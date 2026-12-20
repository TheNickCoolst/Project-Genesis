"""Conservative IR optimization passes for O3.

The passes run after IR construction and before linear-scan register
allocation.  They preserve observable behavior: calls, memory accesses,
bounds checks, traps and exits are never removed; division/modulo by an
unknown or zero divisor is never folded or eliminated.
"""
from __future__ import annotations

from dataclasses import dataclass

from .constfold import compare_const, fold_binary, fold_unary
from .ir import (
    Binary, BoundsCheck, Branch, BranchCmp, Call, CallIndirect, Const, Copy,
    Exit, FrameAddr, GlobalAddr, IRFunction, IRProgram, Imm, Jump, LabelAddr,
    Load, LoadByte, LoadFrame, LoadGlobal, Param, Return, Store, StoreByte,
    StoreFrame, StoreGlobal, Trap, Unary, ZeroFrame, compute_cfg,
    compute_liveness,
)


@dataclass
class IROptStats:
    folded: int = 0
    identities: int = 0
    propagated: int = 0
    dead_removed: int = 0
    blocks_removed: int = 0
    jumps_threaded: int = 0
    rounds: int = 0


def _is_zero(op: object) -> bool:
    return isinstance(op, Imm) and op.value == 0


def _is_one(op: object) -> bool:
    return isinstance(op, Imm) and op.value == 1


def _as_value(op: object) -> int | None:
    return op.value if isinstance(op, Imm) else None


def _copy_or_const(dst: int, op: object):
    if isinstance(op, Imm):
        return Const(dst, op.value)
    return Copy(dst, op)  # type: ignore[arg-type]


def _fold_instruction(instr, stats: IROptStats):
    """Return a replacement (or the same object) for one instruction."""
    if isinstance(instr, Binary):
        dst, op, left, right = instr.dst, instr.op, instr.left, instr.right
        lv, rv = _as_value(left), _as_value(right)
        if lv is not None and rv is not None:
            folded = fold_binary(op, lv, rv)
            if folded is not None:
                stats.folded += 1
                return Const(dst, folded)
        if isinstance(left, int) and left == right:
            if op == "-":
                stats.identities += 1
                return Const(dst, 0)
            if op in ("&", "|", "^", "==", "!=", "<", "<=", ">", ">="):
                stats.identities += 1
                if op in ("&", "|"):
                    return Copy(dst, left)
                if op == "^":
                    return Const(dst, 0)
                return Const(dst, 1 if op in ("==", "<=", ">=") else 0)
        # Identities with immediate operands (both Imms were folded above).
        if op in ("/", "%") and _is_one(right):
            stats.identities += 1
            if op == "/":
                return _copy_or_const(dst, left)
            return Const(dst, 0)
        if op == "+":
            if _is_zero(right):
                stats.identities += 1
                return _copy_or_const(dst, left)
            if _is_zero(left):
                stats.identities += 1
                return _copy_or_const(dst, right)
        elif op == "-":
            if _is_zero(right):
                stats.identities += 1
                return _copy_or_const(dst, left)
            if _is_zero(left) and isinstance(right, (int, Imm)):
                stats.identities += 1
                return Unary(dst, "-", right)
        elif op == "*":
            if _is_one(right):
                stats.identities += 1
                return _copy_or_const(dst, left)
            if _is_one(left):
                stats.identities += 1
                return _copy_or_const(dst, right)
            if _is_zero(left) or _is_zero(right):
                stats.identities += 1
                return Const(dst, 0)
        elif op == "&":
            if _is_zero(left) or _is_zero(right):
                stats.identities += 1
                return Const(dst, 0)
            if isinstance(right, Imm) and right.value == 0xFFFFFFFF:
                stats.identities += 1
                return _copy_or_const(dst, left)
            if isinstance(left, Imm) and left.value == 0xFFFFFFFF:
                stats.identities += 1
                return _copy_or_const(dst, right)
        elif op in ("|", "^"):
            if _is_zero(right):
                stats.identities += 1
                return _copy_or_const(dst, left)
            if _is_zero(left):
                stats.identities += 1
                return _copy_or_const(dst, right)
        elif op in ("<<", ">>"):
            if _is_zero(right):
                stats.identities += 1
                return _copy_or_const(dst, left)
        return instr
    if isinstance(instr, Unary):
        if isinstance(instr.src, Imm):
            folded = fold_unary(instr.op, instr.src.value)
            if folded is None:
                return instr
            stats.folded += 1
            return Const(instr.dst, folded)
        return instr
    return instr


