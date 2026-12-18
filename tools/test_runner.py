#!/usr/bin/env python3
"""Automated test runner for the GENESIS ecosystem.

Runs the unittest suite, records per-test status and timing in JSON, and
returns a non-zero exit code on failure.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _needs_build() -> bool:
    image = ROOT / "build" / "genesis.img"
    if not image.is_file():
        return True
    image_mtime = image.stat().st_mtime
    watched = [ROOT / "genesis", ROOT / "lib", ROOT / "os", ROOT / "apps", ROOT / "spec",
               ROOT / "tools" / "build.py", ROOT / "tools" / "mkfs.py"]
    for path in watched:
        if path.is_file():
            if path.stat().st_mtime > image_mtime:
                return True
        elif path.is_dir():
            for child in path.rglob("*"):
                if child.is_file() and "__pycache__" not in child.parts:
                    if child.stat().st_mtime > image_mtime:
                        return True
    return False


class RecordingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records: list[dict] = []
        self._starts: dict[int, float] = {}

    def startTest(self, test):
        self._starts[id(test)] = time.perf_counter()
        super().startTest(test)

    def _duration(self, test) -> float:
        return round(time.perf_counter() - self._starts.pop(id(test), time.perf_counter()), 4)

    def _record(self, test, status: str, detail: str = "") -> None:
        name = test.id()
        if "." in name:
            name = name.replace("tests.", "", 1)
        self.records.append({"name": name, "status": status, "duration_s": self._duration(test),
                             "detail": detail[:1200]})

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failed", self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error", self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "skipped", reason)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, "expected_failure", self._exc_info_to_string(err, test))

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, "unexpected_success")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run GENESIS tests")
    parser.add_argument("--json", help="write machine-readable results to this path")
    parser.add_argument("--pattern", default="test_*.py")
    parser.add_argument("--fast", action="store_true", help="skip long GUI/3D rendering tests")
    parser.add_argument("--no-build", action="store_true", help="do not rebuild stale disk image")
    args = parser.parse_args(argv)

    if args.fast:
        os.environ["GENESIS_FAST_TESTS"] = "1"
    else:
        os.environ.pop("GENESIS_FAST_TESTS", None)

    started = time.perf_counter()
    if not args.no_build and _needs_build():
        print("[test-runner] disk image missing or stale; building...")
        from tools.build import build
        try:
            build(opt=1, verbose=False)
        except Exception as exc:
            print(f"[test-runner] build failed: {exc}", file=sys.stderr)
            return 1

    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"), pattern=args.pattern, top_level_dir=str(ROOT))
    runner = unittest.TextTestRunner(verbosity=2, resultclass=RecordingResult)
    result: RecordingResult = runner.run(suite)
    duration = round(time.perf_counter() - started, 3)

    records = result.records
    passed = sum(1 for r in records if r["status"] == "passed")
    failed = sum(1 for r in records if r["status"] == "failed")
    errors = sum(1 for r in records if r["status"] == "error")
    skipped = sum(1 for r in records if r["status"] == "skipped")
    summary = {
        "project": "GENESIS",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "fast_mode": args.fast,
        "total": len(records),
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "duration_seconds": duration,
        "all_passed": result.wasSuccessful(),
        "tests": records,
    }
    print(f"\n=== GENESIS test summary: {passed} passed, {failed} failed, {errors} errors, "
          f"{skipped} skipped, {len(records)} total in {duration:.1f}s ===")
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"machine-readable results: {out}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
