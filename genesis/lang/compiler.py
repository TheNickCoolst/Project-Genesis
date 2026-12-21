"""Genesis compiler driver: source -> tokens -> AST -> types -> optimizer -> ISA object."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any

from .ast import Program
from .lexer import tokenize, LexError
from .parser import Parser, ParseError
from .sema import Analyzer, SemaError, Analysis
from .optimizer import optimize, OptStats
from .dce import eliminate_dead_functions
from .codegen import CodeGenerator, CodegenError
from .ir import build_ir, IRError
from .ir_codegen import IRCodeGenerator, IRStats
from .ir_opt import optimize_ir, IROptStats
from .regalloc import RegAllocStats
from ..asm import Assembler, AssemblyError
from ..formats import ObjectFile, write_object
from ..linker import link_objects, LinkError
from ..formats import Executable

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
LIB_DIR = PROJECT_ROOT / "lib"


@dataclass
class Diagnostic:
    file: str
    line: int
    col: int
    stage: str
    message: str
    hint: str = ""

    def __str__(self) -> str:
        text = f"{self.file}:{self.line}:{self.col}: error[{self.stage}]: {self.message}"
        if self.hint:
            text += f"\n  help: {self.hint}"
        return text


class CompileError(ValueError):
    def __init__(self, diagnostic: Diagnostic):
        self.diagnostic = diagnostic
        self.file = diagnostic.file
        self.line = diagnostic.line
        self.col = diagnostic.col
        self.message = diagnostic.message
        self.hint = diagnostic.hint
        self.stage = diagnostic.stage
        super().__init__(str(diagnostic))


@dataclass
class CompileResult:
    object: ObjectFile
    executable: Executable | None
    assembly: str
    analysis: Analysis | None
    opt_stats: OptStats
    source_map: list[str] = field(default_factory=list)
    backend: str = "stack"
    ir_stats: IRStats | None = None
    regalloc_stats: RegAllocStats | None = None
    ir_opt_stats: IROptStats | None = None


def resolve_uses(source: str, filename: str, include_dirs: list[Path] | None = None) -> str:
    """Expand top-level ``use name;`` / ``use "file.gen";`` statements."""
    include_dirs = include_dirs or []
    base_dir = Path(filename).resolve().parent if filename not in ("<input>", "<string>") else Path.cwd()
    pattern = re.compile(r'^[ \t]*use[ \t]+(?:"([^"]+)"|([A-Za-z_][A-Za-z0-9_]*))[ \t]*;[ \t]*$', re.MULTILINE)
    seen: set[str] = set()

    def expand(text: str, current_file: str, depth: int = 0) -> str:
        if depth > 16:
            raise CompileError(Diagnostic(current_file, 1, 1, "loader", "use nesting too deep"))
        current_base = Path(current_file).resolve().parent if current_file not in ("<input>", "<string>") else base_dir
        out: list[str] = []
        last = 0
        for match in pattern.finditer(text):
            out.append(text[last:match.start()])
            quoted, bare = match.group(1), match.group(2)
            path: Path | None = None
            if quoted:
                candidates = [current_base / quoted] + [d / quoted for d in include_dirs]
            else:
                candidates = [current_base / f"{bare}.gen", LIB_DIR / f"{bare}.gen"] + \
                             [d / f"{bare}.gen" for d in include_dirs]
            for cand in candidates:
                if cand.is_file():
                    path = cand
                    break
            if path is None:
                line = text.count("\n", 0, match.start()) + 1
                col = match.start() - text.rfind("\n", 0, match.start())
                raise CompileError(Diagnostic(current_file, line, col, "loader",
                                              f"cannot resolve use '{quoted or bare}'",
                                              f"searched: {', '.join(str(c) for c in candidates[:3])}"))
            key = str(path.resolve())
            if key not in seen:
                seen.add(key)
                try:
                    included = path.read_text(encoding="utf-8")
                except OSError as exc:
                    raise CompileError(Diagnostic(current_file, 1, 1, "loader",
                                                  f"cannot read '{path}': {exc}")) from exc
                out.append(expand(included, str(path), depth + 1))
            last = match.end()
        out.append(text[last:])
        return "".join(out)

    return expand(source, filename)


class Compiler:
    def __init__(self, opt_level: int = 1, include_dirs: list[str | Path] | None = None,
                 backend: str = "auto"):
        if backend not in ("auto", "stack", "ir"):
            raise ValueError("backend must be 'auto', 'stack' or 'ir'")
        self.opt_level = opt_level
        self.include_dirs = [Path(d) for d in (include_dirs or [])]
        self.backend = backend

    def compile_source(self, source: str, filename: str = "<input>", *,
                       entry: str = "main", load_addr: int = 0x10000,
                       link: bool = True, expand_uses: bool = True,
                       entry_symbol: str = "_start") -> CompileResult:
        if expand_uses:
            source = resolve_uses(source, filename, self.include_dirs)
        try:
            tokens = tokenize(source)
        except LexError as exc:
            raise CompileError(Diagnostic(filename, exc.line, exc.col, "lexer", exc.message, exc.hint)) from exc
        try:
            program = Parser(tokens).parse_program()
        except ParseError as exc:
            raise CompileError(Diagnostic(filename, exc.line, exc.col, "parser", exc.message, exc.hint)) from exc
        try:
            analysis = Analyzer(program).analyze()
        except SemaError as exc:
            raise CompileError(Diagnostic(filename, exc.line, exc.col, "types", exc.message, exc.hint)) from exc
        eliminate_dead_functions(program, analysis, entry_symbol)
        program, stats = optimize(program, self.opt_level)
        backend = "stack"
        ir_stats = None
        regalloc_stats = None
        ir_opt_stats = None
        use_ir = self.backend == "ir" or (self.backend == "auto" and self.opt_level >= 2)
        try:
            if use_ir:
                ir_program = build_ir(analysis)
                if self.opt_level >= 3:
                    ir_program, ir_opt_stats = optimize_ir(ir_program)
                generator = IRCodeGenerator(analysis, ir_program)
                assembly = generator.generate()
                backend = "ir"
                ir_stats = generator.stats
                regalloc_stats = generator.regalloc_stats
            else:
                assembly = CodeGenerator(analysis, self.opt_level).generate()
        except (CodegenError, IRError) as exc:
            raise CompileError(Diagnostic(filename, getattr(exc, "line", 0),
                                          getattr(exc, "col", 0), "codegen",
                                          getattr(exc, "message", str(exc)))) from exc
        try:
            obj = Assembler().assemble(assembly, filename=f"{filename}<generated>", entry="_start")
        except AssemblyError as exc:
            raise CompileError(Diagnostic(filename, getattr(exc, "line", 0), 0, "backend",
                                          f"internal assembler error: {exc.message}",
                                          "this is a compiler bug; inspect the generated assembly")) from exc
        exe = None
        if link:
            try:
                exe = link_objects([obj], entry=entry_symbol, load_addr=load_addr)
            except LinkError as exc:
                raise CompileError(Diagnostic(filename, 1, 1, "linker", str(exc))) from exc
        return CompileResult(obj, exe, assembly, analysis, stats, source.splitlines(),
                             backend, ir_stats, regalloc_stats, ir_opt_stats)

    def compile_file(self, path: str | Path, *, entry: str = "main",
                     load_addr: int = 0x10000, link: bool = True,
                     entry_symbol: str = "_start") -> CompileResult:
        path = Path(path)
        try:
            source = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise CompileError(Diagnostic(str(path), 1, 1, "loader", f"cannot read source: {exc}")) from exc
        return self.compile_source(source, str(path), entry=entry, load_addr=load_addr, link=link,
                                   entry_symbol=entry_symbol)

    def compile_to_bytes(self, source: str, filename: str = "<input>", *,
                         load_addr: int = 0x10000) -> tuple[bytes, bytes]:
        """Return (object_bytes, executable_bytes)."""
        result = self.compile_source(source, filename, load_addr=load_addr)
        assert result.executable is not None
        return write_object(result.object), result.executable.to_bytes()


def compile_source(source: str, *, filename: str = "<input>", opt_level: int = 1,
                   load_addr: int = 0x10000, link: bool = True,
                   backend: str = "auto") -> CompileResult:
    return Compiler(opt_level, backend=backend).compile_source(source, filename, load_addr=load_addr, link=link)


def compile_file(path: str | Path, *, opt_level: int = 1, load_addr: int = 0x10000,
                 backend: str = "auto") -> CompileResult:
    return Compiler(opt_level, backend=backend).compile_file(path, load_addr=load_addr)
