#!/usr/bin/env python3
"""Automated test runner for the GENESIS ecosystem.

Runs the unittest suite, records per-test status and timing in JSON, and
returns a non-zero exit code on failure.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from functools import partial
import json
import os
from pathlib import Path
import signal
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
        self._subtest_issues: dict[int, list[tuple[str, str]]] = {}

    def startTest(self, test):
        self._starts[id(test)] = time.perf_counter()
        self._subtest_issues.pop(id(test), None)
        super().startTest(test)

    def stopTest(self, test):
        tid = id(test)
        if tid in self._starts:
            issues = self._subtest_issues.get(tid, [])
            if issues:
                status = "error" if any(kind == "error" for kind, _ in issues) else "failed"
                detail = "\n".join(text for _, text in issues)
                self._record(test, status, detail)
            else:
                self._record(test, "error", "test ended without a recorded result")
        self._subtest_issues.pop(tid, None)
        super().stopTest(test)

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

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            kind = "failed" if issubclass(err[0], test.failureException) else "error"
            detail = f"{subtest}: {self._exc_info_to_string(err, test)}"
            self._subtest_issues.setdefault(id(test), []).append((kind, detail))

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, "expected_failure", self._exc_info_to_string(err, test))

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, "unexpected_success")


class TimeoutRecordingResult(RecordingResult):
    """Recording result that raises TimeoutError when one test runs too long."""

    def __init__(self, *args, timeout: float = 0.0, **kwargs):
        super().__init__(*args, **kwargs)
        self.timeout = timeout
        self._alarm_handler = None
        self._alarm_active = False

    def startTest(self, test):
        super().startTest(test)
        if self.timeout > 0 and hasattr(signal, "setitimer"):
            def _raise_timeout(signum, frame):
                raise TimeoutError(f"test timed out after {self.timeout:g}s")
            self._alarm_handler = signal.signal(signal.SIGALRM, _raise_timeout)
            signal.setitimer(signal.ITIMER_REAL, self.timeout)
            self._alarm_active = True

    def stopTest(self, test):
        if self._alarm_active and hasattr(signal, "setitimer"):
            signal.setitimer(signal.ITIMER_REAL, 0)
            if self._alarm_handler is not None:
                signal.signal(signal.SIGALRM, self._alarm_handler)
            self._alarm_active = False
        super().stopTest(test)


def iter_tests(suite):
    """Yield every TestCase in a (possibly nested) unittest suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_tests(item)
        else:
            yield item


def summarize_records(records: list[dict], *, fast_mode: bool, timestamp_utc: str,
                      duration_seconds: float, all_passed: bool) -> dict:
    """Build the machine-readable result document from per-test records."""
    passed = sum(1 for r in records if r["status"] == "passed")
    failed = sum(1 for r in records if r["status"] in ("failed", "unexpected_success"))
    errors = sum(1 for r in records if r["status"] == "error")
    skipped = sum(1 for r in records if r["status"] == "skipped")
    expected_failures = sum(1 for r in records if r["status"] == "expected_failure")
    return {
        "project": "GENESIS",
        "timestamp_utc": timestamp_utc,
        "fast_mode": fast_mode,
        "total": len(records),
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "expected_failures": expected_failures,
        "duration_seconds": duration_seconds,
        "all_passed": all_passed,
        "tests": records,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run GENESIS tests")
    parser.add_argument("--json", help="write machine-readable results to this path")
    parser.add_argument("--pattern", default="test_*.py")
    parser.add_argument("--filter", help="only run tests whose full name contains this text")
    parser.add_argument("--fast", action="store_true", help="skip long GUI/3D rendering tests")
    parser.add_argument("--no-build", action="store_true", help="do not rebuild stale disk image")
    parser.add_argument("--list", action="store_true", help="list discovered tests and exit")
    parser.add_argument("--failfast", action="store_true", help="stop after the first failure")
    parser.add_argument("--timeout", type=float, default=0.0,
                        help="timeout in seconds per test (0 = no timeout)")
    args = parser.parse_args(argv)
    if args.timeout < 0:
        print("test-runner: --timeout must not be negative", file=sys.stderr)
        return 2

    # Must be set before discovery: tests.helpers.FAST is read at import time.
    if args.fast:
        os.environ["GENESIS_FAST_TESTS"] = "1"
    else:
        os.environ.pop("GENESIS_FAST_TESTS", None)

    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"), pattern=args.pattern, top_level_dir=str(ROOT))
    if args.filter:
        needle = args.filter.lower()
        selected = [test for test in iter_tests(suite) if needle in test.id().lower()]
        if not selected:
            print(f"no tests match filter {args.filter!r}", file=sys.stderr)
            return 1
        suite = unittest.TestSuite(selected)
    if args.list:
        for test in iter_tests(suite):
            name = test.id()
            if "." in name:
                name = name.replace("tests.", "", 1)
            print(name)
        return 0

    started = time.perf_counter()
    if not args.no_build and _needs_build():
        print("[test-runner] disk image missing or stale; building...")
        from tools.build import build
        try:
            build(opt=1, verbose=False)
        except Exception as exc:
            print(f"[test-runner] build failed: {exc}", file=sys.stderr)
            return 1

    resultclass = (partial(TimeoutRecordingResult, timeout=args.timeout)
                   if args.timeout > 0 else RecordingResult)
    runner = unittest.TextTestRunner(verbosity=2, failfast=args.failfast, resultclass=resultclass)
    result: RecordingResult = runner.run(suite)
    duration = round(time.perf_counter() - started, 3)

    summary = summarize_records(
        result.records,
        fast_mode=args.fast,
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        duration_seconds=duration,
        all_passed=result.wasSuccessful(),
    )
    passed, failed, errors, skipped = (summary["passed"], summary["failed"],
                                       summary["errors"], summary["skipped"])
    expected = summary["expected_failures"]
    expected_text = f", {expected} expected failures" if expected else ""
    print(f"\n=== GENESIS test summary: {passed} passed, {failed} failed, {errors} errors, "
          f"{skipped} skipped{expected_text}, {summary['total']} total in {duration:.1f}s ===")
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"machine-readable results: {out}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
