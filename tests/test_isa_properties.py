"""Deterministic property/roundtrip tests for the ISA encoder, decoder and disassembler.

The GENESIS ISA has a 4-bit register field, so valid register numbers are 0..15.
Numbers 16..31 must be rejected even though the task's operand space was phrased
as 0..31.  All randomness uses a fixed seed, so failures are reproducible.
"""
from __future__ import annotations

import random
import unittest

from tests.helpers import ROOT  # noqa: F401
from genesis import disasm, isa

SEED = 0x14
REGISTERS = list(range(16))
INVALID_REGISTERS = list(range(16, 32))

# Opcodes that no instruction in spec/isa.json uses.
UNUSED_OPCODES = sorted(set(range(256)) - set(isa.by_opcode()))

SIGNED_I = [name for name, spec in isa.instructions().items()
            if spec.format == "I" and name != "movhi" and spec.imm_kind != "unsigned"]
UNSIGNED_I = [name for name, spec in isa.instructions().items()
              if spec.format == "I" and (name == "movhi" or spec.imm_kind == "unsigned")]
R_FORMAT = [name for name, spec in isa.instructions().items() if spec.format == "R"]
B_FORMAT = [name for name, spec in isa.instructions().items() if spec.format == "B"]
SYS_WITH_RS1 = {"csrr", "csrw", "ebreak"}


def _reencode(d: isa.Decoded) -> int:
    """Re-encode a decoded word from its fields only."""
    if d.format in ("R",):
        return isa.encode(d.mnemonic, rd=d.rd, rs1=d.rs1, rs2=d.rs2)
    if d.format == "B":
        return isa.encode(d.mnemonic, rs1=d.rs1, rs2=d.rs2, imm=d.imm)
    if d.format == "U":
        return isa.encode(d.mnemonic, rd=d.rd or 0, imm=d.imm)
    if d.format == "SYS":
        if d.mnemonic in SYS_WITH_RS1:
            return isa.encode(d.mnemonic, rd=d.rd or 0, rs1=d.rs1 or 0, imm=d.imm)
        return isa.encode(d.mnemonic, rd=d.rd or 0, imm=d.imm)
    return isa.encode(d.mnemonic, rd=d.rd or 0, rs1=d.rs1 or 0, imm=d.imm)


class TestPropertyTables(unittest.TestCase):
    def test_tables_are_non_empty_and_disjoint(self):
        self.assertTrue(R_FORMAT and SIGNED_I and UNSIGNED_I and B_FORMAT)
        self.assertFalse(set(isa.instructions()) & {"bogus", ""})
        self.assertEqual(len(UNUSED_OPCODES), 256 - len(isa.by_opcode()))


class TestRegisterProperty(unittest.TestCase):
    def test_every_valid_register_survives_all_r_format_roundtrips(self):
        rng = random.Random(SEED)
        for name in R_FORMAT:
            for _ in range(40):
                rd, rs1, rs2 = (rng.choice(REGISTERS) for _ in range(3))
                word = isa.encode(name, rd=rd, rs1=rs1, rs2=rs2)
                d = isa.decode(word)
                self.assertEqual((d.rd, d.rs1, d.rs2), (rd, rs1, rs2))
                self.assertEqual(_reencode(d), word)

    def test_registers_16_to_31_are_rejected_in_every_field(self):
        for number in INVALID_REGISTERS:
            for kwargs in ({"rd": number, "rs1": 0, "rs2": 0},
                           {"rd": 0, "rs1": number, "rs2": 0},
                           {"rd": 0, "rs1": 0, "rs2": number}):
                with self.assertRaises(ValueError):
                    isa.encode("add", **kwargs)
            with self.assertRaises(ValueError):
                isa.reg_number(number)


