"""Semantic analysis and type checking for Genesis."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .ast import *
from .constfold import fold_binary, fold_unary

BUILTINS: dict[str, tuple[list[TypeSpec], TypeSpec]] = {
    "read32": ([INT], INT),
    "write32": ([INT, INT], VOID),
    "read8": ([INT], INT),
    "write8": ([INT, INT], VOID),
    "raw": ([PTR], INT),
    "as_ptr": ([INT], PTR),
    "exit": ([INT], VOID),
    "call_ptr": ([PTR], INT),
    "trap": ([INT], VOID),
    "syscall": ([INT, INT, INT, INT, INT], INT),
    "csrr": ([INT], INT),
    "csrw": ([INT, INT], VOID),
    "trap_return": ([], VOID),
}
BUILTIN_NAMES = set(BUILTINS) | {"addr", "fnptr"}


class SemaError(ValueError):
    def __init__(self, message: str, line: int, col: int, hint: str = ""):
        self.message = message
        self.line = line
        self.col = col
        self.hint = hint
        super().__init__(message)


@dataclass(eq=False)
class VariableSymbol:
    name: str
    type: TypeSpec
    mutable: bool
    kind: str  # local, param, global, forvar
    offset: int = 0  # fp - offset is the base address

    @property
    def size_bytes(self) -> int:
        return (self.type.length or 1) * 4 if self.type.is_array else 4


@dataclass(eq=False)
class FnInfo:
    name: str
    params: list[VariableSymbol]
    return_type: TypeSpec
    node: FnDecl
    locals: list[VariableSymbol] = field(default_factory=list)
    frame_size: int = 0

    def allocate(self, name: str, typ: TypeSpec, mutable: bool, kind: str) -> VariableSymbol:
        size = (typ.length or 1) * 4 if typ.is_array else 4
        self.frame_size += size
        sym = VariableSymbol(name, typ, mutable, kind, self.frame_size)
        self.locals.append(sym)
        return sym


@dataclass
class Analysis:
    program: Program
    functions: dict[str, FnInfo] = field(default_factory=dict)
    globals: dict[str, VariableSymbol] = field(default_factory=dict)
    global_inits: dict[str, Any] = field(default_factory=dict)
    consts: dict[str, tuple[TypeSpec, Any]] = field(default_factory=dict)
    strings: list[str] = field(default_factory=list)
    string_labels: dict[int, str] = field(default_factory=dict)

    def intern_string(self, node: StringLit) -> str:
        key = id(node)
        if key not in self.string_labels:
            label = f".Lstr{len(self.strings)}"
            self.strings.append(node.value)
            self.string_labels[key] = label
        return self.string_labels[key]


def _type_error(message: str, node: Node, hint: str = "") -> SemaError:
    return SemaError(message, node.line, node.col, hint)


def _is_int_like(t: TypeSpec) -> bool:
    return t in (INT, PTR)


def _const_expr_value(node: Any) -> tuple[bool, Any]:
    if hasattr(node, "const_value"):
        return True, node.const_value
    return False, None


class Analyzer:
    def __init__(self, program: Program):
        self.program = program
        self.info = Analysis(program)
        self.scopes: list[dict[str, VariableSymbol]] = []
        self.current_fn: FnInfo | None = None

    def analyze(self) -> Analysis:
        # First pass: constants, function signatures, globals (order-independent).
        for decl in self.program.decls:
            if isinstance(decl, ConstDecl):
                self._declare_const(decl)
            elif isinstance(decl, FnDecl):
                self._declare_fn(decl)
            elif isinstance(decl, GlobalVarDecl):
                self._declare_global(decl)
        for decl in self.program.decls:
            if isinstance(decl, FnDecl):
                self._analyze_fn(decl)
            elif isinstance(decl, GlobalVarDecl):
                self._check_global_init(decl)
        main = self.info.functions.get("main")
        if main is None:
            raise SemaError("missing entry function 'main'", 1, 1,
                            "add: fn main() -> int { return 0; }")
        if main.return_type != INT or main.params:
            raise _type_error("main must have signature 'fn main() -> int'", main.node)
        return self.info

    # ---- declarations ------------------------------------------------
    def _declare_const(self, decl: ConstDecl) -> None:
        name = decl.name
        if name in self.info.consts or name in self.info.functions or name in self.info.globals:
            raise _type_error(f"duplicate top-level name '{name}'", decl)
        if name in BUILTIN_NAMES:
            raise _type_error(f"'{name}' is a reserved builtin name", decl)
        typ, value = self._analyze_expr(decl.value, allow_const_only=True)
        if typ not in (INT, BOOL) or not hasattr(decl.value, "const_value"):
            raise _type_error("top-level constants require a constant int or bool expression", decl)
        if decl.type is not None and decl.type != typ:
            raise _type_error(f"constant '{name}' declared as {decl.type}, initialized with {typ}", decl)
        # Normalize int literals to 32-bit unsigned bit patterns for codegen.
        if typ == INT:
            value = int(value) & 0xFFFFFFFF
        self.info.consts[name] = (typ, value)
        decl.value_typed = (typ, value)

    def _declare_fn(self, decl: FnDecl) -> None:
        name = decl.name
        if name in self.info.functions or name in BUILTIN_NAMES:
            raise _type_error(f"duplicate or reserved function name '{name}'", decl)
        if name in self.info.globals or name in self.info.consts:
            raise _type_error(f"'{name}' already declared as a global", decl)
        if len(decl.params) > 8:
            raise _type_error("functions may have at most 8 parameters (ABI registers a0..a7)", decl)
        seen: set[str] = set()
        params: list[VariableSymbol] = []
        fn = FnInfo(name, params, decl.return_type, decl)
        for p in decl.params:
            if p.name in seen:
                raise _type_error(f"duplicate parameter '{p.name}'", p)
            seen.add(p.name)
            params.append(fn.allocate(p.name, p.type, False, "param"))
        decl.params_syms = params  # type: ignore[attr-defined]
        self.info.functions[name] = fn

    def _declare_global(self, decl: GlobalVarDecl) -> None:
        name = decl.name
        if name in self.info.globals or name in self.info.functions or name in self.info.consts or name in BUILTIN_NAMES:
            raise _type_error(f"duplicate or reserved name '{name}'", decl)
        sym = VariableSymbol(name, decl.type, True, "global", 0)
        self.info.globals[name] = sym
        decl.symbol = sym

    def _check_global_init(self, decl: GlobalVarDecl) -> None:
        typ = decl.type
        init = decl.init
        if typ.is_array:
            if init is None:
                self.info.global_inits[decl.name] = ("zeros", typ.length)
                return
            if not isinstance(init, ArrayLit):
                raise _type_error(f"array global '{decl.name}' needs an array literal initializer", decl)
            if len(init.elements) != typ.length:
                raise _type_error(
                    f"array '{decl.name}' has length {typ.length}, initializer has {len(init.elements)} elements",
                    init, hint="the initializer must have exactly one value per element")
            values = []
            for el in init.elements:
                et, _ = self._analyze_expr(el, allow_const_only=True)
                if et != INT or not hasattr(el, "const_value"):
                    raise _type_error("global array initializers must be constant int expressions", el)
                values.append(int(el.const_value) & 0xFFFFFFFF)
            self.info.global_inits[decl.name] = ("values", values)
            return
        if init is None:
            self.info.global_inits[decl.name] = ("scalar", 0)
            return
        it, _ = self._analyze_expr(init)
        if it != typ:
            raise _type_error(f"global '{decl.name}' has type {typ}, initializer has type {it}", decl)
        has_const, value = _const_expr_value(init)
        if isinstance(init, StringLit) and typ == PTR:
            self.info.intern_string(init)
            self.info.global_inits[decl.name] = ("string", init)
            return
        if isinstance(init, CallExpr) and init.name == "fnptr" and typ == PTR:
            self.info.global_inits[decl.name] = ("fnptr", init.fn_name)
            return
        if not has_const or typ not in (INT, BOOL, PTR):
            raise _type_error(f"initializer of global '{decl.name}' must be a constant expression", decl)
        self.info.global_inits[decl.name] = ("scalar", int(value) & 0xFFFFFFFF)

    # ---- functions ---------------------------------------------------
    def _analyze_fn(self, decl: FnDecl) -> None:
        fn = self.info.functions[decl.name]
        self.current_fn = fn
        self.scopes = [{p.name: p for p in fn.params}]
        self._analyze_block(decl.body, new_scope=False)
        if fn.return_type != VOID and not self._always_returns(decl.body):
            raise _type_error(
                f"function '{fn.name}' with return type {fn.return_type} may finish without returning a value",
                decl, hint="add a return statement on every path")
        self.scopes = []
        self.current_fn = None

    def _always_returns(self, stmt: Any) -> bool:
        if isinstance(stmt, ReturnStmt):
            return True
        if isinstance(stmt, Block):
            for s in stmt.statements:
                if self._always_returns(s):
                    return True
        if isinstance(stmt, IfStmt):
            if hasattr(stmt.cond, "const_value"):
                if stmt.cond.const_value:
                    return self._always_returns(stmt.then_block)
                return bool(stmt.else_block and self._always_returns(stmt.else_block))
            return bool(stmt.else_block and self._always_returns(stmt.then_block)
                        and self._always_returns(stmt.else_block))
        return False

    def _lookup(self, name: str) -> VariableSymbol | None:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return self.info.globals.get(name)

    def _resolve_const(self, name: str):
        return self.info.consts.get(name)

    # ---- statements --------------------------------------------------
    def _analyze_block(self, block: Block, new_scope: bool = True) -> None:
        if new_scope:
            self.scopes.append({})
        try:
            for stmt in block.statements:
                self._analyze_stmt(stmt)
        finally:
            if new_scope:
                self.scopes.pop()

    def _analyze_stmt(self, stmt: Any) -> None:
        if isinstance(stmt, Block):
            self._analyze_block(stmt)
            return
        if isinstance(stmt, LetStmt):
            self._analyze_let(stmt)
            return
        if isinstance(stmt, AssignStmt):
            self._analyze_assign(stmt)
            return
        if isinstance(stmt, ExprStmt):
            expr = stmt.expr
            if not isinstance(expr, CallExpr):
                raise _type_error("expression statement must be a function call", expr)
            self._analyze_expr(expr)
            return
        if isinstance(stmt, IfStmt):
            t, _ = self._analyze_expr(stmt.cond)
            if t != BOOL:
                raise _type_error(f"if condition must be bool, found {t}", stmt.cond)
            self._analyze_block(stmt.then_block)
            if stmt.else_block is not None:
                self._analyze_block(stmt.else_block)
            return
        if isinstance(stmt, WhileStmt):
            t, _ = self._analyze_expr(stmt.cond)
            if t != BOOL:
                raise _type_error(f"while condition must be bool, found {t}", stmt.cond)
            self._analyze_block(stmt.body)
            return
        if isinstance(stmt, ForStmt):
            st, _ = self._analyze_expr(stmt.start)
            en, _ = self._analyze_expr(stmt.end)
            if st != INT or en != INT:
                raise _type_error("for range bounds must be int", stmt)
            self.scopes.append({})
            try:
                assert self.current_fn is not None
                var_sym = self.current_fn.allocate(stmt.var, INT, True, "forvar")
                end_sym = self.current_fn.allocate(f"__for_end_{len(self.current_fn.locals)}", INT, True, "local")
                self.scopes[-1][stmt.var] = var_sym
                stmt.var_sym = var_sym  # type: ignore[attr-defined]
                stmt.end_sym = end_sym  # type: ignore[attr-defined]
                self._analyze_block(stmt.body, new_scope=True)
            finally:
                self.scopes.pop()
            return
        if isinstance(stmt, ReturnStmt):
            assert self.current_fn is not None
            expected = self.current_fn.return_type
            if stmt.value is None:
                if expected != VOID:
                    raise _type_error(f"return needs a value of type {expected}", stmt)
            else:
                t, _ = self._analyze_expr(stmt.value)
                if expected == VOID:
                    raise _type_error("void function cannot return a value", stmt)
                if t != expected:
                    raise _type_error(f"return type mismatch: expected {expected}, found {t}", stmt)
            return
        if isinstance(stmt, (BreakStmt, ContinueStmt)):
            return
        raise _type_error(f"unsupported statement {type(stmt).__name__}", stmt)

    def _analyze_let(self, stmt: LetStmt) -> None:
        scope = self.scopes[-1]
        if stmt.name in scope:
            raise _type_error(f"'{stmt.name}' is already declared in this scope", stmt)
        init_type = None
        if stmt.init is not None:
            init_type, _ = self._analyze_expr(stmt.init)
        declared = stmt.type
        if declared is None:
            if init_type is None:
                raise _type_error("cannot infer type without an initializer", stmt)
            declared = init_type
        if declared == VOID:
            raise _type_error("variables cannot have type void", stmt)
        if declared.is_array:
            if stmt.init is not None:
                if not isinstance(stmt.init, ArrayLit):
                    raise _type_error("array variables must be initialized with an array literal", stmt.init)
                if len(stmt.init.elements) != declared.length:
                    raise _type_error(
                        f"array '{stmt.name}' has length {declared.length}, initializer has {len(stmt.init.elements)} elements",
                        stmt.init)
            # ensure all initializer elements are int constants? locals may be runtime ints
            if isinstance(stmt.init, ArrayLit):
                for el in stmt.init.elements:
                    if getattr(el, "typ", None) != INT:
                        raise _type_error("array elements must be int", el)
        elif stmt.init is not None:
            if init_type != declared:
                raise _type_error(f"'{stmt.name}' declared as {declared}, initialized with {init_type}", stmt)
            if isinstance(stmt.init, ArrayLit):
                raise _type_error("array literal needs an array variable type", stmt.init)
        assert self.current_fn is not None
        sym = self.current_fn.allocate(stmt.name, declared, stmt.mutable, "local")
        scope[stmt.name] = sym
        stmt.symbol = sym
        stmt.inferred_type = declared  # type: ignore[attr-defined]

    def _lvalue_symbol(self, target: Any) -> tuple[VariableSymbol, str | None]:
        if isinstance(target, VarExpr):
            if self._resolve_const(target.name) is not None:
                raise _type_error(f"cannot assign to constant '{target.name}'", target)
            sym = self._lookup(target.name)
            if sym is None:
                raise _type_error(f"unknown variable '{target.name}'", target)
            if not sym.mutable:
                raise _type_error(f"cannot assign to immutable variable '{target.name}'", target,
                                  hint="declare it with 'let mut'")
            if sym.type.is_array:
                raise _type_error(f"cannot assign to whole array '{target.name}'", target)
            target.symbol = sym  # type: ignore[attr-defined]
            return sym, None
        if isinstance(target, IndexExpr):
            sym = self._lookup(target.base)
            if sym is None:
                if self._resolve_const(target.base) is not None:
                    raise _type_error(f"cannot index constant '{target.base}'", target)
                raise _type_error(f"unknown array '{target.base}'", target)
            if not sym.type.is_array:
                raise _type_error(f"'{target.base}' is not an array", target)
            if not sym.mutable:
                raise _type_error(f"cannot modify immutable array '{target.base}'", target,
                                  hint="declare it with 'let mut'")
            idx_t, _ = self._analyze_expr(target.index)
            if idx_t != INT:
                raise _type_error("array index must be int", target.index)
            target.symbol = sym  # type: ignore[attr-defined]
            return sym, "index"
        raise _type_error("invalid assignment target", target)

    def _analyze_assign(self, stmt: AssignStmt) -> None:
        sym, kind = self._lvalue_symbol(stmt.target)
        vt, _ = self._analyze_expr(stmt.value)
        if kind == "index" or sym.type == INT:
            if vt != INT:
                raise _type_error(f"assignment expects int, found {vt}", stmt.value)
        else:
            if vt != sym.type:
                raise _type_error(f"assignment expects {sym.type}, found {vt}", stmt.value)
        if stmt.op not in ("=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>="):
            raise _type_error(f"unknown assignment operator '{stmt.op}'", stmt)
        if stmt.op != "=" and not sym.type.is_array:
            if kind == "index" or sym.type == INT:
                pass  # allowed; checked rhs int above
            else:
                raise _type_error("compound assignment requires an int target", stmt)

    def _analyze_for(self, stmt: ForStmt) -> None:
        # Kept for clarity: handled inline in _analyze_stmt.
        raise NotImplementedError

    def _analyze_call(self, expr: CallExpr) -> tuple[TypeSpec, Any]:
        name = expr.name
        if name == "addr":
            if len(expr.args) != 1 or not isinstance(expr.args[0], VarExpr):
                raise _type_error("addr expects one variable or array name", expr)
            arg = expr.args[0]
            if self._resolve_const(arg.name) is not None:
                raise _type_error("addr cannot be applied to a constant", arg)
            sym = self._lookup(arg.name)
            if sym is None:
                raise _type_error(f"unknown variable '{arg.name}'", arg)
            arg.symbol = sym  # type: ignore[attr-defined]
            return PTR, None
        if name == "fnptr":
            if len(expr.args) != 1 or not isinstance(expr.args[0], VarExpr):
                raise _type_error("fnptr expects one function name", expr)
            target = expr.args[0].name
            if target not in self.info.functions:
                raise _type_error(f"unknown function '{target}' in fnptr", expr.args[0])
            expr.fn_name = target  # type: ignore[attr-defined]
            return PTR, None
        if name in BUILTINS:
            param_types, ret = BUILTINS[name]
            if len(expr.args) != len(param_types):
                raise _type_error(f"'{name}' expects {len(param_types)} argument(s), got {len(expr.args)}", expr)
            for arg, expected in zip(expr.args, param_types):
                at, _ = self._analyze_expr(arg)
                if at != expected:
                    raise _type_error(f"argument of '{name}' expects {expected}, found {at}", arg)
            if name in ("csrr", "csrw"):
                csr = getattr(expr.args[0], "const_value", None)
                if csr is None:
                    raise _type_error(f"'{name}' requires a constant CSR address", expr.args[0])
                csr = int(csr) & 0xFFFFFFFF
                if csr < 0 or csr > 0xFFFF:
                    raise _type_error("CSR address must fit in 16 bits", expr.args[0])
                expr.csr_value = csr  # type: ignore[attr-defined]
            return ret, None
        if name in self.info.functions:
            fn = self.info.functions[name]
            if len(expr.args) != len(fn.params):
                raise _type_error(
                    f"function '{name}' expects {len(fn.params)} argument(s), got {len(expr.args)}", expr)
            for arg, param in zip(expr.args, fn.params):
                at, _ = self._analyze_expr(arg)
                if at != param.type:
                    raise _type_error(
                        f"argument '{param.name}' of '{name}' expects {param.type}, found {at}", arg)
            expr.fn = fn  # type: ignore[attr-defined]
            return fn.return_type, None
        raise _type_error(f"unknown function '{name}'", expr,
                          hint="check the spelling or define the function before compiling")

    def _analyze_expr(self, expr: Any, allow_const_only: bool = False) -> tuple[TypeSpec, Any]:
        if isinstance(expr, IntLit):
            value = expr.value & 0xFFFFFFFF
            expr.typ = INT
            expr.const_value = value
            return INT, value
        if isinstance(expr, BoolLit):
            value = 1 if expr.value else 0
            expr.typ = BOOL
            expr.const_value = value
            return BOOL, value
        if isinstance(expr, StringLit):
            self.info.intern_string(expr)
            expr.typ = PTR
            expr.label = self.info.string_labels[id(expr)]  # type: ignore[attr-defined]
            expr.const_value = None
            return PTR, None
        if isinstance(expr, VarExpr):
            const = self._resolve_const(expr.name)
            if const is not None:
                ctyp, cval = const
                expr.typ = ctyp
                expr.const_value = cval
                expr.is_const = True  # type: ignore[attr-defined]
                return ctyp, cval
            sym = self._lookup(expr.name)
            if sym is None:
                raise _type_error(f"unknown variable '{expr.name}'", expr)
            if sym.type.is_array:
                raise _type_error(f"array '{expr.name}' cannot be used as a value; use addr({expr.name}) or {expr.name}[i]", expr)
            expr.typ = sym.type
            expr.symbol = sym  # type: ignore[attr-defined]
            return sym.type, None
        if isinstance(expr, IndexExpr):
            sym = self._lookup(expr.base)
            if sym is None:
                raise _type_error(f"unknown array '{expr.base}'", expr)
            if not sym.type.is_array:
                raise _type_error(f"'{expr.base}' is not an array", expr)
            it, _ = self._analyze_expr(expr.index)
            if it != INT:
                raise _type_error("array index must be int", expr.index)
            expr.symbol = sym  # type: ignore[attr-defined]
            expr.typ = INT
            return INT, None
        if isinstance(expr, ArrayLit):
            for el in expr.elements:
                et, _ = self._analyze_expr(el, allow_const_only=allow_const_only)
                if et != INT:
                    raise _type_error("array elements must be int", el)
            typ = TypeSpec("array", len(expr.elements))
            expr.typ = typ
            return typ, None
        if isinstance(expr, UnaryExpr):
            t, v = self._analyze_expr(expr.operand)
            if expr.op == "!":
                if t != BOOL:
                    raise _type_error("'!' requires bool", expr)
                expr.typ = BOOL
                if hasattr(expr.operand, "const_value"):
                    expr.const_value = fold_unary("!", int(v))
                    return BOOL, expr.const_value
                return BOOL, None
            if expr.op == "-":
                if t != INT:
                    raise _type_error("unary '-' requires int", expr)
                expr.typ = INT
                if hasattr(expr.operand, "const_value"):
                    expr.const_value = fold_unary("-", int(v))
                    return INT, expr.const_value
                return INT, None
            if expr.op == "~":
                if t != INT:
                    raise _type_error("'~' requires int", expr)
                expr.typ = INT
                if hasattr(expr.operand, "const_value"):
                    expr.const_value = fold_unary("~", int(v))
                    return INT, expr.const_value
                return INT, None
            raise _type_error(f"unknown unary operator '{expr.op}'", expr)
        if isinstance(expr, BinaryExpr):
            lt, lv = self._analyze_expr(expr.left)
            rt, rv = self._analyze_expr(expr.right)
            lconst = hasattr(expr.left, "const_value")
            rconst = hasattr(expr.right, "const_value")
            op = expr.op
            if op in ("&&", "||"):
                if lt != BOOL or rt != BOOL:
                    raise _type_error(f"'{op}' requires bool operands, found {lt} and {rt}", expr)
                expr.typ = BOOL
                if lconst and rconst:
                    val = (int(lv) and int(rv)) if op == "&&" else (int(lv) or int(rv))
                    expr.const_value = 1 if val else 0
                    return BOOL, expr.const_value
                return BOOL, None
            if op in ("==", "!="):
                if not ((lt == rt) or (_is_int_like(lt) and _is_int_like(rt))):
                    raise _type_error(f"cannot compare {lt} and {rt}", expr)
                expr.typ = BOOL
                if lconst and rconst:
                    val = (int(lv) == int(rv)) if op == "==" else (int(lv) != int(rv))
                    expr.const_value = 1 if val else 0
                    return BOOL, expr.const_value
                return BOOL, None
            if op in ("<", "<=", ">", ">="):
                if lt != INT or rt != INT:
                    raise _type_error(f"'{op}' requires int operands, found {lt} and {rt}", expr)
                expr.typ = BOOL
                if lconst and rconst:
                    expr.const_value = fold_binary(op, int(lv), int(rv))
                    return BOOL, expr.const_value
                return BOOL, None
            if op in ("+", "-"):
                if lt == PTR and rt == INT:
                    expr.typ = PTR
                    if lconst and rconst:
                        expr.const_value = (int(lv) + (int(rv) if op == "+" else -int(rv))) & 0xFFFFFFFF
                        return PTR, expr.const_value
                    return PTR, None
                if op == "-" and lt == PTR and rt == PTR:
                    expr.typ = INT
                    return INT, None
                if lt != INT or rt != INT:
                    raise _type_error(f"'{op}' requires int operands, found {lt} and {rt}", expr)
                expr.typ = INT
                if lconst and rconst:
                    expr.const_value = (int(lv) + int(rv)) & 0xFFFFFFFF if op == "+" else (int(lv) - int(rv)) & 0xFFFFFFFF
                    return INT, expr.const_value
                return INT, None
            if op in ("*", "/", "%", "&", "|", "^", "<<", ">>"):
                if lt != INT or rt != INT:
                    raise _type_error(f"'{op}' requires int operands, found {lt} and {rt}", expr)
                expr.typ = INT
                if lconst and rconst:
                    if op in ("/", "%") and int(rv) & 0xFFFFFFFF == 0:
                        raise _type_error("division by zero in constant expression", expr,
                                          hint="the divisor is known to be zero")
                    val = fold_binary(op, int(lv), int(rv))
                    expr.const_value = val
                    return INT, val
                return INT, None
            raise _type_error(f"unknown binary operator '{op}'", expr)
        if isinstance(expr, CallExpr):
            return self._analyze_call(expr)
        raise _type_error(f"unsupported expression {type(expr).__name__}", expr)


def analyze(program: Program) -> Analysis:
    return Analyzer(program).analyze()
