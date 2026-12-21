"""CPU and virtual machine execution tests."""
from __future__ import annotations

import struct
import unittest
from unittest.mock import patch

from tests.helpers import assemble_object, run_assembly
from genesis import isa
from genesis.cpu import (
    Machine, Trap, EXC_ARITHMETIC, EXC_BREAKPOINT, EXC_FETCH_FAULT, EXC_ILLEGAL,
    EXC_LOAD_FAULT, EXC_LOAD_MISALIGNED, EXC_PC_MISALIGNED, EXC_PRIVILEGE,
    EXC_STORE_FAULT, EXC_STORE_MISALIGNED, EXC_SYSCALL, EXC_TIMER,
    CSR_EPC, CSR_ECAUSE, CSR_STATUS, CSR_MTVEC, CSR_SCRATCH, CSR_CYCLE,
    CSR_UBASE, CSR_USIZE, CSR_TIMECMP, CSR_KSP, CSR_CTXPTR, USER_VIRTUAL_BASE,
    CONSOLE_TX, CONSOLE_RX, TIMER_LO, TIMER_HI, HALT_MMIO, RANDOM_MMIO,
    BLK_SECTOR, BLK_ADDR, BLK_COUNT, BLK_CMD, BLK_STATUS, GFX_INFO, GFX_FLUSH,
    FB_BASE, FB_WIDTH, FB_HEIGHT, FB_BYTES, SECTOR_SIZE,
)
from genesis.formats import parse_executable
from genesis.linker import link_objects


class TestAluAndRegisters(unittest.TestCase):
    def test_add_wraps_32bit(self):
        m = run_assembly("""
        .text
        _start:
          li a0, 0x7fffffff
          li a1, 1
          add a2, a0, a1
          exit zero
        """)
        self.assertEqual(m.regs[3], 0x80000000)
        self.assertEqual(m.exit_code, 0)

    def test_sub_wraps_32bit(self):
        m = run_assembly("""
        _start:
          li a0, 0
          li a1, 1
          sub a2, a0, a1
          exit zero
        """)
        self.assertEqual(m.regs[3], 0xFFFFFFFF)

    def test_zero_register_is_immutable(self):
        m = run_assembly("""
        _start:
          li zero, 123
          add a0, zero, zero
          exit zero
        """)
        self.assertEqual(m.regs[0], 0)
        self.assertEqual(m.regs[1], 0)

    def test_read_pc_register(self):
        m = run_assembly("""
        _start:
          addi a0, pc, 0
          exit zero
        """)
        self.assertEqual(m.regs[1], 0x10004)

    def test_alu_ops(self):
        m = run_assembly("""
        _start:
          li a0, 20
          li a1, 6
          add a2, a0, a1
          sub a3, a0, a1
          mul a4, a0, a1
          div a5, a0, a1
          mod a6, a0, a1
          exit zero
        """)
        self.assertEqual((m.regs[3], m.regs[4], m.regs[5], m.regs[6], m.regs[7]), (26, 14, 120, 3, 2))

    def test_signed_division_truncates_toward_zero(self):
        m = run_assembly("""
        _start:
          li a0, -7
          li a1, 2
          div a2, a0, a1
          mod a3, a0, a1
          exit zero
        """)
        self.assertEqual(isa.s32(m.regs[3]), -3)
        self.assertEqual(isa.s32(m.regs[4]), -1)

    def test_signed_division_int_min_by_minus_one(self):
        m = run_assembly("""
        _start:
          li a0, 0x80000000
          movi a1, -1
          div a2, a0, a1
          mod a3, a0, a1
          exit zero
        """)
        self.assertEqual(m.regs[3], 0x80000000)
        self.assertEqual(m.regs[4], 0)

    def test_unsigned_division_and_mod(self):
        m = run_assembly("""
        _start:
          li a0, 0xffffffff
          movi a1, 10
          divu a2, a0, a1
          modu a3, a0, a1
          exit zero
        """)
        self.assertEqual(m.regs[3], 429496729)
        self.assertEqual(m.regs[4], 5)

    def test_bitwise_ops(self):
        m = run_assembly("""
        _start:
          li a0, 0xf0f0f0f0
          li a1, 0x0ff00ff0
          and a2, a0, a1
          or a3, a0, a1
          xor a4, a0, a1
          not a5, a0
          exit zero
        """)
        self.assertEqual(m.regs[3], 0x00f000f0)
        self.assertEqual(m.regs[4], 0xfff0fff0)
        self.assertEqual(m.regs[5], 0xff00ff00)
        self.assertEqual(m.regs[6], 0x0f0f0f0f)

    def test_shifts_and_masking(self):
        m = run_assembly("""
        _start:
          li a0, 0x80000020
          movi a1, 33
          shl a2, a0, a1
          shr a3, a0, a1
          sar a4, a0, a1
          shli a5, a0, 1
          sari a6, a0, 1
          exit zero
        """)
        self.assertEqual(m.regs[3], 0x00000040)
        self.assertEqual(m.regs[4], 0x40000010)
        self.assertEqual(m.regs[5], 0xC0000010)
        self.assertEqual(m.regs[6], 0x00000040)
        self.assertEqual(m.regs[7], 0xC0000010)

    def test_signed_and_unsigned_compare(self):
        m = run_assembly("""
        _start:
          li a0, -1
          movi a1, 1
          slt a2, a0, a1
          sltu a3, a0, a1
          exit zero
        """)
        self.assertEqual(m.regs[3], 1)
        self.assertEqual(m.regs[4], 0)

    def test_immediates_sign_and_zero_extension(self):
        m = run_assembly("""
        _start:
          addi a0, zero, -1
          ori a1, zero, 0xffff
          xori a2, a1, 0xffff
          andi a3, a0, 0xff
          exit zero
        """)
        self.assertEqual(m.regs[1], 0xFFFFFFFF)
        self.assertEqual(m.regs[2], 0xFFFF)
        self.assertEqual(m.regs[3], 0)
        self.assertEqual(m.regs[4], 0xFF)


