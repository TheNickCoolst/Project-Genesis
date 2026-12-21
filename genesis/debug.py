"""GENESIS-DEBUG: instruction-level debugger and profiler."""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import isa
from .cpu import Machine, Trap, CSR_STATUS, CSR_EPC
from .disasm import disassemble_word


@dataclass
class HistoryEntry:
    step: int
    pc: int
    word: int
    text: str
    regs: tuple[int, ...]
    note: str = ""


@dataclass
class DebugStop:
    reason: str  # breakpoint, watchpoint, halted, fault, limit
    pc: int
    detail: str = ""
    watch: dict[str, Any] | None = None


class Debugger:
    def __init__(self, machine: Machine):
        self.m = machine
        self.breakpoints: set[int] = set()
        self.watchpoints: dict[int, int] = {}
        self.history: deque[HistoryEntry] = deque(maxlen=2000)
        self.steps = 0
        self.stop: DebugStop | None = None
        # Decode/disassembly cache keyed by (word, pc): self-modifying code and
        # code at another address are re-decoded automatically; history and
        # trace output stay identical.
        self._disasm_cache: dict[tuple[int, int], str] = {}

    # ---- breakpoints and watchpoints ---------------------------------
    def add_breakpoint(self, addr: int) -> None:
        self.breakpoints.add(addr & 0xFFFFFFFF)

    def remove_breakpoint(self, addr: int) -> None:
        self.breakpoints.discard(addr & 0xFFFFFFFF)

    def add_watchpoint(self, addr: int) -> None:
        addr &= 0xFFFFFFFF
        try:
            value = self.m.read_u32(addr & ~3)
        except Trap:
            value = 0
        self.watchpoints[addr & ~3] = value

    def remove_watchpoint(self, addr: int) -> None:
        self.watchpoints.pop(addr & ~3, None)

    # ---- inspection --------------------------------------------------
    def current_word(self) -> int | None:
        if 0 <= self.m.pc <= self.m.ram_size - 4:
            return self.m.read_u32(self.m.pc)
        return None

    def disassemble(self, addr: int | None = None, count: int = 8) -> list[str]:
        pc = self.m.pc if addr is None else addr
        lines = []
        for i in range(count):
            a = pc + i * 4
            if not 0 <= a <= self.m.ram_size - 4:
                break
            word = self.m.read_u32(a)
            mark = "=>" if a == self.m.pc else "  "
            bp = "*" if a in self.breakpoints else " "
            lines.append(f"{mark}{bp} {a:08x}: {word:08x}  {disassemble_word(word, a)}")
        return lines

    def registers(self) -> str:
        m = self.m
        lines = [f"pc={m.pc:08x}  sp={m.regs[13]:08x}  fp={m.regs[12]:08x}  lr={m.regs[14]:08x}  "
                 f"mode={'user' if m.csr[CSR_STATUS] & 1 else 'kernel'}  cycles={m.cycles}"]
        for row in range(4):
            entries = []
            for col in range(4):
                index = row * 4 + col
                name = isa.register_names().get(index, f"r{index}")
                entries.append(f"{name:>4}={m.regs[index]:08x}")
            lines.append("  ".join(entries))
        return "\n".join(lines)

    def memory(self, addr: int, words: int = 8) -> str:
        lines = []
        base = addr & ~3
        for row in range(words):
            a = base + row * 4
            try:
                value = self.m.read_u32(a)
                lines.append(f"{a:08x}: {value:08x} ({isa.s32(value)})")
            except Trap as exc:
                lines.append(f"{a:08x}: <unmapped: {exc}>")
                break
        return "\n".join(lines)

    def stack(self, words: int = 12) -> str:
        sp = self.m.regs[13]
        return self.memory(sp, words)

    def backtrace(self, max_frames: int = 8) -> list[str]:
        """Walk compiled-code frame pointers: [fp] = caller fp, [fp+4] = return address."""
        frames = []
        fp = self.m.regs[12]
        seen = set()
        for _ in range(max_frames):
            if fp == 0 or fp in seen or not (0 < fp <= self.m.ram_size - 8):
                break
            seen.add(fp)
            try:
                lr = self.m.read_u32(fp + 4)
                next_fp = self.m.read_u32(fp)
            except Trap:
                break
            frames.append(f"fp={fp:08x} return={lr:08x}")
            fp = next_fp
        return frames or ["<no frame chain>"]

    def state(self) -> dict[str, Any]:
        return self.m.state_dict()

    # ---- execution ---------------------------------------------------
    def _check_watchpoints(self) -> dict[str, Any] | None:
        changed = []
        for addr, old in list(self.watchpoints.items()):
            try:
                new = self.m.read_u32(addr)
            except Trap:
                new = None
            if new != old:
                changed.append({"address": f"0x{addr:08x}", "old": old, "new": new})
                if new is not None:
                    self.watchpoints[addr] = new
        if changed:
            return {"changed": changed}
        return None

    def step(self) -> HistoryEntry:
        m = self.m
        pc = m.pc
        word = m.read_u32(pc) if 0 <= pc <= m.ram_size - 4 else 0
        key = (word, pc)
        text = self._disasm_cache.get(key)
        if text is None:
            text = disassemble_word(word, pc)
            if len(self._disasm_cache) >= 4096:
                self._disasm_cache.clear()
            self._disasm_cache[key] = text
        m.step()
        self.steps += 1
        entry = HistoryEntry(self.steps, pc, word, text, tuple(m.regs))
        self.history.append(entry)
        return entry

    def run(self, max_steps: int = 100_000, stop_on_breakpoint: bool = True) -> DebugStop:
        m = self.m
        resume_after_bp = (self.stop is not None and self.stop.reason == "breakpoint"
                           and self.stop.pc == m.pc)
        first = True
        for _ in range(max_steps):
            if m.halted:
                self.stop = DebugStop("halted", m.pc, m.stop_reason.detail)
                return self.stop
            at_bp = stop_on_breakpoint and m.pc in self.breakpoints and not (first and resume_after_bp)
            if at_bp:
                self.stop = DebugStop("breakpoint", m.pc, "breakpoint hit")
                return self.stop
            first = False
            self.step()
            watch = self._check_watchpoints()
            if watch is not None:
                self.stop = DebugStop("watchpoint", m.pc, "watchpoint triggered", watch)
                return self.stop
            if m.halted:
                self.stop = DebugStop("fault" if m.fault else "halted", m.pc,
                                      f"{m.stop_reason.kind}: {m.stop_reason.detail}")
                return self.stop
        self.stop = DebugStop("limit", m.pc, f"step limit {max_steps} reached")
        return self.stop


