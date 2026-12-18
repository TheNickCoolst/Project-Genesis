"""Binary formats for GENESIS executable (GEX1) and object (GENO1) files."""
from __future__ import annotations

from dataclasses import dataclass, field
import struct
import zlib
from typing import Iterable

EXE_MAGIC = b"GEX1"
OBJ_MAGIC = b"GENO"
EXE_HEADER = struct.Struct("<4sIIIIIII")
OBJ_HEADER = struct.Struct("<4sI32s")
OBJ_SECTION = struct.Struct("<8sII")
OBJ_SYMBOL = struct.Struct("<32sII")
OBJ_RELOC = struct.Struct("<IIIIi")

# Relocation types
R_ABS32 = 1   # patch a 32-bit word with S + A
R_HI16 = 2    # patch low 16 bits of a MOVHI with ((S + A) >> 16) & 0xffff
R_LO16 = 3    # patch low 16 bits of an ORI with (S + A) & 0xffff
R_BR16 = 4    # patch 16-bit branch word offset: ((S + A) - P) >> 2
R_CALL20 = 5  # patch 20-bit JAL word offset: ((S + A) - P) >> 2

RELOC_NAMES = {
    R_ABS32: "ABS32",
    R_HI16: "HI16",
    R_LO16: "LO16",
    R_BR16: "BR16",
    R_CALL20: "CALL20",
}


class FormatError(ValueError):
    """Raised when a binary image or object file is malformed."""


@dataclass
class Section:
    name: str
    addr: int
    data: bytearray = field(default_factory=bytearray)


@dataclass
class Symbol:
    name: str
    section: int  # -1 means undefined
    value: int
    global_: bool = False


@dataclass
class Relocation:
    section: int
    offset: int
    type: int
    symbol: int
    addend: int = 0


@dataclass
class ObjectFile:
    entry: str = "_start"
    sections: list[Section] = field(default_factory=list)
    symbols: list[Symbol] = field(default_factory=list)
    relocations: list[Relocation] = field(default_factory=list)


@dataclass
class Executable:
    entry: int
    load_addr: int
    data_addr: int
    code: bytes
    data: bytes
    version: int = 1

    @property
    def code_size(self) -> int:
        return len(self.code)

    @property
    def data_size(self) -> int:
        return len(self.data)

    def payload(self) -> bytes:
        padding = (-len(self.code)) % 16
        return self.code + b"\x00" * padding + self.data

    def checksum(self) -> int:
        # FNV-1a 32-bit: an integrity checksum chosen because the guest
        # bootloader and loader can verify it in a few instructions per byte.
        # It detects accidental corruption, not deliberate tampering.
        return fnv1a32(self.payload())

    def to_bytes(self) -> bytes:
        header = EXE_HEADER.pack(
            EXE_MAGIC,
            self.version,
            self.entry,
            self.load_addr,
            len(self.code),
            self.data_addr,
            len(self.data),
            self.checksum(),
        )
        return header + self.payload()


def fnv1a32(data: bytes | bytearray | memoryview) -> int:
    value = 0x811C9DC5
    for byte in data:
        value ^= byte
        value = (value * 0x01000193) & 0xFFFFFFFF
    return value


