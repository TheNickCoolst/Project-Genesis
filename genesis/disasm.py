"""GENESIS disassembler."""
from __future__ import annotations

from . import isa
from .formats import EXE_HEADER, EXE_MAGIC, parse_executable


def _reg(number: int | None) -> str:
    if number is None:
        return ""
    return isa.register_names().get(number, f"r{number}")


def disassemble_word(word: int, addr: int = 0, machine=None, symbols: dict[int, str] | None = None) -> str:
    try:
        d = isa.decode(word)
    except ValueError:
        return f".word 0x{word & 0xFFFFFFFF:08x}  ; illegal opcode"
    m = d.mnemonic
    rd, rs1, rs2 = _reg(d.rd), _reg(d.rs1), _reg(d.rs2)
    if m in ("nop", "wfi", "fence", "fence.i", "iret"):
        return m
    if m == "halt":
        return f"halt {d.imm}"
    if m == "mov":
        return f"mov {rd}, {rs1}"
    if m == "not":
        return f"not {rd}, {rs1}"
    if m == "movhi":
        return f"movhi {rd}, 0x{d.imm:04x}"
    if d.format == "R":
        if m.startswith("amoadd") or m.startswith("amoswap") or m.startswith("amoxor"):
            return f"{m} {rd}, ({rs1}), {rs2}"
        return f"{m} {rd}, {rs1}, {rs2}"
    if d.format == "I":
        if m in ("lw", "lb", "lbu", "lh", "lhu"):
            return f"{m} {rd}, {d.imm}({rs1})"
        if m in ("sw", "sb", "sh"):
            return f"{m} {rd}, {d.imm}({rs1})"
        if m == "jalr":
            return f"jalr {rd}, {rs1}, {d.imm}"
        if m == "movi":
            return f"movi {rd}, {d.imm}"
        return f"{m} {rd}, {rs1}, {d.imm}"
    if d.format == "B":
        target = addr + d.imm * 4
        label = f"0x{target:08x}"
        if symbols and target in symbols:
            label = symbols[target]
        return f"{m} {rs1}, {rs2}, {label}"
    if d.format == "U":
        if m == "jal":
            target = addr + d.imm * 4
            label = f"0x{target:08x}"
            if symbols and target in symbols:
                label = symbols[target]
            return f"jal {rd or 'zero'}, {label}"
        return f"{m} {rd}, {d.imm}"
    if d.format == "SYS":
        if m == "syscall":
            return f"syscall {d.imm}" if d.imm else "syscall"
        if m == "ebreak":
            return f"ebreak {d.imm}" if d.imm else "ebreak"
        if m == "csrr":
            return f"csrr {rd}, 0x{d.imm:03x}"
        if m == "csrw":
            return f"csrw 0x{d.imm:03x}, {rd}"
        if m == "exit":
            return f"exit {rd}"
    return f".word 0x{word & 0xFFFFFFFF:08x}"


def disassemble_code(code: bytes, base_addr: int = 0x10000,
                     symbols: dict[int, str] | None = None,
                     start_addr: int | None = None,
                     count: int | None = None) -> str:
    if len(code) % 4:
        raise ValueError("code length must be a multiple of 4")
    offsets = list(range(0, len(code), 4))
    if start_addr is not None:
        end_addr = base_addr + len(code)
        if start_addr < base_addr or start_addr >= end_addr:
            raise ValueError(
                f"start address 0x{start_addr:08x} is outside the code range "
                f"0x{base_addr:08x}-0x{end_addr - 1:08x}")
        if (start_addr - base_addr) % 4:
            raise ValueError(f"start address 0x{start_addr:08x} is not word aligned")
        offsets = [o for o in offsets if base_addr + o >= start_addr]
    if count is not None:
        if count < 0:
            raise ValueError("--count must not be negative")
        offsets = offsets[:count]
    lines = []
    for offset in offsets:
        addr = base_addr + offset
        word = int.from_bytes(code[offset:offset + 4], "little")
        label = f"{symbols[addr]}:" if symbols and addr in symbols else None
        if label:
            lines.append(label)
        lines.append(f"  {addr:08x}:  {word:08x}    {disassemble_word(word, addr, symbols=symbols)}")
    return "\n".join(lines)


def disassemble_executable(data: bytes, start_addr: int | None = None,
                           count: int | None = None) -> str:
    exe = parse_executable(data)
    return disassemble_code(exe.code, exe.load_addr, start_addr=start_addr, count=count)


def disassemble_object(obj, start_addr: int | None = None,
                       count: int | None = None) -> str:
    """Disassemble .text of an ObjectFile using its local symbols."""
    text = None
    for sec in obj.sections:
        if sec.name == ".text":
            text = sec
            break
    if text is None:
        return ""
    symbols = {}
    for sym in obj.symbols:
        if sym.section >= 0 and obj.sections[sym.section].name == ".text":
            symbols[sym.value] = sym.name
    return disassemble_code(bytes(text.data), text.addr, symbols,
                            start_addr=start_addr, count=count)
