"""GENESIS-LINK: linker for GENO1 object files."""
from __future__ import annotations

from .formats import (
    Executable, FormatError, ObjectFile, Relocation, Section, Symbol,
    read_object, write_object,
    R_ABS32, R_HI16, R_LO16, R_BR16, R_CALL20, RELOC_NAMES,
)
import struct


class LinkError(FormatError):
    pass


def _align(value: int, boundary: int) -> int:
    return (value + boundary - 1) // boundary * boundary


def link_objects(
    objects: list[ObjectFile],
    *,
    entry: str | None = None,
    load_addr: int = 0x10000,
    data_addr: int | None = None,
) -> Executable:
    if not objects:
        raise LinkError("no input objects")
    entry_name = entry
    if entry_name is None:
        for obj in objects:
            if obj.entry:
                entry_name = obj.entry
                break
    if not entry_name:
        raise LinkError("no entry symbol specified")

    # Lay out .text and .data from each object contiguously.
    text_base: list[int] = []
    data_base: list[int] = []
    text_cursor = 0
    data_cursor = 0
    for obj in objects:
        bases_t: dict[int, int] = {}
        bases_d: dict[int, int] = {}
        for idx, sec in enumerate(obj.sections):
            if sec.name == ".text":
                text_cursor = _align(text_cursor, 4)
                bases_t[idx] = text_cursor
                text_cursor += len(sec.data)
            elif sec.name == ".data":
                data_cursor = _align(data_cursor, 4)
                bases_d[idx] = data_cursor
                data_cursor += len(sec.data)
            else:
                raise LinkError(f"unknown section '{sec.name}'")
        text_base.append(bases_t)
        data_base.append(bases_d)
    text_size = _align(text_cursor, 4)
    final_data_addr = data_addr if data_addr is not None else load_addr + _align(text_size, 16)
    if final_data_addr is None:
        final_data_addr = load_addr + _align(text_size, 16)

    # Global symbol resolution.
    globals_map: dict[str, tuple[int, int, bool]] = {}  # name -> (obj idx, sym idx, defined)
    local_defs: list[dict[str, tuple[int, int]]] = []  # per-object name -> (section idx, value)
    for oi, obj in enumerate(objects):
        locals_def: dict[str, tuple[int, int]] = {}
        for si, sym in enumerate(obj.symbols):
            if sym.section >= 0:
                locals_def.setdefault(sym.name, (sym.section, sym.value))
                if sym.global_ or sym.name == entry_name:
                    if sym.name in globals_map and globals_map[sym.name][2]:
                        raise LinkError(f"duplicate global symbol '{sym.name}'")
                    globals_map[sym.name] = (oi, si, True)
            elif sym.global_:
                if sym.name not in globals_map:
                    globals_map[sym.name] = (oi, si, False)
        local_defs.append(locals_def)

    if entry_name not in globals_map or not globals_map[entry_name][2]:
        raise LinkError(f"entry symbol '{entry_name}' is not defined")
    if entry_name not in globals_map:
        raise LinkError(f"undefined entry symbol '{entry_name}'")

    def symbol_addr(oi: int, sym_idx: int, name: str, addend: int) -> int:
        obj = objects[oi]
        sym = obj.symbols[sym_idx]
        if sym.section >= 0:
            sec = obj.sections[sym.section]
            if sec.name == ".text":
                addr = load_addr + text_base[oi][sym.section] + sym.value
            elif sec.name == ".data":
                addr = final_data_addr + data_base[oi][sym.section] + sym.value
            else:
                raise LinkError(f"symbol '{name}' in unknown section")
            return (addr + addend) & 0xFFFFFFFF
        # Undefined in this object: consult globals, then other objects' locals (for entry).
        if name in globals_map and globals_map[name][2]:
            goi, gsi, _ = globals_map[name]
            return symbol_addr(goi, gsi, name, addend) if not (goi == oi and gsi == sym_idx) else _undefined(name)
        for other_oi, defs in enumerate(local_defs):
            if name in defs:
                sec_idx, value = defs[name]
                sec = objects[other_oi].sections[sec_idx]
                if sec.name == ".text":
                    return (load_addr + text_base[other_oi][sec_idx] + value + addend) & 0xFFFFFFFF
                return (final_data_addr + data_base[other_oi][sec_idx] + value + addend) & 0xFFFFFFFF
        raise LinkError(f"undefined symbol '{name}'")

    def _undefined(name: str) -> int:
        raise LinkError(f"undefined symbol '{name}'")

    # Build image buffers.
    text_bytes = bytearray(text_size)
    data_bytes = bytearray(data_cursor)
    for oi, obj in enumerate(objects):
        for idx, sec in enumerate(obj.sections):
            if sec.name == ".text":
                base = text_base[oi][idx]
                text_bytes[base:base + len(sec.data)] = sec.data
            elif sec.name == ".data":
                base = data_base[oi][idx]
                data_bytes[base:base + len(sec.data)] = sec.data

    entry_oi, entry_si, _ = globals_map[entry_name]
    entry_addr = symbol_addr(entry_oi, entry_si, entry_name, 0)

    def patch_read(section: str, off: int) -> int:
        buf = text_bytes if section == ".text" else data_bytes
        if off < 0 or off + 4 > len(buf):
            raise LinkError(f"relocation offset out of bounds: {section}+{off:#x}")
        return struct.unpack_from("<I", buf, off)[0]

    def patch_write(section: str, off: int, word: int) -> None:
        buf = text_bytes if section == ".text" else data_bytes
        struct.pack_into("<I", buf, off, word & 0xFFFFFFFF)

    for oi, obj in enumerate(objects):
        for rel in obj.relocations:
            if rel.section >= len(obj.sections):
                raise LinkError("relocation references invalid section")
            sec = obj.sections[rel.section]
            if sec.name not in (".text", ".data"):
                raise LinkError(f"relocation in unsupported section {sec.name}")
            if rel.symbol >= len(obj.symbols):
                raise LinkError("relocation references invalid symbol")
            sym_name = obj.symbols[rel.symbol].name
            if sec.name == ".text":
                local_off = text_base[oi][rel.section] + rel.offset
                place = load_addr + local_off
            else:
                local_off = data_base[oi][rel.section] + rel.offset
                place = final_data_addr + local_off
            target = symbol_addr(oi, rel.symbol, sym_name, rel.addend)
            word = patch_read(sec.name, local_off)
            if rel.type == R_ABS32:
                patch_write(sec.name, local_off, target)
            elif rel.type == R_HI16:
                if (word >> 24) != 0x04:
                    raise LinkError(f"HI16 relocation at {place:#x} is not on a MOVHI")
                patch_write(sec.name, local_off, (word & 0xFFFF0000) | ((target >> 16) & 0xFFFF))
            elif rel.type == R_LO16:
                if (word >> 24) != 0x2B:
                    raise LinkError(f"LO16 relocation at {place:#x} is not on an ORI")
                patch_write(sec.name, local_off, (word & 0xFFFF0000) | (target & 0xFFFF))
            elif rel.type in (R_BR16, R_CALL20):
                delta = target - place
                if delta % 4:
                    raise LinkError(f"relocation target is not word-aligned at {place:#x}")
                words = delta // 4
                if rel.type == R_BR16:
                    if not -0x8000 <= words <= 0x7FFF:
                        raise LinkError(f"branch relocation out of range at {place:#x}: {words} words")
                    patch_write(sec.name, local_off, (word & 0xFFFF0000) | (words & 0xFFFF))
                else:
                    if not -0x80000 <= words <= 0x7FFFF:
                        raise LinkError(f"call relocation out of range at {place:#x}: {words} words")
                    patch_write(sec.name, local_off, (word & 0xFFF00000) | (words & 0xFFFFF))
            else:
                raise LinkError(f"unknown relocation type {rel.type}")
    return Executable(
        entry=entry_addr,
        load_addr=load_addr,
        data_addr=final_data_addr,
        code=bytes(text_bytes),
        data=bytes(data_bytes),
    )


def link_files(paths: list[str], *, entry: str | None = None, load_addr: int = 0x10000) -> Executable:
    objects = []
    for path in paths:
        try:
            with open(path, "rb") as handle:
                objects.append(read_object(handle.read()))
        except OSError as exc:
            raise LinkError(f"cannot read object '{path}': {exc}") from exc
    return link_objects(objects, entry=entry, load_addr=load_addr)
