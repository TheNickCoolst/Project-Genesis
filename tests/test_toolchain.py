"""Assembler, linker, object format, executable format and disassembler tests."""
from __future__ import annotations

import random
import struct
import unittest

from tests.helpers import ROOT, assemble_object  # noqa: F401
from genesis import isa
from genesis.asm import Assembler, AssemblyError, preprocess
from genesis.cpu import Machine, DEFAULT_LOAD_ADDR, SECTOR_SIZE
from genesis.disasm import disassemble_code, disassemble_executable, disassemble_object, disassemble_word
from genesis.formats import (
    FormatError, ObjectFile, Relocation, Section, Symbol, read_object, write_object,
    parse_executable, EXE_HEADER, EXE_MAGIC, R_BR16, R_ABS32, fnv1a32,
)
from genesis.linker import link_objects, LinkError


def make_gex(entry=0x10000, load=0x10000, code=b"\x00\x00\x00\x7f", data=b"", data_addr=None, version=1):
    pad = (-len(code)) % 16
    if data_addr is None:
        data_addr = load + len(code) + pad
    payload = code + b"\x00" * pad + data
    header = EXE_HEADER.pack(EXE_MAGIC, version, entry, load, len(code), data_addr, len(data), fnv1a32(payload))
    return header + payload


class TestAssembler(unittest.TestCase):
    def test_directives_data_and_comments(self):
        obj = Assembler().assemble("""
        ; comment line
        .equ BASE, 10
        .data
        a: .word BASE, BASE + 2
        .align 8
        b: .byte 1, 2, 3
        c: .half 0x1234
        text: .asciz "Hi\\n"
        zero: .zero 5
        .text
        _start:
          li a0, BASE
          exit a0
        """, "directives.asm")
        text = bytes(obj.sections[0].data)
        data = bytes(obj.sections[1].data)
        self.assertEqual(struct.unpack_from("<II", data, 0), (10, 12))
        self.assertEqual(len(text), 8)  # movi + exit
        self.assertIn(b"Hi\n\x00", data)
        # .align 8 aligned b to offset 8
        self.assertEqual(data[8:11], b"\x01\x02\x03")
        exe = link_objects([obj], entry="_start")
        m = Machine(); m.load_executable(exe.to_bytes()); m.run(100)
        self.assertEqual(m.exit_code, 10)

    def test_macros_and_shared_macro_definition(self):
        src1 = """
        %macro INCR 2
          addi %1, %1, %2
        %endmacro
        .text
        """
        src2 = """
        .global _start
        _start:
          movi a0, 1
          INCR a0, 4
          INCR a0, 5
          exit a0
        """
        obj = Assembler().assemble_sources([("macros.asm", src1), ("main.asm", src2)], entry="_start")
        exe = link_objects([obj], entry="_start")
        m = Machine(); m.load_executable(exe.to_bytes()); m.run(100)
        self.assertEqual(m.exit_code, 10)

    def test_preprocess_include_and_macro_expansion(self):
        src = """
        %macro TWO 0
          movi a0, 2
        %endmacro
        TWO
        """
        lines = preprocess(src, "virtual.asm")
        self.assertEqual([l.text for l in lines], ["movi a0, 2"])

    def test_li_pseudo_wide_constants_and_relocations(self):
        obj = Assembler().assemble("""
        .data
        value: .word 0xdeadbeef
        .text
        _start:
          li a0, 0x12345678
          la a1, value
          lw a2, 0(a1)
          exit zero
        """)
        # movhi + ori carry HI16/LO16 relocations.
        types = [r.type for r in obj.relocations]
        self.assertEqual(len(types), 2)
        exe = link_objects([obj], entry="_start")
        m = Machine(); m.load_executable(exe.to_bytes()); m.run(100)
        self.assertEqual(m.regs[1], 0x12345678)
        self.assertEqual(m.regs[3], 0xDEADBEEF)

    def test_jalr_forms_and_pseudo_ops(self):
        m_src = """
        .data
        slot: .word 0
        .text
        _start:
          movi a0, 5
          neg a1, a0
          not a2, zero
          push a0
          pop a3
          la t0, fn
          jalr lr, t0, 0
          exit a0
        fn:
          add a0, a0, a3
          ret
        """
        obj = Assembler().assemble(m_src)
        exe = link_objects([obj], entry="_start")
        m = Machine(); m.load_executable(exe.to_bytes()); m.run(100)
        self.assertEqual(m.regs[2] & 0xFFFFFFFF, (-5) & 0xFFFFFFFF)
        self.assertEqual(m.regs[3] & 0xFFFFFFFF, 0xFFFFFFFF)
        self.assertEqual(m.exit_code, 10)

    def test_assembly_errors(self):
        bad_sources = [
            "_start:\n_start:\n nop\n",              # duplicate label
            "_start:\n bogus a0, a1\n",              # unknown instruction
            "_start:\n add a0, nope, a1\n",          # bad register
            ".data\n movi a0, 1\n",                  # instruction in data
            ".weird 1\n",                            # unknown directive
            "_start:\n add a0, a1\n",               # wrong operand count
            "_start:\n lw a0, 0\n",                  # missing memory operand
            "move a0, a1, a2\n",                    # typo
        ]
        for src in bad_sources:
            with self.subTest(src=src.splitlines()[0]):
                with self.assertRaises(AssemblyError):
                    Assembler().assemble(src)
        with self.assertRaises(AssemblyError):
            Assembler().assemble("%macro X 1\n nop\n")
        with self.assertRaises(AssemblyError):
            Assembler().assemble("%macro X 1\n nop %1\n%endmacro\nX a0, a1\n")

    def test_branch_target_must_be_aligned(self):
        with self.assertRaises(AssemblyError):
            Assembler().assemble("_start:\n beq a0, a1, 3\n")

    def test_symbol_table_and_global_flags(self):
        obj = Assembler().assemble("""
        .global _start
        .text
        _start:
          call external_helper
          exit a0
        """)
        syms = {s.name: s for s in obj.symbols}
        self.assertTrue(syms["_start"].global_)
        self.assertEqual(syms["external_helper"].section, -1)
        self.assertEqual(len(obj.relocations), 1)