class TestControlFlow(unittest.TestCase):
    def test_all_branch_conditions(self):
        # Each block sets a distinct bit if its branch is taken correctly.
        m = run_assembly("""
        _start:
          li a0, -5
          movi a1, 3
          movi a7, 0
          beq a0, a0, t1
          j done1
        t1:
          addi a7, a7, 1
        done1:
          bne a0, a1, t2
          j done2
        t2:
          addi a7, a7, 2
        done2:
          blt a0, a1, t3
          j done3
        t3:
          addi a7, a7, 4
        done3:
          bge a1, a0, t4
          j done4
        t4:
          addi a7, a7, 8
        done4:
          bltu a1, a0, t5
          j done5
        t5:
          addi a7, a7, 16
        done5:
          bgeu a0, a1, t6
          j done6
        t6:
          addi a7, a7, 32
        done6:
          bgt a1, a0, t7
          j done7
        t7:
          addi a7, a7, 64
        done7:
          ble a0, a0, t8
          j done8
        t8:
          addi a7, a7, 128
        done8:
          mov a0, a7
          exit a0
        """)
        self.assertEqual(m.regs[8], 0xFF)
        self.assertEqual(m.exit_code, 0xFF)
        self.assertEqual(m.stop_reason.kind, "exit")

    def test_loop_sum_and_jal_jalr(self):
        m = run_assembly("""
        _start:
          movi a0, 0
          movi a1, 1
          movi t0, 100
        loop:
          bgt a1, t0, done
          add a0, a0, a1
          addi a1, a1, 1
          j loop
        done:
          call double
          exit a0
        double:
          add a0, a0, a0
          ret
        """)
        self.assertEqual(m.exit_code, 5050 * 2 % 256)
        self.assertEqual(m.regs[1], 10100)

    def test_halt_and_mmio_halt(self):
        m = run_assembly("_start: halt 7")
        self.assertEqual(m.exit_code, 7)
        self.assertEqual(m.stop_reason.kind, "halt")
        m = run_assembly("""
        _start:
          li t0, 0x10000010
          li t1, 42
          sw t1, 0(t0)
          j _start
        """)
        self.assertEqual(m.exit_code, 42)
        self.assertEqual(m.stop_reason.kind, "exit")

    def test_push_pop_helpers(self):
        m = run_assembly("""
        _start:
          movi a0, 11
          movi a1, 22
          push a0
          push a1
          pop a2
          pop a3
          exit zero
        """)
        self.assertEqual((m.regs[1], m.regs[2], m.regs[3], m.regs[4]), (11, 22, 22, 11))
        self.assertEqual(m.regs[13], m.ram_size - 16)


