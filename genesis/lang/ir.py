"""Three-address intermediate representation with explicit control-flow graph.

The IR backend is used for optimization level 2 and above.  Values live in
virtual registers; scalar locals and parameters that never have their address
taken are promoted to virtual registers, while arrays and address-taken values
stay in the stack frame.  Basic blocks and terminators form a CFG that drives
liveness analysis in ``regalloc.py``.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

from .ast import *  # noqa: F401,F403
from .sema import Analysis, FnInfo, VariableSymbol


class IRError(ValueError):
    def __init__(self, message: str, line: int = 0, col: int = 0):
        self.message = message
        self.line = line
        self.col = col
        super().__init__(message)


@dataclass(frozen=True)
class Imm:
    """A 32-bit constant operand."""

    value: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "value", int(self.value) & 0xFFFFFFFF)


Operand = int | Imm


def _regs(*operands: Operand | None) -> list[int]:
    return [op for op in operands if isinstance(op, int)]


# ---- instructions --------------------------------------------------------
class Instr:
    def uses(self) -> list[int]:
        return []

    def defs(self) -> list[int]:
        return []


@dataclass
class Const(Instr):
    dst: int
    value: int

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class Copy(Instr):
    dst: int
    src: Operand

    def uses(self) -> list[int]:
        return _regs(self.src)

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class Unary(Instr):
    dst: int
    op: str
    src: Operand

    def uses(self) -> list[int]:
        return _regs(self.src)

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class Binary(Instr):
    dst: int
    op: str
    left: Operand
    right: Operand

    def uses(self) -> list[int]:
        return _regs(self.left, self.right)

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class LoadFrame(Instr):
    dst: int
    offset: int  # address is fp - offset

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class StoreFrame(Instr):
    offset: int
    src: Operand

    def uses(self) -> list[int]:
        return _regs(self.src)


@dataclass
class ZeroFrame(Instr):
    offset: int
    length: int  # number of 32-bit words


@dataclass
class FrameAddr(Instr):
    dst: int
    offset: int

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class LoadGlobal(Instr):
    dst: int
    name: str

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class StoreGlobal(Instr):
    name: str
    src: Operand

    def uses(self) -> list[int]:
        return _regs(self.src)


@dataclass
class GlobalAddr(Instr):
    dst: int
    name: str

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class LabelAddr(Instr):
    dst: int
    label: str

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class Load(Instr):
    dst: int
    addr: Operand

    def uses(self) -> list[int]:
        return _regs(self.addr)

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class Store(Instr):
    addr: Operand
    src: Operand

    def uses(self) -> list[int]:
        return _regs(self.addr, self.src)


@dataclass
class LoadByte(Instr):
    dst: int
    addr: Operand

    def uses(self) -> list[int]:
        return _regs(self.addr)

    def defs(self) -> list[int]:
        return [self.dst]


@dataclass
class StoreByte(Instr):
    addr: Operand
    src: Operand

    def uses(self) -> list[int]:
        return _regs(self.addr, self.src)


@dataclass
class BoundsCheck(Instr):
    index: Operand
    length: int

    def uses(self) -> list[int]:
        return _regs(self.index)


@dataclass
class Call(Instr):
    dst: int | None
    name: str
    args: list[Operand]

    def uses(self) -> list[int]:
        regs: list[int] = []
        for arg in self.args:
            regs.extend(_regs(arg))
        return regs

    def defs(self) -> list[int]:
        return [] if self.dst is None else [self.dst]


@dataclass
class CallIndirect(Instr):
    dst: int | None
    target: Operand

    def uses(self) -> list[int]:
        return _regs(self.target)

    def defs(self) -> list[int]:
        return [] if self.dst is None else [self.dst]


@dataclass
class Exit(Instr):
    src: Operand

    def uses(self) -> list[int]:
        return _regs(self.src)


@dataclass
class Trap(Instr):
    src: Operand

    def uses(self) -> list[int]:
        return _regs(self.src)


@dataclass
class Param(Instr):
    dst: int
    index: int

    def defs(self) -> list[int]:
        return [self.dst]


# ---- terminators ---------------------------------------------------------
class Term:
    def uses(self) -> list[int]:
        return []

    def defs(self) -> list[int]:
        return []

    def targets(self) -> list[int]:
        return []


@dataclass
class Jump(Term):
    target: int

    def targets(self) -> list[int]:
        return [self.target]


@dataclass
class Branch(Term):
    cond: Operand
    true_block: int
    false_block: int

    def uses(self) -> list[int]:
        return _regs(self.cond)

    def targets(self) -> list[int]:
        return [self.true_block, self.false_block]


@dataclass
class BranchCmp(Term):
    op: str
    left: Operand
    right: Operand
    true_block: int
    false_block: int

    def uses(self) -> list[int]:
        return _regs(self.left, self.right)

    def targets(self) -> list[int]:
        return [self.true_block, self.false_block]


@dataclass
class Return(Term):
    src: Operand | None = None

    def uses(self) -> list[int]:
        return _regs(self.src)


# ---- CFG containers ------------------------------------------------------
@dataclass
class BasicBlock:
    id: int
    label: str
    instrs: list[Instr] = field(default_factory=list)
    term: Term | None = None
    succ: list[int] = field(default_factory=list)
    pred: list[int] = field(default_factory=list)


@dataclass
class IRFunction:
    name: str
    return_type: TypeSpec
    blocks: list[BasicBlock]
    vreg_count: int
    frame_size: int


@dataclass
class IRProgram:
    functions: list[IRFunction]


@dataclass
class Liveness:
    live_in: dict[int, set[int]]
    live_out: dict[int, set[int]]
    use: dict[int, set[int]]
    defset: dict[int, set[int]]


def compute_cfg(fn: IRFunction) -> None:
    """Attach successor/predecessor lists to every block from its terminator."""
    by_id = {block.id: block for block in fn.blocks}
    for block in fn.blocks:
        block.succ = list(block.term.targets()) if block.term is not None else []
        block.pred = []
    for block in fn.blocks:
        for succ in block.succ:
            if succ not in by_id:
                raise IRError(f"block {block.id} targets missing block {succ}")
            by_id[succ].pred.append(block.id)


def compute_liveness(fn: IRFunction) -> Liveness:
    """Classic iterative liveness over the CFG (non-SSA virtual registers)."""
    compute_cfg(fn)
    use: dict[int, set[int]] = {}
    defset: dict[int, set[int]] = {}
    for block in fn.blocks:
        block_use: set[int] = set()
        block_def: set[int] = set()
        seq: list[Any] = list(block.instrs)
        if block.term is not None:
            seq.append(block.term)
        for item in seq:
            for reg in item.uses():
                if reg not in block_def:
                    block_use.add(reg)
            for reg in item.defs():
                block_def.add(reg)
        use[block.id] = block_use
        defset[block.id] = block_def

    live_in = {block.id: set() for block in fn.blocks}
    live_out = {block.id: set() for block in fn.blocks}
    changed = True
    while changed:
        changed = False
        for block in reversed(fn.blocks):
            out: set[int] = set()
            for succ in block.succ:
                out |= live_in[succ]
            inn = use[block.id] | (out - defset[block.id])
            if out != live_out[block.id] or inn != live_in[block.id]:
                live_out[block.id] = out
                live_in[block.id] = inn
                changed = True
    return Liveness(live_in, live_out, use, defset)


# ---- AST -> IR builder ---------------------------------------------------
def _collect_address_taken(node: Any) -> set[VariableSymbol]:
    taken: set[VariableSymbol] = set()

    def visit(obj: Any) -> None:
        if isinstance(obj, CallExpr) and obj.name == "addr" and obj.args and isinstance(obj.args[0], VarExpr):
            sym = getattr(obj.args[0], "symbol", None)
            if sym is not None:
                taken.add(sym)
        if isinstance(obj, Node):
            for f in fields(obj):
                visit(getattr(obj, f.name))
        elif isinstance(obj, (list, tuple)):
            for item in obj:
                visit(item)

    visit(node)
    return taken


def _remap_term(term: Term, mapping: dict[int, int]) -> None:
    if isinstance(term, Jump):
        term.target = mapping[term.target]
    elif isinstance(term, Branch):
        term.true_block = mapping[term.true_block]
        term.false_block = mapping[term.false_block]
    elif isinstance(term, BranchCmp):
        term.true_block = mapping[term.true_block]
        term.false_block = mapping[term.false_block]


class IRBuilder:
    def __init__(self, info: Analysis):
        self.info = info
        self.fn: FnInfo | None = None
        self.blocks: list[BasicBlock] = []
        self.current: BasicBlock | None = None
        self.next_vreg = 0
        self.var_regs: dict[VariableSymbol, int] = {}
        self.address_taken: set[VariableSymbol] = set()
        self.loop_stack: list[tuple[int, int]] = []

    def build(self) -> IRProgram:
        functions: list[IRFunction] = []
        for decl in self.info.program.decls:
            if isinstance(decl, FnDecl):
                functions.append(self._build_function(decl))
        return IRProgram(functions)

    def _build_function(self, decl: FnDecl) -> IRFunction:
        fn = self.info.functions[decl.name]
        self.fn = fn
        self.blocks = []
        self.current = None
        self.next_vreg = 0
        self.var_regs = {}
        self.address_taken = _collect_address_taken(decl.body)
        self.loop_stack = []
        entry = self.new_block("entry")
        self.set_block(entry)

        for index, sym in enumerate(fn.params):
            pv = self.new_vreg()
            self.emit(Param(pv, index))
            if sym.type.is_array or sym in self.address_taken:
                self.emit(StoreFrame(sym.offset, pv))
            else:
                self.var_regs[sym] = pv

        self._gen_block(decl.body)
        if self.current is not None and self.current.term is None:
            self.terminate(Return(None if fn.return_type == VOID else Imm(0)))
        blocks = self._prune_unreachable()
        irfn = IRFunction(fn.name, fn.return_type, blocks, self.next_vreg, fn.frame_size)
        compute_cfg(irfn)
        return irfn

    # ---- block/emission helpers -------------------------------------
    def new_block(self, prefix: str = "b") -> BasicBlock:
        bid = len(self.blocks)
        label = f".L{self.fn.name}_{prefix}_{bid}" if self.fn is not None else f".Lb{bid}"
        block = BasicBlock(bid, label)
        self.blocks.append(block)
        return block

    def set_block(self, block: BasicBlock) -> None:
        self.current = block

    def new_vreg(self) -> int:
        v = self.next_vreg
        self.next_vreg += 1
        return v

    def emit(self, instr: Instr) -> None:
        if self.current is None:
            self.set_block(self.new_block())
        if self.current.term is not None:
            self.set_block(self.new_block("dead"))
        self.current.instrs.append(instr)

    def terminate(self, term: Term) -> None:
        if self.current is None:
            self.set_block(self.new_block())
        if self.current.term is not None:
            self.set_block(self.new_block("dead"))
        self.current.term = term

    def _prune_unreachable(self) -> list[BasicBlock]:
        by_id = {block.id: block for block in self.blocks}
        reachable: set[int] = set()
        stack = [self.blocks[0].id]
        while stack:
            bid = stack.pop()
            if bid in reachable:
                continue
            reachable.add(bid)
            block = by_id[bid]
            if block.term is not None:
                for target in block.term.targets():
                    if target not in reachable:
                        stack.append(target)
        kept = [block for block in self.blocks if block.id in reachable]
        mapping = {block.id: new_id for new_id, block in enumerate(kept)}
        for new_id, block in enumerate(kept):
            block.id = new_id
            if block.term is not None:
                _remap_term(block.term, mapping)
        return kept

    # ---- expressions -------------------------------------------------
    def _copy_into(self, target: int, operand: Operand) -> int:
        if isinstance(operand, Imm):
            self.emit(Const(target, operand.value))
        elif operand != target:
            self.emit(Copy(target, operand))
        return target

    def _ensure_var_reg(self, sym: VariableSymbol) -> int | None:
        """Promote an address-not-taken scalar local/for variable to a vreg."""
        if sym in self.var_regs:
            return self.var_regs[sym]
        if sym.kind == "global" or sym.type.is_array or sym in self.address_taken:
            return None
        if sym.kind not in ("local", "forvar"):
            return None
        vreg = self.new_vreg()
        self.var_regs[sym] = vreg
        return vreg

    def _read_var(self, sym: VariableSymbol) -> Operand:
        if sym in self.var_regs:
            return self.var_regs[sym]
        dst = self.new_vreg()
        if sym.kind == "global":
            self.emit(LoadGlobal(dst, sym.name))
        else:
            self.emit(LoadFrame(dst, sym.offset))
        return dst

    def _assign_var(self, sym: VariableSymbol, operand: Operand) -> None:
        if sym in self.var_regs:
            self._copy_into(self.var_regs[sym], operand)
        elif sym.kind == "global":
            self.emit(StoreGlobal(sym.name, operand))
        else:
            self.emit(StoreFrame(sym.offset, operand))

    def _array_base(self, sym: VariableSymbol) -> int:
        dst = self.new_vreg()
        if sym.kind == "global":
            self.emit(GlobalAddr(dst, sym.name))
        else:
            self.emit(FrameAddr(dst, sym.offset))
        return dst

    def _index_addr(self, sym: VariableSymbol, index_expr: Any) -> int:
        base = self._array_base(sym)
        idx = self.gen_expr(index_expr)
        length = sym.type.length or 0
        self.emit(BoundsCheck(idx, length))
        if isinstance(idx, Imm):
            offset_value = (idx.value * 4) & 0xFFFFFFFF
            if offset_value == 0:
                return base
            offset: Operand = Imm(offset_value)
        else:
            off = self.new_vreg()
            self.emit(Binary(off, "<<", idx, Imm(2)))
            offset = off
        addr = self.new_vreg()
        self.emit(Binary(addr, "+", base, offset))
        return addr

    def gen_expr(self, expr: Any, target: int | None = None, want_result: bool = True) -> Operand:
        cv = getattr(expr, "const_value", None)
        if cv is not None and (not isinstance(expr, VarExpr) or getattr(expr, "is_const", False)):
            if target is not None:
                self.emit(Const(target, int(cv) & 0xFFFFFFFF))
                return target
            return Imm(int(cv))
        if isinstance(expr, StringLit):
            dst = target if target is not None else self.new_vreg()
            self.emit(LabelAddr(dst, expr.label))  # type: ignore[attr-defined]
            return dst
        if isinstance(expr, VarExpr):
            sym: VariableSymbol = expr.symbol
            if sym in self.var_regs:
                src = self.var_regs[sym]
                if target is not None:
                    return self._copy_into(target, src)
                return src
            if target is None:
                target = self.new_vreg()
            if sym.kind == "global":
                self.emit(LoadGlobal(target, sym.name))
            else:
                self.emit(LoadFrame(target, sym.offset))
            return target
        if isinstance(expr, IndexExpr):
            sym = expr.symbol
            addr = self._index_addr(sym, expr.index)
            dst = target if target is not None else self.new_vreg()
            self.emit(Load(dst, addr))
            return dst
        if isinstance(expr, UnaryExpr):
            operand = self.gen_expr(expr.operand)
            dst = target if target is not None else self.new_vreg()
            self.emit(Unary(dst, expr.op, operand))
            return dst
        if isinstance(expr, BinaryExpr):
            if expr.op in ("&&", "||"):
                result = target if target is not None else self.new_vreg()
                true_b = self.new_block("logic_true")
                false_b = self.new_block("logic_false")
                end_b = self.new_block("logic_end")
                self.emit_cond_branch(expr, true_b.id, false_b.id)
                self.set_block(true_b)
                self.emit(Const(result, 1))
                self.terminate(Jump(end_b.id))
                self.set_block(false_b)
                self.emit(Const(result, 0))
                self.terminate(Jump(end_b.id))
                self.set_block(end_b)
                return result
            left = self.gen_expr(expr.left)
            right = self.gen_expr(expr.right)
            dst = target if target is not None else self.new_vreg()
            self.emit(Binary(dst, expr.op, left, right))
            return dst
        if isinstance(expr, CallExpr):
            return self._gen_call(expr, target, want_result)
        raise IRError(f"unsupported expression {type(expr).__name__}",
                      getattr(expr, "line", 0), getattr(expr, "col", 0))

    def _gen_call(self, expr: CallExpr, target: int | None, want_result: bool) -> Operand:
        name = expr.name
        if name == "addr":
            arg = expr.args[0]
            sym: VariableSymbol = arg.symbol  # type: ignore[attr-defined]
            dst = target if target is not None else self.new_vreg()
            if sym.kind == "global":
                self.emit(GlobalAddr(dst, sym.name))
            else:
                self.emit(FrameAddr(dst, sym.offset))
            return dst
        if name in ("raw", "as_ptr"):
            inner = self.gen_expr(expr.args[0])
            if target is not None:
                return self._copy_into(target, inner)
            return inner
        if name == "read32":
            addr = self.gen_expr(expr.args[0])
            dst = target if target is not None else self.new_vreg()
            self.emit(Load(dst, addr))
            return dst
        if name == "read8":
            addr = self.gen_expr(expr.args[0])
            dst = target if target is not None else self.new_vreg()
            self.emit(LoadByte(dst, addr))
            return dst
        if name == "write32":
            addr = self.gen_expr(expr.args[0])
            val = self.gen_expr(expr.args[1])
            self.emit(Store(addr, val))
            if target is not None:
                self.emit(Const(target, 0))
            return Imm(0)
        if name == "write8":
            addr = self.gen_expr(expr.args[0])
            val = self.gen_expr(expr.args[1])
            self.emit(StoreByte(addr, val))
            if target is not None:
                self.emit(Const(target, 0))
            return Imm(0)
        if name == "exit":
            val = self.gen_expr(expr.args[0])
            self.emit(Exit(val))
            if target is not None:
                self.emit(Const(target, 0))
            return Imm(0)
        if name == "trap":
            val = self.gen_expr(expr.args[0])
            self.emit(Trap(val))
            if target is not None:
                self.emit(Const(target, 0))
            return Imm(0)
        if name == "call_ptr":
            ptr = self.gen_expr(expr.args[0])
            dst = target if target is not None else (self.new_vreg() if want_result else None)
            self.emit(CallIndirect(dst, ptr))
            return dst if dst is not None else Imm(0)
        if name == "fnptr":
            dst = target if target is not None else self.new_vreg()
            self.emit(LabelAddr(dst, f"fn_{expr.fn_name}"))
            return dst
        if name == "syscall":
            args = [self.gen_expr(arg) for arg in expr.args]
            dst = target if target is not None else (self.new_vreg() if want_result else None)
            self.emit(Call(dst, "$syscall", args))
            return dst if dst is not None else Imm(0)
        if name == "csrr":
            dst = target if target is not None else (self.new_vreg() if want_result else None)
            self.emit(Call(dst, "$csrr", [Imm(expr.csr_value)]))
            return dst if dst is not None else Imm(0)
        if name == "csrw":
            value = self.gen_expr(expr.args[1])
            self.emit(Call(None, "$csrw", [Imm(expr.csr_value), value]))
            if target is not None:
                self.emit(Const(target, 0))
            return Imm(0)
        if name == "trap_return":
            self.emit(Call(None, "$trap_return", []))
            if target is not None:
                self.emit(Const(target, 0))
            return Imm(0)
        fn = self.info.functions[name]
        args = [self.gen_expr(arg) for arg in expr.args]
        if target is not None:
            dst = target
        elif want_result and fn.return_type != VOID:
            dst = self.new_vreg()
        else:
            dst = None
        self.emit(Call(dst, name, args))
        return dst if dst is not None else Imm(0)

    # ---- conditions and statements -----------------------------------
    def emit_cond_branch(self, expr: Any, true_block: int, false_block: int) -> None:
        cv = getattr(expr, "const_value", None)
        if cv is not None and (not isinstance(expr, VarExpr) or getattr(expr, "is_const", False)):
            self.terminate(Jump(true_block if int(cv) else false_block))
            return
        if isinstance(expr, UnaryExpr) and expr.op == "!":
            self.emit_cond_branch(expr.operand, false_block, true_block)
            return
        if isinstance(expr, BinaryExpr) and expr.op in ("==", "!=", "<", "<=", ">", ">="):
            left = self.gen_expr(expr.left)
            right = self.gen_expr(expr.right)
            self.terminate(BranchCmp(expr.op, left, right, true_block, false_block))
            return
        if isinstance(expr, BinaryExpr) and expr.op == "&&":
            rhs_b = self.new_block("and_rhs")
            self.emit_cond_branch(expr.left, rhs_b.id, false_block)
            self.set_block(rhs_b)
            self.emit_cond_branch(expr.right, true_block, false_block)
            return
        if isinstance(expr, BinaryExpr) and expr.op == "||":
            rhs_b = self.new_block("or_rhs")
            self.emit_cond_branch(expr.left, true_block, rhs_b.id)
            self.set_block(rhs_b)
            self.emit_cond_branch(expr.right, true_block, false_block)
            return
        cond = self.gen_expr(expr)
        self.terminate(Branch(cond, true_block, false_block))

    def _gen_block(self, block: Block) -> None:
        for stmt in block.statements:
            self.gen_stmt(stmt)

    def _compound_op(self, op: str) -> str:
        mapping = {"+=": "+", "-=": "-", "*=": "*", "/=": "/", "%=": "%",
                   "&=": "&", "|=": "|", "^=": "^", "<<=": "<<", ">>=": ">>"}
        if op not in mapping:
            raise IRError(f"unsupported compound assignment {op}")
        return mapping[op]

    def gen_stmt(self, stmt: Any) -> None:
        if isinstance(stmt, Block):
            self._gen_block(stmt)
            return
        if isinstance(stmt, LetStmt):
            sym: VariableSymbol = stmt.symbol
            if sym.type.is_array:
                length = sym.type.length or 0
                if isinstance(stmt.init, ArrayLit):
                    for i, el in enumerate(stmt.init.elements):
                        val = self.gen_expr(el)
                        self.emit(StoreFrame(sym.offset - i * 4, val))
                else:
                    self.emit(ZeroFrame(sym.offset, length))
                return
            target = self._ensure_var_reg(sym)
            if target is not None:
                if stmt.init is None:
                    self.emit(Const(target, 0))
                else:
                    self.gen_expr(stmt.init, target=target)
            else:
                val = Imm(0) if stmt.init is None else self.gen_expr(stmt.init)
                self.emit(StoreFrame(sym.offset, val))
            return
        if isinstance(stmt, AssignStmt):
            target_expr = stmt.target
            if isinstance(target_expr, VarExpr):
                sym = target_expr.symbol
                if sym in self.var_regs:
                    v = self.var_regs[sym]
                    if stmt.op == "=":
                        self.gen_expr(stmt.value, target=v)
                    else:
                        rhs = self.gen_expr(stmt.value)
                        self.emit(Binary(v, self._compound_op(stmt.op), v, rhs))
                elif sym.kind == "global":
                    if stmt.op == "=":
                        val = self.gen_expr(stmt.value)
                        self.emit(StoreGlobal(sym.name, val))
                    else:
                        old = self.new_vreg()
                        self.emit(LoadGlobal(old, sym.name))
                        rhs = self.gen_expr(stmt.value)
                        self.emit(Binary(old, self._compound_op(stmt.op), old, rhs))
                        self.emit(StoreGlobal(sym.name, old))
                else:
                    if stmt.op == "=":
                        val = self.gen_expr(stmt.value)
                        self.emit(StoreFrame(sym.offset, val))
                    else:
                        old = self.new_vreg()
                        self.emit(LoadFrame(old, sym.offset))
                        rhs = self.gen_expr(stmt.value)
                        self.emit(Binary(old, self._compound_op(stmt.op), old, rhs))
                        self.emit(StoreFrame(sym.offset, old))
                return
            if isinstance(target_expr, IndexExpr):
                sym = target_expr.symbol
                addr = self._index_addr(sym, target_expr.index)
                if stmt.op == "=":
                    val = self.gen_expr(stmt.value)
                    self.emit(Store(addr, val))
                else:
                    old = self.new_vreg()
                    self.emit(Load(old, addr))
                    rhs = self.gen_expr(stmt.value)
                    self.emit(Binary(old, self._compound_op(stmt.op), old, rhs))
                    self.emit(Store(addr, old))
                return
            raise IRError("invalid assignment target", getattr(target_expr, "line", 0))
        if isinstance(stmt, ExprStmt):
            if isinstance(stmt.expr, CallExpr):
                self.gen_expr(stmt.expr, target=None, want_result=False)
            else:
                self.gen_expr(stmt.expr)
            return
        if isinstance(stmt, IfStmt):
            then_b = self.new_block("then")
            else_b = self.new_block("else")
            end_b = self.new_block("end")
            self.emit_cond_branch(stmt.cond, then_b.id, else_b.id)
            self.set_block(then_b)
            self._gen_block(stmt.then_block)
            if self.current is not None and self.current.term is None:
                self.terminate(Jump(end_b.id))
            self.set_block(else_b)
            if stmt.else_block is not None:
                self._gen_block(stmt.else_block)
            if self.current is not None and self.current.term is None:
                self.terminate(Jump(end_b.id))
            self.set_block(end_b)
            return
        if isinstance(stmt, WhileStmt):
            cond_b = self.new_block("while_cond")
            body_b = self.new_block("while_body")
            end_b = self.new_block("while_end")
            self.terminate(Jump(cond_b.id))
            self.set_block(cond_b)
            self.emit_cond_branch(stmt.cond, body_b.id, end_b.id)
            self.set_block(body_b)
            self.loop_stack.append((end_b.id, cond_b.id))
            self._gen_block(stmt.body)
            self.loop_stack.pop()
            if self.current is not None and self.current.term is None:
                self.terminate(Jump(cond_b.id))
            self.set_block(end_b)
            return
        if isinstance(stmt, ForStmt):
            var_sym: VariableSymbol = stmt.var_sym  # type: ignore[attr-defined]
            end_sym: VariableSymbol = stmt.end_sym  # type: ignore[attr-defined]
            self._ensure_var_reg(var_sym)
            self._ensure_var_reg(end_sym)
            self._assign_var(var_sym, self.gen_expr(stmt.start))
            self._assign_var(end_sym, self.gen_expr(stmt.end))
            cond_b = self.new_block("for_cond")
            body_b = self.new_block("for_body")
            step_b = self.new_block("for_step")
            end_b = self.new_block("for_end")
            self.terminate(Jump(cond_b.id))
            self.set_block(cond_b)
            var_op = self._read_var(var_sym)
            end_op = self._read_var(end_sym)
            cmp_op = "<=" if stmt.inclusive else "<"
            self.terminate(BranchCmp(cmp_op, var_op, end_op, body_b.id, end_b.id))
            self.set_block(body_b)
            self.loop_stack.append((end_b.id, step_b.id))
            self._gen_block(stmt.body)
            self.loop_stack.pop()
            if self.current is not None and self.current.term is None:
                self.terminate(Jump(step_b.id))
            self.set_block(step_b)
            if var_sym in self.var_regs:
                v = self.var_regs[var_sym]
                self.emit(Binary(v, "+", v, Imm(1)))
            else:
                old = self.new_vreg()
                self.emit(LoadFrame(old, var_sym.offset))
                self.emit(Binary(old, "+", old, Imm(1)))
                self.emit(StoreFrame(var_sym.offset, old))
            self.terminate(Jump(cond_b.id))
            self.set_block(end_b)
            return
        if isinstance(stmt, ReturnStmt):
            if stmt.value is None:
                self.terminate(Return(None))
            else:
                self.terminate(Return(self.gen_expr(stmt.value)))
            return
        if isinstance(stmt, (BreakStmt, ContinueStmt)):
            if not self.loop_stack:
                raise IRError(f"{type(stmt).__name__.lower()} outside loop", stmt.line, stmt.col)
            target = self.loop_stack[-1][0 if isinstance(stmt, BreakStmt) else 1]
            self.terminate(Jump(target))
            return
        raise IRError(f"unsupported statement {type(stmt).__name__}",
                      getattr(stmt, "line", 0), getattr(stmt, "col", 0))


def build_ir(info: Analysis) -> IRProgram:
    return IRBuilder(info).build()
