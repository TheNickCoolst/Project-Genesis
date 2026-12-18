"""GENESIS assembler (GENESIS-ASM).

Two-pass assembler with macros, constants, labels, data directives, multiple
sections and relocatable references.  Output is a GENO1 object file.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
import re
from typing import Iterable

from . import isa
from .formats import (
    ObjectFile, Relocation, Section, Symbol, FormatError,
    R_ABS32, R_HI16, R_LO16, R_BR16, R_CALL20, write_object,
)


class AssemblyError(ValueError):
    def __init__(self, message: str, file: str = "<input>", line: int = 0):
        self.file = file
        self.line = line
        self.message = message
        super().__init__(f"{file}:{line}: {message}" if line else f"{file}: {message}")


@dataclass
class SourceLine:
    file: str
    line: int
    text: str


@dataclass
class Macro:
    params: list[str]
    lines: list[SourceLine]


@dataclass
class Item:
    file: str
    line: int
    section: str
    offset: int = 0
    size: int = 0
    kind: str = "instr"  # instr, data, align, zero, equ, label
    payload: object = None


def strip_comment(text: str) -> str:
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == ";":
            return text[:index]
    return text


def split_args(text: str) -> list[str]:
    """Split comma-separated operands, respecting parentheses, brackets, strings."""
    result: list[str] = []
    current: list[str] = []
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            current.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
            current.append(char)
        elif char in "([":
            depth += 1
            current.append(char)
        elif char in ")]":
            depth -= 1
            current.append(char)
        elif char == "," and depth == 0:
            result.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    tail = "".join(current).strip()
    if tail or result:
        result.append(tail)
    return result


def parse_string(token: str, file: str, line: int) -> bytes:
    token = token.strip()
    if not (token.startswith('"') and token.endswith('"')):
        raise AssemblyError("expected a quoted string", file, line)
    try:
        value = ast.literal_eval(token)
    except Exception as exc:
        raise AssemblyError(f"invalid string literal: {exc}", file, line) from exc
    if not isinstance(value, str):
        raise AssemblyError("expected a string literal", file, line)
    return value.encode("utf-8").decode("unicode_escape").encode("latin-1")


def _eval_ast(node: ast.AST, env: dict[str, int], file: str, line: int) -> int:
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body, env, file, line)
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return int(node.value)
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        raise AssemblyError(f"unknown constant '{node.id}'", file, line)
    if isinstance(node, ast.UnaryOp):
        val = _eval_ast(node.operand, env, file, line)
        if isinstance(node.op, ast.USub):
            return -val
        if isinstance(node.op, ast.UAdd):
            return val
        if isinstance(node.op, ast.Invert):
            return ~val
    if isinstance(node, ast.BinOp):
        a = _eval_ast(node.left, env, file, line)
        b = _eval_ast(node.right, env, file, line)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.FloorDiv):
            if b == 0:
                raise AssemblyError("division by zero in constant expression", file, line)
            return a // b
        if isinstance(node.op, ast.Mod):
            if b == 0:
                raise AssemblyError("modulo by zero in constant expression", file, line)
            return a % b
        if isinstance(node.op, ast.LShift):
            return a << b
        if isinstance(node.op, ast.RShift):
            return a >> b
        if isinstance(node.op, ast.BitOr):
            return a | b
        if isinstance(node.op, ast.BitAnd):
            return a & b
        if isinstance(node.op, ast.BitXor):
            return a ^ b
    raise AssemblyError("unsupported constant expression", file, line)


def eval_const(expr: str, env: dict[str, int], file: str, line: int) -> int:
    expr = expr.strip()
    try:
        return int(expr, 0)
    except ValueError:
        pass
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise AssemblyError(f"invalid constant expression '{expr}'", file, line) from exc
    return _eval_ast(tree, env, file, line)


def is_constant(expr: str, env: dict[str, int]) -> bool:
    try:
        eval_const(expr, env, "", 0)
        return True
    except AssemblyError:
        return False


def preprocess(text: str, filename: str, macros: dict[str, Macro] | None = None) -> list[SourceLine]:
    """Handle %include, %macro/%endmacro, and macro expansion."""
    macros = {} if macros is None else macros
    raw_lines = text.splitlines()
    expanded: list[SourceLine] = []
    i = 0
    base_dir = None
    try:
        from pathlib import Path
        base_dir = Path(filename).resolve().parent
    except Exception:
        pass

    def read_file_lines(path: str) -> list[str]:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return handle.read().splitlines()
        except OSError as exc:
            raise AssemblyError(f"cannot read include '{path}': {exc}", filename, 0) from exc

    def process(lines: list[str], origin: str) -> None:
        nonlocal i
        idx = 0
        while idx < len(lines):
            lineno = idx + 1
            raw = strip_comment(lines[idx]).strip()
            idx += 1
            if not raw:
                continue
            if raw.startswith("%include"):
                arg = raw[len("%include"):].strip().strip('"<>')
                path = arg
                if base_dir is not None and not re.match(r"^(/|[A-Za-z]:)", path):
                    path = str(base_dir / path)
                process(read_file_lines(path), path)
                continue
            if raw.startswith("%macro"):
                header = raw[len("%macro"):].strip()
                match = re.match(r"([A-Za-z_][\w]*)\s*(.*)$", header)
                if not match:
                    raise AssemblyError("invalid macro declaration", origin, lineno)
                name = match.group(1).lower()
                raw_params = match.group(2).strip()
                if not raw_params:
                    params = []
                elif raw_params.isdigit():
                    params = [str(i) for i in range(1, int(raw_params) + 1)]
                else:
                    params = [p.strip() for p in split_args(raw_params) if p.strip()]
                body: list[SourceLine] = []
                closed = False
                while idx < len(lines):
                    body_raw = strip_comment(lines[idx]).strip()
                    idx += 1
                    if body_raw.lower() == "%endmacro":
                        closed = True
                        break
                    if body_raw:
                        body.append(SourceLine(origin, idx, body_raw))
                if not closed:
                    raise AssemblyError(f"macro '{name}' has no %endmacro", origin, lineno)
                macros[name] = Macro(params, body)
                continue
            if raw.startswith("%"):
                raise AssemblyError(f"unknown directive '{raw.split()[0]}'", origin, lineno)
            # Macro invocation?
            first = raw.split(None, 1)[0].lower()
            if first in macros and not raw.endswith(":"):
                macro = macros[first]
                rest = raw[len(first):].strip()
                args = split_args(rest) if rest else []
                if len(args) != len(macro.params):
                    raise AssemblyError(
                        f"macro '{first}' expects {len(macro.params)} arguments, got {len(args)}",
                        origin, lineno,
                    )
                mapping = dict(zip(macro.params, args))
                for body_line in macro.lines:
                    expanded_text = body_line.text
                    for pname, pvalue in mapping.items():
                        expanded_text = re.sub(rf"%{re.escape(pname)}\b", lambda _m, v=pvalue: v, expanded_text)
                    expanded.append(SourceLine(body_line.file, lineno, expanded_text))
                continue
            expanded.append(SourceLine(origin, lineno, raw))

    process(raw_lines, filename)
    return expanded


def _parse_memory_operand(token: str, env: dict[str, int], file: str, line: int) -> tuple[str, int]:
    """Parse 'imm(base)' and return (base_token, offset_expr)."""
    match = re.match(r"^(.*)\(([^()]+)\)\s*$", token.strip())
    if not match:
        raise AssemblyError(f"expected 'offset(base)' memory operand, got '{token}'", file, line)
    offset_text = match.group(1).strip() or "0"
    base = match.group(2).strip()
    return base, offset_text


class Assembler:
    def __init__(self) -> None:
        self.macros: dict[str, Macro] = {}
        self.constants: dict[str, int] = {}
        self.symbols: dict[str, int] = {}
        self.globals: set[str] = set()
        self.entry: str = "_start"
        self.items: list[Item] = []
        self.current_section: str = ".text"
        self.offset: dict[str, int] = {".text": 0, ".data": 0}

    # ---- pass 1 -----------------------------------------------------
    def _expand_lines(self, lines: list[SourceLine]) -> list[SourceLine]:
        # Preprocess each source in a fresh macro namespace, then merge.
        out: list[SourceLine] = []
        for entry in lines:
            out.append(entry)
        return out

    def assemble_sources(self, sources: list[tuple[str, str]], entry: str | None = None) -> ObjectFile:
        if entry:
            self.entry = entry
        all_lines: list[SourceLine] = []
        # Macros may be defined in one file and used in another.
        for filename, text in sources:
            all_lines.extend(preprocess(text, filename, self.macros))
        self._collect(all_lines)
        return self._emit()

    def assemble(self, text: str, filename: str = "<input>", entry: str | None = None) -> ObjectFile:
        return self.assemble_sources([(filename, text)], entry=entry)

    def _require_section(self, name: str, file: str, line: int) -> None:
        if name not in (".text", ".data"):
            raise AssemblyError(f"unknown section '{name}'", file, line)

    def _collect(self, lines: list[SourceLine]) -> None:
        pending_labels: list[tuple[str, SourceLine]] = []
        for src in lines:
            text = src.text.strip()
            if not text:
                continue
            # Leading labels may precede a directive as well as an instruction.
            while True:
                label_match = re.match(r"^([A-Za-z_.][\w.]*):\s*(.*)$", text)
                if not label_match:
                    break
                label = label_match.group(1)
                if label in self.symbols:
                    raise AssemblyError(f"duplicate label '{label}'", src.file, src.line)
                self.symbols[label] = self.offset[self.current_section]
                self.items.append(Item(src.file, src.line, self.current_section,
                                       self.offset[self.current_section], 0, "label", label))
                text = label_match.group(2).strip()
                if not text:
                    break
            if not text:
                continue
            # Directives that do not emit code.
            if text.startswith("."):
                parts = text.split(None, 1)
                directive = parts[0].lower()
                rest = parts[1].strip() if len(parts) > 1 else ""
                if directive in (".equ", ".set"):
                    args = split_args(rest)
                    if len(args) != 2:
                        raise AssemblyError(f"{directive} expects NAME, expression", src.file, src.line)
                    self.constants[args[0]] = eval_const(args[1], self.constants, src.file, src.line)
                    continue
                if directive == ".global" or directive == ".globl":
                    for name in split_args(rest):
                        self.globals.add(name)
                    continue
                if directive == ".entry":
                    self.entry = rest.strip()
                    continue
                if directive in (".text", ".data"):
                    self.current_section = directive
                    continue
                if directive == ".align":
                    align = eval_const(rest or "4", self.constants, src.file, src.line)
                    if align <= 0 or align & (align - 1):
                        raise AssemblyError("alignment must be a power of two", src.file, src.line)
                    cur = self.offset[self.current_section]
                    pad = (-cur) % align
                    self.items.append(Item(src.file, src.line, self.current_section,
                                           cur, pad, "zero", pad))
                    self.offset[self.current_section] += pad
                    continue
                if directive in (".zero", ".space"):
                    size = eval_const(rest, self.constants, src.file, src.line)
                    if size < 0:
                        raise AssemblyError("negative .zero size", src.file, src.line)
                    cur = self.offset[self.current_section]
                    self.items.append(Item(src.file, src.line, self.current_section,
                                           cur, size, "zero", size))
                    self.offset[self.current_section] += size
                    continue
                if directive == ".word":
                    args = split_args(rest)
                    cur = self.offset[self.current_section]
                    self.items.append(Item(src.file, src.line, self.current_section,
                                           cur, 4 * len(args), "word", args))
                    self.offset[self.current_section] += 4 * len(args)
                    continue
                if directive in (".ascii", ".asciz", ".string"):
                    raw = parse_string(rest, src.file, src.line)
                    if directive != ".ascii":
                        raw += b"\x00"
                    cur = self.offset[self.current_section]
                    self.items.append(Item(src.file, src.line, self.current_section,
                                           cur, len(raw), "data", raw))
                    self.offset[self.current_section] += len(raw)
                    continue
                if directive in (".byte", ".half"):
                    width = 1 if directive == ".byte" else 2
                    args = split_args(rest)
                    cur = self.offset[self.current_section]
                    self.items.append(Item(src.file, src.line, self.current_section,
                                           cur, width * len(args), directive[1:], (args, width)))
                    self.offset[self.current_section] += width * len(args)
                    continue
                raise AssemblyError(f"unknown directive '{directive}'", src.file, src.line)

            # Labels (one or more at start)
            while True:
                match = re.match(r"^([A-Za-z_.][\w.]*):\s*(.*)$", text)
                if not match:
                    break
                label = match.group(1)
                if label in self.symbols:
                    raise AssemblyError(f"duplicate label '{label}'", src.file, src.line)
                self.symbols[label] = self.offset[self.current_section]
                # Record section via a label item.
                self.items.append(Item(src.file, src.line, self.current_section,
                                       self.offset[self.current_section], 0, "label", label))
                text = match.group(2).strip()
                if not text:
                    break
            if not text:
                continue
            if self.current_section != ".text":
                raise AssemblyError("instructions are only allowed in .text", src.file, src.line)
            size = self._instr_size(text, src.file, src.line)
            cur = self.offset[".text"]
            self.items.append(Item(src.file, src.line, ".text", cur, size, "instr", text))
            self.offset[".text"] += size

    # ---- instruction parsing ---------------------------------------
    def _split_mnemonic(self, text: str) -> tuple[str, list[str]]:
        parts = text.split(None, 1)
        mnemonic = parts[0].lower()
        args = split_args(parts[1]) if len(parts) > 1 else []
        return mnemonic, args

    def _needs_two_words_li(self, args: list[str], file: str, line: int) -> bool:
        if len(args) != 2:
            raise AssemblyError("li expects rd, immediate", file, line)
        expr = args[1]
        if is_constant(expr, self.constants):
            value = eval_const(expr, self.constants, file, line)
            if value < 0:
                value &= 0xFFFFFFFF
            return value > 0x7FFF
        return True

    def _instr_size(self, text: str, file: str, line: int) -> int:
        mnemonic, args = self._split_mnemonic(text)
        if mnemonic in ("li", "la"):
            return 8 if self._needs_two_words_li(args, file, line) else 4
        if mnemonic in ("push", "pop"):
            return 8
        if mnemonic in ("nop", "ret", "jr", "ecall", "break", "halt", "neg"):
            return 4
        if mnemonic in ("call", "j", "tail"):
            return 4
        if mnemonic not in isa.instructions():
            raise AssemblyError(f"unknown instruction or pseudo-instruction '{mnemonic}'", file, line)
        spec = isa.instructions()[mnemonic]
        expected = {"R": 3, "I": 3, "B": 3, "U": 1 if mnemonic == "halt" else 2,
                    "SYS": None}[spec.format]
        # Some R/I/SYS instructions take fewer explicit operands.
        if mnemonic in ("mov", "not") and spec.format == "R":
            expected = 2
        elif mnemonic in ("jalr",):
            expected = 3
        elif mnemonic in ("csrr", "csrw", "iret", "syscall", "ebreak"):
            expected = {1: 2, 2: 2, 0: 0, 1: 1}.get(len(args), expected)
        elif mnemonic in ("nop", "wfi", "fence", "fence.i"):
            expected = 0
        return 4

    # ---- pass 2 -----------------------------------------------------
    def _emit(self) -> ObjectFile:
        sections = {
            ".text": Section(".text", 0, bytearray(self.offset[".text"])),
            ".data": Section(".data", 0, bytearray(self.offset[".data"])),
        }
        sec_index = {".text": 0, ".data": 1}
        obj = ObjectFile(entry=self.entry, sections=[sections[".text"], sections[".data"]])
        # Symbol table: section symbols first, then labels in definition order.
        sym_index: dict[str, int] = {}
        for name, value in self.symbols.items():
            # Determine section of label by searching label items.
            section = ".text"
            for item in self.items:
                if item.kind == "label" and item.payload == name:
                    section = item.section
                    break
            sym_index[name] = len(obj.symbols)
            obj.symbols.append(Symbol(name, sec_index[section], value, name in self.globals or name == self.entry))

        def get_symbol(name: str) -> int:
            if name not in sym_index:
                sym_index[name] = len(obj.symbols)
                obj.symbols.append(Symbol(name, -1, 0, True))
            return sym_index[name]

        def patch_word(section: str, offset: int, word: int) -> None:
            sections[section].data[offset:offset + 4] = (word & 0xFFFFFFFF).to_bytes(4, "little")

        def reloc(section: str, offset: int, rtype: int, name: str, addend: int = 0) -> None:
            obj.relocations.append(Relocation(sec_index[section], offset, rtype, get_symbol(name), addend))

        def encode_operand_imm(expr: str, file: str, line: int) -> tuple[bool, int, str | None]:
            if is_constant(expr, self.constants):
                return True, eval_const(expr, self.constants, file, line), None
            if re.fullmatch(r"[A-Za-z_.][\w.]*", expr.strip()):
                return False, 0, expr.strip()
            # Support symbol + constant.
            match = re.fullmatch(r"([A-Za-z_.][\w.]*)\s*([+-])\s*(.+)", expr.strip())
            if match and is_constant(match.group(3), self.constants):
                add = eval_const(match.group(3), self.constants, file, line)
                if match.group(2) == "-":
                    add = -add
                return False, add, match.group(1)
            raise AssemblyError(f"invalid operand expression '{expr}'", file, line)

        def reg(token: str, file: str, line: int) -> int:
            try:
                return isa.reg_number(token)
            except ValueError as exc:
                raise AssemblyError(str(exc), file, line) from exc

        def require_imm16(value: int, signed_ok: bool, file: str, line: int) -> None:
            if signed_ok:
                if not -0x8000 <= value <= 0x7FFF:
                    raise AssemblyError(f"immediate out of signed 16-bit range: {value}", file, line)
            elif not 0 <= value <= 0xFFFF:
                raise AssemblyError(f"immediate out of unsigned 16-bit range: {value}", file, line)

        def target_offset(kind: str, cur: int, sym: str, addend: int, file: str, line: int) -> int:
            """Resolve PC-relative displacement in words for branches/calls."""
            if sym in self.symbols:
                # Only safe when both are in .text; cross-section references are relocations.
                for item in self.items:
                    if item.kind == "label" and item.payload == sym:
                        if item.section == ".text":
                            delta = self.symbols[sym] + addend - cur
                            if delta % 4:
                                raise AssemblyError("branch target is not word-aligned", file, line)
                            return delta // 4
                        break
            # Cross-section or undefined -> relocation.  Addend adjusted for linker.
            return 0

        def emit_instr(section: str, offset: int, text: str, file: str, line: int) -> None:
            mnemonic, args = self._split_mnemonic(text)
            cur_addr = offset  # section-relative; linker computes final PC

            def write(word: int, at: int = offset) -> None:
                patch_word(section, at, word)

            # Pseudo-instructions -------------------------------------
            if mnemonic == "nop":
                write(isa.encode("addi", 0, 0, imm=0))
                return
            if mnemonic == "halt":
                if len(args) > 1:
                    raise AssemblyError("halt expects zero or one operand", file, line)
                if not args:
                    write(isa.encode("halt", imm=0))
                    return
                ok, val, sym = encode_operand_imm(args[0], file, line)
                if not ok:
                    raise AssemblyError("halt status must be a constant", file, line)
                if not -0x80000 <= val <= 0xFFFFF:
                    raise AssemblyError("halt status out of range", file, line)
                write(isa.encode("halt", imm=val))
                return
            if mnemonic == "mov":
                if len(args) != 2:
                    raise AssemblyError("mov expects rd, rs", file, line)
                write(isa.encode("mov", reg(args[0], file, line), reg(args[1], file, line), 0))
                return
            if mnemonic == "neg":
                if len(args) != 2:
                    raise AssemblyError("neg expects rd, rs", file, line)
                write(isa.encode("sub", reg(args[0], file, line), 0, reg(args[1], file, line)))
                return
            if mnemonic == "not":
                if len(args) != 2:
                    raise AssemblyError("not expects rd, rs", file, line)
                write(isa.encode("not", reg(args[0], file, line), reg(args[1], file, line), 0))
                return
            if mnemonic in ("li", "la"):
                if len(args) != 2:
                    raise AssemblyError(f"{mnemonic} expects rd, immediate", file, line)
                rd = reg(args[0], file, line)
                ok, val, sym = encode_operand_imm(args[1], file, line)
                if ok:
                    value = val & 0xFFFFFFFF
                    if value <= 0x7FFF and (value < 0x80000000 or value >= 0xFFFF8000):
                        # fits signed 16 bits
                        write(isa.encode("movi", rd, imm=value if value < 0x80000000 else value - 0x100000000))
                    else:
                        hi = (value >> 16) & 0xFFFF
                        lo = value & 0xFFFF
                        write(isa.encode("movhi", rd, imm=hi), offset)
                        write(isa.encode("ori", rd, rd, imm=lo), offset + 4)
                    return
                # Relocatable symbol: movhi + ori with HI16/LO16 relocations.
                write(isa.encode("movhi", rd, imm=0), offset)
                write(isa.encode("ori", rd, rd, imm=0), offset + 4)
                reloc(section, offset, R_HI16, sym, val)
                reloc(section, offset + 4, R_LO16, sym, val)
                return
            if mnemonic == "j":
                if len(args) != 1:
                    raise AssemblyError("j expects one label", file, line)
                ok, addend, sym = encode_operand_imm(args[0], file, line)
                if ok:
                    delta = (addend - cur_addr) // 4
                    write(isa.encode("jal", 0, 0, 0, delta))
                else:
                    target = target_offset("call", cur_addr, sym, addend, file, line)
                    if target or addend:
                        write(isa.encode("jal", 0, 0, 0, target))
                        # Add back the section base difference if local.
                        base = self.symbols.get(sym, 0) if sym in self.symbols else 0
                        # If local, delta was computed directly; no relocation needed.
                        is_local = any(i.kind == "label" and i.payload == sym and i.section == ".text" for i in self.items)
                        if not is_local:
                            reloc(section, offset, R_CALL20, sym, addend)
                    else:
                        write(isa.encode("jal", 0, 0, 0, 0))
                        reloc(section, offset, R_CALL20, sym, addend)
                return
            if mnemonic in ("call", "tail"):
                if len(args) != 1:
                    raise AssemblyError(f"{mnemonic} expects one label", file, line)
                rd = 14 if mnemonic == "call" else 0
                ok, addend, sym = encode_operand_imm(args[0], file, line)
                if ok:
                    delta = (addend - cur_addr) // 4
                    write(isa.encode("jal", rd, 0, 0, delta))
                else:
                    is_local = any(i.kind == "label" and i.payload == sym and i.section == ".text" for i in self.items)
                    if is_local:
                        delta = (self.symbols[sym] + addend - cur_addr) // 4
                        write(isa.encode("jal", rd, 0, 0, delta))
                    else:
                        write(isa.encode("jal", rd, 0, 0, 0))
                        reloc(section, offset, R_CALL20, sym, addend)
                return
            if mnemonic == "ret":
                write(isa.encode("jalr", 0, 14, 0, 0))
                return
            if mnemonic == "jr":
                if len(args) != 1:
                    raise AssemblyError("jr expects one register", file, line)
                write(isa.encode("jalr", 0, reg(args[0], file, line), 0, 0))
                return
            if mnemonic == "push":
                if len(args) != 1:
                    raise AssemblyError("push expects one register", file, line)
                rs = reg(args[0], file, line)
                write(isa.encode("addi", 13, 13, 0, -4), offset)
                write(isa.encode("sw", rs, 13, 0, 0), offset + 4)
                return
            if mnemonic == "pop":
                if len(args) != 1:
                    raise AssemblyError("pop expects one register", file, line)
                rd = reg(args[0], file, line)
                write(isa.encode("lw", rd, 13, 0, 0), offset)
                write(isa.encode("addi", 13, 13, 0, 4), offset + 4)
                return
            if mnemonic == "ecall":
                write(isa.encode("syscall", 0, 0, 0, 0))
                return
            if mnemonic == "break":
                code = 0
                if args:
                    ok, val, _ = encode_operand_imm(args[0], file, line)
                    if not ok:
                        raise AssemblyError("break code must be constant", file, line)
                    code = val & 0xFFFF
                write(isa.encode("ebreak", 0, 0, 0, code))
                return

            # Real instructions ---------------------------------------
            if mnemonic not in isa.instructions():
                raise AssemblyError(f"unknown instruction '{mnemonic}'", file, line)
            spec = isa.instructions()[mnemonic]

            if mnemonic in ("halt",):
                # handled above
                return
            if spec.format == "R":
                if mnemonic in ("fence", "fence.i", "wfi", "nop"):
                    write(isa.encode(mnemonic))
                elif mnemonic in ("not",):
                    if len(args) != 2:
                        raise AssemblyError(f"{mnemonic} expects rd, rs", file, line)
                    write(isa.encode(mnemonic, reg(args[0], file, line), reg(args[1], file, line), 0))
                elif mnemonic == "lr.w":
                    if len(args) != 2:
                        raise AssemblyError("lr.w expects rd, offset(rs1)", file, line)
                    rd = reg(args[0], file, line)
                    base, off_expr = _parse_memory_operand(args[1], self.constants, file, line)
                    if off_expr.strip() != "0":
                        raise AssemblyError("lr.w offset must be 0 in this ISA", file, line)
                    write(isa.encode(mnemonic, rd, reg(base, file, line), 0, 0))
                else:
                    if len(args) != 3:
                        raise AssemblyError(f"{mnemonic} expects rd, rs1, rs2", file, line)
                    rd = reg(args[0], file, line)
                    write(isa.encode(mnemonic, rd, reg(args[1], file, line), reg(args[2], file, line), 0))
                return
            if spec.format == "B":
                if len(args) != 3:
                    raise AssemblyError(f"{mnemonic} expects rs1, rs2, label", file, line)
                rs1 = reg(args[0], file, line)
                rs2 = reg(args[1], file, line)
                ok, addend, sym = encode_operand_imm(args[2], file, line)
                if ok:
                    delta = addend - cur_addr
                    if delta % 4:
                        raise AssemblyError("branch target is not word-aligned", file, line)
                    write(isa.encode(mnemonic, 0, rs1, rs2, delta // 4))
                else:
                    is_local = any(i.kind == "label" and i.payload == sym and i.section == ".text" for i in self.items)
                    if is_local:
                        delta = self.symbols[sym] + addend - cur_addr
                        if delta % 4:
                            raise AssemblyError("branch target is not word-aligned", file, line)
                        write(isa.encode(mnemonic, 0, rs1, rs2, delta // 4))
                    else:
                        write(isa.encode(mnemonic, 0, rs1, rs2, 0))
                        reloc(section, offset, R_BR16, sym, addend)
                return
            if spec.format == "U":
                if mnemonic == "jal":
                    if len(args) not in (1, 2):
                        raise AssemblyError("jal expects [rd,] label", file, line)
                    rd = 14 if len(args) == 1 else reg(args[0], file, line)
                    expr = args[-1]
                    ok, addend, sym = encode_operand_imm(expr, file, line)
                    if ok:
                        delta = addend - cur_addr
                        if delta % 4:
                            raise AssemblyError("jump target is not word-aligned", file, line)
                        write(isa.encode("jal", rd, 0, 0, delta // 4))
                    else:
                        is_local = any(i.kind == "label" and i.payload == sym and i.section == ".text" for i in self.items)
                        if is_local:
                            delta = self.symbols[sym] + addend - cur_addr
                            write(isa.encode("jal", rd, 0, 0, delta // 4))
                        else:
                            write(isa.encode("jal", rd, 0, 0, 0))
                            reloc(section, offset, R_CALL20, sym, addend)
                    return
                if mnemonic == "halt":
                    return
                raise AssemblyError(f"unsupported U-format instruction '{mnemonic}'", file, line)
            if spec.format == "SYS":
                if mnemonic == "iret":
                    write(isa.encode("iret"))
                elif mnemonic in ("syscall",):
                    if len(args) > 1:
                        raise AssemblyError("syscall expects zero or one code", file, line)
                    code = 0
                    if args:
                        ok, val, _ = encode_operand_imm(args[0], file, line)
                        if not ok:
                            raise AssemblyError("syscall code must be constant", file, line)
                        code = val & 0xFFFF
                    write(isa.encode("syscall", 0, 0, 0, code))
                elif mnemonic == "ebreak":
                    code = 0
                    if args:
                        ok, val, _ = encode_operand_imm(args[0], file, line)
                        if not ok:
                            raise AssemblyError("ebreak code must be constant", file, line)
                        code = val & 0xFFFF
                    write(isa.encode("ebreak", 0, 0, 0, code))
                elif mnemonic == "csrr":
                    if len(args) != 2:
                        raise AssemblyError("csrr expects rd, csr", file, line)
                    rd = reg(args[0], file, line)
                    ok, val, _ = encode_operand_imm(args[1], file, line)
                    if not ok:
                        raise AssemblyError("csr address must be constant", file, line)
                    write(isa.encode("csrr", rd, 0, 0, val & 0xFFFF))
                elif mnemonic == "csrw":
                    if len(args) != 2:
                        raise AssemblyError("csrw expects csr, rs", file, line)
                    ok, val, _ = encode_operand_imm(args[0], file, line)
                    if not ok:
                        raise AssemblyError("csr address must be constant", file, line)
                    rs = reg(args[1], file, line)
                    write(isa.encode("csrw", rs, 0, 0, val & 0xFFFF))
                elif mnemonic == "exit":
                    if len(args) != 1:
                        raise AssemblyError("exit expects one register", file, line)
                    rd = reg(args[0], file, line)
                    write(isa.encode("exit", rd, 0, 0, 0))
                return
            # I format
            if mnemonic in ("lw", "lb", "lbu", "lh", "lhu"):
                if len(args) != 2:
                    raise AssemblyError(f"{mnemonic} expects rd, offset(base)", file, line)
                rd = reg(args[0], file, line)
                base_token, off_expr = _parse_memory_operand(args[1], self.constants, file, line)
                base = reg(base_token, file, line)
                ok, val, sym = encode_operand_imm(off_expr, file, line)
                if not ok:
                    raise AssemblyError("load offset must be a constant", file, line)
                require_imm16(val, True, file, line)
                write(isa.encode(mnemonic, rd, base, 0, val))
                return
            if mnemonic in ("sb", "sh", "sw"):
                if len(args) != 2:
                    raise AssemblyError(f"{mnemonic} expects rs, offset(base)", file, line)
                rs = reg(args[0], file, line)
                base_token, off_expr = _parse_memory_operand(args[1], self.constants, file, line)
                base = reg(base_token, file, line)
                ok, val, sym = encode_operand_imm(off_expr, file, line)
                if not ok:
                    raise AssemblyError("store offset must be a constant", file, line)
                require_imm16(val, True, file, line)
                write(isa.encode(mnemonic, rs, base, 0, val))
                return
            if mnemonic == "jalr":
                if len(args) not in (2, 3):
                    raise AssemblyError("jalr expects [rd,] rs1[, imm]", file, line)
                rd = reg(args[0], file, line) if len(args) == 3 else 0
                rs1 = reg(args[-2], file, line) if len(args) == 3 else reg(args[0], file, line)
                imm = 0
                if len(args) == 3:
                    ok, val, _ = encode_operand_imm(args[2], file, line)
                    if not ok:
                        raise AssemblyError("jalr immediate must be constant", file, line)
                    imm = val
                elif len(args) == 3:
                    pass
                # 2-arg form: jalr rs1, imm  (rd=0) -- distinguish register vs constant
                if len(args) == 2:
                    try:
                        rs1 = reg(args[0], file, line)
                        ok, val, _ = encode_operand_imm(args[1], file, line)
                        if not ok:
                            raise AssemblyError("jalr immediate must be constant", file, line)
                        imm = val
                    except AssemblyError:
                        rs1 = reg(args[0], file, line)
                        rd = 0
                        imm = 0
                require_imm16(imm, True, file, line)
                write(isa.encode("jalr", rd, rs1, 0, imm))
                return
            if mnemonic == "movhi":
                if len(args) != 2:
                    raise AssemblyError("movhi expects rd, imm", file, line)
                rd = reg(args[0], file, line)
                ok, val, _ = encode_operand_imm(args[1], file, line)
                if not ok:
                    raise AssemblyError("movhi immediate must be constant", file, line)
                write(isa.encode("movhi", rd, imm=val & 0xFFFF))
                return
            if mnemonic == "movi":
                if len(args) != 2:
                    raise AssemblyError("movi expects rd, imm16", file, line)
                rd = reg(args[0], file, line)
                ok, val, _ = encode_operand_imm(args[1], file, line)
                if not ok:
                    raise AssemblyError("movi immediate must be constant", file, line)
                require_imm16(val, True, file, line)
                write(isa.encode("movi", rd, imm=val))
                return
            # Generic I arithmetic/logic: rd, rs1, imm16
            if len(args) != 3:
                raise AssemblyError(f"{mnemonic} expects rd, rs1, imm16", file, line)
            rd = reg(args[0], file, line)
            rs1 = reg(args[1], file, line)
            ok, val, sym = encode_operand_imm(args[2], file, line)
            if not ok:
                raise AssemblyError(f"{mnemonic} immediate must be constant", file, line)
            if spec.imm_kind == "unsigned":
                require_imm16(val, False, file, line)
            else:
                require_imm16(val, True, file, line)
            write(isa.encode(mnemonic, rd, rs1, 0, val))

        for item in self.items:
            if item.kind == "instr":
                emit_instr(item.section, item.offset, item.payload, item.file, item.line)
            elif item.kind == "zero":
                sections[item.section].data[item.offset:item.offset + item.size] = b"\x00" * item.size
            elif item.kind == "data":
                sections[item.section].data[item.offset:item.offset + item.size] = item.payload
            elif item.kind == "word":
                for n, expr in enumerate(item.payload):
                    at = item.offset + 4 * n
                    if is_constant(expr, self.constants):
                        val = eval_const(expr, self.constants, item.file, item.line) & 0xFFFFFFFF
                        sections[item.section].data[at:at + 4] = val.to_bytes(4, "little")
                    else:
                        ok, addend, sym = encode_operand_imm(expr, item.file, item.line)
                        if ok or sym is None:
                            raise AssemblyError(f"invalid .word expression '{expr}'", item.file, item.line)
                        sections[item.section].data[at:at + 4] = b"\x00" * 4
                        reloc(item.section, at, R_ABS32, sym, addend)
            elif item.kind in ("byte", "half"):
                args, width = item.payload
                for n, expr in enumerate(args):
                    if not is_constant(expr, self.constants):
                        raise AssemblyError(f".{item.kind} values must be constant", item.file, item.line)
                    val = eval_const(expr, self.constants, item.file, item.line)
                    at = item.offset + n * width
                    sections[item.section].data[at:at + width] = val.to_bytes(width, "little", signed=False)
        return obj


def assemble(text: str, filename: str = "<input>", entry: str | None = None) -> bytes:
    return write_object(Assembler().assemble(text, filename, entry))


def assemble_file(path: str, entry: str | None = None) -> bytes:
    from pathlib import Path
    source = Path(path).read_text(encoding="utf-8")
    return AssembleFileHelper.assemble(path, source, entry)


class AssembleFileHelper:
    @staticmethod
    def assemble(path: str, source: str, entry: str | None) -> bytes:
        return write_object(Assembler().assemble(source, path, entry))
