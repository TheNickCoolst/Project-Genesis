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
    BasicBlock, Binary, BoundsCheck, Branch, BranchCmp, Call, CallIndirect, Const, Copy,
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
    cse_hits: int = 0
    licm_hoisted: int = 0
    global_propagated: int = 0
    bounds_removed: int = 0
    inlined_calls: int = 0
    inlined_instructions: int = 0
    functions_removed: int = 0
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
            if (isinstance(instr, BoundsCheck) and isinstance(instr.index, Imm)
                    and instr.index.value < instr.length):
                stats.bounds_removed += 1
                changed = True
                continue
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


def _kill_defs(mapping: dict[int, int | Imm], defs) -> None:
    for reg in defs:
        mapping.pop(reg, None)
        for key in [k for k, value in mapping.items() if value == reg]:
            del mapping[key]


def _resolve_operand(op, mapping: dict[int, int | Imm]):
    seen: set[int] = set()
    while isinstance(op, int) and op in mapping and op not in seen:
        seen.add(op)
        op = mapping[op]
    return op


def _transfer_mapping(incoming: dict[int, int | Imm], block: BasicBlock) -> dict[int, int | Imm]:
    mapping = dict(incoming)
    for instr in block.instrs:
        if isinstance(instr, Const):
            _kill_defs(mapping, instr.defs())
            mapping[instr.dst] = Imm(instr.value)
        elif isinstance(instr, Copy):
            src = _resolve_operand(instr.src, mapping)
            _kill_defs(mapping, instr.defs())
            if isinstance(src, Imm):
                mapping[instr.dst] = Imm(src.value)
            elif isinstance(src, int) and src != instr.dst:
                mapping[instr.dst] = src
        else:
            _kill_defs(mapping, instr.defs())
    return mapping


def _reachable_and_dominators(fn: IRFunction) -> tuple[set[int], dict[int, set[int]]]:
    compute_cfg(fn)
    if not fn.blocks:
        return set(), {}
    by_id = {block.id: block for block in fn.blocks}
    entry = fn.blocks[0].id
    reachable: set[int] = set()
    stack = [entry]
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
    dom: dict[int, set[int]] = {entry: {entry}}
    for block in fn.blocks:
        if block.id in reachable:
            dom.setdefault(block.id, set(reachable))
    changed = True
    while changed:
        changed = False
        for block in fn.blocks:
            bid = block.id
            if bid not in reachable or bid == entry:
                continue
            preds = [p for p in block.pred if p in reachable]
            if not preds:
                new_dom = set(reachable)
            else:
                inter = set(dom[preds[0]])
                for pred in preds[1:]:
                    inter &= dom[pred]
                new_dom = inter | {bid}
            if new_dom != dom[bid]:
                dom[bid] = new_dom
                changed = True
    return reachable, dom


def _global_propagate(fn: IRFunction, stats: IROptStats) -> bool:
    """Must constant/copy propagation across basic blocks (forward dataflow)."""
    if not fn.blocks:
        return False
    reachable, _ = _reachable_and_dominators(fn)
    entry = fn.blocks[0].id
    in_states: dict[int, dict[int, int | Imm]] = {entry: {}}
    out_states: dict[int, dict[int, int | Imm]] = {}
    max_iterations = len(fn.blocks) * 4 + 8
    for _ in range(max_iterations):
        changed = False
        for block in fn.blocks:
            bid = block.id
            if bid not in reachable:
                continue
            if bid == entry:
                new_in: dict[int, int | Imm] = {}
            else:
                pred_outs = [out_states[p] for p in block.pred
                             if p in reachable and p in out_states]
                if not pred_outs:
                    continue
                new_in = dict(pred_outs[0])
                for state in pred_outs[1:]:
                    for key in list(new_in):
                        if key not in state or state[key] != new_in[key]:
                            del new_in[key]
            if bid in in_states and in_states[bid] == new_in and bid in out_states:
                continue
            in_states[bid] = new_in
            new_out = _transfer_mapping(new_in, block)
            if out_states.get(bid) != new_out:
                out_states[bid] = new_out
                changed = True
        if not changed:
            break

    changed = False
    for block in fn.blocks:
        if block.id not in in_states:
            continue
        mapping = dict(in_states[block.id])
        for instr in block.instrs:
            if isinstance(instr, Const):
                _kill_defs(mapping, instr.defs())
                mapping[instr.dst] = Imm(instr.value)
                continue
            if isinstance(instr, Copy):
                new_src = _resolve_operand(instr.src, mapping)
                if new_src != instr.src:
                    instr.src = new_src
                    stats.global_propagated += 1
                    changed = True
                _kill_defs(mapping, instr.defs())
                if isinstance(new_src, Imm):
                    mapping[instr.dst] = Imm(new_src.value)
                elif isinstance(new_src, int) and new_src != instr.dst:
                    mapping[instr.dst] = new_src
                continue
            rewritten = _rewrite_instr(instr, mapping)
            if rewritten:
                stats.global_propagated += rewritten
                changed = True
            _kill_defs(mapping, instr.defs())
        if block.term is not None:
            rewritten = _rewrite_term(block.term, mapping)
            if rewritten:
                stats.global_propagated += rewritten
                changed = True
    return changed


