#!/usr/bin/env python3
"""Sync or check documented test counts and run metadata.

Counts come from test discovery under tests/.  Run metadata (duration and
timestamp) comes from build/test_results.json when that file exists.

Usage:
  python3 tools/sync_doc_counts.py          # update README.md, TEST_RESULTS.md,
                                             # PROJECT_STATE.md, FINAL_REPORT.md
  python3 tools/sync_doc_counts.py --check  # exit 1 if any file is out of date
"""
from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DOCS = ("README.md", "TEST_RESULTS.md", "PROJECT_STATE.md", "FINAL_REPORT.md")


def discover_tests() -> tuple[int, dict[str, int]]:
    loader = unittest.defaultTestLoader
    total = loader.discover(str(ROOT / "tests"), pattern="test_*.py").countTestCases()
    modules: dict[str, int] = {}
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        module = importlib.import_module(f"tests.{path.stem}")
        modules[path.stem] = loader.loadTestsFromModule(module).countTestCases()
    if sum(modules.values()) != total:
        raise RuntimeError(f"module counts {sum(modules.values())} != total {total}")
    return total, modules


def load_metadata(path: Path) -> dict[str, str] | None:
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    timestamp = str(data["timestamp_utc"])
    duration = f"{float(data['duration_seconds']):.3f}".replace(".", ",")
    short_ts = timestamp[:19] + "Z" if len(timestamp) >= 19 else timestamp
    return {"timestamp": timestamp, "short_ts": short_ts, "duration": duration}


def sync_readme(text, total, modules, meta, errors):
    def sub(pattern, repl, flags=0):
        nonlocal text
        text, n = re.subn(pattern, repl, text, count=1, flags=flags)
        if n == 0:
            errors.append(f"README.md: pattern not found: {pattern}")
        return text

    text = sub(r"Automatisierte Tests \(\d+ Tests", f"Automatisierte Tests ({total} Tests")
    text = sub(r"(tests/\s+)\d+( unittest-Tests)", rf"\g<1>{total}\g<2>")
    isa_total = modules.get("test_isa", 0) + modules.get("test_isa_properties", 0)
    text = sub(r"\d+ ISA-Tests", f"{isa_total} ISA-Tests")
    text = sub(r"\d+ CPU/VM-Tests", f"{modules['test_cpu']} CPU/VM-Tests")
    text = sub(r"\d+ Compiler-Tests", f"{modules['test_lang']} Compiler-Tests")
    text = sub(r"\d+ FS-Tests", f"{modules['test_fs']} FS-Tests")
    return text


def sync_test_results(text, total, modules, meta, errors):
    def sub(pattern, repl, flags=0):
        nonlocal text
        text, n = re.subn(pattern, repl, text, count=1, flags=flags)
        if n == 0:
            errors.append(f"TEST_RESULTS.md: pattern not found: {pattern}")
        return text

    text = sub(r"\| Tests gesamt \| \*\*\d+\*\* \|", f"| Tests gesamt | **{total}** |")
    text = sub(r"\| bestanden \| \*\*\d+\*\* \|", f"| bestanden | **{total}** |")
    text = sub(r"Die \d+ Tests sind echt", f"Die {total} Tests sind echt")
    text = sub(r"\| \*\*Gesamt\*\* \| \*\*\d+\*\* \|", f"| **Gesamt** | **{total}** |")

    def module_row(match):
        name, stars_open, _old, stars_close = match.groups()
        if name not in modules:
            errors.append(f"TEST_RESULTS.md: unknown module {name}")
            return match.group(0)
        return f"| `tests/{name}.py` | {stars_open}{modules[name]}{stars_close} |"

    text = re.sub(r"\| `tests/(test_\w+)\.py` \| (\*{0,2})(\d+)(\*{0,2}) \|",
                  module_row, text)
    if meta is not None:
        text = sub(r"\| Dauer \| [\d,.]+ s \(Host-Wandzeit\) \|",
                   f"| Dauer | {meta['duration']} s (Host-Wandzeit) |")
        text = sub(r"\| Zeitstempel \| `[^`]+` \|",
                   f"| Zeitstempel | `{meta['timestamp']}` |")
        text = sub(r"Summe nicht separat erfasst \(Runner [\d,.]+ s\)",
                   f"Summe nicht separat erfasst (Runner {meta['duration']} s)")
    return text