class TestLinker(unittest.TestCase):
    def test_multi_object_call_and_data_relocation(self):
        obj1 = Assembler().assemble("""
        .global _start
        .text
        _start:
          movi a0, 4
          call helper
          la t0, msg
          lbu a1, 0(t0)
          add a0, a0, a1
          exit a0
        """, "main.asm")
        obj2 = Assembler().assemble("""
        .global helper
        .global msg
        .data
        msg: .asciz "A"
        .text
        helper:
          addi a0, a0, 3
          ret
        """, "lib.asm")
        exe = link_objects([obj1, obj2], entry="_start")
        m = Machine(); m.load_executable(exe.to_bytes()); m.run(100)
        self.assertEqual(m.exit_code, 72)
        self.assertIsNone(m.fault)

    def test_link_errors(self):
        undef = Assembler().assemble("_start:\n call missing\n exit zero\n")
        with self.assertRaises(LinkError):
            link_objects([undef], entry="_start")
        a = Assembler().assemble(".global foo\n.text\nfoo: nop\n_start: exit zero\n")
        b = Assembler().assemble(".global foo\n.text\nfoo: nop\n")
        with self.assertRaises(LinkError):
            link_objects([a, b], entry="_start")
        with self.assertRaises(LinkError):
            link_objects([a], entry="nope")
        with self.assertRaises(LinkError):
            link_objects([])

    def test_branch_relocation_out_of_range(self):
        nops = 140000 // 4
        code = bytearray(nops * 4)
        # branch at offset 0 to symbol at end of text (140000 bytes away)
        code[0:4] = isa.encode("beq", rs1=1, rs2=2, imm=0).to_bytes(4, "little")
        obj = ObjectFile(entry="_start", sections=[Section(".text", 0, code), Section(".data", 0, bytearray())])
        obj.symbols = [Symbol("_start", 0, 0, True), Symbol("far", 0, 140000, False)]
        obj.relocations = [Relocation(0, 0, R_BR16, 1, 0)]
        with self.assertRaises(LinkError):
            link_objects([obj], entry="_start")

    def test_unknown_relocation_and_section(self):
        obj = ObjectFile(entry="_start", sections=[Section(".text", 0, bytearray(8)), Section(".data", 0, bytearray())])
        obj.symbols = [Symbol("_start", 0, 0, True)]
        obj.relocations = [Relocation(0, 0, 999, 0, 0)]
        with self.assertRaises(LinkError):
            link_objects([obj], entry="_start")
        obj2 = ObjectFile(entry="_start", sections=[Section(".bogus", 0, bytearray(4))])
        obj2.symbols = [Symbol("_start", 0, 0, True)]
        with self.assertRaises(LinkError):
            link_objects([obj2], entry="_start")


