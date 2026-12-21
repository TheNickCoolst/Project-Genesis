"""Dead-function elimination for typed Genesis ASTs.

Only functions reachable from the entry point, global initializers, direct
calls and ``fnptr(...)`` references are kept.  This also keeps trap/interrupt
handlers alive as long as a reachable function or a global initializer takes
their address with ``fnptr(handler)``.
"""
from __future__ import annotations

from dataclasses import fields
from typing import Any, Iterator

from .ast import CallExpr, FnDecl, Node, Program, StringLit, VarExpr
from .sema import Analysis


def _iter_nodes(value: Any) -> Iterator[Node]:
    if isinstance(value, Node):
        yield value
        for field_info in fields(value):
            yield from _iter_nodes(getattr(value, field_info.name))
    elif isinstance(value, list):
        for item in value:
            yield from _iter_nodes(item)


def _referenced_functions(root: Any, function_names: set[str]) -> list[str]:
    found: list[str] = []
    for node in _iter_nodes(root):
        if not isinstance(node, CallExpr):
            continue
        if node.name == "fnptr":
            target = getattr(node, "fn_name", None)
            if target is None and node.args and isinstance(node.args[0], VarExpr):
                target = node.args[0].name
            if target in function_names:
                found.append(target)
        elif node.name in function_names:
            found.append(node.name)
    return found


def _prune_strings(program: Program, analysis: Analysis) -> None:
    strings: list[str] = []
    seen: set[int] = set()
    for node in _iter_nodes(program):
        if not isinstance(node, StringLit):
            continue
        key = id(node)
        if key in seen:
            continue
        if key not in analysis.string_labels:
            continue
        seen.add(key)
        label = f".Lstr{len(strings)}"
        analysis.string_labels[key] = label
        node.label = label  # type: ignore[attr-defined]
        strings.append(node.value)
    analysis.strings = strings


def eliminate_dead_functions(program: Program, analysis: Analysis,
                             entry_symbol: str = "_start") -> list[str]:
    """Remove unreachable FnDecls from ``program`` and ``analysis``.

    Returns the names of the removed functions in declaration order.
    """
    defs: dict[str, FnDecl] = {}
    for decl in program.decls:
        if isinstance(decl, FnDecl):
            defs[decl.name] = decl
    names = set(defs)

    roots: set[str] = set()
    if "main" in names:
        roots.add("main")
    # Two supported entry forms: synthetic ``_start`` calls main, and tests
    # may link directly to ``fn_main`` (or another function symbol).
    if entry_symbol in names:
        roots.add(entry_symbol)
    if entry_symbol.startswith("fn_") and entry_symbol[3:] in names:
        roots.add(entry_symbol[3:])
    # Globals and constants are always part of the program; scan their
    # initializers for function references (for example fnptr(handler)).
    for decl in program.decls:
        if not isinstance(decl, FnDecl):
            roots.update(_referenced_functions(decl, names))

    reachable: set[str] = set()
    work = list(roots)
    while work:
        name = work.pop()
        if name in reachable or name not in defs:
            continue
        reachable.add(name)
        work.extend(_referenced_functions(defs[name].body, names))

    removed = [decl.name for decl in program.decls
               if isinstance(decl, FnDecl) and decl.name not in reachable]
    if removed:
        program.decls = [decl for decl in program.decls
                         if not (isinstance(decl, FnDecl) and decl.name not in reachable)]
        for name in removed:
            analysis.functions.pop(name, None)
        _prune_strings(program, analysis)
    return removed