def _cstring(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace")


def _fixed(name: str, size: int) -> bytes:
    raw = name.encode("utf-8")
    if len(raw) > size:
        raise FormatError(f"name too long for field of {size} bytes: {name!r}")
    return raw + b"\x00" * (size - len(raw))


def write_object(obj: ObjectFile) -> bytes:
    out = bytearray(OBJ_HEADER.pack(OBJ_MAGIC, 1, _fixed(obj.entry, 32)))
    out += struct.pack("<I", len(obj.sections))
    for sec in obj.sections:
        out += OBJ_SECTION.pack(_fixed(sec.name, 8), sec.addr, len(sec.data))
        out += sec.data
    out += struct.pack("<I", len(obj.symbols))
    for sym in obj.symbols:
        flags = 1 if sym.global_ else 0
        out += OBJ_SYMBOL.pack(_fixed(sym.name, 32), sym.value, flags)
        out += struct.pack("<i", sym.section)
    out += struct.pack("<I", len(obj.relocations))
    for rel in obj.relocations:
        out += OBJ_RELOC.pack(rel.section, rel.offset, rel.type, rel.symbol, rel.addend)
    return bytes(out)


def read_object(data: bytes) -> ObjectFile:
    if len(data) < OBJ_HEADER.size:
        raise FormatError("object file is shorter than its header")
    magic, version, entry_raw = OBJ_HEADER.unpack_from(data, 0)
    if magic != OBJ_MAGIC:
        raise FormatError("bad object magic (expected GENO)")
    if version != 1:
        raise FormatError(f"unsupported object version {version}")
    pos = OBJ_HEADER.size
    obj = ObjectFile(entry=_cstring(entry_raw))

    def need(count: int) -> None:
        if pos + count > len(data):
            raise FormatError("truncated object file")

    need(4)
    (nsec,) = struct.unpack_from("<I", data, pos)
    pos += 4
    if nsec > 1024:
        raise FormatError("unreasonable section count")
    for _ in range(nsec):
        need(OBJ_SECTION.size)
        raw_name, addr, size = OBJ_SECTION.unpack_from(data, pos)
        pos += OBJ_SECTION.size
        need(size)
        obj.sections.append(Section(_cstring(raw_name), addr, bytearray(data[pos:pos + size])))
        pos += size
    need(4)
    (nsym,) = struct.unpack_from("<I", data, pos)
    pos += 4
    if nsym > 100000:
        raise FormatError("unreasonable symbol count")
    for _ in range(nsym):
        need(OBJ_SYMBOL.size + 4)
        raw_name, value, flags = OBJ_SYMBOL.unpack_from(data, pos)
        (section,) = struct.unpack_from("<i", data, pos + OBJ_SYMBOL.size)
        pos += OBJ_SYMBOL.size + 4
        obj.symbols.append(Symbol(_cstring(raw_name), section, value, bool(flags & 1)))
    need(4)
    (nrel,) = struct.unpack_from("<I", data, pos)
    pos += 4
    if nrel > 100000:
        raise FormatError("unreasonable relocation count")
    for _ in range(nrel):
        need(OBJ_RELOC.size)
        sec, off, typ, sym, addend = OBJ_RELOC.unpack_from(data, pos)
        pos += OBJ_RELOC.size
        obj.relocations.append(Relocation(sec, off, typ, sym, addend))
    if pos != len(data):
        raise FormatError("trailing bytes in object file")
    return obj


def parse_executable(data: bytes, *, max_code: int = 0x200000,
                     max_data: int = 0x200000) -> Executable:
    if len(data) < EXE_HEADER.size:
        raise FormatError("executable is shorter than its header")
    magic, version, entry, load_addr, code_size, data_addr, data_size, checksum = (
        EXE_HEADER.unpack_from(data, 0)
    )
    if magic != EXE_MAGIC:
        raise FormatError("bad executable magic (expected GEX1)")
    if version != 1:
        raise FormatError(f"unsupported executable version {version}")
    if code_size == 0 or code_size > max_code:
        raise FormatError(f"invalid code size: {code_size}")
    if data_size > max_data:
        raise FormatError(f"invalid data size: {data_size}")
    if code_size % 4:
        raise FormatError("code size is not a multiple of 4")
    if load_addr % 4:
        raise FormatError("load address is not word-aligned")
    if entry % 4:
        raise FormatError("entry point is not word-aligned")
    if entry < load_addr or entry >= load_addr + code_size:
        raise FormatError("entry point lies outside the code segment")
    expected_pad = (-code_size) % 16
    expected_data_addr = (load_addr + code_size + expected_pad) & 0xFFFFFFFF
    if data_addr % 16:
        raise FormatError("data address is not 16-byte aligned")
    if data_addr != expected_data_addr:
        raise FormatError("data address does not follow code segment")
    payload_len = code_size + expected_pad + data_size
    payload = data[EXE_HEADER.size:]
    if len(payload) != payload_len:
        raise FormatError(f"payload size {len(payload)} does not match header ({payload_len})")
    if fnv1a32(payload) != checksum:
        raise FormatError("executable checksum mismatch")
    code = payload[:code_size]
    if data_size:
        data_bytes = payload[code_size + expected_pad:code_size + expected_pad + data_size]
    else:
        data_bytes = b""
    return Executable(entry, load_addr, expected_data_addr, code, data_bytes, version)


def describe_executable(data: bytes) -> dict[str, int | str]:
    exe = parse_executable(data)
    return {
        "magic": "GEX1",
        "entry": f"0x{exe.entry:08x}",
        "load_addr": f"0x{exe.load_addr:08x}",
        "code_size": exe.code_size,
        "data_addr": f"0x{exe.data_addr:08x}",
        "data_size": exe.data_size,
        "checksum": f"0x{exe.checksum():08x}",
    }