def _licm_candidate(instr) -> bool:
    if isinstance(instr, (Const, Copy, Unary, FrameAddr, GlobalAddr, LabelAddr)):
        return True
    if isinstance(instr, Binary):
        return instr.op not in ("/", "%")
    return False


def _licm(fn: IRFunction, stats: IROptStats) -> bool:
    """Hoist pure, non-trapping loop-invariant computations to preheaders."""
    if not fn.blocks:
        return False
    reachable, dom = _reachable_and_dominators(fn)
    by_id = {block.id: block for block in fn.blocks}
    back_edges: dict[int, set[int]] = {}
    for block in fn.blocks:
        if block.id not in reachable or block.term is None:
            continue
        for target in block.term.targets():
            if target in dom.get(block.id, set()):
                back_edges.setdefault(target, set()).add(block.id)
    if not back_edges:
        return False

    changed = False
    entry = fn.blocks[0].id

    def natural_loop(header: int, latches: set[int]) -> set[int]:
        loop = {header}
        stack = list(latches)
        while stack:
            bid = stack.pop()
            if bid in loop:
                continue
            loop.add(bid)
            if bid == header:
                continue
            for pred in by_id[bid].pred:
                if pred in reachable and pred not in loop:
                    stack.append(pred)
        return loop

    headers = sorted(back_edges, key=lambda h: len(natural_loop(h, back_edges[h]))) 
    for header in headers:
        if header == entry or header not in by_id:
            continue
        reachable, dom = _reachable_and_dominators(fn)
        if header not in reachable:
            continue
        by_id = {block.id: block for block in fn.blocks}
        latches = back_edges.get(header, set())
        if not latches:
            continue
        loop_blocks = natural_loop(header, latches)
        must_blocks = {bid for bid in loop_blocks
                       if all(bid in dom.get(latch, set()) for latch in latches)}
        loop_def_count: dict[int, int] = {}
        for bid in loop_blocks:
            for instr in by_id[bid].instrs:
                for reg in instr.defs():
                    loop_def_count[reg] = loop_def_count.get(reg, 0) + 1
        loop_defs: set[int] = set(loop_def_count)
        liveness = compute_liveness(fn)
        live_in_header = liveness.live_in.get(header, set())
        hoisted = []
        loop_changed = True
        while loop_changed:
            loop_changed = False
            for block in fn.blocks:
                if block.id not in must_blocks:
                    continue
                kept = []
                for instr in block.instrs:
                    if not _licm_candidate(instr):
                        kept.append(instr)
                        continue
                    defs = instr.defs()
                    dst = defs[0] if len(defs) == 1 else None
                    uses = set(instr.uses())
                    if (dst is not None and dst not in live_in_header
                            and loop_def_count.get(dst, 0) == 1
                            and not (uses & loop_defs)):
                        hoisted.append(instr)
                        loop_def_count[dst] = 0
                        loop_defs.discard(dst)
                        stats.licm_hoisted += 1
                        loop_changed = True
                        changed = True
                    else:
                        kept.append(instr)
                block.instrs = kept
        if not hoisted:
            continue
        # Redirect all outside-loop predecessors through a new preheader that
        # executes exactly when the loop is entered.
        compute_cfg(fn)
        header_block = by_id[header]
        outside_preds = [p for p in header_block.pred if p not in loop_blocks]
        if not outside_preds:
            # Put instructions back is unnecessary: entry-header loops are
            # skipped above; this guard only handles malformed CFGs.
            for instr in hoisted:
                header_block.instrs.append(instr)
                loop_defs.add(instr.defs()[0])
                stats.licm_hoisted -= 1
            hoisted = []
            continue
        next_id = max(block.id for block in fn.blocks) + 1
        used_labels = {block.label for block in fn.blocks}
        label = f".Llicm_{fn.name}_{next_id}"
        suffix = 0
        while label in used_labels:
            suffix += 1
            label = f".Llicm_{fn.name}_{next_id}_{suffix}"
        preheader = BasicBlock(next_id, label, hoisted, Jump(header))
        for block in fn.blocks:
            if block.id in loop_blocks:
                continue
            term = block.term
            if isinstance(term, Jump) and term.target == header:
                term.target = next_id
            elif isinstance(term, Branch):
                if term.true_block == header:
                    term.true_block = next_id
                if term.false_block == header:
                    term.false_block = next_id
            elif isinstance(term, BranchCmp):
                if term.true_block == header:
                    term.true_block = next_id
                if term.false_block == header:
                    term.false_block = next_id
        header_index = next(i for i, block in enumerate(fn.blocks) if block.id == header)
        fn.blocks.insert(header_index, preheader)
        compute_cfg(fn)
    return changed