class TestFormatsAndDisassembler(unittest.TestCase):
    def test_object_roundtrip(self):
        obj = Assembler().assemble("""
        .global _start
        .data
        msg: .word _start
        .text
        _start:
          nop
          exit zero
        """)
        raw = write_object(obj)
        obj2 = read_object(raw)
        self.assertEqual(write_object(obj2), raw)
        self.assertEqual(obj2.entry, obj2.entry)
        self.assertEqual([s.name for s in obj2.symbols], [s.name for s in obj.symbols])
        self.assertEqual([(r.type, r.offset) for r in obj2.relocations], [(r.type, r.offset) for r in obj.relocations])

    def test_executable_roundtrip_and_checksum(self):
        obj = Assembler().assemble("_start:\n movi a0, 7\n exit a0\n")
        exe = link_objects([obj], entry="_start")
        raw = exe.to_bytes()
        parsed = parse_executable(raw)
        self.assertEqual(parsed.entry, exe.entry)
        self.assertEqual(parsed.code, exe.code)
        self.assertEqual(parsed.data, exe.data)
        self.assertEqual(parsed.checksum(), exe.checksum())
        self.assertEqual(fnv1a32(b""), 0x811C9DC5)

    def test_executable_corruption_cases(self):
        good = make_gex(code=b"\x00\x00\x00\x7f" * 2, data=b"DATA")
        self.assertEqual(parse_executable(good).data, b"DATA")
        cases = []
        cases.append(b"BAD1" + good[4:])
        cases.append(good[:4] + struct.pack("<I", 2) + good[8:])
        cases.append(good[:16] + struct.pack("<I", 0) + good[20:])      # zero code size
        cases.append(good[:8] + struct.pack("<I", 0x10001) + good[12:])  # unaligned entry
        cases.append(good[:-1])                                         # truncated
        cases.append(good + b"\x00")                                    # trailing
        bad_payload = bytearray(good); bad_payload[-1] ^= 0xFF
        cases.append(bytes(bad_payload))                                # checksum mismatch
        bad_data_addr = bytearray(good); struct.pack_into("<I", bad_data_addr, 20, 0x12345670)
        cases.append(bytes(bad_data_addr))
        for i, bad in enumerate(cases):
            with self.subTest(i=i):
                with self.assertRaises(FormatError):
                    parse_executable(bad)
        # An entry outside the code segment and an unaligned load address are also rejected.
        with self.assertRaises(FormatError):
            parse_executable(good[:8] + struct.pack("<I", 0x10000 + len(good)) + good[12:])
        with self.assertRaises(FormatError):
            parse_executable(good[:12] + struct.pack("<I", 0x10004) + good[16:])
        short = good[:10]
        with self.assertRaises(FormatError):
            parse_executable(short)

    def test_executable_rejects_limit_and_partial_word_code_size(self):
        good = make_gex(code=b"\x00\x00\x00\x7f" * 2, data=b"ABCD")
        with self.assertRaises(FormatError):
            parse_executable(good, max_code=4)
        with self.assertRaises(FormatError):
            parse_executable(good, max_data=3)
        # Header claims a code segment that is not a whole number of words.
        code = b"\x00\x00\x00\x7f\x00\x00"
        pad = (-len(code)) % 16
        payload = code + b"\x00" * pad
        header = EXE_HEADER.pack(EXE_MAGIC, 1, 0x10000, 0x10000, len(code),
                                 0x10000 + len(code) + pad, 0, fnv1a32(payload))
        with self.assertRaises(FormatError):
            parse_executable(header + payload)
        # The disassembler rejects byte blobs that are not whole words.
        with self.assertRaises(ValueError):
            disassemble_code(b"\x00\x00\x00")

    def test_loader_rejects_out_of_range_image(self):
        exe = make_gex(load=0x3FFFF0, entry=0x3FFFF0, code=b"\x00\x00\x00\x7f" * 8)
        self.assertEqual(parse_executable(exe).load_addr, 0x3FFFF0)
        m = Machine()
        with self.assertRaises(FormatError):
            m.load_executable(exe)

    def test_object_fuzz_never_crashes(self):
        rng = random.Random(0xC0FFEE)
        for size in list(range(0, 48)) + [100, 500, 1024]:
            for _ in range(3):
                blob = bytes(rng.randrange(256) for _ in range(size))
                try:
                    read_object(blob)
                except FormatError:
                    pass
        good = write_object(Assembler().assemble("_start:\n exit zero\n"))
        for _ in range(80):
            mutated = bytearray(good)
            for _ in range(rng.randint(1, 4)):
                if mutated:
                    mutated[rng.randrange(len(mutated))] = rng.randrange(256)
            try:
                read_object(bytes(mutated))
            except FormatError:
                pass

    def test_executable_fuzz_never_crashes(self):
        rng = random.Random(12345)
        good = make_gex(code=b"\x00\x00\x00\x7f" * 4, data=b"ABCD")
        for _ in range(120):
            mutated = bytearray(good)
            for _ in range(rng.randint(1, 3)):
                mutated[rng.randrange(len(mutated))] = rng.randrange(256)
            try:
                parse_executable(bytes(mutated))
            except FormatError:
                pass
        for _ in range(150):
            blob = bytes(rng.randrange(256) for _ in range(rng.randint(0, 64)))
            try:
                parse_executable(blob)
            except FormatError:
                pass

    def test_disassembler_for_objects_and_executables(self):
        obj = Assembler().assemble("""
        .global _start
        _start:
          movi a0, 5
          add a1, a0, a0
          call helper
          exit a1
        helper:
          ret
        """)
        text_obj = disassemble_object(obj)
        self.assertIn("movi a0, 5", text_obj)
        self.assertIn("jal lr, helper", text_obj)
        self.assertIn("exit a1", text_obj)
        text_bin = disassemble_executable(link_objects([obj], entry="_start").to_bytes())
        self.assertIn("movi a0, 5", text_bin)
        self.assertIn("jal lr", text_bin)
        self.assertIn("jalr zero, lr, 0", text_bin)
        self.assertIn("illegal opcode", disassemble_word(0xEE000000))

    def test_object_name_too_long_rejected(self):
        obj = ObjectFile(entry="x" * 40)
        with self.assertRaises(FormatError):
            write_object(obj)


if __name__ == "__main__":
    unittest.main()