class TestMemory(unittest.TestCase):
    def test_load_store_sizes_and_endianness(self):
        m = run_assembly("""
        .data
        buf: .zero 8
        .text
        _start:
          la t0, buf
          li t1, 0x80ff7f01
          sw t1, 0(t0)
          lbu a0, 0(t0)
          lb a1, 0(t0)
          lhu a2, 2(t0)
          lh a3, 2(t0)
          lw a4, 0(t0)
          li t2, 0xabcd
          sh t2, 4(t0)
          li a7, 0x5a
          sb a7, 6(t0)
          lw a5, 4(t0)
          exit zero
        """)
        self.assertEqual(m.regs[1], 0x01)
        self.assertEqual(m.regs[2], 0x01)
        self.assertEqual(m.regs[3], 0x80FF)
        self.assertEqual(isa.s32(m.regs[4]), -32513)
        self.assertEqual(m.regs[5], 0x80FF7F01)
        self.assertEqual(m.regs[6], 0x005AABCD)

    def test_word_alignment_traps(self):
        m = run_assembly("""
        _start:
          movi t0, 0x1001
          lw a0, 0(t0)
        """)
        self.assertEqual(m.fault["cause"], EXC_LOAD_MISALIGNED)
        m = run_assembly("""
        _start:
          movi t0, 0x1001
          sw a0, 0(t0)
        """)
        self.assertEqual(m.fault["cause"], EXC_STORE_MISALIGNED)

    def test_halfword_alignment_traps(self):
        m = run_assembly("""
        _start:
          movi t0, 0x1001
          lh a0, 0(t0)
        """)
        self.assertEqual(m.fault["cause"], EXC_LOAD_MISALIGNED)
        m = run_assembly("""
        _start:
          movi t0, 0x1001
          sh a0, 0(t0)
        """)
        self.assertEqual(m.fault["cause"], EXC_STORE_MISALIGNED)

    def test_unmapped_access_faults(self):
        m = run_assembly("""
        _start:
          li t0, 0x05000000
          lw a0, 0(t0)
        """)
        self.assertEqual(m.fault["cause"], EXC_LOAD_FAULT)

    def test_store_fault_cause(self):
        m = run_assembly("""
        _start:
          li t0, 0x05000000
          sw a0, 0(t0)
        """)
        self.assertEqual(m.fault["cause"], EXC_STORE_FAULT)

    def test_zero_page_and_stack_memory(self):
        m = run_assembly("""
        _start:
          movi t0, 0x100
          li t1, 0x12345678
          sw t1, 0(t0)
          lw a0, 0(t0)
          push a0
          pop a1
          exit a1
        """)
        self.assertEqual(m.regs[1], 0x12345678)
        self.assertEqual(m.exit_code, 0x78)


class TestStackAndAtomics(unittest.TestCase):
    def test_lr_sc_success_and_failure(self):
        m = run_assembly("""
        .data
        cell: .word 10
        .text
        _start:
          la t0, cell
          lr.w a0, 0(t0)
          addi a1, a0, 5
          sc.w a2, t0, a1
          sc.w a3, t0, a1
          lw a4, 0(t0)
          exit zero
        """)
        self.assertEqual(m.regs[1], 10)
        self.assertEqual(m.regs[3], 0)  # first SC succeeds
        self.assertEqual(m.regs[4], 1)  # second SC fails (reservation cleared)
        self.assertEqual(m.regs[5], 15)

    def test_amo_operations(self):
        m = run_assembly("""
        .data
        cell: .word 7
        .text
        _start:
          la t0, cell
          movi t1, 3
          amoadd.w a0, t0, t1
          amoswap.w a1, t0, t1
          amoxor.w a2, t0, t1
          lw a3, 0(t0)
          exit zero
        """)
        self.assertEqual(m.regs[1], 7)
        self.assertEqual(m.regs[2], 10)
        self.assertEqual(m.regs[3], 3)
        self.assertEqual(m.regs[4], 0)