def _remap_term(term, mapping: dict[int, int]) -> None:
    if isinstance(term, Jump):
        term.target = mapping[term.target]
    elif isinstance(term, Branch):
        term.true_block = mapping[term.true_block]
        term.false_block = mapping[term.false_block]
    elif isinstance(term, BranchCmp):
        term.true_block = mapping[term.true_block]
        term.false_block = mapping[term.false_block]


def _fold_terms(fn: IRFunction, stats: IROptStats) -> bool:
    changed = False
    for block in fn.blocks:
        term = block.term
        if isinstance(term, Branch):
            if isinstance(term.cond, Imm):
                stats.folded += 1
                block.term = Jump(term.true_block if term.cond.value != 0 else term.false_block)
                changed = True
            elif term.true_block == term.false_block:
                stats.identities += 1
                block.term = Jump(term.true_block)
                changed = True
        elif isinstance(term, BranchCmp):
            if term.true_block == term.false_block:
                stats.identities += 1
                block.term = Jump(term.true_block)
                changed = True
                continue
            lv, rv = _as_value(term.left), _as_value(term.right)
            if lv is not None and rv is not None:
                stats.folded += 1
                chosen = term.true_block if compare_const(term.op, lv, rv) else term.false_block
                block.term = Jump(chosen)
                changed = True
            elif isinstance(term.left, int) and term.left == term.right:
                stats.identities += 1
                truth = term.op in ("==", "<=", ">=")
                block.term = Jump(term.true_block if truth else term.false_block)
                changed = True
    return changed


def _fold_function(fn: IRFunction, stats: IROptStats) -> bool:
    changed = False
    for block in fn.blocks:
        out = []
        for instr in block.instrs:
            new_instr = _fold_instruction(instr, stats)
            if isinstance(new_instr, Copy) and isinstance(new_instr.src, int) and new_instr.src == new_instr.dst:
                stats.identities += 1
                changed = True
                continue
            if new_instr is not instr:
                changed = True
            out.append(new_instr)
        block.instrs = out
    if _fold_terms(fn, stats):
        changed = True
        compute_cfg(fn)
    return changed


def _substitute(op, mapping: dict[int, int | Imm]):
    if isinstance(op, int) and op in mapping:
        return mapping[op]
    return op


def _rewrite_instr(instr, mapping) -> int:
    changed = 0

    def sub(op):
        nonlocal changed
        new_op = _substitute(op, mapping)
        if new_op is not op:
            changed += 1
        return new_op

    if isinstance(instr, Copy):
        instr.src = sub(instr.src)
    elif isinstance(instr, Unary):
        instr.src = sub(instr.src)
    elif isinstance(instr, Binary):
        instr.left = sub(instr.left)
        instr.right = sub(instr.right)
    elif isinstance(instr, StoreFrame):
        instr.src = sub(instr.src)
    elif isinstance(instr, StoreGlobal):
        instr.src = sub(instr.src)
    elif isinstance(instr, Load):
        instr.addr = sub(instr.addr)
    elif isinstance(instr, Store):
        instr.addr = sub(instr.addr)
        instr.src = sub(instr.src)
    elif isinstance(instr, LoadByte):
        instr.addr = sub(instr.addr)
    elif isinstance(instr, StoreByte):
        instr.addr = sub(instr.addr)
        instr.src = sub(instr.src)
    elif isinstance(instr, BoundsCheck):
        instr.index = sub(instr.index)
    elif isinstance(instr, Call):
        instr.args = [sub(arg) for arg in instr.args]
    elif isinstance(instr, CallIndirect):
        instr.target = sub(instr.target)
    elif isinstance(instr, (Exit, Trap)):
        instr.src = sub(instr.src)
    return changed


def _rewrite_term(term, mapping) -> int:
    changed = 0
    if isinstance(term, Branch):
        new = _substitute(term.cond, mapping)
        if new is not term.cond:
            term.cond = new
            changed += 1
    elif isinstance(term, BranchCmp):
        new_left = _substitute(term.left, mapping)
        new_right = _substitute(term.right, mapping)
        if new_left is not term.left:
            term.left = new_left
            changed += 1
        if new_right is not term.right:
            term.right = new_right
            changed += 1
    elif isinstance(term, Return):
        if term.src is not None:
            new = _substitute(term.src, mapping)
            if new is not term.src:
                term.src = new
                changed += 1
    return changed


