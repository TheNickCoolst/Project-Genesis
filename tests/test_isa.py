"""ISA specification and encoder/decoder tests."""
from __future__ import annotations

import unittest

from tests.helpers import ROOT  # noqa: F401
from genesis import isa
from genesis.formats import EXE_HEADER, EXE_MAGIC


class TestIsaSpec(unittest.TestCase):
    def test_spec_is_consistent(self):
        self.assertEqual(isa.validate_spec(), [])

    def test_word_size_and_endianness(self):
        spec = isa.load_spec()
        self.assertEqual(spec["word_bits"], 32)
        self.assertEqual(spec["endianness"], "little")
        self.assertEqual(spec["alignment"], {"word": 4, "halfword": 2, "byte": 1})

    def test_register_file_complete_and_unique(self):
        regs = isa.load_spec()["registers"]
        self.assertEqual(len(regs), 16)
        self.assertEqual([r["number"] for r in regs], list(range(16)))
        self.assertEqual(isa.register_names()[0], "zero")
        self.assertEqual(isa.register_names()[13], "sp")
        self.assertEqual(isa.register_names()[14], "lr")
        self.assertEqual(isa.register_names()[15], "pc")

    def test_register_aliases(self):
        self.assertEqual(isa.reg_number("zero"), 0)
        self.assertEqual(isa.reg_number("r0"), 0)
        self.assertEqual(isa.reg_number("a0"), 1)
        self.assertEqual(isa.reg_number("A7"), 8)
        self.assertEqual(isa.reg_number("t0"), 9)
        self.assertEqual(isa.reg_number("fp"), 12)
        self.assertEqual(isa.reg_number("sp"), 13)
        self.assertEqual(isa.reg_number("lr"), 14)
        self.assertEqual(isa.reg_number("pc"), 15)

    def test_register_alias_roundtrip(self):
        for number, name in isa.register_names().items():
            self.assertEqual(isa.reg_number(name), number)
            self.assertEqual(isa.reg_number(f"r{number}"), number)

    def test_unknown_or_bad_registers(self):
        for token in ("r16", "r-1", "bogus", "zeroo"):
            with self.assertRaises(ValueError):
                isa.reg_number(token)
        for number in (-1, 16, 100):
            with self.assertRaises(ValueError):
                isa.reg_number(number)

    def test_all_instruction_categories_present(self):
        cats = {spec.category for spec in isa.instructions().values()}
        for needed in ("transfer", "arithmetic", "bitwise", "compare", "branch", "jump",
                       "memory", "system", "control", "atomic"):
            self.assertIn(needed, cats)

    def test_opcode_table_unique(self):
        opcodes = [spec.opcode for spec in isa.instructions().values()]
        self.assertEqual(len(opcodes), len(set(opcodes)))
        self.assertEqual(len(isa.by_opcode()), len(opcodes))

    def test_all_256_opcodes_decode_or_raise(self):
        known = set(isa.by_opcode())
        for opcode in range(256):
            word = opcode << 24
            if opcode in known:
                decoded = isa.decode(word)
                self.assertEqual(decoded.opcode, opcode)
            else:
                with self.assertRaises(ValueError):
                    isa.decode(word)

    def test_render_markdown_contains_all_instructions(self):
        text = isa.render_markdown()
        self.assertIn("# GENESIS-ISA", text)
        self.assertIn("## Registers", text)
        for name in isa.instructions():
            self.assertIn(f"`{name}`", text)


