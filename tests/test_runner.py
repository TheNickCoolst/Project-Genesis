"""Test runner helper and discovery tests."""
from __future__ import annotations

import contextlib
import io
from pathlib import Path
from functools import partial
import subprocess
import sys
import time
import unittest

from tools import test_runner

ROOT = Path(__file__).resolve().parent.parent


class TestTestRunner(unittest.TestCase):
    def test_summarize_records_schema_and_counts(self):
        records = [
            {"name": "a", "status": "passed", "duration_s": 0.1, "detail": ""},
            {"name": "b", "status": "skipped", "duration_s": 0.0, "detail": "fast"},
            {"name": "c", "status": "failed", "duration_s": 0.2, "detail": "x"},
            {"name": "d", "status": "error", "duration_s": 0.3, "detail": "y"},
        ]
        summary = test_runner.summarize_records(
            records, fast_mode=True, timestamp_utc="2026-01-01T00:00:00+00:00",
            duration_seconds=1.25, all_passed=False)
        self.assertEqual(summary["project"], "GENESIS")
        self.assertEqual((summary["total"], summary["passed"], summary["failed"],
                          summary["errors"], summary["skipped"]), (4, 1, 1, 1, 1))
        self.assertTrue(summary["fast_mode"])
        self.assertFalse(summary["all_passed"])
        self.assertEqual(summary["duration_seconds"], 1.25)
        self.assertEqual(summary["tests"], records)
        extra = records + [
            {"name": "e", "status": "expected_failure", "duration_s": 0.1, "detail": ""},
            {"name": "u", "status": "unexpected_success", "duration_s": 0.1, "detail": ""},
        ]
        extra_summary = test_runner.summarize_records(
            extra, fast_mode=False, timestamp_utc="2026-01-01T00:00:00+00:00",
            duration_seconds=1.5, all_passed=False)
        self.assertEqual((extra_summary["total"], extra_summary["passed"], extra_summary["failed"],
                          extra_summary["errors"], extra_summary["skipped"],
                          extra_summary["expected_failures"]), (6, 1, 2, 1, 1, 1))

    def test_per_test_timeout_marks_error_and_clears_alarm(self):
        class SlowSample(unittest.TestCase):
            def test_slow(self):
                time.sleep(0.5)

        buf = io.StringIO()
        runner = unittest.TextTestRunner(
            stream=buf, verbosity=0,
            resultclass=partial(test_runner.TimeoutRecordingResult, timeout=0.05))
        result = runner.run(unittest.TestSuite([SlowSample("test_slow")]))
        self.assertFalse(result.wasSuccessful())
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.records[0]["status"], "error")
        self.assertIn("timed out", result.records[0]["detail"])

    def test_list_discovers_without_running(self):
        # A failing subtest must still produce a failed JSON record for its parent test.
        class SubtestSample(unittest.TestCase):
            def test_subtests(self):
                for value in (1, 2):
                    with self.subTest(value=value):
                        self.assertEqual(value, 1)

        buf = io.StringIO()
        result = unittest.TextTestRunner(stream=buf, verbosity=0,
                                         resultclass=test_runner.RecordingResult).run(
            unittest.TestSuite([SubtestSample("test_subtests")]))
        self.assertFalse(result.wasSuccessful())
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.records[0]["status"], "failed")
        summary = test_runner.summarize_records(
            result.records, fast_mode=False, timestamp_utc="2026-01-01T00:00:00+00:00",
            duration_seconds=0.1, all_passed=result.wasSuccessful())
        self.assertEqual((summary["total"], summary["passed"], summary["failed"]), (1, 0, 1))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = test_runner.main(["--list", "--pattern", "test_cli.py"])
        self.assertEqual(code, 0)
        out = buf.getvalue()
        self.assertIn("test_cli.TestCLI.test_version_and_isa_doc", out)
        self.assertNotIn("Ran ", out)

    def test_documented_test_counts_match_discovered_suite(self):
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "sync_doc_counts.py"), "--check"],
            cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