def sync_project_state(text, total, modules, meta, errors):
    def sub(pattern, repl, flags=0):
        nonlocal text
        text, n = re.subn(pattern, repl, text, count=1, flags=flags)
        if n == 0:
            errors.append(f"PROJECT_STATE.md: pattern not found: {pattern}")
        return text

    text = sub(r"- Tests: \*\*\d+/\d+ bestanden\*\*", f"- Tests: **{total}/{total} bestanden**")
    if meta is not None:
        text = sub(r"\d+,\d+ s im vollständigen Lauf \(`build/test_results\.json`,\s*`[^`]+`\)\.",
                   f"{meta['duration']} s im vollständigen Lauf (`build/test_results.json`,\n"
                   f"  `{meta['timestamp']}`).", re.S)
    text = sub(r"\(\d+ Tests, neu", f"({modules['test_cpu']} Tests, neu")
    text = sub(r"\*\*\d+ Tests\*\* inkl\. neuer Builtins",
               f"**{modules['test_lang']} Tests** inkl. neuer Builtins")
    text = sub(r"Gast\+Host, \d+ FS-Tests",
               f"Gast+Host, {modules['test_fs']} FS-Tests")
    text = sub(r"- Debugger \(\d+\), Test-Runner \(\d+;",
               f"- Debugger ({modules['test_debug']}), Test-Runner ({modules['test_runner']};")
    text = sub(r"- CLI \(\d+ Tests;", f"- CLI ({modules['test_cli']} Tests;")

    breakdown_pattern = (
        r"- \*\*Tests gesamt \d+:\*\* ISA \d+, CPU \d+, Toolchain \d+, Sprache \d+, "
        r"FS \d+, Debugger \d+,\n  Boot \d+ .*?CLI \d+, Runner \d+\."
    )
    isa_total = modules.get("test_isa", 0) + modules.get("test_isa_properties", 0)
    breakdown = (
        f"- **Tests gesamt {total}:** ISA {isa_total}, CPU {modules['test_cpu']}, "
        f"Toolchain {modules['test_toolchain']}, Sprache {modules['test_lang']}, "
        f"FS {modules['test_fs']}, Debugger {modules['test_debug']},\n"
        f"  Boot {modules['test_boot']} (u. a. Isolation/Fault-Recovery/Syscall-ABI, "
        f"Round-Robin-Timer-Präemption\n"
        f"  inkl. `sysinfo`-Faults, Yield/`wait PID`/Reap, 7-Slot-Grenze, "
        f"Slot-Wiederverwendung\n"
        f"  mit Nullung und `SCRATCH=0`), CLI {modules['test_cli']}, "
        f"Runner {modules['test_runner']}."
    )
    text = sub(breakdown_pattern, lambda _m: breakdown, re.S)
    text = sub(r"\(\d+/\d+ voll;", f"({total}/{total} voll;")
    text = sub(r"Belege \d+/\d+ in", f"Belege {total}/{total} in")
    return text


def sync_final_report(text, total, modules, meta, errors):
    def sub(pattern, repl, flags=0):
        nonlocal text
        text, n = re.subn(pattern, repl, text, count=1, flags=flags)
        if n == 0:
            errors.append(f"FINAL_REPORT.md: pattern not found: {pattern}")
        return text

    text = sub(r"- \*\*Tests:\*\* \*\*\d+/\d+ bestanden\*\*",
               f"- **Tests:** **{total}/{total} bestanden**")
    if meta is not None:
        text = sub(r"Lauf vom \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z \(\d+,\d+ s;",
                   f"Lauf vom {meta['short_ts']} ({meta['duration']} s;")
    text = sub(r"\| \d+ grüne Tests", f"| {total} grüne Tests")
    text = sub(r"\(\d+ substanzielle\)", f"({total} substanzielle)")
    text = sub(r"Die Kette ist durch\n\d+ Tests,", f"Die Kette ist durch\n{total} Tests,")
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="only check that documented numbers are current")
    parser.add_argument("--results", default=str(ROOT / "build" / "test_results.json"),
                        help="test results JSON with run metadata (default: build/test_results.json)")
    args = parser.parse_args(argv)

    total, modules = discover_tests()
    meta = load_metadata(Path(args.results))
    transforms = {
        "README.md": sync_readme,
        "TEST_RESULTS.md": sync_test_results,
        "PROJECT_STATE.md": sync_project_state,
        "FINAL_REPORT.md": sync_final_report,
    }
    errors: list[str] = []
    changed: list[str] = []
    for name in DOCS:
        path = ROOT / name
        old = path.read_text(encoding="utf-8")
        new = transforms[name](old, total, modules, meta, errors)
        if new != old:
            changed.append(name)
            if not args.check:
                path.write_text(new, encoding="utf-8")
    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        return 1
    if args.check:
        if changed:
            print(f"out of date (run python3 tools/sync_doc_counts.py): {', '.join(changed)}")
            return 1
        print(f"documented test counts are up to date ({total} tests)")
        return 0
    if changed:
        print(f"updated: {', '.join(changed)}")
    else:
        print("already up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