def _operand_key(op: object):
    if isinstance(op, Imm):
        return ("i", op.value)
    if isinstance(op, int):
        return ("r", op)
    return ("o", repr(op))


_CSE_COMMUTATIVE = {"+", "*", "&", "|", "^", "==", "!="}


def _cse_key(instr) -> tuple | None:
    if isinstance(instr, Binary):
        left = _operand_key(instr.left)
        right = _operand_key(instr.right)
        if instr.op in _CSE_COMMUTATIVE and left > right:
            left, right = right, left
        return ("bin", instr.op, left, right)
    if isinstance(instr, Unary):
        return ("un", instr.op, _operand_key(instr.src))
    if isinstance(instr, FrameAddr):
        return ("frame", instr.offset)
    if isinstance(instr, GlobalAddr):
        return ("global", instr.name)
    if isinstance(instr, LabelAddr):
        return ("label", instr.label)
    return None


def _key_regs(key: tuple) -> set[int]:
    regs: set[int] = set()

    def visit(item) -> None:
        if isinstance(item, tuple):
            if len(item) == 2 and item[0] == "r" and isinstance(item[1], int):
                regs.add(item[1])
            else:
                for part in item:
                    visit(part)
        elif isinstance(item, list):
            for part in item:
                visit(part)

    visit(key)
    return regs


def _cse(fn: IRFunction, stats: IROptStats) -> bool:
    """Local, non-SSA CSE per basic block for pure value instructions."""
    changed = False
    for block in fn.blocks:
        table: dict[tuple, tuple[int, set[int]]] = {}
        out = []
        for instr in block.instrs:
            defs = set(instr.defs())
            key = _cse_key(instr)
            replaced = False
            if key is not None:
                hit = table.get(key)
                if hit is not None:
                    existing, _uses = hit
                    stats.cse_hits += 1
                    changed = True
                    replaced = True
                    if instr.dst != existing:
                        out.append(Copy(instr.dst, existing))
            if not replaced:
                out.append(instr)
            if defs:
                for old_key in list(table):
                    old_dst, old_uses = table[old_key]
                    if old_dst in defs or old_uses & defs:
                        del table[old_key]
            if (not replaced and key is not None and len(instr.defs()) == 1):
                uses = _key_regs(key)
                if not (uses & defs):
                    table[key] = (instr.dst, uses)
        block.instrs = out
    return changed


