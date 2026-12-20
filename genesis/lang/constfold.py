"""Shared 32-bit constant-folding rules for the Genesis compiler.

Sema, the IR optimizer and the IR backend all use these helpers so compile-time
constants, O3 folding and lowering agree on signed/unsigned behavior.
"""
from __future__ import annotations


def to_u32(value: int) -> int:
    return int(value) & 0xFFFFFFFF


def to_s32(value: int) -> int:
    value = to_u32(value)
    return value - 0x100000000 if value & 0x80000000 else value


def fold_unary(op: str, value: int) -> int | None:
    v = to_u32(value)
    if op == "-":
        return to_u32(-v)
    if op == "~":
        return (~v) & 0xFFFFFFFF
    if op == "!":
        return (v ^ 1) & 0xFFFFFFFF
    return None


def fold_binary(op: str, left: int, right: int) -> int | None:
    """Fold two 32-bit constants, or return None for unknown/trapping ops."""
    a, b = to_u32(left), to_u32(right)
    if op == "+":
        return to_u32(a + b)
    if op == "-":
        return to_u32(a - b)
    if op == "*":
        return to_u32(a * b)
    if op in ("/", "%"):
        if b == 0:
            return None
        sa, sb = to_s32(a), to_s32(b)
        if op == "/":
            q = abs(sa) // abs(sb)
            if (sa < 0) != (sb < 0):
                q = -q
            return to_u32(q)
        r = abs(sa) % abs(sb)
        if sa < 0:
            r = -r
        return to_u32(r)
    if op == "&":
        return a & b
    if op == "|":
        return a | b
    if op == "^":
        return a ^ b
    if op == "<<":
        return to_u32(a << (b & 31))
    if op == ">>":
        return to_u32(to_s32(a) >> (b & 31))
    if op == "<":
        return 1 if to_s32(a) < to_s32(b) else 0
    if op == "<=":
        return 1 if to_s32(a) <= to_s32(b) else 0
    if op == ">":
        return 1 if to_s32(a) > to_s32(b) else 0
    if op == ">=":
        return 1 if to_s32(a) >= to_s32(b) else 0
    if op == "==":
        return 1 if a == b else 0
    if op == "!=":
        return 1 if a != b else 0
    return None


def compare_const(op: str, left: int, right: int) -> bool:
    result = fold_binary(op, left, right)
    if result is None:
        raise ValueError(f"unknown comparison operator '{op}'")
    return bool(result)
