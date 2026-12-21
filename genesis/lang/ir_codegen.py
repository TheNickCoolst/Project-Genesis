"""Lower the register-allocated Genesis IR to GENESIS assembly.

Every IR function is allocated independently with linear scan
(``regalloc.py``).  Virtual registers live either in a physical register
(``a0..a7``, ``t0``) or in a spill slot in the function frame.  ``t1`` and
``t2`` are reserved scratch registers for lowering, argument shuffling and
bounds checks.  Spill slots are addressed relative to ``sp`` (which stays
constant inside an IR function body), local arrays and address-taken locals
stay in their original ``fp``-relative frame slots.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .ast import *  # noqa: F401,F403
from .constfold import compare_const, fold_binary, to_u32 as _u32
from .ir import (
    Binary,
    BoundsCheck,
    Branch,
    BranchCmp,
    Call,
    CallIndirect,
    Const,
    Copy,
    Exit,
    FrameAddr,
    GlobalAddr,
    IRError,
    IRFunction,
    IRProgram,
    Imm,
    Jump,
    LabelAddr,
    Load,
    LoadByte,
    LoadFrame,
    LoadGlobal,
    Param,
    Return,
    Store,
    StoreByte,
    StoreFrame,
    StoreGlobal,
    Trap,
    Unary,
    ZeroFrame,
)
from .regalloc import (
    ALLOCATABLE_REGS,
    Location,
    RegAllocStats,
    allocate_registers,
)
from .sema import Analysis


@dataclass
class IRStats:
    functions: int = 0
    blocks: int = 0
    cfg_edges: int = 0
    instructions: int = 0
    terminators: int = 0
    calls: int = 0


class IRCodeGenerator:
    """Generate GENESIS-ASM text for a whole ``IRProgram``."""

    BRANCH_MNEMONIC = {"==": "beq", "!=": "bne", "<": "blt", "<=": "ble",
                       ">": "bgt", ">=": "bge"}
    BRANCH_INVERSE = {"beq": "bne", "bne": "beq", "blt": "bge", "bge": "blt",
                      "bgt": "ble", "ble": "bgt"}
    BINARY_ARITH = {"*": "mul", "/": "div", "%": "mod", "&": "and", "|": "or",
                    "^": "xor"}

    def __init__(self, info: Analysis, ir_program: IRProgram):
        self.info = info
        self.ir = ir_program
        self.lines: list[str] = []
        self.data: list[str] = []
        self.label_counter = 0
        self.stats = IRStats()
        self.regalloc_stats = RegAllocStats()

        # Per-function state.
        self.locations: dict[int, Location] = {}
        self.total_frame = 0
        self.epilogue_label = ""
        self.block_labels: dict[int, str] = {}
        self.used_vregs: set[int] = set()

    # ---- utilities ---------------------------------------------------
    def new_label(self, prefix: str) -> str:
        self.label_counter += 1
        return f"{prefix}{self.label_counter}"

    def emit(self, line: str) -> None:
        self.lines.append("  " + line)

    def label(self, name: str) -> None:
        self.lines.append(f"{name}:")

    def emit_li(self, reg: str, value: int) -> None:
        value &= 0xFFFFFFFF
        if value == 0:
            self.emit(f"movi {reg}, 0")
        elif value < 0x8000 or value >= 0xFFFF8000:
            signed = value if value < 0x80000000 else value - 0x100000000
            self.emit(f"movi {reg}, {signed}")
        else:
            self.emit(f"li {reg}, 0x{value:x}")

    # ---- data and entry ----------------------------------------------
    def _emit_data(self) -> None:
        info = self.info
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

    def generate(self) -> str:
        self._emit_data()
        self.label("_start")
        self.emit("call fn_main")
        self.emit("exit a0")
        for fn in self.ir.functions:
            self._gen_function(fn)
        parts = [".text", ".global _start"] + self.lines + [".data"] + self.data
        return "\n".join(parts) + "\n"

    # ---- per-function code generation --------------------------------
    def _loc(self, vreg: int) -> Location:
        loc = self.locations.get(vreg)
        if loc is None:
            raise IRError(f"virtual register v{vreg} has no allocated location")
        return loc

    def _slot_sp_imm(self, fp_offset: int) -> int:
        # Spill slots are allocated below the original frame; sp is constant
        # in the function body, so sp-relative offsets are small and positive.
        imm = self.total_frame - fp_offset
        if imm < 0 or imm > 32767:
            raise IRError("too many spill slots for sp-relative addressing")
        return imm

    def _load_slot(self, dest: str, fp_offset: int) -> None:
        imm = self._slot_sp_imm(fp_offset)
        self.emit(f"lw {dest}, {imm}(sp)")

    def _store_slot(self, src: str, fp_offset: int) -> None:
        imm = self._slot_sp_imm(fp_offset)
        self.emit(f"sw {src}, {imm}(sp)")

    def _const_to_location(self, loc: Location, value: int) -> None:
        if loc.kind == "reg":
            self.emit_li(str(loc.value), value)
        elif _u32(value) == 0:
            self._store_slot("zero", int(loc.value))
        else:
            self.emit_li("t1", value)
            self._store_slot("t1", int(loc.value))

    def _operand_reg(self, op: Any, scratch: str) -> str:
        """Return a register holding ``op`` (reading only; may return zero)."""
        if isinstance(op, Imm):
            if op.value == 0:
                return "zero"
            self.emit_li(scratch, op.value)
            return scratch
        loc = self._loc(op)
        if loc.kind == "reg":
            return str(loc.value)
        self._load_slot(scratch, int(loc.value))
        return scratch

    def _operand_to_reg(self, op: Any, dest: str) -> str:
        """Materialize ``op`` into the exact register ``dest``."""
        if isinstance(op, Imm):
            self.emit_li(dest, op.value)
            return dest
        loc = self._loc(op)
        if loc.kind == "reg":
            reg = str(loc.value)
            if reg != dest:
                self.emit(f"mov {dest}, {reg}")
            return dest
        self._load_slot(dest, int(loc.value))
        return dest

    def _emit_frame_addr(self, reg: str, fp_offset: int) -> None:
        delta = -fp_offset
        if -32768 <= delta <= 32767:
            if delta == 0:
                self.emit(f"mov {reg}, fp")
            else:
                self.emit(f"addi {reg}, fp, {delta}")
            return
        sp_delta = self.total_frame - fp_offset
        if 0 <= sp_delta <= 32767:
            if sp_delta == 0:
                self.emit(f"mov {reg}, sp")
            else:
                self.emit(f"addi {reg}, sp, {sp_delta}")
            return
        self.emit_li(reg, fp_offset)
        self.emit(f"sub {reg}, fp, {reg}")

    def _source_spec(self, op: Any) -> tuple[str, Any]:
        if isinstance(op, Imm):
            return ("imm", op.value)
        loc = self._loc(op)
        if loc.kind == "reg":
            return ("reg", str(loc.value))
        return ("slot", int(loc.value))

    # ---- parallel moves (parameters and call arguments) --------------
    def _emit_move(self, dst: tuple[str, Any], src: tuple[str, Any]) -> None:
        dk, dv = dst
        sk, sv = src
        if dk == "reg":
            if sk == "reg":
                if dv != sv:
                    self.emit(f"mov {dv}, {sv}")
            elif sk == "slot":
                self._load_slot(str(dv), int(sv))
            else:
                self.emit_li(str(dv), int(sv))
            return
        # Stack slot destination: t2 is a safe scratch (t1 may hold a cycle temp).
        if sk == "reg":
            self._store_slot(str(sv), int(dv))
        elif sk == "slot":
            self._load_slot("t2", int(sv))
            self._store_slot("t2", int(dv))
        else:
            self.emit_li("t2", int(sv))
            self._store_slot("t2", int(dv))

    def _emit_parallel_moves(self, moves: list[tuple[tuple[str, Any], tuple[str, Any]]]) -> None:
        """Emit parallel register/slot/constant assignments without clobbering."""
        pending: list[tuple[tuple[str, Any], tuple[str, Any]]] = []
        seen_dst: set[tuple[str, Any]] = set()
        for dst, src in moves:
            if dst == src:
                continue
            if dst in seen_dst:
                raise IRError(f"internal parallel move conflict at destination {dst}")
            seen_dst.add(dst)
            pending.append((dst, src))
        while pending:
            ready = None
            for i, (dst, _src) in enumerate(pending):
                if all(not (dst == other[1]) for j, other in enumerate(pending) if j != i):
                    ready = i
                    break
            if ready is not None:
                dst, src = pending.pop(ready)
                self._emit_move(dst, src)
                continue
            # No ready move: remaining moves form a register cycle.
            cycle = None
            for i, (dst, src) in enumerate(pending):
                if dst[0] == "reg" and src[0] == "reg":
                    cycle = i
                    break
            if cycle is None:
                raise IRError("internal parallel move cycle has no register destination")
            dst, _src = pending[cycle]
            if any(src == ("reg", "t1") for _d, src in pending):
                raise IRError("internal parallel move scratch register conflict")
            self.emit(f"mov t1, {dst[1]}")
            pending = [(d, ("reg", "t1") if s == dst else s) for d, s in pending]

    # ---- function prologue/epilogue ----------------------------------
    def _collect_used_vregs(self, fn: IRFunction) -> set[int]:
        used: set[int] = set()
        for block in fn.blocks:
            for instr in block.instrs:
                used.update(instr.uses())
            if block.term is not None:
                used.update(block.term.uses())
        return used

    def _gen_function(self, fn: IRFunction) -> None:
        ra = allocate_registers(fn)
        self.locations = ra.locations
        self.total_frame = ra.frame_size
        self.epilogue_label = self.new_label(".Lretir_")
        self.block_labels = {block.id: block.label for block in fn.blocks}
        self.used_vregs = self._collect_used_vregs(fn)

        self.stats.functions += 1
        self.stats.blocks += len(fn.blocks)
        self.stats.cfg_edges += sum(len(block.succ) for block in fn.blocks)
        self.stats.instructions += sum(len(block.instrs) for block in fn.blocks)
        self.stats.terminators += sum(1 for block in fn.blocks if block.term is not None)
        self.stats.calls += sum(
            1 for block in fn.blocks for instr in block.instrs
            if isinstance(instr, (Call, CallIndirect))
        )

        rs = ra.stats
        agg = self.regalloc_stats
        agg.virtual_registers += rs.virtual_registers
        agg.intervals += rs.intervals
        agg.allocated_registers += rs.allocated_registers
        agg.spilled += rs.spilled
        agg.forced_spills += rs.forced_spills
        agg.pressure_spills += rs.pressure_spills
        agg.spill_slots += rs.spill_slots
        agg.call_sites += rs.call_sites
        agg.max_active = max(agg.max_active, rs.max_active)
        agg.registers_used = [name for name in ALLOCATABLE_REGS
                              if name in agg.registers_used or name in rs.registers_used]

        self.label(f"fn_{fn.name}")
        self.emit("push fp")
        self.emit("push lr")
        self.emit("mov fp, sp")
        if self.total_frame:
            if self.total_frame <= 2048:
                self.emit(f"addi sp, sp, -{self.total_frame}")
            else:
                self.emit_li("t0", self.total_frame)
                self.emit("sub sp, sp, t0")

        # Incoming ABI arguments: move them all in parallel from a0..a7.
        entry = fn.blocks[0] if fn.blocks else None
        moves: list[tuple[tuple[str, Any], tuple[str, Any]]] = []
        if entry is not None:
            for instr in entry.instrs:
                if not isinstance(instr, Param):
                    continue
                if instr.dst not in self.used_vregs:
                    continue  # unused parameter (its location may be shared)
                loc = self._loc(instr.dst)
                dst = ("reg", str(loc.value)) if loc.kind == "reg" else ("slot", int(loc.value))
                moves.append((dst, ("reg", f"a{instr.index}")))
        self._emit_parallel_moves(moves)

        last_index = len(fn.blocks) - 1
        for index, block in enumerate(fn.blocks):
            self.label(block.label)
            next_label = fn.blocks[index + 1].label if index < last_index else None
            for instr in block.instrs:
                if isinstance(instr, Param):
                    continue
                self._lower_instr(instr)
            if block.term is not None:
                self._lower_term(block.term, next_label, index == last_index)

        self.label(self.epilogue_label)
        self.emit("mov sp, fp")
        self.emit("pop lr")
        self.emit("pop fp")
        self.emit("ret")

    # ---- instruction lowering ----------------------------------------
    def _lower_instr(self, instr: Any) -> None:
        if isinstance(instr, Const):
            self._const_to_location(self._loc(instr.dst), instr.value)
            return
        if isinstance(instr, Copy):
            self._lower_copy(instr)
            return
        if isinstance(instr, Unary):
            self._lower_unary(instr)
            return
        if isinstance(instr, Binary):
            self._lower_binary(instr)
            return
        if isinstance(instr, LoadFrame):
            self._lower_load_frame(instr)
            return
        if isinstance(instr, StoreFrame):
            self._lower_store_frame(instr)
            return
        if isinstance(instr, ZeroFrame):
            self._lower_zero_frame(instr)
            return
        if isinstance(instr, FrameAddr):
            self._write_addr_result(instr.dst, lambda reg: self._emit_frame_addr(reg, instr.offset))
            return
        if isinstance(instr, GlobalAddr):
            self._write_addr_result(instr.dst, lambda reg: self.emit(f"la {reg}, g_{instr.name}"))
            return
        if isinstance(instr, LabelAddr):
            self._write_addr_result(instr.dst, lambda reg: self.emit(f"la {reg}, {instr.label}"))
            return
        if isinstance(instr, LoadGlobal):
            self._write_addr_result(
                instr.dst,
                lambda reg: (self.emit(f"la {reg}, g_{instr.name}"),
                             self.emit(f"lw {reg}, 0({reg})")),
            )
            return
        if isinstance(instr, StoreGlobal):
            self._lower_store_global(instr)
            return
        if isinstance(instr, Load):
            self._lower_load(instr.dst, instr.addr, "lw")
            return
        if isinstance(instr, LoadByte):
            self._lower_load(instr.dst, instr.addr, "lbu")
            return
        if isinstance(instr, Store):
            self._lower_store(instr.addr, instr.src, "sw")
            return
        if isinstance(instr, StoreByte):
            self._lower_store(instr.addr, instr.src, "sb")
            return
        if isinstance(instr, BoundsCheck):
            self._lower_bounds_check(instr)
            return
        if isinstance(instr, Call):
            self._lower_call(instr)
            return
        if isinstance(instr, CallIndirect):
            self._lower_call_indirect(instr)
            return
        if isinstance(instr, Exit):
            self._operand_to_reg(instr.src, "a0")
            self.emit("exit a0")
            return
        if isinstance(instr, Trap):
            self.emit("ebreak 0xBA")
            return
        if isinstance(instr, Param):
            return
        raise IRError(f"unsupported IR instruction {type(instr).__name__}")

    def _write_addr_result(self, dst: int, emit_into: Any) -> None:
        loc = self._loc(dst)
        if loc.kind == "reg":
            emit_into(str(loc.value))
        else:
            emit_into("t1")
            self._store_slot("t1", int(loc.value))

    def _lower_copy(self, instr: Copy) -> None:
        dst = self._loc(instr.dst)
        if isinstance(instr.src, Imm):
            self._const_to_location(dst, instr.src.value)
            return
        src = self._loc(instr.src)
        if dst.kind == "reg":
            reg = str(dst.value)
            if src.kind == "reg":
                sreg = str(src.value)
                if reg != sreg:
                    self.emit(f"mov {reg}, {sreg}")
            else:
                self._load_slot(reg, int(src.value))
            return
        if src.kind == "reg":
            self._store_slot(str(src.value), int(dst.value))
        elif dst.value != src.value:
            self._load_slot("t1", int(src.value))
            self._store_slot("t1", int(dst.value))

    def _lower_unary(self, instr: Unary) -> None:
        loc = self._loc(instr.dst)
        sreg = self._operand_reg(instr.src, "t1")
        out = str(loc.value) if loc.kind == "reg" else "t1"
        if instr.op == "-":
            self.emit(f"sub {out}, zero, {sreg}")
        elif instr.op == "~":
            self.emit(f"not {out}, {sreg}")
        elif instr.op == "!":
            self.emit(f"xori {out}, {sreg}, 1")
        else:
            raise IRError(f"unknown unary operator '{instr.op}'")
        if loc.kind == "slot":
            self._store_slot(out, int(loc.value))

    @staticmethod
    def _s16(value: int) -> int | None:
        value = _u32(value)
        signed = value if value < 0x80000000 else value - 0x100000000
        return signed if -32768 <= signed <= 32767 else None

    def _lower_binary(self, instr: Binary) -> None:
        dst = self._loc(instr.dst)
        op = instr.op
        left, right = instr.left, instr.right
        out = str(dst.value) if dst.kind == "reg" else "t1"

        if isinstance(left, Imm) and isinstance(right, Imm):
            folded = fold_binary(op, left.value, right.value)
            if folded is not None:
                self._const_to_location(dst, folded)
                return

        # Commutative operators: move an immediate to the right-hand side.
        if isinstance(left, Imm) and not isinstance(right, Imm) and \
                op in ("+", "*", "&", "|", "^", "==", "!="):
            left, right = right, left

        # Immediate fast paths.
        if isinstance(right, Imm):
            imm = right.value
            if op == "+" and (sv := self._s16(imm)) is not None:
                lreg = self._operand_reg(left, "t1")
                self.emit(f"addi {out}, {lreg}, {sv}")
                if dst.kind == "slot":
                    self._store_slot(out, int(dst.value))
                return
            if op == "-" and (sv := self._s16(imm)) is not None:
                lreg = self._operand_reg(left, "t1")
                self.emit(f"subi {out}, {lreg}, {sv}")
                if dst.kind == "slot":
                    self._store_slot(out, int(dst.value))
                return
            if op == "&" and (sv := self._s16(imm)) is not None and _u32(sv) == _u32(imm):
                lreg = self._operand_reg(left, "t1")
                self.emit(f"andi {out}, {lreg}, {sv}")
                if dst.kind == "slot":
                    self._store_slot(out, int(dst.value))
                return
            if op == "|" and 0 <= _u32(imm) <= 0xFFFF:
                lreg = self._operand_reg(left, "t1")
                self.emit(f"ori {out}, {lreg}, {_u32(imm)}")
                if dst.kind == "slot":
                    self._store_slot(out, int(dst.value))
                return
            if op == "^" and 0 <= _u32(imm) <= 0xFFFF:
                lreg = self._operand_reg(left, "t1")
                self.emit(f"xori {out}, {lreg}, {_u32(imm)}")
                if dst.kind == "slot":
                    self._store_slot(out, int(dst.value))
                return
            if op == "<<":
                lreg = self._operand_reg(left, "t1")
                self.emit(f"shli {out}, {lreg}, {imm & 31}")
                if dst.kind == "slot":
                    self._store_slot(out, int(dst.value))
                return
            if op == ">>":
                lreg = self._operand_reg(left, "t1")
                self.emit(f"sari {out}, {lreg}, {imm & 31}")
                if dst.kind == "slot":
                    self._store_slot(out, int(dst.value))
                return

        lreg = self._operand_reg(left, "t1")
        rreg = self._operand_reg(right, "t2")
        if op == "+":
            self.emit(f"add {out}, {lreg}, {rreg}")
        elif op == "-":
            self.emit(f"sub {out}, {lreg}, {rreg}")
        elif op in self.BINARY_ARITH:
            self.emit(f"{self.BINARY_ARITH[op]} {out}, {lreg}, {rreg}")
        elif op == "<<":
            self.emit(f"shl {out}, {lreg}, {rreg}")
        elif op == ">>":
            self.emit(f"sar {out}, {lreg}, {rreg}")
        elif op == "<":
            self.emit(f"slt {out}, {lreg}, {rreg}")
        elif op == ">":
            self.emit(f"slt {out}, {rreg}, {lreg}")
        elif op == "<=":
            self.emit(f"slt {out}, {rreg}, {lreg}")
            self.emit(f"xori {out}, {out}, 1")
        elif op == ">=":
            self.emit(f"slt {out}, {lreg}, {rreg}")
            self.emit(f"xori {out}, {out}, 1")
        elif op == "==":
            self.emit(f"xor {out}, {lreg}, {rreg}")
            self.emit(f"sltu {out}, zero, {out}")
            self.emit(f"xori {out}, {out}, 1")
        elif op == "!=":
            self.emit(f"xor {out}, {lreg}, {rreg}")
            self.emit(f"sltu {out}, zero, {out}")
        else:
            raise IRError(f"unknown binary operator '{op}'")
        if dst.kind == "slot":
            self._store_slot(out, int(dst.value))

    def _lower_load_frame(self, instr: LoadFrame) -> None:
        dst = self._loc(instr.dst)
        if dst.kind == "reg":
            reg = str(dst.value)
            self._emit_frame_addr(reg, instr.offset)
            self.emit(f"lw {reg}, 0({reg})")
        else:
            self._emit_frame_addr("t1", instr.offset)
            self.emit("lw t1, 0(t1)")
            self._store_slot("t1", int(dst.value))

    def _lower_store_frame(self, instr: StoreFrame) -> None:
        sreg = self._operand_reg(instr.src, "t1")
        self._emit_frame_addr("t2", instr.offset)
        self.emit(f"sw {sreg}, 0(t2)")

    def _lower_zero_frame(self, instr: ZeroFrame) -> None:
        self._emit_frame_addr("t1", instr.offset)
        self.emit_li("t2", instr.length)
        loop = self.new_label(".Lzf_")
        end = self.new_label(".Lze_")
        self.label(loop)
        self.emit(f"beq t2, zero, {end}")
        self.emit("sw zero, 0(t1)")
        self.emit("addi t1, t1, 4")
        self.emit("addi t2, t2, -1")
        self.emit(f"j {loop}")
        self.label(end)

    def _lower_store_global(self, instr: StoreGlobal) -> None:
        sreg = self._operand_reg(instr.src, "t1")
        self.emit(f"la t2, g_{instr.name}")
        self.emit(f"sw {sreg}, 0(t2)")

    def _lower_load(self, dst_vreg: int, addr: Any, mnemonic: str) -> None:
        dst = self._loc(dst_vreg)
        areg = self._operand_reg(addr, "t1")
        if dst.kind == "reg":
            reg = str(dst.value)
            self.emit(f"{mnemonic} {reg}, 0({areg})")
        else:
            res = "t2" if areg == "t1" else "t1"
            self.emit(f"{mnemonic} {res}, 0({areg})")
            self._store_slot(res, int(dst.value))

    def _lower_store(self, addr: Any, src: Any, mnemonic: str) -> None:
        areg = self._operand_reg(addr, "t1")
        if isinstance(src, Imm) and src.value == 0:
            sreg = "zero"
        else:
            sreg = self._operand_reg(src, "t2")
        self.emit(f"{mnemonic} {sreg}, 0({areg})")

    def _lower_bounds_check(self, instr: BoundsCheck) -> None:
        idx = instr.index
        length = instr.length
        if isinstance(idx, Imm):
            if idx.value >= length:
                self.emit("ebreak 0xBA")
            return
        loc = self._loc(idx)
        if loc.kind == "reg":
            ireg = str(loc.value)
            self.emit_li("t1", length)
            ok = self.new_label(".Lbc_")
            self.emit(f"bltu {ireg}, t1, {ok}")
            self.emit("ebreak 0xBA")
            self.label(ok)
        else:
            self._load_slot("t1", int(loc.value))
            self.emit_li("t2", length)
            ok = self.new_label(".Lbc_")
            self.emit(f"bltu t1, t2, {ok}")
            self.emit("ebreak 0xBA")
            self.label(ok)

    def _store_call_result(self, dst: int | None) -> None:
        if dst is None:
            return
        loc = self._loc(dst)
        if loc.kind == "reg":
            reg = str(loc.value)
            if reg != "a0":
                self.emit(f"mov {reg}, a0")
        else:
            self._store_slot("a0", int(loc.value))

    def _lower_call(self, instr: Call) -> None:
        if instr.name == "$syscall":
            if len(instr.args) != 5:
                raise IRError("internal syscall expects five operands")
            targets = ("a7", "a0", "a1", "a2", "a3")
            moves = [(('reg', targets[i]), self._source_spec(arg))
                     for i, arg in enumerate(instr.args)]
            self._emit_parallel_moves(moves)
            self.emit("syscall 0")
            self._store_call_result(instr.dst)
            return
        if instr.name == "$csrr":
            csr = instr.args[0]
            if not isinstance(csr, Imm):
                raise IRError("internal csrr expects an immediate CSR")
            self.emit(f"csrr a0, {csr.value & 0xFFFF}")
            self._store_call_result(instr.dst)
            return
        if instr.name == "$csrw":
            csr = instr.args[0]
            if not isinstance(csr, Imm):
                raise IRError("internal csrw expects an immediate CSR")
            self._emit_parallel_moves([(('reg', 'a0'), self._source_spec(instr.args[1]))])
            self.emit(f"csrw {csr.value & 0xFFFF}, a0")
            return
        if instr.name == "$trap_return":
            self.emit("iret")
            return
        moves: list[tuple[tuple[str, Any], tuple[str, Any]]] = []
        for index, arg in enumerate(instr.args):
            moves.append((("reg", f"a{index}"), self._source_spec(arg)))
        self._emit_parallel_moves(moves)
        self.emit(f"call fn_{instr.name}")
        self._store_call_result(instr.dst)

    def _lower_call_indirect(self, instr: CallIndirect) -> None:
        if isinstance(instr.target, Imm):
            self.emit_li("a0", instr.target.value)
        else:
            loc = self._loc(instr.target)
            if loc.kind == "reg":
                reg = str(loc.value)
                if reg != "a0":
                    self.emit(f"mov a0, {reg}")
            else:
                self._load_slot("a0", int(loc.value))
        self.emit("jalr lr, a0, 0")
        self._store_call_result(instr.dst)

    # ---- terminators --------------------------------------------------
    def _block_label(self, block_id: int) -> str:
        try:
            return self.block_labels[block_id]
        except KeyError as exc:
            raise IRError(f"branch to unknown block {block_id}") from exc

    def _emit_jump(self, label: str, next_label: str | None) -> None:
        if label != next_label:
            self.emit(f"j {label}")

    def _lower_term(self, term: Any, next_label: str | None, is_last: bool) -> None:
        if isinstance(term, Jump):
            self._emit_jump(self._block_label(term.target), next_label)
            return
        if isinstance(term, Branch):
            if isinstance(term.cond, Imm):
                chosen = term.true_block if term.cond.value != 0 else term.false_block
                self._emit_jump(self._block_label(chosen), next_label)
                return
            loc = self._loc(term.cond)
            if loc.kind == "reg":
                reg = str(loc.value)
            else:
                self._load_slot("t1", int(loc.value))
                reg = "t1"
            true_label = self._block_label(term.true_block)
            false_label = self._block_label(term.false_block)
            if true_label == false_label:
                self._emit_jump(true_label, next_label)
            elif true_label == next_label:
                self.emit(f"beq {reg}, zero, {false_label}")
            elif false_label == next_label:
                self.emit(f"bne {reg}, zero, {true_label}")
            else:
                self.emit(f"bne {reg}, zero, {true_label}")
                self.emit(f"j {false_label}")
            return
        if isinstance(term, BranchCmp):
            op = term.op
            if isinstance(term.left, Imm) and isinstance(term.right, Imm):
                if op not in self.BRANCH_MNEMONIC:
                    raise IRError(f"unknown comparison operator '{op}'")
                chosen = term.true_block if compare_const(op, term.left.value, term.right.value) \
                    else term.false_block
                self._emit_jump(self._block_label(chosen), next_label)
                return
            try:
                mnemonic = self.BRANCH_MNEMONIC[op]
            except KeyError as exc:
                raise IRError(f"unknown comparison operator '{op}'") from exc
            lreg = self._operand_reg(term.left, "t1")
            rreg = self._operand_reg(term.right, "t2")
            true_label = self._block_label(term.true_block)
            false_label = self._block_label(term.false_block)
            if true_label == false_label:
                self._emit_jump(true_label, next_label)
            elif true_label == next_label:
                inv = self.BRANCH_INVERSE[mnemonic]
                self.emit(f"{inv} {lreg}, {rreg}, {false_label}")
            elif false_label == next_label:
                self.emit(f"{mnemonic} {lreg}, {rreg}, {true_label}")
            else:
                self.emit(f"{mnemonic} {lreg}, {rreg}, {true_label}")
                self.emit(f"j {false_label}")
            return
        if isinstance(term, Return):
            if term.src is None:
                self.emit("movi a0, 0")
            else:
                self._operand_to_reg(term.src, "a0")
            if not is_last:
                self.emit(f"j {self.epilogue_label}")
            return
        raise IRError(f"unsupported IR terminator {type(term).__name__}")
