"""Debugger, profiler and tracing tests."""
from __future__ import annotations

from collections import Counter
import unittest

from tests.helpers import assemble_object
from genesis import isa
from genesis.cpu import Machine
from genesis.debug import Debugger, profile_executable
from genesis.disasm import disassemble_word
from genesis.linker import link_objects
from genesis.formats import write_object

SRC = """
.data
cell: .word 0
.text
.global _start
_start:
  movi a0, 0
  movi a1, 5
loop:
  add a0, a0, a1
  la t0, cell
  sw a0, 0(t0)
  addi a1, a1, -1
  bne a1, zero, loop
  exit a0
"""


class TestDebugger(unittest.TestCase):
    def setUp(self):
        self.obj = assemble_object(SRC)
        self.exe = link_objects([self.obj], entry="_start")
        syms = {s.name: s for s in self.obj.symbols if s.section == 0}
        self.loop = self.exe.load_addr + syms["loop"].value
        self.cell = self.exe.data_addr + self.obj.symbols[[s.name for s in self.obj.symbols].index("cell")].value
        self.m = Machine()
        self.m.load_executable(self.exe.to_bytes())

    def test_breakpoint_step_and_history(self):
        d = Debugger(self.m)
        d.add_breakpoint(self.loop)
        stop = d.run(1000)
        self.assertEqual(stop.reason, "breakpoint")
        self.assertEqual(self.m.pc, self.loop)
        self.assertEqual(len(d.history), 2)
        entry = d.step()
        self.assertEqual(entry.pc, self.loop)
        self.assertIn("add", entry.text)
        self.assertGreater(d.steps, 0)
        regs = d.registers()
        self.assertIn("pc=", regs)
        self.assertIn("a0=", regs)
        # Without the breakpoint the loop finishes normally.
        d.remove_breakpoint(self.loop)
        stop = d.run(1000)
        self.assertEqual(stop.reason, "halted")
        self.assertEqual(self.m.exit_code, 15)

    def test_watchpoint_detects_memory_write(self):
        d = Debugger(self.m)
        d.add_watchpoint(self.cell)
        stop = d.run(1000)
        self.assertEqual(stop.reason, "watchpoint")
        self.assertIsNotNone(stop.watch)
        change = stop.watch["changed"][0]
        self.assertEqual(change["old"], 0)
        self.assertEqual(change["new"], 5)
        self.assertIn("0x", change["address"])
        d.remove_watchpoint(self.cell)
        stop = d.run(1000)
        self.assertEqual(stop.reason, "halted")
        self.assertEqual(self.m.exit_code, 15)

    def test_memory_disassembly_stack_and_state(self):
        d = Debugger(self.m)
        lines = d.disassemble(self.exe.load_addr, 5)
        self.assertEqual(len(lines), 5)
        self.assertIn("movi a0, 0", lines[0])
        mem = d.memory(0, 4)
        self.assertIn("00000000:", mem)
        stack = d.stack(4)
        self.assertIn("003ffff0:", stack)
        state = d.state()
        self.assertEqual(state["mode"], "kernel")
        self.assertEqual(state["pc"], self.exe.load_addr)
        bt = d.backtrace()
        self.assertTrue(len(bt) >= 1)
        d.run(1000)
        self.assertEqual(self.m.read_u32(self.cell), 15)

    def test_profile_opcode_histogram(self):
        data = self.exe.to_bytes()
        result = profile_executable(data, max_steps=10_000)
        self.assertEqual(result["exit_code"], 15)
        self.assertTrue(result["halted"])
        self.assertGreater(result["steps"], 20)
        self.assertIn("add", result["opcodes"])
        self.assertIn("sw", result["opcodes"])
        self.assertIn("bne", result["opcodes"])
        self.assertIn("exit", result["opcodes"])
        self.assertGreater(result["categories"]["branch"], 0)
        self.assertEqual(sum(result["opcodes"].values()), result["steps"])
        self.assertEqual(sum(count for _, count in result["hotspots"]), result["steps"])
        self.assertRegex(result["hotspots"][0][0], r"^0x[0-9a-f]{8}$")

        # The cached decode path must match an uncached manual profile exactly.
        m = Machine()
        m.load_executable(data)
        counts: Counter[str] = Counter()
        categories: Counter[str] = Counter()
        steps = 0
        while steps < 10_000 and not m.halted:
            word = m.read_u32(m.pc & 0xFFFFFFFF)
            decoded = isa.decode(word)
            counts[decoded.mnemonic] += 1
            categories[isa.instructions()[decoded.mnemonic].category] += 1
            m.step()
            steps += 1
        self.assertEqual(result["steps"], steps)
        self.assertEqual(result["opcodes"], dict(counts.most_common()))
        self.assertEqual(result["categories"], dict(categories.most_common()))
        self.assertEqual(result["exit_code"], m.exit_code)
        self.assertEqual(result["cycles"], m.cycles)
        self.assertEqual(result["retired"], m.retired)

    def test_debugger_step_matches_machine_step_with_tracing(self):
        data = self.exe.to_bytes()
        m_dbg = Machine(trace=True)
        m_ref = Machine(trace=True)
        m_dbg.load_executable(data)
        m_ref.load_executable(data)
        d = Debugger(m_dbg)
        for _ in range(25):
            pc = m_ref.pc
            word = m_ref.read_u32(pc)
            entry = d.step()
            m_ref.step()
            self.assertEqual(entry.pc, pc)
            self.assertEqual(entry.word, word)
            self.assertEqual(entry.text, disassemble_word(word, pc))
            self.assertEqual(entry.regs, tuple(m_ref.regs))
            self.assertEqual(m_dbg.state_dict(), m_ref.state_dict())
            self.assertEqual(bytes(m_dbg.ram), bytes(m_ref.ram))
            self.assertEqual(m_dbg.output, m_ref.output)
            self.assertEqual(m_dbg.trace_log, m_ref.trace_log)
            if m_ref.halted:
                break
        self.assertEqual(d.steps, m_ref.retired)
        self.assertEqual(len(d.history), min(25, m_ref.retired))

    def test_debugger_breakpoint_and_resume_match_machine_state(self):
        data = self.exe.to_bytes()
        m_dbg = Machine()
        m_ref = Machine()
        m_dbg.load_executable(data)
        m_ref.load_executable(data)
        d = Debugger(m_dbg)
        d.add_breakpoint(self.loop)
        stop = d.run(1000)
        self.assertEqual(stop.reason, "breakpoint")
        self.assertEqual(m_dbg.pc, self.loop)
        while m_ref.pc != self.loop and not m_ref.halted:
            m_ref.step()
        self.assertEqual(m_dbg.state_dict(), m_ref.state_dict())
        self.assertEqual(bytes(m_dbg.ram), bytes(m_ref.ram))

        # Single-step at the breakpoint, then resume to the next hit.
        entry = d.step()
        m_ref.step()
        self.assertEqual(entry.pc, self.loop)
        self.assertEqual(entry.regs, tuple(m_ref.regs))
        self.assertEqual(m_dbg.state_dict(), m_ref.state_dict())
        self.assertEqual(bytes(m_dbg.ram), bytes(m_ref.ram))
        stop = d.run(1000)
        self.assertEqual(stop.reason, "breakpoint")
        while m_ref.pc != self.loop and not m_ref.halted:
            m_ref.step()
        self.assertEqual(m_dbg.state_dict(), m_ref.state_dict())
        self.assertEqual(bytes(m_dbg.ram), bytes(m_ref.ram))

        # Remove the breakpoint and run both to completion.
        d.remove_breakpoint(self.loop)
        stop = d.run(1000)
        self.assertEqual(stop.reason, "halted")
        while not m_ref.halted:
            m_ref.step()
        self.assertEqual(m_dbg.state_dict(), m_ref.state_dict())
        self.assertEqual(bytes(m_dbg.ram), bytes(m_ref.ram))
        self.assertEqual(m_dbg.exit_code, 15)


    def test_debugger_inspection_at_ram_edges_and_breakpoint_markers(self):
        d = Debugger(self.m)
        self.assertEqual(d.current_word(), self.m.read_u32(self.m.pc))
        lines = d.disassemble(self.m.pc, 2)
        self.assertTrue(lines[0].startswith("=>"))
        d.add_breakpoint(self.m.pc)
        self.assertIn("*", d.disassemble(self.m.pc, 1)[0])
        d.remove_breakpoint(self.m.pc)
        self.assertNotIn("*", d.disassemble(self.m.pc, 1)[0])
        # At the last RAM word only one line fits; past the end nothing is shown.
        self.assertEqual(len(d.disassemble(self.m.ram_size - 4, 4)), 1)
        self.m.pc = self.m.ram_size
        self.assertIsNone(d.current_word())
        self.assertEqual(d.disassemble(count=3), [])
        self.m.pc = self.exe.load_addr
        # Memory and stack stop at the first unmapped word.
        mem = d.memory(self.m.ram_size - 4, 3).splitlines()
        self.assertEqual(len(mem), 2)
        self.assertIn("<unmapped:", mem[1])
        self.m.regs[13] = self.m.ram_size - 4
        self.assertIn("<unmapped:", d.stack(3))
        regs = d.registers()
        self.assertIn("mode=", regs)
        self.assertIn("sp=", regs)

    def test_backtrace_frame_chain_cycle_and_invalid_fp(self):
        d = Debugger(self.m)
        self.assertEqual(d.backtrace(), ["<no frame chain>"])
        fp = 0x3F0000
        self.m.write_u32(fp, 0)
        self.m.write_u32(fp + 4, 0x1234)
        self.m.regs[12] = fp
        self.assertEqual(d.backtrace(), [f"fp={fp:08x} return=00001234"])
        # A self-referencing frame pointer must not loop forever.
        self.m.write_u32(fp, fp)
        self.assertEqual(d.backtrace(), [f"fp={fp:08x} return=00001234"])
        # Frame pointers outside RAM are ignored.
        for bad in (-4, self.m.ram_size - 4, self.m.ram_size + 4):
            self.m.regs[12] = bad
            self.assertEqual(d.backtrace(), ["<no frame chain>"], bad)

    def test_run_stop_reasons_limit_fault_halted_and_watchpoint_trap(self):
        d = Debugger(self.m)
        stop = d.run(2)
        self.assertEqual(stop.reason, "limit")
        self.assertIn("step limit 2", stop.detail)
        self.m.run(1000)
        stop = d.run(10)
        self.assertEqual(stop.reason, "halted")
        self.assertIn("exit", stop.detail)

        # Watchpoint on unmapped memory: trap while polling reports new=None.
        m2 = Machine()
        m2.load_executable(self.exe.to_bytes())
        d2 = Debugger(m2)
        d2.add_watchpoint(m2.ram_size + 4)
        stop = d2.run(10)
        self.assertEqual(stop.reason, "watchpoint")
        change = stop.watch["changed"][0]
        self.assertEqual(change["address"], f"0x{m2.ram_size + 4:08x}")
        self.assertIsNone(change["new"])

        # Illegal opcode stops the debugger with reason "fault".
        m3 = Machine()
        m3.pc = 0x10000
        m3.write_u32(0x10000, 0xFFFFFFFF)
        stop = Debugger(m3).run(10)
        self.assertEqual(stop.reason, "fault")
        self.assertIn("fault", stop.detail)

    def test_profile_executable_factory_illegal_opcode_and_misaligned_pc(self):
        data = self.exe.to_bytes()
        base = profile_executable(data, max_steps=10_000)
        via_factory = profile_executable(data, max_steps=10_000, machine_factory=Machine)
        self.assertEqual(via_factory["steps"], base["steps"])
        self.assertEqual(via_factory["opcodes"], base["opcodes"])
        self.assertEqual(via_factory["categories"], base["categories"])

        def illegal_factory():
            m = Machine()
            m.pc = 0x10000
            m.write_u32(0x10000, 0xFFFFFFFF)
            return m

        illegal = profile_executable(b"", max_steps=5, machine_factory=illegal_factory)
        self.assertEqual(illegal["steps"], 1)
        self.assertEqual(illegal["categories"], {"illegal": 1})
        self.assertEqual(illegal["opcodes"], {"illegal": 1})
        self.assertEqual(illegal["stop"], "fault")

        def misaligned_factory():
            m = Machine()
            m.pc = 0x10002
            return m

        misaligned = profile_executable(b"", max_steps=5, machine_factory=misaligned_factory)
        self.assertEqual(misaligned["steps"], 0)
        self.assertEqual(misaligned["stop"], "fault")


if __name__ == "__main__":
    unittest.main()