class TestTrapsAndPrivilege(unittest.TestCase):
    def test_illegal_instruction(self):
        m = Machine()
        m.load_bytes(0x10000, (0xEE << 24).to_bytes(4, "little"))
        m.pc = 0x10000
        m.run(10)
        self.assertEqual(m.fault["cause"], EXC_ILLEGAL)

    def test_breakpoint_exception(self):
        m = run_assembly("_start: break 5")
        self.assertEqual(m.fault["cause"], EXC_BREAKPOINT)

    def test_syscall_exception(self):
        m = run_assembly("_start: li a0, 123\n syscall 7")
        self.assertEqual(m.fault["cause"], EXC_SYSCALL)

    def test_division_by_zero_traps(self):
        m = run_assembly("_start:\n div a0, a0, zero")
        self.assertEqual(m.fault["cause"], EXC_ARITHMETIC)
        m = run_assembly("_start:\n mod a0, a0, zero")
        self.assertEqual(m.fault["cause"], EXC_ARITHMETIC)

    def test_pc_misalignment_and_fetch_fault(self):
        m = Machine()
        m.load_bytes(0x10000, (0x00 << 24).to_bytes(4, "little"))
        m.pc = 0x10002
        m.run(1)
        self.assertEqual(m.fault["cause"], EXC_PC_MISALIGNED)
        m = run_assembly("_start:\n li t0, 0x06000000\n jr t0")
        self.assertEqual(m.fault["cause"], EXC_FETCH_FAULT)

    def test_trap_handler_and_iret(self):
        m = run_assembly("""
        _start:
          la t0, handler
          csrw 0x103, t0
          li a0, 21
          li a1, 0
          div a2, a0, a1
          exit a0
        handler:
          csrr a0, 0x102
          csrr t1, 0x101
          addi t1, t1, 4
          csrw 0x101, t1
          iret
        """)
        self.assertEqual(m.exit_code, EXC_ARITHMETIC)
        self.assertEqual(m.csr[CSR_EPC], 0x10000 + 0x18)  # address after div

    def test_csr_read_write_and_cycle(self):
        m = run_assembly("""
        _start:
          li t0, 0x12345678
          csrw 0x104, t0
          csrr a0, 0x104
          csrr a1, 0x105
          exit zero
        """)
        self.assertEqual(m.regs[1], 0x12345678)
        self.assertGreater(m.regs[2], 0)

    def test_wfi_fence_and_fence_i_are_noops(self):
        m = run_assembly("""
        _start:
          wfi
          fence
          fence.i
          movi a0, 9
          exit a0
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, 9)
        self.assertEqual(m.retired, 5)

    def test_user_mode_ecall_traps_as_syscall(self):
        m = run_assembly("""
        _start:
          movi t0, 1
          csrw 0x100, t0
          li a0, 5
          syscall 5
          exit zero
        """)
        self.assertEqual(m.fault["cause"], EXC_SYSCALL)
        self.assertIn("syscall 5", m.fault["message"])

    def test_user_mode_mmio_access_faults(self):
        m = run_assembly("""
        _start:
          movi t0, 1
          csrw 0x100, t0
          li t1, 0x10000000
          lw a0, 0(t1)
        """)
        self.assertEqual(m.fault["cause"], EXC_PRIVILEGE)

    def test_user_mode_ram_access_allowed(self):
        m = run_assembly("""
        _start:
          la t0, handler
          csrw 0x103, t0
          movi t0, 1
          csrw 0x100, t0
          movi t1, 0x1000
          li t2, 77
          sw t2, 0(t1)
          lw a0, 0(t1)
          syscall 0
        handler:
          exit a0
        """)
        self.assertEqual(m.exit_code, 77)
        self.assertIsNone(m.fault)


class TestUserModeContextAndTimer(unittest.TestCase):
    """Context hardware, user window enforcement and timer interrupts."""

    KERNEL_SETUP = """
        _start:
          la t0, trap_handler
          csrw 0x103, t0
          li t0, 0x000E0000
          csrw 0x109, t0
          li t0, 0x00100000
          csrw 0x106, t0
          li t0, 0x00040000
          csrw 0x107, t0
          li t0, 0x00005000
          csrw 0x10A, t0
          iret
        trap_handler:
          csrr a0, 0x102
          exit a0
    """

    def _run_user(self, user_source: str, initial=None, max_steps: int = 100_000):
        obj = assemble_object(user_source, "user.asm", entry="_start")
        exe = link_objects([obj], entry="_start", load_addr=USER_VIRTUAL_BASE)
        ctx = [0] * 16
        ctx[12] = 0x0033FFF0
        ctx[13] = 0x00330000
        ctx[14] = exe.entry
        ctx[15] = 3
        for index, value in (initial or {}).items():
            ctx[index] = value

        def setup(m: Machine) -> None:
            m.load_bytes(0x00100000, exe.code)
            if exe.data_size:
                m.load_bytes(0x00100000 + exe.data_addr - USER_VIRTUAL_BASE, exe.data)
            for index, word in enumerate(ctx):
                m.write_u32(0x5000 + index * 4, word)

        return run_assembly(self.KERNEL_SETUP, setup=setup, max_steps=max_steps)

    @staticmethod
    def _context(m: Machine) -> list[int]:
        return list(struct.unpack_from("<16I", m.ram, 0x5000))

    def test_context_save_restore_and_kernel_stack(self):
        m = self._run_user("""
        _start:
          addi a0, a0, 1
          add a1, a1, t0
          add t1, t1, t2
          mov t2, fp
          syscall 0
        """, initial={
            0: 10, 1: 20, 8: 5, 9: 6, 10: 7, 11: 8,
        })
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, EXC_SYSCALL)
        self.assertEqual(m.regs[13], 0x000E0000)  # handler runs on the trap stack
        self.assertEqual(m.csr[CSR_STATUS] & 1, 0)  # handler runs in kernel mode
        self.assertEqual((m.csr[CSR_STATUS] >> 2) & 3, 3)  # saved user mode + IE
        ctx = self._context(m)
        self.assertEqual(ctx[:12], [11, 25, 0, 0, 0, 0, 0, 0, 5, 13, 8, 8])
        self.assertEqual(ctx[12], 0x0033FFF0)
        self.assertEqual(ctx[13], 0x00330000)
        self.assertEqual(ctx[14], 0x00300000 + 16)  # faulting syscall PC
        self.assertEqual(ctx[15], 3)

    def test_user_window_translation_and_boundaries(self):
        # Valid virtual addresses map into the process slot, not flat RAM.
        m = self._run_user("""
        _start:
          li t1, 0x00300100
          li t2, 0x11223344
          sw t2, 0(t1)
          lw a0, 0(t1)
          li t1, 0x0033FFE0
          li t2, 0xCAFEBABE
          sw t2, 0(t1)
          lw a1, 0(t1)
          syscall 0
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, EXC_SYSCALL)
        self.assertEqual(m.read_ram(0x00100100, 4), (0x11223344).to_bytes(4, "little"))
        self.assertEqual(m.read_ram(0x0013FFE0, 4), (0xCAFEBABE).to_bytes(4, "little"))
        self.assertEqual(m.read_ram(0x00300100, 4), b"\x00\x00\x00\x00")
        self.assertEqual(self._context(m)[0], 0x11223344)
        self.assertEqual(self._context(m)[1], 0xCAFEBABE)

        # User-writable framebuffer stays shared; MMIO and kernel RAM do not.
        m = self._run_user("""
        _start:
          li t1, 0x20000000
          li t2, 0x00123456
          sw t2, 0(t1)
          lw a0, 0(t1)
          syscall 0
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, EXC_SYSCALL)
        self.assertEqual(m.vram[:4], (0x00123456).to_bytes(4, "little"))

        denied = {
            "below": ("_start:\n sw zero, 0(t1)\n syscall 0", {9: 0x002FFFFC}),
            "above": ("_start:\n lw a0, 0(t1)\n syscall 0", {9: 0x00340000}),
            "kernel_ram": ("_start:\n sw t2, 0(t1)\n syscall 0", {9: 0x00050000, 10: 0xDEADBEEF}),
            "mmio": ("_start:\n sw t2, 0(t1)\n syscall 0", {9: 0x10000010, 10: 99}),
        }
        for name, (source, initial) in denied.items():
            with self.subTest(access=name):
                m = self._run_user(source, initial=initial)
                self.assertIsNone(m.fault)
                self.assertEqual(m.exit_code, EXC_PRIVILEGE)
                ctx = self._context(m)
                self.assertEqual(ctx[14], USER_VIRTUAL_BASE)  # faulting store/load PC
        self.assertEqual(m.read_ram(0x00050000, 4), b"\x00\x00\x00\x00")

    def test_user_csr_and_privileged_instruction_rules(self):
        m = self._run_user("""
        _start:
          csrr a0, 0x100
          li t0, 7
          csrw 0x104, t0
          csrr a1, 0x104
          csrr a2, 0x105
          syscall 0
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, EXC_SYSCALL)
        ctx = self._context(m)
        self.assertEqual(ctx[0], 3)
        self.assertEqual(ctx[1], 7)
        self.assertGreater(ctx[2], 0)

        forbidden_reads = (CSR_EPC, CSR_ECAUSE, CSR_MTVEC, CSR_UBASE, CSR_USIZE,
                           CSR_TIMECMP, CSR_KSP, CSR_CTXPTR)
        for csr in forbidden_reads:
            with self.subTest(kind="csrr", csr=hex(csr)):
                m = self._run_user(f"_start:\n csrr a0, {csr:#x}\n syscall 0")
                self.assertIsNone(m.fault)
                self.assertEqual(m.exit_code, EXC_PRIVILEGE)

        forbidden_writes = (CSR_STATUS, CSR_CYCLE, CSR_UBASE, CSR_USIZE,
                            CSR_TIMECMP, CSR_KSP, CSR_CTXPTR, CSR_MTVEC)
        for csr in forbidden_writes:
            with self.subTest(kind="csrw", csr=hex(csr)):
                m = self._run_user(f"_start:\n movi t0, 0\n csrw {csr:#x}, t0\n syscall 0")
                self.assertIsNone(m.fault)
                self.assertEqual(m.exit_code, EXC_PRIVILEGE)

        privileged = {
            "halt": "halt",
            "exit": "exit zero",
            "iret": "iret",
            "wfi": "wfi",
        }
        for name, instr in privileged.items():
            with self.subTest(instr=name):
                m = self._run_user(f"_start:\n {instr}\n syscall 0")
                self.assertIsNone(m.fault)
                self.assertEqual(m.exit_code, EXC_PRIVILEGE)

    def test_timer_interrupt_requires_enable_and_compare(self):
        m = run_assembly("""
        _start:
          la t0, handler
          csrw 0x103, t0
          csrr t0, 0x105
          addi t0, t0, 5
          csrw 0x108, t0
          movi t0, 2
          csrw 0x100, t0
        loop:
          addi a0, a0, 1
          j loop
        handler:
          csrr a1, 0x102
          csrw 0x108, zero
          exit a1
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, EXC_TIMER)
        self.assertEqual(m.regs[2], EXC_TIMER)

        # Interrupts disabled: an expired compare value must not trap.
        m = run_assembly("""
        _start:
          csrr t0, 0x105
          addi t0, t0, 3
          csrw 0x108, t0
          movi a0, 0
          movi t1, 20
        loop:
          addi a0, a0, 1
          addi t1, t1, -1
          bne t1, zero, loop
          exit a0
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, 20)

        # Interrupts enabled but compare zero (disabled): no trap either.
        m = run_assembly("""
        _start:
          movi t0, 2
          csrw 0x100, t0
          movi a0, 0
          movi t1, 20
        loop:
          addi a0, a0, 1
          addi t1, t1, -1
          bne t1, zero, loop
          exit a0
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, 20)

    def test_timer_compare_uses_timer_clock_in_non_deterministic_mode(self):
        import time
        obj = assemble_object("""
        _start:
          la t0, handler
          csrw 0x103, t0
          li t0, 5000
          csrw 0x108, t0
          movi t0, 2
          csrw 0x100, t0
          addi a0, a0, 1
          addi a0, a0, 1
          addi a0, a0, 1
          exit zero
        handler:
          csrr a0, 0x102
          csrw 0x108, zero
          exit a0
        """, "timer_clock.asm", entry="_start")
        exe = link_objects([obj], entry="_start", load_addr=0x10000)
        m = Machine(deterministic=False)
        m.load_executable(exe.to_bytes())
        time.sleep(0.02)  # elapsed timer ticks > 5000 while cycles is still 0
        m.run(1000)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, EXC_TIMER)

    def test_timer_paths_deterministic_and_wall_clock_match(self):
        src = """
        _start:
          la t0, handler
          csrw 0x103, t0
          csrr t0, 0x105
          addi t0, t0, 5
          csrw 0x108, t0
          movi t0, 2
          csrw 0x100, t0
        loop:
          addi a0, a0, 1
          j loop
        handler:
          csrw 0x108, zero
          li t1, 0x10000000
          movi t2, 84
          sw t2, 0(t1)
          csrr a0, 0x102
          exit a0
        """
        obj = assemble_object(src, "timer_paths.asm", entry="_start")
        exe = link_objects([obj], entry="_start", load_addr=0x10000)
        data = exe.to_bytes()

        def run_machine(deterministic, clock_calls):
            m = Machine(deterministic=deterministic)
            m.load_executable(data)
            m._start_time = 0.0

            def clock():
                clock_calls.append(m.cycles)
                return (m.cycles + 0.5) / 1_000_000

            with patch("genesis.cpu.time.monotonic", clock):
                m.run(1000)
            return m

        det_calls, wall_calls = [], []
        det = run_machine(True, det_calls)
        wall = run_machine(False, wall_calls)

        # The deterministic branch compares cycles directly; the wall-clock
        # branch goes through _timer_pending() -> _timer_value() -> monotonic.
        self.assertEqual(det_calls, [])
        self.assertTrue(wall_calls)
        self.assertEqual(det.exit_code, EXC_TIMER)
        self.assertEqual(wall.exit_code, EXC_TIMER)
        self.assertEqual(det.output, b"T")
        self.assertEqual(wall.output, bytes(det.output))
        self.assertEqual(wall.cycles, det.cycles)
        self.assertEqual(wall.retired, det.retired)
        self.assertEqual(wall.regs[:5], det.regs[:5])


class TestDevicesAndDeterminism(unittest.TestCase):
    def test_console_output_and_input(self):
        m = run_assembly("""
        _start:
          li t0, 0x10000000
          movi t1, 65
          sw t1, 0(t0)
          movi t1, 10
          sw t1, 0(t0)
          li t0, 0x10000004
          lw a0, 0(t0)
          lw a1, 0(t0)
          exit zero
        """, setup=lambda m: m.feed("Z"))
        self.assertEqual(m.output_text(), "A\n")
        self.assertEqual(m.regs[1], ord("Z"))
        self.assertEqual(m.regs[2], 0xFFFFFFFF)

    def test_deterministic_timer_and_random(self):
        src = """
        _start:
          li t0, 0x10000014
          lw a0, 0(t0)
          lw a1, 0(t0)
          li t1, 0x10000008
          lw a2, 0(t1)
          exit zero
        """
        a = run_assembly(src)
        b = run_assembly(src)
        self.assertEqual(a.regs[:5], b.regs[:5])
        self.assertEqual(a.cycles, b.cycles)
        self.assertNotEqual(a.regs[1], a.regs[2])
        self.assertGreater(a.regs[3], 0)

    def test_block_device_read_write_and_bounds(self):
        disk = bytearray(SECTOR_SIZE * 8)
        m = Machine(disk=disk)
        m.load_bytes(0x2000, b"HELLO-BLOCK".ljust(SECTOR_SIZE, b"\x00"))
        m.load_bytes(0x2400, b"\x00" * SECTOR_SIZE)
        program = f"""
        _start:
          li t0, {BLK_SECTOR}
          movi t1, 3
          sw t1, 0(t0)
          li t1, 0x2000
          sw t1, 4(t0)
          movi t1, 1
          sw t1, 8(t0)
          movi t1, 2
          sw t1, 12(t0)
          lw a0, 16(t0)
          li t1, 0x2400
          sw t1, 4(t0)
          movi t1, 1
          sw t1, 12(t0)
          lw a1, 16(t0)
          movi t1, 1
          movi t2, 1
          sw t2, 8(t0)
          sw t1, 12(t0)
          lw a2, 16(t0)
          li t1, 99
          sw t1, 0(t0)
          movi t1, 1
          sw t1, 12(t0)
          lw a3, 16(t0)
          exit zero
        """
        obj = __import__("genesis.asm", fromlist=["Assembler"]).Assembler().assemble(program)
        exe = __import__("genesis.linker", fromlist=["link_objects"]).link_objects([obj], entry="_start")
        m.load_executable(exe.to_bytes())
        m.run(1000)
        self.assertEqual((m.regs[1], m.regs[2]), (0, 0))
        self.assertEqual(bytes(m.read_ram(0x2400, 12)), b"HELLO-BLOCK\x00")
        self.assertEqual(bytes(m.disk[3 * SECTOR_SIZE:3 * SECTOR_SIZE + 12]), b"HELLO-BLOCK\x00")
        self.assertEqual(m.regs[3], 0)  # third command status
        self.assertNotEqual(m.regs[4], 0)  # out-of-range sector status
        self.assertNotEqual(m.blk_status, 0)

    def test_framebuffer_mmio_and_flush(self):
        m = Machine()
        frames = []
        m.on_frame = lambda fb: frames.append(fb)
        # Write pixel (5, 7) directly and flush via MMIO.
        pixel_addr = FB_BASE + (7 * FB_WIDTH + 5) * 4
        m.write_u32(pixel_addr, 0x00ABCDEF)
        m.write_u32(GFX_INFO, 0)
        self.assertEqual(m.read_u32(GFX_INFO), (FB_HEIGHT << 16) | FB_WIDTH)
        m.write_u32(GFX_FLUSH, 1)
        self.assertEqual(m.frame_count, 1)
        self.assertEqual(len(frames[0]), FB_BYTES)
        self.assertEqual(int.from_bytes(frames[0][(7 * FB_WIDTH + 5) * 4:(7 * FB_WIDTH + 5) * 4 + 4], "little"), 0x00ABCDEF)

    def test_step_limit_stops_cleanly(self):
        m = run_assembly("_start: j _start", max_steps=50)
        self.assertEqual(m.stop_reason.kind, "limit")
        self.assertFalse(m.halted)
        self.assertEqual(m.cycles, 50)

    def test_full_snapshot_restore_reproducible(self):
        src = """
        .data
        counter: .word 0
        .text
        _start:
          li t0, 0x10000014
          lw a0, 0(t0)
          la t1, counter
          li a2, 40
        loop:
          lw a1, 0(t1)
          add a1, a1, a0
          sw a1, 0(t1)
          li t2, 0x10000010
          lw a3, 0(t2)
          add a0, a0, a3
          addi a2, a2, -1
          bne a2, zero, loop
          exit a1
        """
        obj = __import__("genesis.asm", fromlist=["Assembler"]).Assembler().assemble(src)
        exe = __import__("genesis.linker", fromlist=["link_objects"]).link_objects([obj], entry="_start")
        m = Machine()
        m.load_executable(exe.to_bytes())
        m.run(12)
        snap = m.snapshot()
        m.run(10000)
        first = (m.exit_code, m.cycles, m.regs[:], bytes(m.ram), m.output_text())
        self.assertEqual(m.stop_reason.kind, "exit")
        m2 = Machine()
        m2.restore(snap)
        m2.run(10000)
        second = (m2.exit_code, m2.cycles, m2.regs[:], bytes(m2.ram), m2.output_text())
        self.assertEqual(first, second)


class TestDecodeCacheAndTracing(unittest.TestCase):
    def test_guest_self_modifying_sw_and_sb_invalidate_cache(self):
        m = run_assembly("""
        _start:
          movi a0, 0
          la t1, target
          call target
          lw t2, 0(t1)
          addi t2, t2, 4
          sw t2, 0(t1)
          call target
          exit a0
        target:
          addi a0, a0, 1
          ret
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.regs[1], 6)
        self.assertEqual(m.exit_code, 6)

        # A single-byte store into the immediate field must invalidate the
        # cached decoded instruction too.
        m = run_assembly("""
        _start:
          movi a0, 0
          la t1, target
          call target
          movi t2, 5
          sb t2, 0(t1)
          call target
          exit a0
        target:
          addi a0, a0, 1
          ret
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.regs[1], 6)
        self.assertEqual(m.exit_code, 6)

    def test_host_writes_direct_ram_and_restore_invalidate_cache(self):
        m = Machine(deterministic=True)
        movi = isa.encode("movi", rd=1, imm=1)
        exit0 = isa.encode("exit", rd=0)
        m.load_bytes(0x10000, movi.to_bytes(4, "little") + exit0.to_bytes(4, "little"))

        def run_one():
            m.pc = 0x10000
            m.halted = False
            m.exit_code = None
            self.assertTrue(m.step())

        run_one()
        self.assertEqual(m.regs[1], 1)  # warm/cache the decoded movi
        m.write_u32(0x10000, isa.encode("movi", rd=1, imm=10))
        run_one()
        self.assertEqual(m.regs[1], 10)
        m.write_u16(0x10000, 12)
        run_one()
        self.assertEqual(m.regs[1], 12)
        m.write_u8(0x10000, 4)
        run_one()
        self.assertEqual(m.regs[1], 4)
        # Direct mutation of the public ram bytearray is detected by the raw
        # word stored in each decode-cache entry.
        m.ram[0x10000] = 8
        run_one()
        self.assertEqual(m.regs[1], 8)
        m.load_bytes(0x10000, isa.encode("movi", rd=1, imm=7).to_bytes(4, "little"))
        run_one()
        self.assertEqual(m.regs[1], 7)

        snap = m.snapshot()
        m.write_u32(0x10000, isa.encode("movi", rd=1, imm=9))
        run_one()
        self.assertEqual(m.regs[1], 9)
        m.restore(snap)
        run_one()
        self.assertEqual(m.regs[1], 7)

    def test_tracing_logs_cached_instructions_on_every_step(self):
        m = run_assembly("""
        _start:
          movi a0, 0
          movi a1, 3
        loop:
          addi a0, a0, 1
          addi a1, a1, -1
          bne a1, zero, loop
          exit a0
        """, trace=True)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, 3)
        self.assertEqual(m.retired, 12)
        self.assertEqual(len(m.trace_log), 12)
        self.assertEqual(sum("bne" in line for line in m.trace_log), 3)
        for line in m.trace_log:
            self.assertRegex(line, r"^[0-9a-f]{8}: [0-9a-f]{8} ")


if __name__ == "__main__":
    unittest.main()
