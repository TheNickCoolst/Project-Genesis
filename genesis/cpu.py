"""GENESIS-VM: virtual computer, CPU interpreter and devices.

The machine is a complete deterministic 32-bit computer:
  * 4 MiB RAM at 0x00000000 (configurable)
  * console TX/RX, timer, RNG, halt, block device, graphics registers (MMIO)
  * 320x200x32 framebuffer at 0x20000000
  * one block disk backed by a host bytearray

MMIO map (word accesses):
  0x10000000 CONSOLE_TX   write low byte to console
  0x10000004 CONSOLE_RX   read next byte or -1
  0x10000008 TIMER_LO     free-running 64-bit cycle/time counter, low word
  0x1000000C TIMER_HI     high word
  0x10000010 HALT         write exit code
  0x10000014 RANDOM       deterministic xorshift32 next value
  0x10001000 BLK_SECTOR   sector number
  0x10001004 BLK_ADDR     RAM address
  0x10001008 BLK_COUNT    sector count
  0x1000100C BLK_CMD      write 1=read, 2=write
  0x10001010 BLK_STATUS   read 0=ok, nonzero=error
  0x10002000 GFX_INFO     read (height << 16) | width
  0x10002004 GFX_FLUSH    write 1 to publish framebuffer to host
  0x20000000..0x2003E7FF  framebuffer, 320x200 little-endian 0x00RRGGBB words
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import struct
from pathlib import Path
import time
import zlib
from typing import Callable, Iterable

from . import isa
from .formats import Executable, FormatError, parse_executable

MASK32 = 0xFFFFFFFF
SIGN32 = 0x80000000

_unpack_from = struct.unpack_from
_unpack_u32 = struct.Struct("<I").unpack_from
_pack_into = struct.pack_into
_ICODE_LIMIT = 131072

MMIO_BASE = 0x10000000
CONSOLE_TX = 0x10000000
CONSOLE_RX = 0x10000004
TIMER_LO = 0x10000008
TIMER_HI = 0x1000000C
HALT_MMIO = 0x10000010
RANDOM_MMIO = 0x10000014
BLK_SECTOR = 0x10001000
BLK_ADDR = 0x10001004
BLK_COUNT = 0x10001008
BLK_CMD = 0x1000100C
BLK_STATUS = 0x10001010
GFX_INFO = 0x10002000
GFX_FLUSH = 0x10002004
FB_BASE = 0x20000000
FB_WIDTH = 320
FB_HEIGHT = 200
FB_BYTES = FB_WIDTH * FB_HEIGHT * 4
SECTOR_SIZE = 512

# Exception causes (duplicated in spec/isa.json)
EXC_PC_MISALIGNED = 0
EXC_FETCH_FAULT = 1
EXC_ILLEGAL = 2
EXC_BREAKPOINT = 3
EXC_LOAD_MISALIGNED = 4
EXC_LOAD_FAULT = 5
EXC_STORE_MISALIGNED = 6
EXC_STORE_FAULT = 7
EXC_SYSCALL = 8
EXC_ARITHMETIC = 9
EXC_PRIVILEGE = 10
EXC_INVALID_SYSCALL = 11
EXC_TIMER = 12

CSR_STATUS = 0x100
CSR_EPC = 0x101
CSR_ECAUSE = 0x102
CSR_MTVEC = 0x103
CSR_SCRATCH = 0x104
CSR_CYCLE = 0x105
CSR_UBASE = 0x106
CSR_USIZE = 0x107
CSR_TIMECMP = 0x108
CSR_KSP = 0x109
CSR_CTXPTR = 0x10A

# Base-and-bound user window.  The guest kernel sets UBASE to the physical
# slot and USIZE to the window size before returning to user mode; user
# virtual addresses [USER_VIRTUAL_BASE, USER_VIRTUAL_BASE + USIZE) map to
# [UBASE, UBASE + USIZE).  USIZE == 0 keeps the legacy flat-RAM behaviour used
# by small CPU tests that only toggle the privilege bit.
USER_VIRTUAL_BASE = 0x00300000
BOOT_STACK_TOP = 0x000FF000

DEFAULT_LOAD_ADDR = 0x10000


class Trap(Exception):
    def __init__(self, cause: int, message: str = "", value: int = 0):
        self.cause = cause
        self.message = message
        self.value = value
        super().__init__(message)


@dataclass
class StopReason:
    kind: str  # halted, exit, limit, fault, waiting_input, error
    detail: str = ""
    pc: int = 0
    cause: int | None = None


class Machine:
    """A GENESIS virtual computer."""

    def __init__(
        self,
        ram_size: int = 4 * 1024 * 1024,
        disk: bytes | bytearray | None = None,
        *,
        deterministic: bool = True,
        trace: bool = False,
    ) -> None:
        if ram_size < 0x10000 or ram_size % 4:
            raise ValueError("ram_size must be at least 64 KiB and a multiple of 4")
        self.ram_size = ram_size
        self.ram = bytearray(ram_size)
        self.regs = [0] * 16
        self.regs[13] = ram_size - 16  # stack pointer
        self.pc = DEFAULT_LOAD_ADDR
        self.csr: dict[int, int] = {
            CSR_STATUS: 0,
            CSR_EPC: 0,
            CSR_ECAUSE: 0,
            CSR_MTVEC: 0,
            CSR_SCRATCH: 0,
            CSR_UBASE: 0,
            CSR_USIZE: 0,
            CSR_TIMECMP: 0,
            CSR_KSP: 0,
            CSR_CTXPTR: 0,
        }
        self.halted = False
        self.exit_code: int | None = None
        self.cycles = 0
        self.retired = 0
        self.deterministic = deterministic
        self.trace = trace
        self.trace_log: list[str] = []
        # Physical-address instruction decode cache. Invalidated on every RAM
        # write/load/reset; entries also carry the raw word so a direct host
        # edit to the public ram bytearray is detected and re-decoded.
        self._icode: dict[int, tuple[int, int, int, int, int, int, int, int]] = {}
        self.fault: dict[str, object] | None = None
        self.stop_reason = StopReason("limit")
        self.output = bytearray()
        self.on_output: Callable[[int], None] | None = None
        self.input: deque[int] = deque()
        self.on_input: Callable[[], int | None] | None = None
        self.waiting_for_input = False
        self.disk = bytearray(disk) if disk is not None else bytearray()
        self.blk_sector = 0
        self.blk_addr = 0
        self.blk_count = 0
        self.blk_status = 0
        self.reservation_addr: int | None = None
        self.vram = bytearray(FB_BYTES)
        # Dark blue-black background (native framebuffer, not a host canvas).
        for offset in range(0, FB_BYTES, 4):
            self.vram[offset:offset + 4] = struct.pack("<I", 0x00101824)
        self.frame_count = 0
        self.on_frame: Callable[[bytes], None] | None = None
        self.last_frame: bytes | None = None
        self.rng_state = 0x6D2B79F5
        self._start_time = time.monotonic()
        # Counters for analysis and tests.
        self.stats: dict[str, int] = {}

    # ------------------------------------------------------------------
    # Loading and inspection
    # ------------------------------------------------------------------
    def load_bytes(self, addr: int, data: bytes) -> None:
        if addr < 0 or addr + len(data) > self.ram_size:
            raise ValueError(f"load range outside RAM: {addr:#x}+{len(data)}")
        self.ram[addr:addr + len(data)] = data
        self._icode.clear()

    def read_ram(self, addr: int, size: int) -> bytes:
        if addr < 0 or addr + size > self.ram_size:
            raise ValueError(f"RAM read outside RAM: {addr:#x}+{size}")
        return bytes(self.ram[addr:addr + size])

    def load_executable(self, data: bytes | Executable, *, set_sp: bool = True) -> Executable:
        try:
            exe = data if isinstance(data, Executable) else parse_executable(data)
        except FormatError as exc:
            raise FormatError(str(exc)) from exc
        if exe.load_addr < 0 or exe.load_addr + exe.code_size > self.ram_size:
            raise FormatError("executable code dose not fit in RAM")
        if exe.data_size and (exe.data_addr < 0 or exe.data_addr + exe.data_size > self.ram_size):
            raise FormatError("executable data does not fit in RAM")
        if exe.load_addr % 4 or exe.entry % 4:
            raise FormatError("executable load address and entry must be word-aligned")
        self.load_bytes(exe.load_addr, exe.code)
        if exe.data_size:
            self.load_bytes(exe.data_addr, exe.data)
        self.pc = exe.entry
        if set_sp:
            self.regs[13] = self.ram_size - 16
            self.regs[12] = 0
            self.regs[14] = 0
            if exe.entry != exe.load_addr:
                # Application ABI: the header entry is a callable function (fn_main)
                # invoked by the shell via call_ptr.  For standalone host runs, place
                # an ``exit a0`` trampoline at the top of RAM and use it as lr so a
                # normal ``ret`` terminates the machine with the return value.
                trampoline = self.ram_size - 4
                self.load_bytes(trampoline, isa.encode("exit", rd=1).to_bytes(4, "little"))
                self.regs[14] = trampoline
        self.halted = False
        self.exit_code = None
        self.fault = None
        return exe

    def load_executable_file(self, path: str | Path, *, set_sp: bool = True) -> Executable:
        return self.load_executable(Path(path).read_bytes(), set_sp=set_sp)

    def boot_disk(self, disk: bytes | bytearray, *, boot_addr: int = 0x1000) -> None:
        """Virtual firmware: load sector 0 as a flat boot image and start it."""
        if len(disk) < SECTOR_SIZE:
            raise ValueError("disk image is smaller than one sector")
        self.disk = bytearray(disk)
        self.ram[boot_addr:boot_addr + SECTOR_SIZE] = self.disk[:SECTOR_SIZE]
        self._icode.clear()
        self.pc = boot_addr
        self.regs = [0] * 16
        self.regs[13] = BOOT_STACK_TOP
        self.halted = False
        self.exit_code = None
        self.fault = None
        for addr in list(self.csr):
            self.csr[addr] = 0

    def feed(self, data: str | bytes | Iterable[int]) -> None:
        if isinstance(data, str):
            data = data.encode("utf-8")
        for byte in data:
            self.input.append(int(byte))

    def state_dict(self) -> dict[str, object]:
        return {
            "pc": self.pc,
            "regs": list(self.regs),
            "csr": dict(self.csr),
            "halted": self.halted,
            "exit_code": self.exit_code,
            "cycles": self.cycles,
            "retired": self.retired,
            "mode": "user" if self.csr[CSR_STATUS] & 1 else "kernel",
            "reservation": self.reservation_addr,
            "rng": self.rng_state,
        }

    def snapshot(self) -> "Snapshot":
        """Full deterministic machine snapshot (excluding host callbacks)."""
        return Snapshot(
            ram=bytes(self.ram),
            vram=bytes(self.vram),
            regs=tuple(self.regs),
            pc=self.pc,
            csr=dict(self.csr),
            halted=self.halted,
            exit_code=self.exit_code,
            cycles=self.cycles,
            retired=self.retired,
            disk=bytes(self.disk),
            input=tuple(self.input),
            output=bytes(self.output),
            blk=(self.blk_sector, self.blk_addr, self.blk_count, self.blk_status),
            reservation=self.reservation_addr,
            rng=self.rng_state,
            frame_count=self.frame_count,
        )

    def restore(self, snap: "Snapshot") -> None:
        if len(snap.ram) != self.ram_size:
            raise ValueError("snapshot RAM size does not match machine")
        self.ram[:] = snap.ram
        self._icode.clear()
        self.vram[:] = snap.vram
        self.regs = list(snap.regs)
        self.pc = snap.pc
        self.csr = dict(snap.csr)
        self.halted = snap.halted
        self.exit_code = snap.exit_code
        self.cycles = snap.cycles
        self.retired = snap.retired
        self.disk[:] = snap.disk
        self.input = deque(snap.input)
        self.output[:] = snap.output
        self.blk_sector, self.blk_addr, self.blk_count, self.blk_status = snap.blk
        self.reservation_addr = snap.reservation
        self.rng_state = snap.rng
        self.frame_count = snap.frame_count
        self.fault = None

    # ------------------------------------------------------------------
    # Memory and MMIO
    # ------------------------------------------------------------------
    def _map_access(self, addr: int, width: int, kind: str) -> int:
        """Virtual address check/translation for RAM accesses.

        In user mode device registers (MMIO) are privileged; the framebuffer is
        a shared user-writable output surface.  When the user window is active,
        RAM addresses must lie inside it and are relocated to the process slot.
        """
        addr &= MASK32
        if not (self.csr[CSR_STATUS] & 1):
            return addr
        if MMIO_BASE <= addr < MMIO_BASE + 0x100000:
            raise Trap(EXC_PRIVILEGE, f"user access to device address {addr:#010x}")
        if FB_BASE <= addr and addr + width <= FB_BASE + FB_BYTES:
            return addr
        size = self.csr[CSR_USIZE]
        if size == 0:
            # Legacy mode for tiny privilege-bit tests (no process window).
            return addr
        base = self.csr[CSR_UBASE]
        if addr < USER_VIRTUAL_BASE or addr + width > USER_VIRTUAL_BASE + size:
            raise Trap(EXC_PRIVILEGE,
                       f"user {kind} outside user window at {addr:#010x}")
        if base + size > self.ram_size:
            raise Trap(EXC_PRIVILEGE, "user window lies outside RAM")
        phys = base + (addr - USER_VIRTUAL_BASE)
        if phys + width > self.ram_size:
            raise Trap(EXC_PRIVILEGE, f"user {kind} maps outside RAM at {addr:#010x}")
        return phys

    def _timer_value(self) -> int:
        if self.deterministic:
            return self.cycles
        return int((time.monotonic() - self._start_time) * 1_000_000) & 0xFFFFFFFFFFFFFFFF

    def _mmio_read(self, addr: int) -> int:
        if addr == CONSOLE_RX:
            if self.input:
                return self.input.popleft()
            if self.on_input is not None:
                value = self.on_input()
                if value is not None:
                    return value & 0xFF
            self.waiting_for_input = True
            return -1
        if addr == TIMER_LO:
            return self._timer_value() & 0xFFFFFFFF
        if addr == TIMER_HI:
            return (self._timer_value() >> 32) & 0xFFFFFFFF
        if addr == RANDOM_MMIO:
            x = self.rng_state
            x ^= (x << 13) & MASK32
            x ^= x >> 17
            x ^= (x << 5) & MASK32
            self.rng_state = x & MASK32
            return self.rng_state
        if addr == BLK_STATUS:
            return self.blk_status & MASK32
        if addr == GFX_INFO:
            return (FB_HEIGHT << 16) | FB_WIDTH
        if addr == BLK_SECTOR:
            return self.blk_sector & MASK32
        if addr in (CONSOLE_TX, TIMER_LO, TIMER_HI, HALT_MMIO, BLK_ADDR, BLK_COUNT, BLK_CMD, GFX_FLUSH):
            return 0
        raise Trap(EXC_LOAD_FAULT, f"unmapped MMIO read at {addr:#010x}")

    def _mmio_write(self, addr: int, value: int) -> None:
        value &= MASK32
        if addr == CONSOLE_TX:
            byte = value & 0xFF
            self.output.append(byte)
            if self.on_output is not None:
                self.on_output(byte)
            return
        if addr == HALT_MMIO:
            self.halted = True
            self.exit_code = value & 0xFF
            self.stop_reason = StopReason("exit", f"MMIO halt {self.exit_code}", self.pc)
            return
        if addr == BLK_SECTOR:
            self.blk_sector = value
            return
        if addr == BLK_ADDR:
            self.blk_addr = value
            return
        if addr == BLK_COUNT:
            self.blk_count = value
            return
        if addr == BLK_CMD:
            self._block_command(value)
            return
        if addr == GFX_FLUSH:
            self.frame_count += 1
            self.last_frame = bytes(self.vram)
            if self.on_frame is not None:
                self.on_frame(self.last_frame)
            return
        if addr in (CONSOLE_RX, TIMER_LO, TIMER_HI, RANDOM_MMIO, BLK_STATUS, GFX_INFO):
            return  # read-only registers ignore writes
        raise Trap(EXC_STORE_FAULT, f"unmapped MMIO write at {addr:#010x}")

    def _block_command(self, command: int) -> None:
        self.blk_status = 0
        if command not in (1, 2):
            self.blk_status = 2
            return
        sector, addr, count = self.blk_sector, self.blk_addr, self.blk_count
        if count > 65536 or sector + count > len(self.disk) // SECTOR_SIZE:
            self.blk_status = 1
            return
        if addr + count * SECTOR_SIZE > self.ram_size or addr < 0:
            self.blk_status = 3
            return
        host_off = sector * SECTOR_SIZE
        byte_count = count * SECTOR_SIZE
        if command == 1:
            self.ram[addr:addr + byte_count] = self.disk[host_off:host_off + byte_count]
            self._icode.clear()
        else:
            self.disk[host_off:host_off + byte_count] = self.ram[addr:addr + byte_count]

    def read_u8(self, addr: int) -> int:
        addr &= MASK32
        csr = self.csr
        if not (csr[CSR_STATUS] & 1) and addr < self.ram_size:
            return self.ram[addr]
        addr = self._map_access(addr, 1, "load")
        if addr < self.ram_size:
            return self.ram[addr]
        if FB_BASE <= addr < FB_BASE + FB_BYTES:
            return self.vram[addr - FB_BASE]
        if addr % 4 == 0 and MMIO_BASE <= addr < MMIO_BASE + 0x100000:
            return self._mmio_read(addr) & 0xFF
        raise Trap(EXC_LOAD_FAULT, f"load fault at {addr:#010x}")

    def read_u16(self, addr: int) -> int:
        addr &= MASK32
        if addr & 1:
            raise Trap(EXC_LOAD_MISALIGNED, f"misaligned halfword load at {addr:#010x}")
        csr = self.csr
        if not (csr[CSR_STATUS] & 1) and addr + 2 <= self.ram_size:
            ram = self.ram
            return ram[addr] | (ram[addr + 1] << 8)
        addr = self._map_access(addr, 2, "load")
        if addr + 2 <= self.ram_size:
            return self.ram[addr] | (self.ram[addr + 1] << 8)
        if FB_BASE <= addr and addr + 2 <= FB_BASE + FB_BYTES:
            off = addr - FB_BASE
            return self.vram[off] | (self.vram[off + 1] << 8)
        if addr % 4 == 0 and MMIO_BASE <= addr < MMIO_BASE + 0x100000:
            return self._mmio_read(addr) & 0xFFFF
        raise Trap(EXC_LOAD_FAULT, f"load fault at {addr:#010x}")

    def read_u32(self, addr: int) -> int:
        addr &= MASK32
        if addr & 3:
            raise Trap(EXC_LOAD_MISALIGNED, f"misaligned word load at {addr:#010x}")
        csr = self.csr
        if not (csr[CSR_STATUS] & 1) and addr + 4 <= self.ram_size:
            return _unpack_from("<I", self.ram, addr)[0]
        addr = self._map_access(addr, 4, "load")
        if addr + 4 <= self.ram_size:
            return struct.unpack_from("<I", self.ram, addr)[0]
        if FB_BASE <= addr and addr + 4 <= FB_BASE + FB_BYTES:
            return struct.unpack_from("<I", self.vram, addr - FB_BASE)[0]
        if MMIO_BASE <= addr < MMIO_BASE + 0x100000:
            return self._mmio_read(addr) & MASK32
        raise Trap(EXC_LOAD_FAULT, f"load fault at {addr:#010x}")

    def _invalidate_code_range(self, addr: int, width: int) -> None:
        cache = self._icode
        if not cache:
            return
        start = addr & ~3
        end = (addr + width - 1) & ~3
        if start == end:
            cache.pop(start, None)
            return
        while start <= end:
            cache.pop(start, None)
            start += 4

    def write_u8(self, addr: int, value: int) -> None:
        addr &= MASK32
        csr = self.csr
        if not (csr[CSR_STATUS] & 1) and addr < self.ram_size:
            self.ram[addr] = value & 0xFF
            self._invalidate_code_range(addr, 1)
            return
        addr = self._map_access(addr, 1, "store")
        if addr < self.ram_size:
            self.ram[addr] = value & 0xFF
            self._invalidate_code_range(addr, 1)
            return
        if FB_BASE <= addr < FB_BASE + FB_BYTES:
            self.vram[addr - FB_BASE] = value & 0xFF
            return
        if addr % 4 == 0 and MMIO_BASE <= addr < MMIO_BASE + 0x100000:
            self._mmio_write(addr, value)
            return
        raise Trap(EXC_STORE_FAULT, f"store fault at {addr:#010x}")

    def write_u16(self, addr: int, value: int) -> None:
        addr &= MASK32
        if addr & 1:
            raise Trap(EXC_STORE_MISALIGNED, f"misaligned halfword store at {addr:#010x}")
        csr = self.csr
        if not (csr[CSR_STATUS] & 1) and addr + 2 <= self.ram_size:
            self.ram[addr:addr + 2] = struct.pack("<H", value & 0xFFFF)
            self._invalidate_code_range(addr, 2)
            return
        addr = self._map_access(addr, 2, "store")
        if addr + 2 <= self.ram_size:
            self.ram[addr:addr + 2] = struct.pack("<H", value & 0xFFFF)
            self._invalidate_code_range(addr, 2)
            return
        if FB_BASE <= addr and addr + 2 <= FB_BASE + FB_BYTES:
            off = addr - FB_BASE
            self.vram[off:off + 2] = struct.pack("<H", value & 0xFFFF)
            return
        if addr % 4 == 0 and MMIO_BASE <= addr < MMIO_BASE + 0x100000:
            self._mmio_write(addr, value & 0xFFFF)
            return
        raise Trap(EXC_STORE_FAULT, f"store fault at {addr:#010x}")

    def write_u32(self, addr: int, value: int) -> None:
        addr &= MASK32
        if addr & 3:
            raise Trap(EXC_STORE_MISALIGNED, f"misaligned word store at {addr:#010x}")
        csr = self.csr
        if not (csr[CSR_STATUS] & 1) and addr + 4 <= self.ram_size:
            _pack_into("<I", self.ram, addr, value & MASK32)
            self._invalidate_code_range(addr, 4)
            return
        addr = self._map_access(addr, 4, "store")
        if addr + 4 <= self.ram_size:
            _pack_into("<I", self.ram, addr, value & MASK32)
            self._invalidate_code_range(addr, 4)
            return
        if FB_BASE <= addr and addr + 4 <= FB_BASE + FB_BYTES:
            struct.pack_into("<I", self.vram, addr - FB_BASE, value & MASK32)
            return
        if MMIO_BASE <= addr < MMIO_BASE + 0x100000:
            self._mmio_write(addr, value)
            return
        raise Trap(EXC_STORE_FAULT, f"store fault at {addr:#010x}")

    def _fetch(self, addr: int) -> int:
        if addr & 3:
            raise Trap(EXC_PC_MISALIGNED, f"misaligned PC {addr:#010x}")
        addr = self._map_access(addr, 4, "fetch")
        if addr + 4 > self.ram_size:
            raise Trap(EXC_FETCH_FAULT, f"instruction fetch outside RAM at {addr:#010x}")
        return struct.unpack_from("<I", self.ram, addr)[0]

    # ------------------------------------------------------------------
    # Traps and CSRs
    # ------------------------------------------------------------------
    def _save_context(self, ctx: int, fault_pc: int, old_status: int) -> bool:
        """Write the trapping process context to a 16-word block in RAM."""
        ctx &= MASK32
        if ctx == 0 or (ctx & 3) or ctx + 64 > self.ram_size:
            return False
        regs = self.regs
        # a0..a7, t0..t2, fp, sp, lr, pc, status
        words = [regs[i] & MASK32 for i in range(1, 12)] + [
            regs[12] & MASK32, regs[13] & MASK32, regs[14] & MASK32,
            fault_pc & MASK32, old_status & 3,
        ]
        for i, word in enumerate(words):
            struct.pack_into("<I", self.ram, ctx + i * 4, word & MASK32)
        return True

    def _load_context(self, ctx: int) -> bool:
        ctx &= MASK32
        if ctx == 0 or (ctx & 3) or ctx + 64 > self.ram_size:
            return False
        words = [struct.unpack_from("<I", self.ram, ctx + i * 4)[0] for i in range(16)]
        self.regs = [0] * 16
        for i in range(14):
            self.regs[i + 1] = words[i]
        self.pc = words[14] & MASK32
        self.csr[CSR_STATUS] = words[15] & 3
        self.reservation_addr = None
        return True

    def _enter_trap(self, fault_pc: int, cause: int, message: str = "") -> None:
        self.csr[CSR_EPC] = fault_pc & MASK32
        self.csr[CSR_ECAUSE] = cause & MASK32
        old_status = self.csr[CSR_STATUS]
        vector = self.csr[CSR_MTVEC]
        if vector == 0:
            self.halted = True
            self.fault = {"cause": cause, "message": message, "pc": fault_pc}
            self.exit_code = 128 + (cause & 0x7F)
            self.stop_reason = StopReason("fault", message, fault_pc, cause)
            return
        ctx = self.csr[CSR_CTXPTR]
        if ctx:
            if not self._save_context(ctx, fault_pc, old_status):
                self.halted = True
                self.fault = {"cause": cause, "message": "invalid trap context pointer",
                              "pc": fault_pc}
                self.exit_code = 128 + (cause & 0x7F)
                self.stop_reason = StopReason("fault", "invalid trap context pointer", fault_pc, cause)
                return
            # Kernel trap handler always runs on its own stack with fresh GPRs.
            # A trap invalidates any pending LR/SC reservation.
            self.regs = [0] * 16
            self.regs[13] = self.csr[CSR_KSP] & MASK32
            self.reservation_addr = None
        prev_mode = old_status & 1
        prev_ie = (old_status >> 1) & 1
        # kernel mode, interrupts disabled; previous privilege/IE saved in bits 2/3
        self.csr[CSR_STATUS] = (prev_mode << 2) | (prev_ie << 3)
        self.pc = vector & ~3

    def _csr_read(self, addr: int) -> int:
        if (self.csr[CSR_STATUS] & 1) and addr not in (CSR_STATUS, CSR_SCRATCH, CSR_CYCLE):
            raise Trap(EXC_PRIVILEGE, f"user CSR read from {addr:#x}")
        if addr == CSR_CYCLE:
            return self.retired & MASK32
        return self.csr.get(addr, 0) & MASK32

    def _csr_write(self, addr: int, value: int) -> None:
        if (self.csr[CSR_STATUS] & 1) and addr != CSR_SCRATCH:
            raise Trap(EXC_PRIVILEGE, f"user CSR write to {addr:#x}")
        if addr == CSR_CYCLE:
            return
        self.csr[addr] = value & MASK32

    def _timer_pending(self) -> bool:
        if not (self.csr[CSR_STATUS] & 2):
            return False
        compare = self.csr[CSR_TIMECMP]
        if compare == 0:
            return False
        return self._timer_value() >= compare

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    def _reg(self, index: int, pc: int) -> int:
        if index == 0:
            return 0
        if index == 15:
            return (pc + 4) & MASK32
        return self.regs[index] & MASK32

    def _set_reg(self, index: int, value: int) -> None:
        if index != 0 and index != 15:
            self.regs[index] = value & MASK32

    def step(self) -> bool:
        """Execute one instruction.  Returns False when the CPU is stopped."""
        if self.halted:
            return False
        self.waiting_for_input = False
        pc = self.pc & MASK32
        csr = self.csr
        status = csr[CSR_STATUS]
        if status & 2:
            compare = csr[CSR_TIMECMP]
            if compare and (self.cycles >= compare if self.deterministic
                            else self._timer_pending()):
                self._enter_trap(pc, EXC_TIMER, "timer interrupt")
                return not self.halted
        ram = self.ram
        ram_size = self.ram_size
        if not (status & 1) and not (pc & 3) and pc + 4 <= ram_size:
            # Kernel-mode fast path for the boot-dominant instructions.  The
            # general path below keeps all user-mode/MMIO/trap semantics.
            word = _unpack_from("<I", ram, pc)[0]
            self.pc = (pc + 4) & MASK32
            self.cycles += 1
            icache = self._icode
            entry = icache.get(pc)
            if entry is None or entry[0] != word:
                op = (word >> 24) & 0xFF
                rd = (word >> 20) & 0xF
                rs1 = (word >> 16) & 0xF
                rs2 = (word >> 12) & 0xF
                imm16u = word & 0xFFFF
                entry = (word, op, rd, rs1, rs2, isa.s16(imm16u), imm16u,
                         isa.s20(word & 0xFFFFF))
                if len(icache) >= _ICODE_LIMIT:
                    icache.clear()
                icache[pc] = entry
            try:
                _, op, rd, rs1, rs2, imm16, imm16u, imm20 = entry
                regs = self.regs
                pc4 = (pc + 4) & MASK32
                if op == 0x28:  # addi
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = (a + imm16) & MASK32
                elif op == 0x48:  # jal
                    if rd and rd != 15:
                        regs[rd] = pc4
                    self.pc = (pc + imm20 * 4) & MASK32
                elif op == 0x40:  # beq
                    a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
                    b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if a == b:
                        self.pc = (pc + imm16 * 4) & MASK32
                elif op == 0x19:  # xor
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = a ^ b
                elif op == 0x12:  # mul
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = (a * b) & MASK32
                elif op == 0x22:  # lbu
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    addr = (a + imm16) & MASK32
                    val = ram[addr] if addr < ram_size else self.read_u8(addr)
                    if rd and rd != 15:
                        regs[rd] = val
                elif op == 0x20:  # lw
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    addr = (a + imm16) & MASK32
                    if (addr & 3) == 0 and addr + 4 <= ram_size:
                        val = _unpack_from("<I", ram, addr)[0]
                    else:
                        val = self.read_u32(addr)
                    if rd and rd != 15:
                        regs[rd] = val
                elif op == 0x27:  # sw
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    addr = (a + imm16) & MASK32
                    val = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
                    if (addr & 3) == 0 and addr + 4 <= ram_size:
                        _pack_into("<I", ram, addr, val)
                        if icache:
                            icache.pop(addr & ~3, None)
                    else:
                        self.write_u32(addr, val)
                elif op == 0x03:  # movi
                    if rd and rd != 15:
                        regs[rd] = imm16 & MASK32
                elif op == 0x10:  # add
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = (a + b) & MASK32
                elif op == 0x04:  # movhi
                    if rd and rd != 15:
                        regs[rd] = (imm16u << 16) & MASK32
                elif op == 0x2B:  # ori
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = a | imm16u
                elif op == 0x2D:  # shli
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = (a << (imm16u & 31)) & MASK32
                elif op == 0x44:  # bltu
                    a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
                    b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if a < b:
                        self.pc = (pc + imm16 * 4) & MASK32
                elif op == 0x02:  # mov
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = a
                elif op == 0x43:  # bge
                    a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
                    b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    sa = a - 0x100000000 if a & SIGN32 else a
                    sb = b - 0x100000000 if b & SIGN32 else b
                    if sa >= sb:
                        self.pc = (pc + imm16 * 4) & MASK32
                elif op == 0x1F:  # sltu
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = 1 if a < b else 0
                elif op == 0x49:  # jalr
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    target = (a + imm16) & MASK32 & ~3
                    if rd and rd != 15:
                        regs[rd] = pc4
                    self.pc = target
                elif op == 0x41:  # bne
                    a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
                    b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if a != b:
                        self.pc = (pc + imm16 * 4) & MASK32
                else:
                    self._execute(word, pc, entry)
            except Trap as trap:
                self._enter_trap(pc, trap.cause, trap.message)
        else:
            fast_phys = -1
            if not (pc & 3):
                if MMIO_BASE <= pc < MMIO_BASE + 0x100000:
                    pass  # user MMIO fetch trap via the slow path
                elif FB_BASE <= pc and pc + 4 <= FB_BASE + FB_BYTES:
                    pass  # fetch fault via the slow path
                else:
                    size = csr[CSR_USIZE]
                    if size == 0:
                        if pc + 4 <= ram_size:
                            fast_phys = pc
                    else:
                        base = csr[CSR_UBASE]
                        if (pc >= USER_VIRTUAL_BASE
                                and pc + 4 <= USER_VIRTUAL_BASE + size
                                and base + size <= ram_size):
                            phys = base + (pc - USER_VIRTUAL_BASE)
                            if phys + 4 <= ram_size:
                                fast_phys = phys
            try:
                if fast_phys >= 0:
                    word = _unpack_from("<I", ram, fast_phys)[0]
                else:
                    word = self._fetch(pc)
            except Trap as trap:
                self._enter_trap(pc, trap.cause, trap.message)
                return not self.halted
            self.pc = (pc + 4) & MASK32
            self.cycles += 1
            entry = None
            if fast_phys >= 0:
                icache = self._icode
                entry = icache.get(fast_phys)
                if entry is None or entry[0] != word:
                    op = (word >> 24) & 0xFF
                    rd = (word >> 20) & 0xF
                    rs1 = (word >> 16) & 0xF
                    rs2 = (word >> 12) & 0xF
                    imm16u = word & 0xFFFF
                    entry = (word, op, rd, rs1, rs2, isa.s16(imm16u), imm16u,
                             isa.s20(word & 0xFFFFF))
                    if len(icache) >= _ICODE_LIMIT:
                        icache.clear()
                    icache[fast_phys] = entry
            try:
                self._execute(word, pc, entry)
            except Trap as trap:
                self._enter_trap(pc, trap.cause, trap.message)
        self.regs[0] = 0
        self.retired += 1
        if self.trace:
            line = f"{pc:08x}: {word:08x} {self._disasm_for_trace(word)}"
            self.trace_log.append(line)
            if len(self.trace_log) > 10000:
                del self.trace_log[:5000]
            if getattr(self, "_trace_echo", False):
                print(line)
        return not self.halted

    def _disasm_for_trace(self, word: int) -> str:
        from .disasm import disassemble_word
        return disassemble_word(word, self.pc - 4, self)

    def _execute(self, word: int, pc: int, decoded=None) -> None:
        if decoded is None:
            op = (word >> 24) & 0xFF
            rd = (word >> 20) & 0xF
            rs1 = (word >> 16) & 0xF
            rs2 = (word >> 12) & 0xF
            imm16u = word & 0xFFFF
            imm16 = isa.s16(imm16u)
            imm20 = isa.s20(word & 0xFFFFF)
        else:
            _, op, rd, rs1, rs2, imm16, imm16u, imm20 = decoded
        regs = self.regs
        pc4 = (pc + 4) & MASK32
        csr = self.csr
        status = csr[CSR_STATUS]
        ram = self.ram
        ram_size = self.ram_size
        icache = self._icode

        # Hot straight-line / memory / branch paths.  Rare opcodes fall back
        # to the generic path below; all of them keep the exact trap and
        # privilege semantics.
        if op == 0x28:  # addi
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if rd and rd != 15:
                regs[rd] = (a + imm16) & MASK32
            return
        if op == 0x20:  # lw
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            addr = (a + imm16) & MASK32
            val = None
            if (addr & 3) == 0:
                if not (status & 1):
                    if addr + 4 <= ram_size:
                        val = _unpack_from("<I", ram, addr)[0]
                elif MMIO_BASE <= addr < MMIO_BASE + 0x100000:
                    pass
                elif FB_BASE <= addr and addr + 4 <= FB_BASE + FB_BYTES:
                    val = _unpack_from("<I", self.vram, addr - FB_BASE)[0]
                else:
                    size = csr[CSR_USIZE]
                    if size == 0:
                        if addr + 4 <= ram_size:
                            val = _unpack_from("<I", ram, addr)[0]
                    else:
                        base = csr[CSR_UBASE]
                        if (addr >= USER_VIRTUAL_BASE
                                and addr + 4 <= USER_VIRTUAL_BASE + size
                                and base + size <= ram_size):
                            phys = base + (addr - USER_VIRTUAL_BASE)
                            if phys + 4 <= ram_size:
                                val = _unpack_from("<I", ram, phys)[0]
            if val is None:
                val = self.read_u32(addr)
            if rd and rd != 15:
                regs[rd] = val
            return
        if op == 0x27:  # sw
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            addr = (a + imm16) & MASK32
            val = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
            done = False
            if (addr & 3) == 0:
                if not (status & 1):
                    if addr + 4 <= ram_size:
                        _pack_into("<I", ram, addr, val)
                        if icache:
                            icache.pop(addr & ~3, None)
                        done = True
                elif MMIO_BASE <= addr < MMIO_BASE + 0x100000:
                    pass
                elif FB_BASE <= addr and addr + 4 <= FB_BASE + FB_BYTES:
                    _pack_into("<I", self.vram, addr - FB_BASE, val)
                    done = True
                else:
                    size = csr[CSR_USIZE]
                    if size == 0:
                        if addr + 4 <= ram_size:
                            _pack_into("<I", ram, addr, val)
                            if icache:
                                icache.pop(addr & ~3, None)
                            done = True
                    else:
                        base = csr[CSR_UBASE]
                        if (addr >= USER_VIRTUAL_BASE
                                and addr + 4 <= USER_VIRTUAL_BASE + size
                                and base + size <= ram_size):
                            phys = base + (addr - USER_VIRTUAL_BASE)
                            if phys + 4 <= ram_size:
                                _pack_into("<I", ram, phys, val)
                                if icache:
                                    key = phys & ~3
                                    icache.pop(key, None)
                                    if phys & 3:
                                        icache.pop(key + 4, None)
                                done = True
            if not done:
                self.write_u32(addr, val)
            return
        if op == 0x10:  # add
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if rd and rd != 15:
                regs[rd] = (a + b) & MASK32
            return
        if op == 0x03:  # movi
            if rd and rd != 15:
                regs[rd] = imm16 & MASK32
            return
        if op == 0x40:  # beq
            a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
            b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if a == b:
                self.pc = (pc + imm16 * 4) & MASK32
            return
        if op == 0x41:  # bne
            a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
            b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if a != b:
                self.pc = (pc + imm16 * 4) & MASK32
            return
        if op == 0x48:  # jal
            if rd and rd != 15:
                regs[rd] = pc4
            self.pc = (pc + imm20 * 4) & MASK32
            return
        if op == 0x22:  # lbu
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            addr = (a + imm16) & MASK32
            if not (status & 1) and addr < ram_size:
                val = ram[addr]
            else:
                val = self.read_u8(addr)
            if rd and rd != 15:
                regs[rd] = val
            return
        if op == 0x25:  # sb
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            addr = (a + imm16) & MASK32
            val = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
            if not (status & 1) and addr < ram_size:
                ram[addr] = val & 0xFF
                if icache:
                    icache.pop(addr & ~3, None)
            else:
                self.write_u8(addr, val)
            return
        if op == 0x02:  # mov
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if rd and rd != 15:
                regs[rd] = a
            return
        if op == 0x11:  # sub
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if rd and rd != 15:
                regs[rd] = (a - b) & MASK32
            return
        if op == 0x12:  # mul
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if rd and rd != 15:
                regs[rd] = (a * b) & MASK32
            return
        if op == 0x04:  # movhi
            if rd and rd != 15:
                regs[rd] = (imm16u << 16) & MASK32
            return
        if op == 0x49:  # jalr
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            target = (a + imm16) & MASK32 & ~3
            if rd and rd != 15:
                regs[rd] = pc4
            self.pc = target
            return
        if op == 0x29:  # subi
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if rd and rd != 15:
                regs[rd] = (a - imm16) & MASK32
            return
        if op == 0x21:  # lb
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            addr = (a + imm16) & MASK32
            if not (status & 1) and addr < ram_size:
                val = ram[addr]
                if val & 0x80:
                    val -= 0x100
            else:
                val = self.read_u8(addr)
                if val & 0x80:
                    val -= 0x100
            if rd and rd != 15:
                regs[rd] = val
            return
        if op == 0x23:  # lh
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            addr = (a + imm16) & MASK32
            if (addr & 1) == 0 and not (status & 1) and addr + 2 <= ram_size:
                val = ram[addr] | (ram[addr + 1] << 8)
            else:
                val = self.read_u16(addr)
            if val & 0x8000:
                val -= 0x10000
            if rd and rd != 15:
                regs[rd] = val
            return
        if op == 0x24:  # lhu
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            addr = (a + imm16) & MASK32
            if (addr & 1) == 0 and not (status & 1) and addr + 2 <= ram_size:
                val = ram[addr] | (ram[addr + 1] << 8)
            else:
                val = self.read_u16(addr)
            if rd and rd != 15:
                regs[rd] = val
            return
        if op == 0x26:  # sh
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            addr = (a + imm16) & MASK32
            val = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
            if (addr & 1) == 0 and not (status & 1) and addr + 2 <= ram_size:
                _pack_into("<H", ram, addr, val & 0xFFFF)
                if icache:
                    icache.pop(addr & ~3, None)
            else:
                self.write_u16(addr, val)
            return
        if op == 0x2A:  # andi
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if rd and rd != 15:
                regs[rd] = a & (imm16 & MASK32)
            return
        if op == 0x2B:  # ori
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if rd and rd != 15:
                regs[rd] = a | imm16u
            return
        if op == 0x2C:  # xori
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if rd and rd != 15:
                regs[rd] = a ^ imm16u
            return
        if op == 0x2D:  # shli
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if rd and rd != 15:
                regs[rd] = (a << (imm16u & 31)) & MASK32
            return
        if op == 0x2E:  # shri
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if rd and rd != 15:
                regs[rd] = a >> (imm16u & 31)
            return
        if op == 0x2F:  # sari
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if a & SIGN32:
                a -= 0x100000000
            if rd and rd != 15:
                regs[rd] = (a >> (imm16u & 31)) & MASK32
            return
        if op == 0x17:  # and
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if rd and rd != 15:
                regs[rd] = a & b
            return
        if op == 0x18:  # or
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if rd and rd != 15:
                regs[rd] = a | b
            return
        if op == 0x19:  # xor
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if rd and rd != 15:
                regs[rd] = a ^ b
            return
        if op == 0x1A:  # not
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if rd and rd != 15:
                regs[rd] = (~a) & MASK32
            return
        if op == 0x1B:  # shl
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if rd and rd != 15:
                regs[rd] = (a << (b & 31)) & MASK32
            return
        if op == 0x1C:  # shr
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if rd and rd != 15:
                regs[rd] = a >> (b & 31)
            return
        if op == 0x1D:  # sar
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if a & SIGN32:
                a -= 0x100000000
            if rd and rd != 15:
                regs[rd] = (a >> (b & 31)) & MASK32
            return
        if op == 0x1E:  # slt
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if a & SIGN32:
                a -= 0x100000000
            if b & SIGN32:
                b -= 0x100000000
            if rd and rd != 15:
                regs[rd] = 1 if a < b else 0
            return
        if op == 0x1F:  # sltu
            a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
            if rd and rd != 15:
                regs[rd] = 1 if a < b else 0
            return
        if 0x42 <= op <= 0x47:  # blt/bge/bltu/bgeu/bgt/ble
            a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
            b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
            if op == 0x44:
                take = a < b
            elif op == 0x45:
                take = a >= b
            else:
                sa = a - 0x100000000 if a & SIGN32 else a
                sb = b - 0x100000000 if b & SIGN32 else b
                if op == 0x42:
                    take = sa < sb
                elif op == 0x43:
                    take = sa >= sb
                elif op == 0x46:
                    take = sa > sb
                else:
                    take = sa <= sb
            if take:
                self.pc = (pc + imm16 * 4) & MASK32
            return

        if (status & 1) and op in (0x01, 0x61, 0x64, 0x7E, 0x7F):
            raise Trap(EXC_PRIVILEGE, f"privileged instruction {op:#04x} in user mode")
        reg = lambda index: self._reg(index, pc)
        setr = self._set_reg
        if op == 0x00:  # nop
            return
        if op == 0x01:  # halt
            self.halted = True
            self.exit_code = (word & 0xFFFFF) & 0xFF
            self.stop_reason = StopReason("halt", f"halt {self.exit_code}", pc)
            return
        if op == 0x02:  # mov
            setr(rd, reg(rs1)); return
        if op == 0x03:  # movi
            setr(rd, imm16 & MASK32); return
        if op == 0x04:  # movhi
            setr(rd, (imm16u << 16) & MASK32); return
        if op == 0x10:  # add
            setr(rd, reg(rs1) + reg(rs2)); return
        if op == 0x11:  # sub
            setr(rd, reg(rs1) - reg(rs2)); return
        if op == 0x12:  # mul
            setr(rd, reg(rs1) * reg(rs2)); return
        if op == 0x13:  # div
            a, b = isa.s32(reg(rs1)), isa.s32(reg(rs2))
            if b == 0:
                raise Trap(EXC_ARITHMETIC, "signed division by zero")
            q = abs(a) // abs(b)
            if (a < 0) != (b < 0):
                q = -q
            setr(rd, q)
            return
        if op == 0x14:  # divu
            a, b = reg(rs1), reg(rs2)
            if b == 0:
                raise Trap(EXC_ARITHMETIC, "unsigned division by zero")
            setr(rd, a // b)
            return
        if op == 0x15:  # mod
            a, b = isa.s32(reg(rs1)), isa.s32(reg(rs2))
            if b == 0:
                raise Trap(EXC_ARITHMETIC, "signed modulo by zero")
            r = abs(a) % abs(b)
            if a < 0:
                r = -r
            setr(rd, r)
            return
        if op == 0x16:  # modu
            a, b = reg(rs1), reg(rs2)
            if b == 0:
                raise Trap(EXC_ARITHMETIC, "unsigned modulo by zero")
            setr(rd, a % b)
            return
        if op == 0x17:
            setr(rd, reg(rs1) & reg(rs2)); return
        if op == 0x18:
            setr(rd, reg(rs1) | reg(rs2)); return
        if op == 0x19:
            setr(rd, reg(rs1) ^ reg(rs2)); return
        if op == 0x1A:
            setr(rd, ~reg(rs1)); return
        if op == 0x1B:
            setr(rd, reg(rs1) << (reg(rs2) & 31)); return
        if op == 0x1C:
            setr(rd, reg(rs1) >> (reg(rs2) & 31)); return
        if op == 0x1D:
            setr(rd, isa.s32(reg(rs1)) >> (reg(rs2) & 31)); return
        if op == 0x1E:
            setr(rd, 1 if isa.s32(reg(rs1)) < isa.s32(reg(rs2)) else 0); return
        if op == 0x1F:
            setr(rd, 1 if reg(rs1) < reg(rs2) else 0); return
        if op == 0x20:  # lw
            addr = (reg(rs1) + imm16) & MASK32
            setr(rd, self.read_u32(addr)); return
        if op == 0x21:  # lb
            addr = (reg(rs1) + imm16) & MASK32
            value = self.read_u8(addr)
            setr(rd, value - 0x100 if value & 0x80 else value); return
        if op == 0x22:  # lbu
            addr = (reg(rs1) + imm16) & MASK32
            setr(rd, self.read_u8(addr)); return
        if op == 0x23:  # lh
            addr = (reg(rs1) + imm16) & MASK32
            value = self.read_u16(addr)
            setr(rd, value - 0x10000 if value & 0x8000 else value); return
        if op == 0x24:  # lhu
            addr = (reg(rs1) + imm16) & MASK32
            setr(rd, self.read_u16(addr)); return
        if op == 0x25:  # sb
            addr = (reg(rs1) + imm16) & MASK32
            self.write_u8(addr, reg(rd)); return
        if op == 0x26:  # sh
            addr = (reg(rs1) + imm16) & MASK32
            self.write_u16(addr, reg(rd)); return
        if op == 0x27:  # sw
            addr = (reg(rs1) + imm16) & MASK32
            self.write_u32(addr, reg(rd)); return
        if op == 0x28:
            setr(rd, reg(rs1) + imm16); return
        if op == 0x29:
            setr(rd, reg(rs1) - imm16); return
        if op == 0x2A:
            setr(rd, reg(rs1) & (imm16 & MASK32)); return
        if op == 0x2B:
            setr(rd, reg(rs1) | imm16u); return
        if op == 0x2C:
            setr(rd, reg(rs1) ^ imm16u); return
        if op == 0x2D:
            setr(rd, reg(rs1) << (imm16u & 31)); return
        if op == 0x2E:
            setr(rd, reg(rs1) >> (imm16u & 31)); return
        if op == 0x2F:
            setr(rd, isa.s32(reg(rs1)) >> (imm16u & 31)); return
        if 0x40 <= op <= 0x47:  # branches (B format registers sit at bits 23..16)
            a, b = reg((word >> 20) & 0xF), reg((word >> 16) & 0xF)
            sa, sb = isa.s32(a), isa.s32(b)
            take = {
                0x40: a == b,
                0x41: a != b,
                0x42: sa < sb,
                0x43: sa >= sb,
                0x44: a < b,
                0x45: a >= b,
                0x46: sa > sb,
                0x47: sa <= sb,
            }[op]
            if take:
                self.pc = (pc + imm16 * 4) & MASK32
            return
        if op == 0x48:  # jal
            setr(rd, (pc + 4) & MASK32)
            self.pc = (pc + imm20 * 4) & MASK32
            return
        if op == 0x49:  # jalr
            target = (reg(rs1) + imm16) & MASK32 & ~3
            setr(rd, (pc + 4) & MASK32)
            self.pc = target
            return
        if op == 0x60:  # syscall
            raise Trap(EXC_SYSCALL, f"syscall {imm16u}", imm16u)
        if op == 0x61:  # iret
            ctx = self.csr[CSR_CTXPTR]
            if ctx and self._load_context(ctx):
                return
            old = self.csr[CSR_STATUS]
            self.csr[CSR_STATUS] = ((old >> 2) & 1) | (((old >> 3) & 1) << 1)
            self.pc = self.csr[CSR_EPC] & MASK32
            return
        if op == 0x62:  # csrr: rd, csr
            setr(rd, self._csr_read(imm16u)); return
        if op == 0x63:  # csrw: rd is source, imm is csr
            self._csr_write(imm16u, reg(rd)); return
        if op == 0x64:  # wfi
            return
        if op == 0x65:  # ebreak
            raise Trap(EXC_BREAKPOINT, f"breakpoint {imm16u}")
        if op in (0x70, 0x71, 0x72, 0x73, 0x74):
            addr = reg(rs1)
            if op == 0x70:  # lr.w
                value = self.read_u32(addr)
                self.reservation_addr = addr
                setr(rd, value)
                return
            if op == 0x71:  # sc.w
                if self.reservation_addr == addr:
                    self.write_u32(addr, reg(rs2))
                    self.reservation_addr = None
                    setr(rd, 0)
                else:
                    setr(rd, 1)
                return
            old = self.read_u32(addr)
            if op == 0x72:
                self.write_u32(addr, old + reg(rs2))
            elif op == 0x73:
                self.write_u32(addr, reg(rs2))
            else:
                self.write_u32(addr, old ^ reg(rs2))
            setr(rd, old)
            return
        if op in (0x75, 0x76):
            return
        if op == 0x7E:  # exit rd
            self.halted = True
            self.exit_code = reg(rd) & 0xFF
            self.stop_reason = StopReason("exit", f"exit {self.exit_code}", pc)
            return
        if op == 0x7F:  # halt imm20 (already caught by 0x01? no, 0x7F is real)
            self.halted = True
            self.exit_code = imm20 & 0xFF
            self.stop_reason = StopReason("halt", f"halt {self.exit_code}", pc)
            return
        raise Trap(EXC_ILLEGAL, f"illegal opcode {op:#04x}")

    def run(self, max_steps: int = 1_000_000, *, stop_on_input_empty: bool = False) -> StopReason:
        """Run until halt/fault or step budget is reached."""
        steps = 0
        step = self.step
        if stop_on_input_empty or self.trace:
            while steps < max_steps and not self.halted:
                pc = self.pc
                step()
                steps += 1
                if stop_on_input_empty and self.waiting_for_input:
                    self.stop_reason = StopReason("waiting_input", "waiting for console input", pc)
                    return self.stop_reason
        else:
            # Tight kernel loop: keeps the hot machine state in locals and
            # only calls step() for slow paths (user mode, traps, MMIO, timer,
            # unknown opcodes).  Semantics, cycles and retired counts match
            # step() exactly.
            ram = self.ram
            ram_size = self.ram_size
            icache = self._icode
            csr = self.csr
            regs = self.regs
            regs[0] = 0
            pc = self.pc & MASK32
            cycles = self.cycles
            retired = self.retired
            unpack_from = _unpack_u32
            pack_into = _pack_into
            status = csr[CSR_STATUS]
            timecmp = csr[CSR_TIMECMP]
            timer_check = bool((status & 2) and timecmp)
            deterministic = self.deterministic
            halted = self.halted
            while steps < max_steps and not halted:
                if (status & 1) or (pc & 3) or pc + 4 > ram_size:
                    self.pc = pc
                    self.cycles = cycles
                    self.retired = retired
                    step()
                    steps += 1
                    if self.halted:
                        pc = self.pc & MASK32
                        cycles = self.cycles
                        retired = self.retired
                        break
                    ram = self.ram
                    ram_size = self.ram_size
                    icache = self._icode
                    csr = self.csr
                    regs = self.regs
                    pc = self.pc & MASK32
                    cycles = self.cycles
                    retired = self.retired
                    status = csr[CSR_STATUS]
                    timecmp = csr[CSR_TIMECMP]
                    timer_check = bool((status & 2) and timecmp)
                    continue
                if timer_check and (cycles >= timecmp if deterministic
                                    else self._timer_pending()):
                    self.pc = pc
                    self.cycles = cycles
                    self.retired = retired
                    step()
                    steps += 1
                    if self.halted:
                        pc = self.pc & MASK32
                        cycles = self.cycles
                        retired = self.retired
                        break
                    ram = self.ram
                    ram_size = self.ram_size
                    icache = self._icode
                    csr = self.csr
                    regs = self.regs
                    pc = self.pc & MASK32
                    cycles = self.cycles
                    retired = self.retired
                    status = csr[CSR_STATUS]
                    timecmp = csr[CSR_TIMECMP]
                    timer_check = bool((status & 2) and timecmp)
                    continue
                if self.waiting_for_input:
                    self.waiting_for_input = False
                word = unpack_from(ram, pc)[0]
                try:
                    entry = icache[pc]
                    if entry[0] != word:
                        raise KeyError
                except KeyError:
                    op = (word >> 24) & 0xFF
                    rd = (word >> 20) & 0xF
                    rs1 = (word >> 16) & 0xF
                    rs2 = (word >> 12) & 0xF
                    imm16u = word & 0xFFFF
                    entry = (word, op, rd, rs1, rs2, isa.s16(imm16u), imm16u,
                             isa.s20(word & 0xFFFFF))
                    if len(icache) >= _ICODE_LIMIT:
                        icache.clear()
                    icache[pc] = entry
                _, op, rd, rs1, rs2, imm16, imm16u, imm20 = entry
                pc4 = (pc + 4) & MASK32
                next_pc = pc4
                if op == 0x28:  # addi
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = (a + imm16) & MASK32
                elif op == 0x48:  # jal
                    if rd and rd != 15:
                        regs[rd] = pc4
                    next_pc = (pc + imm20 * 4) & MASK32
                elif op == 0x40:  # beq
                    a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
                    b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if a == b:
                        next_pc = (pc + imm16 * 4) & MASK32
                elif op == 0x19:  # xor
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = a ^ b
                elif op == 0x12:  # mul
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = (a * b) & MASK32
                elif op == 0x22:  # lbu
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    addr = (a + imm16) & MASK32
                    if addr < ram_size:
                        if rd and rd != 15:
                            regs[rd] = ram[addr]
                    else:
                        next_pc = -1
                elif op == 0x20:  # lw
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    addr = (a + imm16) & MASK32
                    if (addr & 3) == 0 and addr + 4 <= ram_size:
                        if rd and rd != 15:
                            regs[rd] = unpack_from(ram, addr)[0]
                    else:
                        next_pc = -1
                elif op == 0x27:  # sw
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    addr = (a + imm16) & MASK32
                    if (addr & 3) == 0 and addr + 4 <= ram_size:
                        val = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
                        pack_into("<I", ram, addr, val)
                        if icache:
                            icache.pop(addr & ~3, None)
                    else:
                        next_pc = -1
                elif op == 0x03:  # movi
                    if rd and rd != 15:
                        regs[rd] = imm16 & MASK32
                elif op == 0x10:  # add
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = (a + b) & MASK32
                elif op == 0x04:  # movhi
                    if rd and rd != 15:
                        regs[rd] = (imm16u << 16) & MASK32
                elif op == 0x2B:  # ori
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = a | imm16u
                elif op == 0x2D:  # shli
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = (a << (imm16u & 31)) & MASK32
                elif op == 0x44:  # bltu
                    a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
                    b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if a < b:
                        next_pc = (pc + imm16 * 4) & MASK32
                elif op == 0x02:  # mov
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = a
                elif op == 0x43:  # bge
                    a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
                    b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    sa = a - 0x100000000 if a & SIGN32 else a
                    sb = b - 0x100000000 if b & SIGN32 else b
                    if sa >= sb:
                        next_pc = (pc + imm16 * 4) & MASK32
                elif op == 0x1F:  # sltu
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    b = 0 if rs2 == 0 else (pc4 if rs2 == 15 else regs[rs2] & MASK32)
                    if rd and rd != 15:
                        regs[rd] = 1 if a < b else 0
                elif op == 0x49:  # jalr
                    a = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    target = (a + imm16) & MASK32 & ~3
                    if rd and rd != 15:
                        regs[rd] = pc4
                    next_pc = target
                elif op == 0x41:  # bne
                    a = 0 if rd == 0 else (pc4 if rd == 15 else regs[rd] & MASK32)
                    b = 0 if rs1 == 0 else (pc4 if rs1 == 15 else regs[rs1] & MASK32)
                    if a != b:
                        next_pc = (pc + imm16 * 4) & MASK32
                else:
                    next_pc = -1
                if next_pc < 0:
                    self.pc = pc
                    self.cycles = cycles
                    self.retired = retired
                    step()
                    steps += 1
                    if self.halted:
                        pc = self.pc & MASK32
                        cycles = self.cycles
                        retired = self.retired
                        break
                    ram = self.ram
                    ram_size = self.ram_size
                    icache = self._icode
                    csr = self.csr
                    regs = self.regs
                    pc = self.pc & MASK32
                    cycles = self.cycles
                    retired = self.retired
                    status = csr[CSR_STATUS]
                    timecmp = csr[CSR_TIMECMP]
                    timer_check = bool((status & 2) and timecmp)
                    continue
                pc = next_pc
                cycles += 1
                retired += 1
                steps += 1
            self.pc = pc
            self.cycles = cycles
            self.retired = retired
        if self.halted:
            return self.stop_reason
        self.stop_reason = StopReason("limit", f"step limit {max_steps} reached", self.pc)
        return self.stop_reason

    def run_snapshot(self, max_steps: int = 1_000_000) -> StopReason:
        return self.run(max_steps)

    def output_text(self) -> str:
        return self.output.decode("utf-8", errors="replace")


@dataclass(frozen=True)
class Snapshot:
    ram: bytes
    vram: bytes
    regs: tuple[int, ...]
    pc: int
    csr: dict[int, int]
    halted: bool
    exit_code: int | None
    cycles: int
    retired: int
    disk: bytes
    input: tuple[int, ...]
    output: bytes
    blk: tuple[int, int, int, int]
    reservation: int | None
    rng: int
    frame_count: int
