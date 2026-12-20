"""Linear-scan register allocation for the Genesis IR.

The allocator works on the virtual registers of one ``IRFunction`` after
liveness analysis over its CFG.  Allocatable registers are ``a0..a7`` and
``t0``; ``t1`` and ``t2`` are reserved code-generation scratch registers,
``fp``/``sp``/``lr`` are fixed by the calling convention and ``zero`` is
constant.  All allocatable registers are caller-saved: a virtual register
whose live interval strictly spans a call is forced into a stack spill slot.
Virtual registers that do not fit into the ten registers are spilled
eagerly (spill-everywhere): every use reloads from the slot and every
definition stores to it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .ir import (
    Call,
    CallIndirect,
    IRError,
    IRFunction,
    Liveness,
    compute_liveness,
)

ALLOCATABLE_REGS: tuple[str, ...] = ("a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "t0")
SCRATCH_REGS: tuple[str, ...] = ("t1", "t2")
REG_ORDER = {name: index for index, name in enumerate(ALLOCATABLE_REGS)}


@dataclass(frozen=True)
class Location:
    """Final storage location of a virtual register."""

    kind: str  # "reg" or "slot"
    value: str | int  # register name or positive frame offset (address = fp - value)


@dataclass
class Interval:
    vreg: int
    start: int
    end: int
    forced_spill: bool = False
    location: Location | None = None


@dataclass
class RegAllocStats:
    virtual_registers: int = 0
    intervals: int = 0
    allocated_registers: int = 0
    spilled: int = 0
    forced_spills: int = 0
    pressure_spills: int = 0
    spill_slots: int = 0
    call_sites: int = 0
    max_active: int = 0
    registers_used: list[str] = field(default_factory=list)


@dataclass
class RegAllocResult:
    locations: dict[int, Location]
    intervals: dict[int, Interval]
    spill_slots: int
    frame_size: int
    stats: RegAllocStats


def _collect_intervals(fn: IRFunction, liveness: Liveness) -> tuple[dict[int, tuple[int, int]], list[int]]:
    """Turn CFG liveness into conservative linear live intervals.

    Positions follow the code emission order (``fn.blocks`` order).  A
    virtual register's interval covers every instruction/terminator it is
    used or defined in plus the boundaries of blocks where it is live in or
    live out.  This is conservative across loops and branches, which is safe
    for register allocation.
    """
    first: dict[int, int] = {}
    last: dict[int, int] = {}
    call_positions: set[int] = set()

    def touch(vreg: int, pos: int) -> None:
        if vreg not in first or pos < first[vreg]:
            first[vreg] = pos
        if vreg not in last or pos > last[vreg]:
            last[vreg] = pos

    pos = 0
    for block in fn.blocks:
        block_start = pos
        for instr in block.instrs:
            if isinstance(instr, (Call, CallIndirect)):
                call_positions.add(pos)
            for reg in instr.uses():
                touch(reg, pos)
            for reg in instr.defs():
                touch(reg, pos)
            pos += 1
        if block.term is not None:
            for reg in block.term.uses():
                touch(reg, pos)
            pos += 1
        block_end = pos - 1
        if block_start <= block_end:
            for reg in liveness.live_in.get(block.id, ()):
                touch(reg, block_start)
            for reg in liveness.live_out.get(block.id, ()):
                touch(reg, block_end)
    intervals = {vreg: (first[vreg], last[vreg]) for vreg in first}
    return intervals, sorted(call_positions)


def _live_across_calls(fn: IRFunction, liveness: Liveness) -> set[int]:
    """Return virtual registers whose values survive across a call.

    Uses instruction-level backward liveness inside each block, seeded with the
    CFG live-out set, so a loop-carried value is found even when its linear
    interval starts at the call position.  A call's own result destination is
    not live across that call.
    """
    crossing: set[int] = set()
    for block in fn.blocks:
        live = set(liveness.live_out.get(block.id, ()))
        if block.term is not None:
            live.update(block.term.uses())
        for instr in reversed(block.instrs):
            defs = set(instr.defs())
            if isinstance(instr, (Call, CallIndirect)):
                crossing.update(reg for reg in live if reg not in defs)
            live.difference_update(defs)
            live.update(instr.uses())
    return crossing


def allocate_registers(fn: IRFunction, *, liveness: Liveness | None = None) -> RegAllocResult:
    """Allocate registers and spill slots for one IR function with linear scan."""
    if liveness is None:
        liveness = compute_liveness(fn)
    raw_intervals, call_positions = _collect_intervals(fn, liveness)
    ordered = [Interval(vreg, start, end) for vreg, (start, end) in raw_intervals.items()]
    ordered.sort(key=lambda iv: (iv.start, iv.end, iv.vreg))

    # (1) Values live across a call must live in memory because all
    # allocatable registers are caller-saved.
    call_crossing = _live_across_calls(fn, liveness)
    for iv in ordered:
        if iv.vreg in call_crossing:
            iv.forced_spill = True

    original_frame = fn.frame_size
    slot_count = 0
    forced_count = 0
    pressure_count = 0

    def assign_slot(iv: Interval) -> None:
        nonlocal slot_count
        offset = original_frame + 4 * (slot_count + 1)
        iv.location = Location("slot", offset)
        slot_count += 1

    # (2) Forced spills get slots first (in interval order, deterministic).
    for iv in ordered:
        if iv.forced_spill:
            assign_slot(iv)
            forced_count += 1

    # (3) Linear scan over all other intervals.
    active: list[Interval] = []
    free_regs: list[str] = list(ALLOCATABLE_REGS)
    used_regs: set[str] = set()
    max_active = 0

    for iv in ordered:
        if iv.forced_spill:
            continue
        # Intervals that end at this instruction may share a register with a
        # definition at the same instruction: all lowerings read operands
        # before writing a destination.
        for other in list(active):
            if other.end <= iv.start:
                active.remove(other)
                assert other.location is not None and other.location.kind == "reg"
                free_regs.append(str(other.location.value))
        free_regs.sort(key=lambda name: REG_ORDER[name])
        max_active = max(max_active, len(active) + 1)

        if free_regs:
            reg = free_regs.pop(0)
            iv.location = Location("reg", reg)
            active.append(iv)
            used_regs.add(reg)
            continue

        candidates = active + [iv]
        victim = max(candidates, key=lambda item: (item.end, item.vreg))
        if victim is iv:
            assign_slot(iv)
            pressure_count += 1
            continue
        # Spill the active interval with the farthest end and reuse its register.
        active.remove(victim)
        freed_reg = str(victim.location.value) if victim.location else ""
        if not freed_reg:
            raise IRError("internal register allocator error: active interval without register")
        victim.location = None
        assign_slot(victim)
        pressure_count += 1
        iv.location = Location("reg", freed_reg)
        active.append(iv)
        used_regs.add(freed_reg)

    locations = {iv.vreg: iv.location for iv in ordered if iv.location is not None}
    allocated = sum(1 for iv in ordered if iv.location and iv.location.kind == "reg")
    spilled = sum(1 for iv in ordered if iv.location and iv.location.kind == "slot")
    stats = RegAllocStats(
        virtual_registers=fn.vreg_count,
        intervals=len(ordered),
        allocated_registers=allocated,
        spilled=spilled,
        forced_spills=forced_count,
        pressure_spills=pressure_count,
        spill_slots=slot_count,
        call_sites=len(call_positions),
        max_active=max_active,
        registers_used=[name for name in ALLOCATABLE_REGS if name in used_regs],
    )
    return RegAllocResult(
        locations=locations,
        intervals={iv.vreg: iv for iv in ordered},
        spill_slots=slot_count,
        frame_size=original_frame + 4 * slot_count,
        stats=stats,
    )
