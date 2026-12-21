"""Machine-readable GENESIS ISA tables and encoder/decoder.

The single source of truth is spec/isa.json.  Encoders, decoders, the
assembler, disassembler and documentation all read this module.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
from typing import Any

SPEC_PATH = Path(__file__).resolve().parent.parent / "spec" / "isa.json"


@dataclass(frozen=True)
class InstrSpec:
    mnemonic: str
    opcode: int
    format: str
    category: str
    imm_kind: str | None
    semantics: str

    @property
    def has_rd(self) -> bool:
        return self.format in {"R", "I", "U", "SYS"}


@dataclass(frozen=True)
class Decoded:
    mnemonic: str
    opcode: int
    rd: int | None
    rs1: int | None
    rs2: int | None
    imm: int
    word: int
    format: str


@lru_cache(maxsize=1)
def load_spec() -> dict[str, Any]:
    with SPEC_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache(maxsize=1)
def instructions() -> dict[str, InstrSpec]:
    result: dict[str, InstrSpec] = {}
    for raw in load_spec()["instructions"]:
        opcode = int(raw["opcode"], 0)
        if opcode in {item.opcode for item in result.values()}:
            # halt (0x01) and exit (0x7E) are distinct.  Reject other duplicates.
            raise ValueError(f"duplicate opcode {opcode:#x}")
        item = InstrSpec(
            mnemonic=raw["mnemonic"].lower(),
            opcode=opcode,
            format=raw["format"],
            category=raw["category"],
            imm_kind=raw.get("imm_kind"),
            semantics=raw["semantics"],
        )
        result[item.mnemonic] = item
    return result


@lru_cache(maxsize=1)
def by_opcode() -> dict[int, InstrSpec]:
    return {item.opcode: item for item in instructions().values()}


@lru_cache(maxsize=1)
def registers() -> dict[str, int]:
    result: dict[str, int] = {}
    for raw in load_spec()["registers"]:
        result[raw["name"].lower()] = raw["number"]
        result[raw["abi"].lower()] = raw["number"]
        result[f"r{raw['number']}"] = raw["number"]
    return result


@lru_cache(maxsize=1)
def register_names() -> dict[int, str]:
    return {raw["number"]: raw["abi"].lower() for raw in load_spec()["registers"]}


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def s32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


def s16(value: int) -> int:
    value &= 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


def s20(value: int) -> int:
    value &= 0xFFFFF
    return value - 0x100000 if value & 0x80000 else value


def reg_number(token: str | int) -> int:
    if isinstance(token, int):
        number = token
    else:
        key = token.strip().lower()
        if key not in registers():
            raise ValueError(f"unknown register '{token}'")
        number = registers()[key]
    if not 0 <= number <= 15:
        raise ValueError(f"register number out of range: {number}")
    return number


def _check_reg(number: int) -> None:
    if not 0 <= number <= 15:
        raise ValueError(f"register field out of range: {number}")


def _enc_r(op: int, rd: int, rs1: int, rs2: int) -> int:
    _check_reg(rd)
    _check_reg(rs1)
    _check_reg(rs2)
    return (op << 24) | (rd << 20) | (rs1 << 16) | (rs2 << 12)


def _enc_i(op: int, rd: int, rs1: int, imm: int) -> int:
    _check_reg(rd)
    _check_reg(rs1)
    if not -0x8000 <= imm <= 0xFFFF:
        raise ValueError(f"16-bit immediate out of range: {imm}")
    return (op << 24) | (rd << 20) | (rs1 << 16) | (imm & 0xFFFF)


def _enc_b(op: int, rs1: int, rs2: int, imm_words: int) -> int:
    _check_reg(rs1)
    _check_reg(rs2)
    if not -0x8000 <= imm_words <= 0x7FFF:
        raise ValueError(f"branch offset out of range: {imm_words} words")
    # B format packs two 4-bit registers above a full 16-bit signed offset.
    return (op << 24) | (rs1 << 20) | (rs2 << 16) | (imm_words & 0xFFFF)


def _enc_u(op: int, rd: int, imm20: int) -> int:
    if op == 0x7F:  # halt: unsigned exit status 0..0xfffff
        if not 0 <= imm20 <= 0xFFFFF:
            raise ValueError(f"halt status out of range: {imm20}")
    elif not -0x80000 <= imm20 <= 0x7FFFF:  # jal: signed 20-bit word offset
        raise ValueError(f"20-bit signed immediate out of range: {imm20}")
    return (op << 24) | ((rd & 0xF) << 20) | (imm20 & 0xFFFFF)


def _enc_sys(op: int, rd: int, rs1: int, imm: int) -> int:
    _check_reg(rd)
    _check_reg(rs1)
    if not 0 <= imm <= 0xFFFF:
        raise ValueError(f"system immediate out of range: {imm}")
    return (op << 24) | (rd << 20) | (rs1 << 16) | imm


# Instruction formats with non-standard field roles.
_SYS_WITH_RS1 = {"csrr", "csrw", "ebreak"}
_SPECIAL_IMM_RANGE: dict[str, tuple[int, int]] = {
    # R-type shamt fields use the low 12 bits.  The encoder accepts 0..31.
}


def encode(mnemonic: str, rd: int = 0, rs1: int = 0, rs2: int = 0,
           imm: int = 0) -> int:
    """Encode one GENESIS instruction word.

    Formats:
      R:       encode(mnem, rd=, rs1=, rs2=)
      I:       encode(mnem, rd=, rs1=, imm=)
      B:       encode(mnem, rs1=, rs2=, imm=word_offset)
      U:       encode(mnem, rd=, imm=)
      SYS:     encode(mnem, rd=, rs1=, imm=)
    Stores put the source register in rd.
    """
    key = mnemonic.lower()
    if key not in instructions():
        raise ValueError(f"unknown mnemonic '{mnemonic}'")
    spec = instructions()[key]
    op = spec.opcode
    if spec.format == "R":
        return _enc_r(op, rd, rs1, rs2)
    if spec.format == "B":
        return _enc_b(op, rs1, rs2, imm)
    if spec.format == "U":
        return _enc_u(op, rd, imm)
    if spec.format == "SYS":
        if key in _SYS_WITH_RS1:
            return _enc_sys(op, rd, rs1, imm)
        # syscall, iret, csrr: rd plus a 16-bit immediate in rs1/imm.
        return _enc_sys(op, rd, 0, imm)
    # I format
    if key == "movhi":
        if not 0 <= imm <= 0xFFFF:
            raise ValueError(f"movhi immediate out of range: {imm}")
        return (op << 24) | ((rd & 0xF) << 20) | (imm & 0xFFFF)
    if spec.imm_kind == "unsigned":
        if not 0 <= imm <= 0xFFFF:
            raise ValueError(f"unsigned immediate out of range: {imm}")
    else:
        if not -0x8000 <= imm <= 0x7FFF:
            raise ValueError(f"signed immediate out of range: {imm}")
    return _enc_i(op, rd, rs1, imm)


@lru_cache(maxsize=16384)
def decode(word: int) -> Decoded:
    """Decode a 32-bit word.  Raises ValueError for unknown opcodes."""
    word &= 0xFFFFFFFF
    op = (word >> 24) & 0xFF
    spec = by_opcode().get(op)
    if spec is None:
        raise ValueError(f"illegal opcode 0x{op:02x} in word 0x{word:08x}")
    rd_field = (word >> 20) & 0xF
    rs1_field = (word >> 16) & 0xF
    rs2_field = (word >> 12) & 0xF
    imm16 = word & 0xFFFF
    imm20 = word & 0xFFFFF
    if spec.format == "R":
        return Decoded(spec.mnemonic, op, rd_field, rs1_field, rs2_field, 0, word, "R")
    if spec.format == "B":
        branch_rs1 = (word >> 20) & 0xF
        branch_rs2 = (word >> 16) & 0xF
        return Decoded(spec.mnemonic, op, None, branch_rs1, branch_rs2, s16(imm16), word, "B")
    if spec.format == "U":
        if spec.mnemonic == "halt":
            return Decoded(spec.mnemonic, op, None, None, None, imm20, word, "U")
        return Decoded(spec.mnemonic, op, rd_field, None, None, s20(imm20), word, "U")
    if spec.format == "SYS":
        if spec.mnemonic in _SYS_WITH_RS1:
            return Decoded(spec.mnemonic, op, rd_field, rs1_field, None, imm16, word, "SYS")
        return Decoded(spec.mnemonic, op, rd_field, None, None, imm16, word, "SYS")
    # I format
    if spec.mnemonic in {"ori", "xori", "shli", "shri", "sari", "movhi"}:
        imm = imm16
    else:
        imm = s16(imm16)
    return Decoded(spec.mnemonic, op, rd_field, rs1_field, None, imm, word, "I")


@lru_cache(maxsize=16384)
def decode_profile_info(word: int) -> tuple[str, str]:
    """Cached (mnemonic, category) lookup for debugger/profiler hot paths."""
    try:
        decoded = decode(word)
        return decoded.mnemonic, instructions()[decoded.mnemonic].category
    except Exception:
        return "illegal", "illegal"


def validate_spec() -> list[str]:
    """Return a list of consistency problems.  Empty means valid."""
    errors: list[str] = []
    seen_op: set[int] = set()
    seen_name: set[str] = set()
    for spec in instructions().values():
        if spec.opcode in seen_op:
            errors.append(f"duplicate opcode {spec.opcode:#x}")
        if spec.mnemonic in seen_name:
            errors.append(f"duplicate mnemonic {spec.mnemonic}")
        seen_op.add(spec.opcode)
        seen_name.add(spec.mnemonic)
        try:
            encode(spec.mnemonic)
        except Exception as exc:  # pragma: no cover - defensive
            errors.append(f"{spec.mnemonic}: cannot encode zero operands: {exc}")
    return errors


def render_markdown() -> str:
    """Generate the ISA reference tables from the JSON specification."""
    spec = load_spec()
    lines = [
        f"# {spec['name']} {spec['version']}",
        "",
        f"Word size: {spec['word_bits']} bits. Endianness: {spec['endianness']}. "
        "All instructions are 32 bits long.",
        "",
        "## Registers",
        "",
        "| Number | Name | ABI | Role |",
        "|---:|---|---|---|",
    ]
    for reg in spec["registers"]:
        lines.append(f"| {reg['number']} | `{reg['name']}` | `{reg['abi']}` | {reg['role']} |")
    lines += ["", "## Encoding layouts", ""]
    for name, layout in spec["instruction_formats"].items():
        lines.append(f"- **{name}**: {layout}")
    lines += ["", "## Instructions", "", "| Opcode | Mnemonic | Format | Category | Semantics |",
              "|---|---|---|---|---|"]
    for item in sorted(instructions().values(), key=lambda item: item.opcode):
        lines.append(
            f"| `0x{item.opcode:02X}` | `{item.mnemonic}` | {item.format} | "
            f"{item.category} | {item.semantics} |"
        )
    lines += ["", "## Control and status registers", "", "| Address | Name | Description |", "|---|---|---|"]
    for csr in spec["csrs"]:
        lines.append(f"| `{csr['address']}` | {csr['name']} | {csr['description']} |")
    lines += ["", "## Exceptions", "", "| Cause | Meaning |", "|---:|---|"]
    for cause, text in sorted(spec["exceptions"].items(), key=lambda item: int(item[0])):
        lines.append(f"| {cause} | {text} |")
    lines.append("")
    return "\n".join(lines)
