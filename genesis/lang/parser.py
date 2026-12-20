"""Recursive-descent parser for Genesis."""
from __future__ import annotations

from .ast import *
from .lexer import Token, tokenize


class ParseError(ValueError):
    def __init__(self, message: str, line: int, col: int, hint: str = ""):
        self.message = message
        self.line = line
        self.col = col
        self.hint = hint
        super().__init__(message)


BASE_TYPES = {"int": INT, "bool": BOOL, "ptr": PTR, "void": VOID}
ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>="}


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0
        self.loop_depth = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, offset: int = 1) -> Token:
        idx = min(self.pos + offset, len(self.tokens) - 1)
        return self.tokens[idx]

    def at(self, kind: str) -> bool:
        return self.current.kind == kind

    def match(self, kind: str) -> Token | None:
        if self.at(kind):
            tok = self.current
            self.pos += 1
            return tok
        return None

    def expect(self, kind: str, message: str | None = None, hint: str = "") -> Token:
        if not self.at(kind):
            tok = self.current
            wanted = message or f"expected '{kind}', found '{tok.kind}'"
            raise ParseError(wanted, tok.line, tok.col, hint)
        tok = self.current
        self.pos += 1
        return tok

    def expect_ident(self, what: str = "identifier") -> Token:
        tok = self.current
        if tok.kind != "IDENT":
            raise ParseError(f"expected {what}, found '{tok.kind}'", tok.line, tok.col)
        self.pos += 1
        return tok

    # ---- types -------------------------------------------------------
    def parse_type(self) -> TypeSpec:
        tok = self.current
        if tok.kind == "[":
            self.pos += 1
            elem = self.expect("int", "array element type must be 'int'")
            self.expect(";", "expected ';' in array type", hint="syntax: [int; length]")
            length_tok = self.expect("INT", "expected a constant array length")
            length = int(length_tok.value)  # type: ignore[arg-type]
            if length <= 0 or length > 1_000_000:
                raise ParseError("array length must be between 1 and 1000000",
                                 length_tok.line, length_tok.col)
            self.expect("]", "expected ']' after array type")
            return TypeSpec("array", length)
        if tok.kind in BASE_TYPES:
            self.pos += 1
            return BASE_TYPES[tok.kind]
        raise ParseError(f"expected a type, found '{tok.kind}'", tok.line, tok.col,
                         hint="valid types: int, bool, ptr, void, [int; N]")

    # ---- program -----------------------------------------------------
    def parse_program(self) -> Program:
        module = "main"
        if self.match("module"):
            module = self.expect_ident("module name").value  # type: ignore[assignment]
            self.expect(";", "expected ';' after module name")
        decls = []
        while not self.at("EOF"):
            if self.at("use"):
                # Includes are resolved before parsing; tolerate an empty use statement.
                self.pos += 1
                if self.at("STRING") or self.at("IDENT"):
                    self.pos += 1
                self.match(";")
                continue
            if self.at("const"):
                decls.append(self.parse_const())
            elif self.at("var"):
                decls.append(self.parse_global_var())
            elif self.at("fn"):
                decls.append(self.parse_fn())
            else:
                tok = self.current
                raise ParseError(f"expected 'fn', 'const' or 'var' at top level, found '{tok.kind}'",
                                 tok.line, tok.col)
        if not any(isinstance(d, FnDecl) for d in decls):
            tok = self.current
            raise ParseError("program has no functions", tok.line, tok.col,
                             hint="add: fn main() -> int { return 0; }")
        return Program(module, decls)

    def parse_const(self) -> ConstDecl:
        start = self.expect("const")
        name = self.expect_ident("constant name")
        typ = None
        if self.match(":"):
            typ = self.parse_type()
        self.expect("=", "constants require an initializer", hint="const NAME: int = 42;")
        value = self.parse_expr()
        self.expect(";", "expected ';' after constant declaration")
        if typ is not None and typ not in (INT, BOOL, PTR):
            raise ParseError("constants may have type int, bool or ptr", start.line, start.col)
        return ConstDecl(name=name.value, type=typ, value=value, line=start.line, col=start.col)

    def parse_global_var(self) -> GlobalVarDecl:
        start = self.expect("var")
        name = self.expect_ident("global variable name")
        self.expect(":", "global variables need an explicit type", hint="var name: int = 0;")
        typ = self.parse_type()
        init = None
        if self.match("="):
            init = self.parse_expr()
        self.expect(";", "expected ';' after global variable")
        return GlobalVarDecl(name=name.value, type=typ, init=init, line=start.line, col=start.col)

    def parse_fn(self) -> FnDecl:
        start = self.expect("fn")
        name = self.expect_ident("function name")
        self.expect("(", "expected '(' after function name")
        params: list[Param] = []
        if not self.at(")"):
            while True:
                p = self.expect_ident("parameter name")
                self.expect(":", "parameter needs a type", hint="write name: int")
                typ = self.parse_type()
                if typ.is_array or typ == VOID:
                    raise ParseError("parameters must be int, bool or ptr", p.line, p.col)
                params.append(Param(name=p.value, type=typ, line=p.line, col=p.col))
                if not self.match(","):
                    break
        self.expect(")", "expected ')' after parameters")
        ret = VOID
        if self.match("->"):
            ret = self.parse_type()
            if ret.is_array:
                raise ParseError("functions cannot return arrays", self.current.line, self.current.col)
        body = self.parse_block()
        return FnDecl(name=name.value, params=params, return_type=ret, body=body,
                      line=start.line, col=start.col)

    # ---- statements --------------------------------------------------
    def parse_block(self) -> Block:
        start = self.expect("{", "expected '{'")
        stmts = []
        while not self.at("}") and not self.at("EOF"):
            stmts.append(self.parse_stmt())
        self.expect("}", "expected '}' to close block", hint="check for a missing closing brace")
        return Block(statements=stmts, line=start.line, col=start.col)

    def parse_stmt(self):
        tok = self.current
        if tok.kind == "let":
            return self.parse_let()
        if tok.kind == "if":
            return self.parse_if()
        if tok.kind == "while":
            return self.parse_while()
        if tok.kind == "for":
            return self.parse_for()
        if tok.kind == "return":
            self.pos += 1
            value = None
            if not self.at(";"):
                value = self.parse_expr()
            self.expect(";", "expected ';' after return")
            return ReturnStmt(value=value, line=tok.line, col=tok.col)
        if tok.kind == "break":
            self.pos += 1
            if self.loop_depth == 0:
                raise ParseError("'break' outside a loop", tok.line, tok.col)
            self.expect(";", "expected ';' after break")
            return BreakStmt(line=tok.line, col=tok.col)
        if tok.kind == "continue":
            self.pos += 1
            if self.loop_depth == 0:
                raise ParseError("'continue' outside a loop", tok.line, tok.col)
            self.expect(";", "expected ';' after continue")
            return ContinueStmt(line=tok.line, col=tok.col)
        if tok.kind == "{":
            return self.parse_block()
        expr = self.parse_expr()
        if self.current.kind in ASSIGN_OPS:
            op_tok = self.current
            if not isinstance(expr, (VarExpr, IndexExpr)):
                raise ParseError("left side of assignment must be a variable or array element",
                                 op_tok.line, op_tok.col)
            self.pos += 1
            value = self.parse_expr()
            self.expect(";", "expected ';' after assignment")
            return AssignStmt(target=expr, op=op_tok.kind, value=value,
                              line=tok.line, col=tok.col)
        self.expect(";", "expected ';' after expression",
                    hint="each statement ends with ';'")
        return ExprStmt(expr=expr, line=tok.line, col=tok.col)

    def parse_let(self) -> LetStmt:
        start = self.expect("let")
        mutable = bool(self.match("mut"))
        name = self.expect_ident("variable name")
        typ = None
        if self.match(":"):
            typ = self.parse_type()
        init = None
        if self.match("="):
            init = self.parse_expr()
        if init is None and typ is None:
            raise ParseError("let needs a type or an initializer", start.line, start.col,
                             hint="let x: int = 0;  or  let x = 0;")
        self.expect(";", "expected ';' after let")
        return LetStmt(name=name.value, type=typ, init=init, mutable=mutable,
                       line=start.line, col=start.col)

    def parse_if(self) -> IfStmt:
        start = self.expect("if")
        cond = self.parse_expr()
        then_block = self.parse_block()
        else_block = None
        if self.match("else"):
            if self.at("if"):
                nested = self.parse_if()
                else_block = Block(statements=[nested], line=nested.line, col=nested.col)
            else:
                else_block = self.parse_block()
        return IfStmt(cond=cond, then_block=then_block, else_block=else_block,
                      line=start.line, col=start.col)

    def parse_while(self) -> WhileStmt:
        start = self.expect("while")
        cond = self.parse_expr()
        self.loop_depth += 1
        try:
            body = self.parse_block()
        finally:
            self.loop_depth -= 1
        return WhileStmt(cond=cond, body=body, line=start.line, col=start.col)

    def parse_for(self) -> ForStmt:
        start = self.expect("for")
        var = self.expect_ident("loop variable")
        self.expect("in", "expected 'in' in for loop", hint="for i in 0..10 { ... }")
        lower = self.parse_expr()
        inclusive = False
        if self.match("..="):
            inclusive = True
        else:
            self.expect("..", "expected '..' or '..=' in for range",
                        hint="use 0..n for exclusive and 0..=n for inclusive ranges")
        upper = self.parse_expr()
        self.loop_depth += 1
        try:
            body = self.parse_block()
        finally:
            self.loop_depth -= 1
        return ForStmt(var=var.value, start=lower, end=upper, inclusive=inclusive, body=body,
                       line=start.line, col=start.col)

    # ---- expressions -------------------------------------------------
    def parse_expr(self):
        return self.parse_binary(1)

    PRECEDENCE = {
        "||": 1, "&&": 2, "|": 3, "^": 4, "&": 5,
        "==": 6, "!=": 6,
        "<": 7, "<=": 7, ">": 7, ">=": 7,
        "<<": 8, ">>": 8,
        "+": 9, "-": 9,
        "*": 10, "/": 10, "%": 10,
    }

    def parse_binary(self, min_prec: int):
        left = self.parse_unary()
        while True:
            op_tok = self.current
            prec = self.PRECEDENCE.get(op_tok.kind)
            if prec is None or prec < min_prec:
                break
            self.pos += 1
            right = self.parse_binary(prec + 1)
            left = BinaryExpr(op=op_tok.kind, left=left, right=right,
                              line=op_tok.line, col=op_tok.col)
        return left

    def parse_unary(self):
        tok = self.current
        if tok.kind in ("-", "!", "~", "+"):
            self.pos += 1
            operand = self.parse_unary()
            if tok.kind == "+":
                return operand
            return UnaryExpr(op=tok.kind, operand=operand, line=tok.line, col=tok.col)
        return self.parse_postfix()

    def parse_postfix(self):
        expr = self.parse_primary()
        while True:
            if self.match("("):
                if not isinstance(expr, VarExpr):
                    raise ParseError("only named functions can be called", self.current.line, self.current.col)
                args = []
                if not self.at(")"):
                    while True:
                        args.append(self.parse_expr())
                        if not self.match(","):
                            break
                self.expect(")", "expected ')' after arguments")
                expr = CallExpr(name=expr.name, args=args, line=expr.line, col=expr.col)
            elif self.match("["):
                if not isinstance(expr, VarExpr):
                    raise ParseError("only one-dimensional arrays are supported", self.current.line, self.current.col)
                idx = self.parse_expr()
                self.expect("]", "expected ']' after index")
                expr = IndexExpr(base=expr.name, index=idx, line=expr.line, col=expr.col)
            else:
                break
        return expr

    def parse_primary(self):
        tok = self.current
        if tok.kind == "INT":
            self.pos += 1
            return IntLit(value=int(tok.value), line=tok.line, col=tok.col)  # type: ignore[arg-type]
        if tok.kind in ("true", "false"):
            self.pos += 1
            return BoolLit(value=(tok.kind == "true"), line=tok.line, col=tok.col)
        if tok.kind == "STRING":
            self.pos += 1
            return StringLit(value=str(tok.value), line=tok.line, col=tok.col)
        if tok.kind == "IDENT":
            self.pos += 1
            return VarExpr(name=str(tok.value), line=tok.line, col=tok.col)
        if tok.kind == "(":
            self.pos += 1
            expr = self.parse_expr()
            self.expect(")", "expected ')' after expression")
            return expr
        if tok.kind == "[":
            self.pos += 1
            elements = []
            if not self.at("]"):
                while True:
                    elements.append(self.parse_expr())
                    if not self.match(","):
                        break
                    if self.at("]"):
                        break
            self.expect("]", "expected ']' after array literal")
            return ArrayLit(elements=elements, line=tok.line, col=tok.col)
        raise ParseError(f"expected an expression, found '{tok.kind}'", tok.line, tok.col)


def parse(source: str) -> Program:
    return Parser(tokenize(source)).parse_program()