class TestImmediateBoundaries(unittest.TestCase):
    def test_signed_i_format_edges_roundtrip_and_overflow_rejected(self):
        for name in SIGNED_I:
            for imm in (-0x8000, -1, 0, 1, 0x7FFF):
                word = isa.encode(name, rd=1, rs1=2, imm=imm)
                d = isa.decode(word)
                self.assertEqual((d.rd, d.rs1, d.imm), (1, 2, imm))
                self.assertEqual(_reencode(d), word)
            for bad in (-0x8001, 0x8000, 0x1_0000):
                with self.assertRaises(ValueError):
                    isa.encode(name, rd=1, rs1=2, imm=bad)

    def test_unsigned_i_format_edges(self):
        for name in UNSIGNED_I:
            for imm in (0, 1, 0x7FFF, 0x8000, 0xFFFF):
                word = isa.encode(name, rd=3, rs1=4, imm=imm)
                d = isa.decode(word)
                self.assertEqual(d.imm, imm)
                self.assertEqual(_reencode(d), word)
            for bad in (-1, 0x1_0000):
                with self.assertRaises(ValueError):
                    isa.encode(name, rd=3, rs1=4, imm=bad)

    def test_branch_offset_edges(self):
        for name in B_FORMAT:
            for imm in (-0x8000, -1, 0, 1, 0x7FFF):
                word = isa.encode(name, rd=0, rs1=5, rs2=6, imm=imm)
                d = isa.decode(word)
                self.assertEqual((d.rs1, d.rs2, d.imm), (5, 6, imm))
                self.assertEqual(_reencode(d), word)
            for bad in (-0x8001, 0x8000):
                with self.assertRaises(ValueError):
                    isa.encode(name, rs1=5, rs2=6, imm=bad)

    def test_jal_and_halt_edges(self):
        for imm in (-0x80000, -1, 0, 1, 0x7FFFF):
            word = isa.encode("jal", rd=14, imm=imm)
            self.assertEqual(_reencode(isa.decode(word)), word)
        for bad in (-0x80001, 0x80000):
            with self.assertRaises(ValueError):
                isa.encode("jal", rd=14, imm=bad)
        for imm in (0, 1, 0x7FFFF, 0xFFFFF):
            word = isa.encode("halt", imm=imm)
            d = isa.decode(word)
            self.assertEqual((d.mnemonic, d.imm), ("halt", imm))
            self.assertEqual(_reencode(d), word)
        for bad in (-1, 0x10_0000):
            with self.assertRaises(ValueError):
                isa.encode("halt", imm=bad)


class TestSystemAndDisassembler(unittest.TestCase):
    def test_system_immediates_edges(self):
        for name, imm in (("syscall", 0xFFFF), ("ebreak", 0xFFFF),
                          ("csrr", 0xFFFF), ("csrw", 0xFFFF)):
            word = isa.encode(name, rd=1, imm=imm)
            d = isa.decode(word)
            self.assertEqual((d.mnemonic, d.imm), (name, imm))
            self.assertEqual(_reencode(d), word)
            with self.assertRaises(ValueError):
                isa.encode(name, rd=1, imm=imm + 1)

    def test_random_words_roundtrip_exactly(self):
        rng = random.Random(SEED)
        for name in R_FORMAT:
            word = isa.encode(name, rd=rng.randrange(16), rs1=rng.randrange(16),
                              rs2=rng.randrange(16))
            self.assertEqual(_reencode(isa.decode(word)), word)
        for name in SIGNED_I:
            word = isa.encode(name, rd=rng.randrange(16), rs1=rng.randrange(16),
                              imm=rng.randrange(-0x8000, 0x8000))
            self.assertEqual(_reencode(isa.decode(word)), word)
        for name in B_FORMAT:
            word = isa.encode(name, rs1=rng.randrange(16), rs2=rng.randrange(16),
                              imm=rng.randrange(-0x8000, 0x8000))
            self.assertEqual(_reencode(isa.decode(word)), word)

    def test_all_unused_opcodes_are_illegal(self):
        for opcode in UNUSED_OPCODES:
            word = opcode << 24
            with self.assertRaises(ValueError):
                isa.decode(word)
            text = disasm.disassemble_word(word)
            self.assertIn("illegal opcode", text)
            self.assertTrue(text.startswith(".word"))

    def test_disassembler_marks_no_encoded_instruction_illegal(self):
        for name, spec in isa.instructions().items():
            if spec.format == "R":
                word = isa.encode(name, rd=1, rs1=2, rs2=3)
            elif spec.format == "B":
                word = isa.encode(name, rs1=2, rs2=3, imm=-4)
            elif spec.format == "U":
                word = isa.encode(name, rd=1, imm=1)
            elif spec.format == "SYS":
                word = isa.encode(name, rd=1, rs1=2, imm=0x20)
            else:
                word = isa.encode(name, rd=1, rs1=2, imm=1)
            text = disasm.disassemble_word(word)
            self.assertNotIn("illegal", text)
            self.assertFalse(text.startswith(".word"))
            self.assertTrue(text.split()[0] in (name, name + ","), text)


if __name__ == "__main__":
    unittest.main()