def _propagate(fn: IRFunction, stats: IROptStats) -> bool:
    changed = False
    for block in fn.blocks:
        mapping: dict[int, int | Imm] = {}
        for instr in block.instrs:
            if isinstance(instr, (Const, Copy)):
                # The definition replaces any older mapping of this vreg and
                # invalidates mappings that still referred to the old value.
                for reg in instr.defs():
                    mapping.pop(reg, None)
                    for key in [k for k, v in mapping.items() if v == reg]:
                        del mapping[key]
                if isinstance(instr, Const):
                    mapping[instr.dst] = Imm(instr.value)
                else:
                    instr.src = _substitute(instr.src, mapping)
                    mapping[instr.dst] = instr.src
                continue
            rewritten = _rewrite_instr(instr, mapping)
            if rewritten:
                stats.propagated += rewritten
                changed = True
            for reg in instr.defs():
                mapping.pop(reg, None)
                for key in [k for k, v in mapping.items() if v == reg]:
                    del mapping[key]
        if block.term is not None:
            rewritten = _rewrite_term(block.term, mapping)
            if rewritten:
                stats.propagated += rewritten
                changed = True
    return changed


def _is_removable(instr) -> bool:
    if isinstance(instr, (Const, Copy, Unary, FrameAddr, GlobalAddr, LabelAddr, Param)):
        return True
    if isinstance(instr, Binary):
        if instr.op in ("/", "%"):
            return isinstance(instr.right, Imm) and instr.right.value != 0
        return True
    return False


def _dce(fn: IRFunction, stats: IROptStats) -> bool:
    liveness = compute_liveness(fn)
    changed = False
    for block in fn.blocks:
        live = set(liveness.live_out.get(block.id, set()))
        if block.term is not None:
            live.update(block.term.uses())
        kept = []
        for instr in reversed(block.instrs):
            defs = instr.defs()
            if defs and all(reg not in live for reg in defs) and _is_removable(instr):
                stats.dead_removed += 1
                changed = True
                continue
            for reg in defs:
                live.discard(reg)
            live.update(instr.uses())
            kept.append(instr)
        kept.reverse()
        block.instrs = kept
    return changed


def _thread_jumps(fn: IRFunction, stats: IROptStats) -> bool:
    by_id = {block.id: block for block in fn.blocks}

    def resolve(bid: int) -> int:
        seen: set[int] = set()
        current = bid
        while current not in seen:
            seen.add(current)
            block = by_id.get(current)
            if block is None or block.instrs or not isinstance(block.term, Jump):
                return current
            current = block.term.target
        return bid

    changed = False
    for block in fn.blocks:
        term = block.term
        if isinstance(term, Jump):
            target = resolve(term.target)
            if target != term.target:
                term.target = target
                stats.jumps_threaded += 1
                changed = True
        elif isinstance(term, (Branch, BranchCmp)):
            true_target = resolve(term.true_block)
            false_target = resolve(term.false_block)
            if true_target != term.true_block or false_target != term.false_block:
                term.true_block = true_target
                term.false_block = false_target
                stats.jumps_threaded += 1
                changed = True
            if true_target == false_target:
                block.term = Jump(true_target)
                stats.identities += 1
                changed = True
    if changed:
        compute_cfg(fn)
    return changed


def _remove_unreachable(fn: IRFunction, stats: IROptStats) -> bool:
    if not fn.blocks:
        return False
    by_id = {block.id: block for block in fn.blocks}
    reachable: set[int] = set()
    stack = [fn.blocks[0].id]
    while stack:
        bid = stack.pop()
        if bid in reachable or bid not in by_id:
            continue
        reachable.add(bid)
        term = by_id[bid].term
        if term is not None:
            for target in term.targets():
                if target not in reachable:
                    stack.append(target)
    if len(reachable) == len(fn.blocks):
        return False
    removed = len(fn.blocks) - len(reachable)
    kept = [block for block in fn.blocks if block.id in reachable]
    mapping = {block.id: index for index, block in enumerate(kept)}
    for index, block in enumerate(kept):
        block.id = index
        if block.term is not None:
            _remap_term(block.term, mapping)
    fn.blocks = kept
    stats.blocks_removed += removed
    compute_cfg(fn)
    return True


def optimize_ir(program: IRProgram, max_rounds: int = 8) -> tuple[IRProgram, IROptStats]:
    """Run all IR optimization passes to a fixed point (bounded)."""
    stats = IROptStats()
    for fn in program.functions:
        for _ in range(max_rounds):
            stats.rounds += 1
            changed = False
            changed |= _fold_function(fn, stats)
            changed |= _propagate(fn, stats)
            changed |= _dce(fn, stats)
            changed |= _thread_jumps(fn, stats)
            changed |= _remove_unreachable(fn, stats)
            if not changed:
                break
    return program, stats