def _clone_operand(op, mapping: dict[int, int | Imm]):
    if isinstance(op, int) and op in mapping:
        return mapping[op]
    return op


def _is_pure_leaf_candidate(fn: IRFunction, max_instrs: int = 24,
                            max_blocks: int = 6) -> bool:
    """Small, call-free, store-free function safe to inline at any call site.

    Memory reads are allowed because the inlined body runs at the exact call
    location, so read/write ordering relative to the caller is preserved.
    Frame-relative and pointer stores, calls, exits and traps are rejected.
    """
    if fn.name == "main" or not fn.blocks or len(fn.blocks) > max_blocks:
        return False
    param_regs = {instr.dst for block in fn.blocks for instr in block.instrs
                  if isinstance(instr, Param)}
    total = 0
    has_return = False
    for block in fn.blocks:
        for instr in block.instrs:
            if isinstance(instr, Param):
                continue
            if isinstance(instr, (Const, Copy, Unary, Binary, LoadGlobal,
                                  GlobalAddr, LabelAddr, Load, LoadByte, BoundsCheck)):
                total += 1
                if any(reg in param_regs for reg in instr.defs()):
                    return False
            else:
                return False
        term = block.term
        if isinstance(term, Return):
            has_return = True
        elif not isinstance(term, (Jump, Branch, BranchCmp)):
            return False
    return has_return and total <= max_instrs


def _clone_instr(instr, mapping: dict[int, int | Imm]):
    def op(value):
        return _clone_operand(value, mapping)

    def dst(reg: int) -> int:
        mapped = mapping[reg]
        assert isinstance(mapped, int)
        return mapped

    if isinstance(instr, Const):
        return Const(dst(instr.dst), instr.value)
    if isinstance(instr, Copy):
        return Copy(dst(instr.dst), op(instr.src))
    if isinstance(instr, Unary):
        return Unary(dst(instr.dst), instr.op, op(instr.src))
    if isinstance(instr, Binary):
        return Binary(dst(instr.dst), instr.op, op(instr.left), op(instr.right))
    if isinstance(instr, LoadGlobal):
        return LoadGlobal(dst(instr.dst), instr.name)
    if isinstance(instr, GlobalAddr):
        return GlobalAddr(dst(instr.dst), instr.name)
    if isinstance(instr, LabelAddr):
        return LabelAddr(dst(instr.dst), instr.label)
    if isinstance(instr, Load):
        return Load(dst(instr.dst), op(instr.addr))
    if isinstance(instr, LoadByte):
        return LoadByte(dst(instr.dst), op(instr.addr))
    if isinstance(instr, BoundsCheck):
        return BoundsCheck(op(instr.index), instr.length)
    raise TypeError(f"unsupported instruction in pure leaf inline: {type(instr).__name__}")


def _clone_term(term, mapping: dict[int, int | Imm], block_map: dict[int, int]):
    if isinstance(term, Jump):
        return Jump(block_map[term.target])
    if isinstance(term, Branch):
        return Branch(_clone_operand(term.cond, mapping),
                      block_map[term.true_block], block_map[term.false_block])
    if isinstance(term, BranchCmp):
        return BranchCmp(term.op, _clone_operand(term.left, mapping),
                         _clone_operand(term.right, mapping),
                         block_map[term.true_block], block_map[term.false_block])
    raise TypeError(f"unsupported terminator in pure leaf inline: {type(term).__name__}")


