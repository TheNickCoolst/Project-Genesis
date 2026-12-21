#!/usr/bin/env python3
"""Measure line coverage of genesis/ while running unittest tests.

Usage: python3 tools/coverage.py [--pattern test_*.py] [--json build/coverage.json] [--quiet]

Only the standard library is used (`trace`).  Tests run in-process with
unittest discovery; subprocesses started by tests are not traced.
"""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import sys
import trace
import types
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def executable_lines(path: Path) -> set[int]:
    source = path.read_text(encoding="utf-8")
    code = compile(source, str(path), "exec")
    lines: set[int] = set()
    stack = [code]
    while stack:
        current = stack.pop()
        for _start, _end, line in current.co_lines():
            if line is not None:
                lines.add(line)
        for const in current.co_consts:
            if isinstance(const, types.CodeType):
                stack.append(const)
    return lines


def measure(pattern: str = "test_*.py") -> tuple[dict, bool]:
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern=pattern)
    tracer = trace.Trace(count=1, trace=0)
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = tracer.runfunc(runner.run, suite)
    executed: dict[str, set[int]] = {}
    for (filename, lineno), count in tracer.results().counts.items():
        if count <= 0:
            continue
        try:
            rel = Path(filename).resolve().relative_to(ROOT).as_posix()
        except ValueError:
            continue
        executed.setdefault(rel, set()).add(lineno)
    files: dict[str, dict] = {}
    covered_total = 0
    total_lines = 0
    for path in sorted((ROOT / "genesis").rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        lines = executable_lines(path)
        if not lines:
            continue
        covered = len(lines & executed.get(rel, set()))
        total_lines += len(lines)
        covered_total += covered
        files[rel] = {
            "covered": covered,
            "total": len(lines),
            "percent": round(100.0 * covered / len(lines), 1),
        }
    summary = {
        "pattern": pattern,
        "tests_run": result.testsRun,
        "tests_ok": result.wasSuccessful(),
        "covered_lines": covered_total,
        "total_lines": total_lines,
        "percent": round(100.0 * covered_total / total_lines, 1) if total_lines else 0.0,
        "files": files,
    }
    return summary, result.wasSuccessful()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure line coverage of genesis/")
    parser.add_argument("--pattern", default="test_*.py",
                        help="unittest discovery file pattern (default: test_*.py)")
    parser.add_argument("--json", dest="json_path",
                        help="write the coverage summary as JSON to this path")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    summary, ok = measure(args.pattern)
    if args.json_path:
        out = Path(args.json_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if not args.quiet:
        for name, info in summary["files"].items():
            print(f"{name}: {info['covered']}/{info['total']} lines ({info['percent']} %)")
        print(f"TOTAL: {summary['covered_lines']}/{summary['total_lines']} lines "
              f"({summary['percent']} %, {summary['tests_run']} tests, pattern {summary['pattern']})")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