class TestEncodingRoundtrip(unittest.TestCase):
    def test_all_r_format_instructions_roundtrip(self):
        count = 0
        for name, spec in isa.instructions().items():
            if spec.format != "R":
                continue
            for rd, rs1, rs2 in [(0, 0, 0), (1, 2, 3), (15, 14, 13), (8, 7, 6), (5, 10, 12)]:
                word = isa.encode(name, rd=rd, rs1=rs1, rs2=rs2)
                d = isa.decode(word)
                self.assertEqual(d.mnemonic, name)
                self.assertEqual((d.rd, d.rs1, d.rs2), (rd, rs1, rs2))
                self.assertEqual(d.word, word)
                count += 1
        self.assertGreater(count, 70)

    def test_all_i_format_instructions_roundtrip(self):
        count = 0
        for name, spec in isa.instructions().items():
            if spec.format != "I":
                continue
            values = [0, 1, 32767, 65535] if spec.imm_kind == "unsigned" or name == "movhi" else [-32768, -1, 0, 1, 32767]
            for value in values:
                for rd, rs1 in [(0, 0), (1, 2), (12, 13)]:
                    word = isa.encode(name, rd=rd, rs1=rs1, imm=value)
                    d = isa.decode(word)
                    self.assertEqual(d.mnemonic, name)
                    self.assertEqual(d.rd, rd)
                    if name != "movhi":
                        self.assertEqual(d.rs1, rs1)
                        self.assertEqual(d.imm, value)
                        # Re-encoding decoded fields must reproduce the exact word.
                        self.assertEqual(isa.encode(d.mnemonic, rd=d.rd, rs1=d.rs1, imm=d.imm), word)
                    else:
                        self.assertEqual(d.imm, value)
                        self.assertEqual(isa.encode(d.mnemonic, rd=d.rd, imm=d.imm), word)
                    count += 1
        self.assertGreater(count, 100)

    def test_all_branch_instructions_roundtrip(self):
        count = 0
        for name, spec in isa.instructions().items():
            if spec.format != "B":
                continue
            for offset in (-32768, -1, 0, 1, 2, 100, 32767):
                word = isa.encode(name, rd=0, rs1=3, rs2=7, imm=offset)
                d = isa.decode(word)
                self.assertEqual(d.mnemonic, name)
                self.assertEqual((d.rs1, d.rs2, d.imm), (3, 7, offset))
                self.assertEqual(isa.encode(name, rs1=3, rs2=7, imm=offset), word)
                count += 1
        self.assertEqual(count, 8 * 7)

    def test_jump_and_halt_roundtrip(self):
        for offset in (-524288, -1, 0, 1, 524287):
            word = isa.encode("jal", rd=14, imm=offset)
            d = isa.decode(word)
            self.assertEqual((d.mnemonic, d.rd, d.imm), ("jal", 14, offset))
            self.assertEqual(isa.encode("jal", rd=14, imm=offset), word)
        for code in (0, 1, 42, 0xFFFFF):
            word = isa.encode("halt", imm=code)
            d = isa.decode(word)
            self.assertEqual((d.mnemonic, d.imm, d.rd), ("halt", code, None))

    def test_system_instructions_roundtrip(self):
        word = isa.encode("syscall", imm=77)
        d = isa.decode(word)
        self.assertEqual((d.mnemonic, d.imm), ("syscall", 77))
        word = isa.encode("ebreak", imm=0x1234)
        d = isa.decode(word)
        self.assertEqual((d.mnemonic, d.imm), ("ebreak", 0x1234))
        word = isa.encode("csrr", rd=5, imm=0x100)
        d = isa.decode(word)
        self.assertEqual((d.mnemonic, d.rd, d.imm), ("csrr", 5, 0x100))
        word = isa.encode("csrw", rd=6, imm=0x103)
        d = isa.decode(word)
        self.assertEqual((d.mnemonic, d.rd, d.imm), ("csrw", 6, 0x103))
        word = isa.encode("exit", rd=1)
        d = isa.decode(word)
        self.assertEqual((d.mnemonic, d.rd), ("exit", 1))
        self.assertEqual(isa.decode(isa.encode("iret")).mnemonic, "iret")

    def test_operand_range_checks(self):
        with self.assertRaises(ValueError):
            isa.encode("addi", rd=1, rs1=2, imm=40000)
        with self.assertRaises(ValueError):
            isa.encode("addi", rd=1, rs1=2, imm=-40000)
        with self.assertRaises(ValueError):
            isa.encode("jal", rd=1, imm=600000)
        with self.assertRaises(ValueError):
            isa.encode("beq", rs1=1, rs2=2, imm=40000)
        with self.assertRaises(ValueError):
            isa.encode("add", rd=16, rs1=1, rs2=2)
        with self.assertRaises(ValueError):
            isa.encode("ori", rd=1, rs1=2, imm=-1)
        with self.assertRaises(ValueError):
            isa.encode("nonexistent")

    def test_format_bit_layouts_do_not_overlap(self):
        # B format packs rs1 at 23..20 and rs2 at 19..16.
        word = isa.encode("bne", rs1=0xF, rs2=0x1, imm=-1)
        self.assertEqual((word >> 24) & 0xFF, 0x41)
        self.assertEqual((word >> 20) & 0xF, 0xF)
        self.assertEqual((word >> 16) & 0xF, 0x1)
        self.assertEqual(isa.decode(word).imm, -1)
        # I format imm16 lives in bits 15..0.
        word = isa.encode("addi", rd=1, rs1=2, imm=0x1234)
        self.assertEqual(word & 0xFFFF, 0x1234)
        self.assertEqual((word >> 20) & 0xF, 1)
        self.assertEqual((word >> 16) & 0xF, 2)

    def test_executable_header_constant_is_32_bytes(self):
        self.assertEqual(EXE_HEADER.size, 32)
        self.assertEqual(EXE_MAGIC, b"GEX1")


if __name__ == "__main__":
    unittest.main()
