"""Debugger, profiler and tracing tests."""
from __future__ import annotations

import unittest

from tests.helpers import assemble_object
from genesis.cpu import Machine
from genesis.debug import Debugger, profile_executable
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


if __name__ == "__main__":
    unittest.main()
