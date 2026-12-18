"""AST-level optimization passes for Genesis.

The optimizer is deliberately conservative.  Every transformation preserves
32-bit two's-complement semantics and the language's evaluation order.
Passes:
  * constant folding (performed during semantic analysis and recorded on nodes)
  * constant branch elimination
  * empty-statement elimination
  * algebraic identity simplification
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .ast import *


@dataclass
class OptStats:
    folded_expressions: int = 0
    eliminated_branches: int = 0
    removed_statements: int = 0
    identities: int = 0


class Optimizer:
    def __init__(self, level: int = 1):
        self.level = max(0, min(3, level))
        self.stats = OptStats()

    def optimize(self, program: Program) -> Program:
        if self.level == 0:
            return program
        for decl in program.decls:
            if isinstance(decl, FnDecl):
                decl.body = self._block(decl.body)
        return program

    def _block(self, block: Block) -> Block:
        out: list[Any] = []
        for stmt in block.statements:
            new_stmt = self._stmt(stmt)
            if new_stmt is None:
                self.stats.removed_statements += 1
                continue
            if isinstance(new_stmt, list):
                out.extend(new_stmt)
                self.stats.eliminated_branches += 1
            else:
                out.append(new_stmt)
        block.statements = out
        return block

    def _stmt(self, stmt: Any):
        if isinstance(stmt, Block):
            return self._block(stmt)
        if isinstance(stmt, ExprStmt):
            self._expr(stmt.expr)
            return stmt
        if isinstance(stmt, LetStmt):
            if stmt.init is not None:
                stmt.init = self._expr(stmt.init)
            return stmt
        if isinstance(stmt, AssignStmt):
            stmt.value = self._expr(stmt.value)
            return stmt
        if isinstance(stmt, ReturnStmt):
            if stmt.value is not None:
                stmt.value = self._expr(stmt.value)
            return stmt
        if isinstance(stmt, IfStmt):
            stmt.cond = self._expr(stmt.cond)
            stmt.then_block = self._block(stmt.then_block)
            if stmt.else_block is not None:
                stmt.else_block = self._block(stmt.else_block)
            if self.level >= 2 and hasattr(stmt.cond, "const_value"):
                chosen = stmt.then_block if stmt.cond.const_value else stmt.else_block
                return chosen.statements if chosen is not None else []
            return stmt
        if isinstance(stmt, WhileStmt):
            stmt.cond = self._expr(stmt.cond)
            stmt.body = self._block(stmt.body)
            if self.level >= 2 and hasattr(stmt.cond, "const_value") and not stmt.cond.const_value:
                return []
            return stmt
        if isinstance(stmt, ForStmt):
            stmt.start = self._expr(stmt.start)
            stmt.end = self._expr(stmt.end)
            stmt.body = self._block(stmt.body)
            return stmt
        return stmt

    def _expr(self, expr: Any):
        if hasattr(expr, "const_value") and not isinstance(expr, (IntLit, BoolLit)):
            self.stats.folded_expressions += 1
            typ = getattr(expr, "typ", INT)
            if typ == BOOL:
                folded = BoolLit(bool(expr.const_value), line=expr.line, col=expr.col)
            elif typ == INT:
                folded = IntLit(int(expr.const_value) & 0xFFFFFFFF, line=expr.line, col=expr.col)
            else:
                folded = expr
            folded.typ = typ
            folded.const_value = expr.const_value
            return folded
        if isinstance(expr, UnaryExpr):
            expr.operand = self._expr(expr.operand)
            return expr
        if isinstance(expr, BinaryExpr):
            expr.left = self._expr(expr.left)
            expr.right = self._expr(expr.right)
            if self.level >= 1:
                # Algebraic identities; only when both operands are pure (literals/vars).
                pure_left = isinstance(expr.left, (IntLit, BoolLit, VarExpr))
                pure_right = isinstance(expr.right, (IntLit, BoolLit, VarExpr))
                if expr.op == "+" and pure_right and isinstance(expr.right, IntLit) and expr.right.value == 0:
                    self.stats.identities += 1
                    return expr.left
                if expr.op == "+" and pure_left and isinstance(expr.left, IntLit) and expr.left.value == 0:
                    self.stats.identities += 1
                    return expr.right
                if expr.op == "*" and pure_right and isinstance(expr.right, IntLit) and expr.right.value == 1:
                    self.stats.identities += 1
                    return expr.left
                if expr.op == "*" and pure_left and isinstance(expr.left, IntLit) and expr.left.value == 1:
                    self.stats.identities += 1
                    return expr.right
                if expr.op in ("&&", "||") and pure_left and isinstance(expr.left, BoolLit):
                    if expr.op == "&&" and not expr.left.value:
                        self.stats.identities += 1
                        return expr.left
                    if expr.op == "||" and expr.left.value:
                        self.stats.identities += 1
                        return expr.left
            return expr
        if isinstance(expr, CallExpr):
            expr.args = [self._expr(arg) for arg in expr.args]
            return expr
        if isinstance(expr, IndexExpr):
            expr.index = self._expr(expr.index)
            return expr
        if isinstance(expr, ArrayLit):
            expr.elements = [self._expr(el) for el in expr.elements]
            return expr
        return expr


def optimize(program: Program, level: int = 1) -> tuple[Program, OptStats]:
    opt = Optimizer(level)
    return opt.optimize(program), opt.stats
