"""Abstract syntax tree for the Genesis language."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TypeSpec:
    name: str  # int, bool, ptr, void, array
    length: int | None = None

    def __str__(self) -> str:
        if self.name == "array":
            return f"[int; {self.length}]"
        return self.name

    @property
    def is_array(self) -> bool:
        return self.name == "array"


INT = TypeSpec("int")
BOOL = TypeSpec("bool")
PTR = TypeSpec("ptr")
VOID = TypeSpec("void")
INT_ARRAY = TypeSpec("array", None)


@dataclass
class Node:
    line: int = field(default=0, kw_only=True)
    col: int = field(default=0, kw_only=True)


# ---- expressions ---------------------------------------------------------
@dataclass
class IntLit(Node):
    value: int


@dataclass
class BoolLit(Node):
    value: bool


@dataclass
class StringLit(Node):
    value: str


@dataclass
class VarExpr(Node):
    name: str


@dataclass
class UnaryExpr(Node):
    op: str
    operand: Any


@dataclass
class BinaryExpr(Node):
    op: str
    left: Any
    right: Any


@dataclass
class CallExpr(Node):
    name: str
    args: list[Any]


@dataclass
class IndexExpr(Node):
    base: str
    index: Any


@dataclass
class ArrayLit(Node):
    elements: list[Any]


# ---- statements ----------------------------------------------------------
@dataclass
class Block(Node):
    statements: list[Any]


@dataclass
class LetStmt(Node):
    name: str
    type: TypeSpec | None
    init: Any | None
    mutable: bool = False
    symbol: Any = field(default=None, init=False)


@dataclass
class AssignStmt(Node):
    target: Any
    op: str  # =, +=, -=, *=, /=, %=, &=, |=, ^=, <<=, >>=
    value: Any


@dataclass
class ExprStmt(Node):
    expr: Any


@dataclass
class IfStmt(Node):
    cond: Any
    then_block: Block
    else_block: Block | None


@dataclass
class WhileStmt(Node):
    cond: Any
    body: Block


@dataclass
class ForStmt(Node):
    var: str
    start: Any
    end: Any
    inclusive: bool
    body: Block


@dataclass
class ReturnStmt(Node):
    value: Any | None


@dataclass
class BreakStmt(Node):
    pass


@dataclass
class ContinueStmt(Node):
    pass


# ---- declarations --------------------------------------------------------
@dataclass
class ConstDecl(Node):
    name: str
    type: TypeSpec | None
    value: Any
    value_typed: Any = field(default=None, init=False)


@dataclass
class GlobalVarDecl(Node):
    name: str
    type: TypeSpec
    init: Any | None
    symbol: Any = field(default=None, init=False)


@dataclass
class Param(Node):
    name: str
    type: TypeSpec = field(default_factory=lambda: INT)


@dataclass
class FnDecl(Node):
    name: str
    params: list[Param]
    return_type: TypeSpec
    body: Block


@dataclass
class Program(Node):
    module: str
    decls: list[Any]