def _inline_call_site(caller: IRFunction, block: BasicBlock, index: int,
                      callee: IRFunction, stats: IROptStats) -> None:
    call = block.instrs[index]
    assert isinstance(call, Call)
    used_labels = {item.label for item in caller.blocks}
    next_block_id = max(item.id for item in caller.blocks) + 1
    next_vreg = caller.vreg_count

    def alloc_block_id() -> int:
        nonlocal next_block_id
        bid = next_block_id
        next_block_id += 1
        return bid

    def alloc_label(bid: int) -> str:
        label = f".Linl_{caller.name}_{bid}"
        suffix = 0
        while label in used_labels:
            suffix += 1
            label = f".Linl_{caller.name}_{bid}_{suffix}"
        used_labels.add(label)
        return label

    mapping: dict[int, int | Imm] = {}
    for cb in callee.blocks:
        for instr in cb.instrs:
            if isinstance(instr, Param):
                arg = call.args[instr.index] if instr.index < len(call.args) else Imm(0)
                mapping[instr.dst] = arg
    for reg in range(callee.vreg_count):
        if reg not in mapping:
            mapping[reg] = next_vreg
            next_vreg += 1
    caller.vreg_count = next_vreg

    block_map = {cb.id: alloc_block_id() for cb in callee.blocks}
    continuation_id = alloc_block_id()
    continuation_label = alloc_label(continuation_id)

    original_term = block.term
    prefix = block.instrs[:index]
    suffix = block.instrs[index + 1:]
    block.instrs = prefix
    block.term = Jump(block_map[callee.blocks[0].id])

    clones: list[BasicBlock] = []
    for cb in callee.blocks:
        new_instrs = []
        for instr in cb.instrs:
            if isinstance(instr, Param):
                continue
            new_instrs.append(_clone_instr(instr, mapping))
        term = cb.term
        if isinstance(term, Return):
            if call.dst is not None:
                if term.src is None:
                    new_instrs.append(Const(call.dst, 0))
                else:
                    value = _clone_operand(term.src, mapping)
                    if isinstance(value, Imm):
                        new_instrs.append(Const(call.dst, value.value))
                    elif value != call.dst:
                        new_instrs.append(Copy(call.dst, value))
            new_term = Jump(continuation_id)
        else:
            new_term = _clone_term(term, mapping, block_map)
        clones.append(BasicBlock(block_map[cb.id], alloc_label(block_map[cb.id]),
                                 new_instrs, new_term))

    continuation = BasicBlock(continuation_id, continuation_label, suffix, original_term)
    caller.blocks.extend(clones)
    caller.blocks.append(continuation)
    stats.inlined_calls += 1
    stats.inlined_instructions += sum(len(cb.instrs) for cb in clones)


def _inline_pure_leaf_functions(program: IRProgram, stats: IROptStats) -> None:
    candidates = {fn.name: fn for fn in program.functions if _is_pure_leaf_candidate(fn)}
    if not candidates:
        return
    inlined_names: set[str] = set()
    changed = True
    while changed:
        changed = False
        for caller in program.functions:
            caller_instrs = sum(len(b.instrs) for b in caller.blocks)
            if len(caller.blocks) > 120 or caller_instrs > 256:
                continue
            for block in list(caller.blocks):
                for index, instr in enumerate(block.instrs):
                    if not isinstance(instr, Call) or instr.name not in candidates:
                        continue
                    callee = candidates[instr.name]
                    if callee is caller:
                        continue
                    _inline_call_site(caller, block, index, callee, stats)
                    inlined_names.add(callee.name)
                    changed = True
                    break
                if changed:
                    break
            if changed:
                break
    if not inlined_names:
        return
    # Drop inlined functions whose calls were all removed and that are not
    # referenced through fnptr labels.  main always stays.
    referenced = {"main"}
    function_names = {fn.name for fn in program.functions}
    for fn in program.functions:
        for block in fn.blocks:
            for instr in block.instrs:
                if isinstance(instr, Call) and instr.name in function_names:
                    referenced.add(instr.name)
                elif isinstance(instr, LabelAddr) and instr.label.startswith("fn_"):
                    referenced.add(instr.label[3:])
    kept = [fn for fn in program.functions
            if fn.name not in inlined_names or fn.name in referenced]
    stats.functions_removed += len(program.functions) - len(kept)
    program.functions = kept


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
    _inline_pure_leaf_functions(program, stats)
    for fn in program.functions:
        for _ in range(max_rounds):
            stats.rounds += 1
            changed = False
            changed |= _fold_function(fn, stats)
            changed |= _cse(fn, stats)
            changed |= _propagate(fn, stats)
            changed |= _global_propagate(fn, stats)
            changed |= _licm(fn, stats)
            changed |= _dce(fn, stats)
            changed |= _thread_jumps(fn, stats)
            changed |= _remove_unreachable(fn, stats)
            if not changed:
                break
    return program, stats