def profile_executable(data: bytes, max_steps: int = 5_000_000,
                       disk: bytes | None = None, machine_factory=None) -> dict[str, Any]:
    """Run an executable and return an opcode-level execution profile."""
    if machine_factory is not None:
        m = machine_factory()
    else:
        m = Machine(disk=disk)
    if data[:4] == b"GEX1":
        m.load_executable(data)
    counts: Counter[str] = Counter()
    directions: Counter[str] = Counter()
    pc_counts: Counter[int] = Counter()
    executed = 0
    while executed < max_steps and not m.halted:
        pc = m.pc & 0xFFFFFFFF
        if pc + 4 > m.ram_size or pc & 3:
            m.step()
            break
        word = m.read_u32(pc)
        name, cat = isa.decode_profile_info(word)
        pc_counts[pc] += 1
        counts[name] += 1
        directions[cat] += 1
        m.step()
        executed += 1
    categories = Counter()
    for name, count in counts.items():
        try:
            categories[isa.instructions()[name].category] += count
        except KeyError:
            categories["illegal"] += count
    return {
        "steps": executed,
        "halted": m.halted,
        "exit_code": m.exit_code,
        "cycles": m.cycles,
        "retired": m.retired,
        "fault": m.fault,
        "stop": m.stop_reason.kind,
        "output": m.output_text(),
        "opcodes": dict(counts.most_common()),
        "categories": dict(categories.most_common()),
        "hotspots": [(f"0x{pc:08x}", count) for pc, count in pc_counts.most_common()],
    }
