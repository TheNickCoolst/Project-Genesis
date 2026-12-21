"""GENESIS-ISA code generator.

The backend lowers typed Genesis AST directly to GENESIS assembly and then
reuses GENESIS-ASM and GENESIS-LINK.  Calling convention:
  a0..a7  arguments and a0 return value, t0..t2 temporaries, fp frame pointer,
  sp stack pointer, lr link register.  Locals live below fp; expression
  temporaries use the hardware stack.
"""
from __future__ import annotations

from typing import Any

from .ast import *
from .sema import Analysis, VariableSymbol


class CodegenError(ValueError):
    def __init__(self, message: str, line: int = 0, col: int = 0):
        self.message = message
        self.line = line
        self.col = col
        super().__init__(message)


class CodeGenerator:
    def __init__(self, info: Analysis, opt_level: int = 1):
        self.info = info
        self.opt_level = opt_level
        self.text: list[str] = []
        self.data: list[str] = []
        self.label_counter = 0
        self.current_fn = None
        self.ret_label = ""
        self.loop_stack: list[tuple[str, str]] = []  # (break, continue)

    # ---- utilities ---------------------------------------------------
    def new_label(self, prefix: str = ".L") -> str:
        self.label_counter += 1
        return f"{prefix}{self.label_counter}"

    def emit(self, line: str) -> None:
        self.text.append("  " + line if not line.endswith(":") else line)

    def label(self, name: str) -> None:
        self.text.append(f"{name}:")

    def emit_li(self, reg: str, value: int) -> None:
        value &= 0xFFFFFFFF
        if value == 0:
            self.emit(f"movi {reg}, 0")
        elif value < 0x8000 or value >= 0xFFFF8000:
            signed = value if value < 0x80000000 else value - 0x100000000
            self.emit(f"movi {reg}, {signed}")
        else:
            self.emit(f"li {reg}, 0x{value:x}")

    def push(self, reg: str = "a0") -> None:
        self.emit("addi sp, sp, -4")
        self.emit(f"sw {reg}, 0(sp)")

    def pop(self, reg: str) -> None:
        self.emit(f"lw {reg}, 0(sp)")
        self.emit("addi sp, sp, 4")

    def frame_delta(self, sym: VariableSymbol, extra: int = 0) -> int:
        return -sym.offset + extra

    def emit_frame_addr(self, reg: str, sym: VariableSymbol, extra: int = 0) -> None:
        delta = self.frame_delta(sym, extra)
        if -32768 <= delta <= 32767:
            if delta == 0:
                self.emit(f"mov {reg}, fp")
            else:
                self.emit(f"addi {reg}, fp, {delta}")
        else:
            # large frame: reg = fp - offset + extra
            self.emit_li(reg, -delta & 0xFFFFFFFF)
            self.emit(f"sub {reg}, fp, {reg}")

    def store_at(self, value_reg: str, base_reg: str, byte_offset: int = 0) -> None:
        if 0 <= byte_offset <= 2047:
            self.emit(f"sw {value_reg}, {byte_offset}({base_reg})")
        else:
            self.emit_li("t1", byte_offset & 0xFFFFFFFF)
            self.emit(f"add t1, {base_reg}, t1")
            self.emit(f"sw {value_reg}, 0(t1)")

    def load_local(self, reg: str, sym: VariableSymbol) -> None:
        delta = self.frame_delta(sym)
        if -32768 <= delta <= 2047:
            self.emit(f"lw {reg}, {delta}(fp)")
        else:
            self.emit_frame_addr("t0", sym)
            self.emit(f"lw {reg}, 0(t0)")

    def store_local(self, reg: str, sym: VariableSymbol) -> None:
        delta = self.frame_delta(sym)
        if -32768 <= delta <= 2047:
            self.emit(f"sw {reg}, {delta}(fp)")
        else:
            self.emit_frame_addr("t0", sym)
            self.emit(f"sw {reg}, 0(t0)")

    # ---- top level ---------------------------------------------------
    def generate(self) -> str:
        info = self.info
        # Data segment: strings first, then globals.
        for index, text in enumerate(info.strings):
            self.data.append("  .align 4")
            self.data.append(f".Lstr{index}:")
            words = [ord(ch) for ch in text] + [0]
            self.data.append("  .word " + ", ".join(str(w) for w in words))
        for decl in info.program.decls:
            if not isinstance(decl, GlobalVarDecl):
                continue
            sym = decl.symbol
            init_kind, init_val = info.global_inits[decl.name]
            self.data.append("  .align 4")
            self.data.append(f"g_{decl.name}:")
            if init_kind == "zeros":
                self.data.append(f"  .zero {sym.size_bytes}")
            elif init_kind == "values":
                self.data.append("  .word " + ", ".join(str(v) for v in init_val))
            elif init_kind == "string":
                self.data.append(f"  .word {init_val.label}")
            elif init_kind == "fnptr":
                self.data.append(f"  .word fn_{init_val}")
            else:
                self.data.append(f"  .word {int(init_val) & 0xFFFFFFFF}")

        self.label("  .text") if False else None
        self.text.append("  .text")
        self.label("_start")
        self.emit(".global _start") if False else None
        # Directive must be at column zero; keep directives in a separate preamble item.
        self.emit("call fn_main")
        self.emit("exit a0")

        for decl in info.program.decls:
            if isinstance(decl, FnDecl):
                self.gen_function(decl)

        parts = [".text", ".global _start"] + self.text + [".data"] + self.data
        return "\n".join(parts) + "\n"

    def gen_function(self, decl: FnDecl) -> None:
        fn = self.info.functions[decl.name]
        self.current_fn = fn
        self.ret_label = self.new_label(f".Lret_{fn.name}_")
        self.label(f"fn_{fn.name}")
        self.emit("push fp")
        self.emit("push lr")
        self.emit("mov fp, sp")
        if fn.frame_size:
            if fn.frame_size <= 2048:
                self.emit(f"addi sp, sp, -{fn.frame_size}")
            else:
                self.emit_li("t0", fn.frame_size)
                self.emit("sub sp, sp, t0")
        # Save incoming arguments into parameter slots.
        for index, sym in enumerate(fn.params):
            self.emit(f"sw a{index}, {self.frame_delta(sym)}(fp)")
        for stmt in decl.body.statements:
            self.gen_stmt(stmt)
        if fn.return_type == VOID:
            self.emit("movi a0, 0")
            self.emit(f"j {self.ret_label}")
        else:
            # Semantic analysis proves all paths return; this is a safe fallback.
            self.emit("movi a0, 0")
        self.label(self.ret_label)
        self.emit("mov sp, fp")
        self.emit("pop lr")
        self.emit("pop fp")
        self.emit("ret")
        self.current_fn = None

    # ---- statements --------------------------------------------------
    def gen_stmt(self, stmt: Any) -> None:
        if isinstance(stmt, Block):
            for s in stmt.statements:
                self.gen_stmt(s)
            return
        if isinstance(stmt, LetStmt):
            sym: VariableSymbol = stmt.symbol
            if sym.type.is_array:
                length = sym.type.length or 0
                if isinstance(stmt.init, ArrayLit):
                    for i, el in enumerate(stmt.init.elements):
                        self.gen_expr(el)
                        # gen_expr may use t0, so recompute the base address.
                        self.emit_frame_addr("t0", sym)
                        self.store_at("a0", "t0", i * 4)
                else:
                    # zero-initialize at runtime; keeps code size small for large arrays
                    self.emit_frame_addr("t2", sym)
                    self.emit_li("t0", length)
                    self.emit("movi t1, 0")
                    loop = self.new_label(".Lzl_")
                    end = self.new_label(".Lze_")
                    self.label(loop)
                    self.emit("bge t1, t0, " + end)
                    self.emit("sw zero, 0(t2)")
                    self.emit("addi t2, t2, 4")
                    self.emit("addi t1, t1, 1")
                    self.emit(f"j {loop}")
                    self.label(end)
            else:
                if stmt.init is None:
                    self.emit_li("a0", 0)
                else:
                    self.gen_expr(stmt.init)
                self.store_local("a0", sym)
            return
        if isinstance(stmt, AssignStmt):
            self.gen_lvalue_addr_push(stmt.target)
            if stmt.op == "=":
                self.gen_expr(stmt.value)
                self.pop("t0")
                self.emit("sw a0, 0(t0)")
            else:
                op_map = {"+=": "add", "-=": "sub", "*=": "mul", "/=": "div", "%=": "mod",
                          "&=": "and", "|=": "or", "^=": "xor", "<<=": "shl", ">>=": "sar"}
                self.pop("t0")
                self.emit("lw t1, 0(t0)")
                self.push("t0")
                self.push("t1")
                self.gen_expr(stmt.value)
                self.pop("a1")
                self.emit(f"{op_map[stmt.op]} a0, a1, a0")
                self.pop("t0")
                self.emit("sw a0, 0(t0)")
            return
        if isinstance(stmt, ExprStmt):
            self.gen_expr(stmt.expr)
            return
        if isinstance(stmt, IfStmt):
            if self.opt_level >= 1 and hasattr(stmt.cond, "const_value") and stmt.cond.const_value is not None:
                chosen = stmt.then_block if stmt.cond.const_value else stmt.else_block
                if chosen is not None:
                    for s in chosen.statements:
                        self.gen_stmt(s)
                return
            else_label = self.new_label(".Lelse_")
            end_label = self.new_label(".Lendif_")
            self.gen_expr(stmt.cond)
            self.emit(f"beq a0, zero, {else_label}")
            for s in stmt.then_block.statements:
                self.gen_stmt(s)
            if stmt.else_block is not None:
                self.emit(f"j {end_label}")
            self.label(else_label)
            if stmt.else_block is not None:
                for s in stmt.else_block.statements:
                    self.gen_stmt(s)
                self.label(end_label)
            return
        if isinstance(stmt, WhileStmt):
            loop = self.new_label(".Lwhile_")
            end = self.new_label(".Lwend_")
            self.label(loop)
            self.gen_expr(stmt.cond)
            self.emit(f"beq a0, zero, {end}")
            self.loop_stack.append((end, loop))
            for s in stmt.body.statements:
                self.gen_stmt(s)
            self.loop_stack.pop()
            self.emit(f"j {loop}")
            self.label(end)
            return
        if isinstance(stmt, ForStmt):
            var_sym: VariableSymbol = stmt.var_sym  # type: ignore[attr-defined]
            end_sym: VariableSymbol = stmt.end_sym  # type: ignore[attr-defined]
            self.gen_expr(stmt.start)
            self.store_local("a0", var_sym)
            self.gen_expr(stmt.end)
            self.store_local("a0", end_sym)
            loop = self.new_label(".Lfor_")
            cont = self.new_label(".Lforc_")
            end = self.new_label(".Lfore_")
            self.label(loop)
            self.load_local("a0", var_sym)
            self.load_local("a1", end_sym)
            if stmt.inclusive:
                self.emit(f"bgt a0, a1, {end}")
            else:
                self.emit(f"bge a0, a1, {end}")
            self.loop_stack.append((end, cont))
            for s in stmt.body.statements:
                self.gen_stmt(s)
            self.loop_stack.pop()
            self.label(cont)
            self.load_local("a0", var_sym)
            self.emit("addi a0, a0, 1")
            self.store_local("a0", var_sym)
            self.emit(f"j {loop}")
            self.label(end)
            return
        if isinstance(stmt, ReturnStmt):
            if stmt.value is not None:
                self.gen_expr(stmt.value)
            else:
                self.emit("movi a0, 0")
            self.emit(f"j {self.ret_label}")
            return
        if isinstance(stmt, BreakStmt):
            if not self.loop_stack:
                raise CodegenError("break outside loop", stmt.line, stmt.col)
            self.emit(f"j {self.loop_stack[-1][0]}")
            return
        if isinstance(stmt, ContinueStmt):
            if not self.loop_stack:
                raise CodegenError("continue outside loop", stmt.line, stmt.col)
            self.emit(f"j {self.loop_stack[-1][1]}")
            return
        raise CodegenError(f"unsupported statement {type(stmt).__name__}", getattr(stmt, "line", 0))

    # ---- addresses ---------------------------------------------------
    def emit_var_base(self, reg: str, sym: VariableSymbol) -> None:
        if sym.kind == "global":
            self.emit(f"la {reg}, g_{sym.name}")
        else:
            self.emit_frame_addr(reg, sym)

    def gen_lvalue_addr_push(self, target: Any) -> None:
        if isinstance(target, VarExpr):
            sym: VariableSymbol = target.symbol
            self.emit_var_base("t0", sym)
            self.push("t0")
            return
        if isinstance(target, IndexExpr):
            self.gen_index_addr_push(target)
            return
        raise CodegenError("invalid assignment target", getattr(target, "line", 0))

    def gen_index_addr_push(self, expr: IndexExpr) -> None:
        sym: VariableSymbol = expr.symbol
        length = sym.type.length or 0
        self.emit_var_base("t0", sym)
        self.push("t0")
        self.gen_expr(expr.index)
        ok = self.new_label(".Lbc_")
        self.emit_li("t1", length)
        self.emit(f"bltu a0, t1, {ok}")
        self.emit("ebreak 0xBA")
        self.label(ok)
        self.emit("shli t1, a0, 2")
        self.pop("t0")
        self.emit("add t0, t0, t1")
        self.push("t0")

    # ---- expressions -------------------------------------------------
    def gen_expr(self, expr: Any) -> None:
        # Constant-folded nodes carry a compile-time value.
        if hasattr(expr, "const_value") and expr.const_value is not None and not isinstance(expr, (VarExpr,)) or \
           (isinstance(expr, VarExpr) and getattr(expr, "is_const", False)):
            self.emit_li("a0", int(getattr(expr, "const_value")))
            return
        if isinstance(expr, IntLit):
            self.emit_li("a0", expr.value)
            return
        if isinstance(expr, BoolLit):
            self.emit_li("a0", 1 if expr.value else 0)
            return
        if isinstance(expr, StringLit):
            self.emit(f"la a0, {expr.label}")
            return
        if isinstance(expr, VarExpr):
            sym: VariableSymbol = expr.symbol
            if sym.kind == "global":
                self.emit(f"la t0, g_{sym.name}")
                self.emit("lw a0, 0(t0)")
            else:
                self.load_local("a0", sym)
            return
        if isinstance(expr, IndexExpr):
            self.gen_index_addr_push(expr)
            self.pop("t0")
            self.emit("lw a0, 0(t0)")
            return
        if isinstance(expr, UnaryExpr):
            self.gen_expr(expr.operand)
            if expr.op == "-":
                self.emit("sub a0, zero, a0")
            elif expr.op == "~":
                self.emit("not a0, a0")
            elif expr.op == "!":
                self.emit("xori a0, a0, 1")
            else:
                raise CodegenError(f"unknown unary op {expr.op}", expr.line, expr.col)
            return
        if isinstance(expr, BinaryExpr):
            op = expr.op
            if op == "&&":
                false_l = self.new_label(".Landf_")
                end_l = self.new_label(".Lande_")
                self.gen_expr(expr.left)
                self.emit(f"beq a0, zero, {false_l}")
                self.gen_expr(expr.right)
                self.emit(f"beq a0, zero, {false_l}")
                self.emit_li("a0", 1)
                self.emit(f"j {end_l}")
                self.label(false_l)
                self.emit_li("a0", 0)
                self.label(end_l)
                return
            if op == "||":
                true_l = self.new_label(".Lort_")
                end_l = self.new_label(".Lore_")
                self.gen_expr(expr.left)
                self.emit(f"bne a0, zero, {true_l}")
                self.gen_expr(expr.right)
                self.emit(f"bne a0, zero, {true_l}")
                self.emit_li("a0", 0)
                self.emit(f"j {end_l}")
                self.label(true_l)
                self.emit_li("a0", 1)
                self.label(end_l)
                return
            self.gen_expr(expr.left)
            self.push()
            self.gen_expr(expr.right)
            self.pop("a1")
            if op == "+":
                self.emit("add a0, a1, a0")
            elif op == "-":
                self.emit("sub a0, a1, a0")
            elif op == "*":
                self.emit("mul a0, a1, a0")
            elif op == "/":
                self.emit("div a0, a1, a0")
            elif op == "%":
                self.emit("mod a0, a1, a0")
            elif op == "&":
                self.emit("and a0, a1, a0")
            elif op == "|":
                self.emit("or a0, a1, a0")
            elif op == "^":
                self.emit("xor a0, a1, a0")
            elif op == "<<":
                self.emit("shl a0, a1, a0")
            elif op == ">>":
                self.emit("sar a0, a1, a0")
            elif op == "<":
                self.emit("slt a0, a1, a0")
            elif op == "<=":
                self.emit("slt a0, a0, a1")
                self.emit("xori a0, a0, 1")
            elif op == ">":
                self.emit("slt a0, a0, a1")
            elif op == ">=":
                self.emit("slt a0, a1, a0")
                self.emit("xori a0, a0, 1")
            elif op == "==":
                self.emit("xor a0, a1, a0")
                self.emit("sltu a0, zero, a0")
                self.emit("xori a0, a0, 1")
            elif op == "!=":
                self.emit("xor a0, a1, a0")
                self.emit("sltu a0, zero, a0")
            else:
                raise CodegenError(f"unknown operator {op}", expr.line, expr.col)
            return
        if isinstance(expr, CallExpr):
            self.gen_call(expr)
            return
        raise CodegenError(f"unsupported expression {type(expr).__name__}", getattr(expr, "line", 0))

    def gen_call(self, expr: CallExpr) -> None:
        name = expr.name
        if name == "addr":
            arg = expr.args[0]
            sym: VariableSymbol = arg.symbol
            self.emit_var_base("a0", sym)
            return
        if name == "read32":
            self.gen_expr(expr.args[0])
            self.emit("lw a0, 0(a0)")
            return
        if name == "write32":
            self.gen_expr(expr.args[0])
            self.push()
            self.gen_expr(expr.args[1])
            self.pop("t0")
            self.emit("sw a0, 0(t0)")
            self.emit("movi a0, 0")
            return
        if name == "read8":
            self.gen_expr(expr.args[0])
            self.emit("lbu a0, 0(a0)")
            return
        if name == "write8":
            self.gen_expr(expr.args[0])
            self.push()
            self.gen_expr(expr.args[1])
            self.pop("t0")
            self.emit("sb a0, 0(t0)")
            self.emit("movi a0, 0")
            return
        if name in ("raw", "as_ptr"):
            self.gen_expr(expr.args[0])
            return
        if name == "exit":
            self.gen_expr(expr.args[0])
            self.emit("exit a0")
            self.emit("movi a0, 0")
            return
        if name == "trap":
            self.gen_expr(expr.args[0])
            self.emit("ebreak 0xBA")
            return
        if name == "call_ptr":
            self.gen_expr(expr.args[0])
            self.emit("jalr lr, a0, 0")
            return
        if name == "fnptr":
            self.emit(f"la a0, fn_{expr.fn_name}")
            return
        if name == "syscall":
            # ABI: a7 = number, a0..a3 = arguments, return in a0.
            for arg in expr.args:
                self.gen_expr(arg)
                self.push()
            targets = ("a7", "a0", "a1", "a2", "a3")
            for index in range(4, -1, -1):
                self.pop(targets[index])
            self.emit("syscall 0")
            return
        if name == "csrr":
            self.emit(f"csrr a0, {expr.csr_value}")
            return
        if name == "csrw":
            self.gen_expr(expr.args[1])
            self.emit(f"csrw {expr.csr_value}, a0")
            self.emit("movi a0, 0")
            return
        if name == "trap_return":
            self.emit("iret")
            return
        # User-defined function.
        fn = self.info.functions[name]
        for arg in expr.args:
            self.gen_expr(arg)
            self.push()
        # Pop arguments in reverse order into a0..a7.
        for index in range(len(expr.args) - 1, -1, -1):
            self.pop(f"a{index}")
        self.emit(f"call fn_{name}")
