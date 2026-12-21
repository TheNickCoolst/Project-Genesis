"""Test runner helper and discovery tests."""
from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
import re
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
        loader = unittest.defaultTestLoader
        count = loader.discover(str(ROOT / "tests"), pattern="test_*.py").countTestCases()
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        results = (ROOT / "TEST_RESULTS.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"Automatisierte Tests \((\d+) Tests", readme), [str(count)])
        self.assertEqual(re.findall(r"tests/\s+(\d+) unittest-Tests", readme), [str(count)])
        self.assertEqual(re.findall(r"\| Tests gesamt \| \*\*(\d+)\*\* \|", results), [str(count)])
        self.assertEqual(re.findall(r"\| bestanden \| \*\*(\d+)\*\* \|", results), [str(count)])
        self.assertEqual(re.findall(r"\| \*\*Gesamt\*\* \| \*\*(\d+)\*\* \|", results), [str(count)])
        modules = {}
        for path in sorted((ROOT / "tests").glob("test_*.py")):
            module = importlib.import_module(f"tests.{path.stem}")
            modules[path.stem] = loader.loadTestsFromModule(module).countTestCases()
        documented = {name: int(num) for name, num in re.findall(
            r"\| `tests/(test_\w+)\.py` \| \*{0,2}(\d+)\*{0,2} \|", results)}
        self.assertEqual(documented, modules)

        project_state = (ROOT / "PROJECT_STATE.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"\*\*(\d+)/\d+ bestanden\*\*", project_state), [str(count)])
        breakdown = re.findall(
            r"\*\*Tests gesamt (\d+):\*\*\s+ISA (\d+), CPU (\d+), Toolchain (\d+), Sprache (\d+), "
            r"FS (\d+), Debugger (\d+),\s+Boot (\d+).*?CLI (\d+), Runner (\d+)",
            project_state, re.S)
        self.assertEqual(len(breakdown), 1)
        total, isa, cpu, toolchain, lang, fs, debug, boot, cli, runner = (int(v) for v in breakdown[0])
        self.assertEqual(total, count)
        self.assertEqual(
            {"test_isa": isa, "test_cpu": cpu, "test_toolchain": toolchain, "test_lang": lang,
             "test_fs": fs, "test_debug": debug, "test_boot": boot, "test_cli": cli,
             "test_runner": runner},
            modules)

        final_report = (ROOT / "FINAL_REPORT.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"\*\*(\d+)/\d+ bestanden\*\*", final_report), [str(count)])
        self.assertEqual(re.findall(r"(\d+) grüne Tests", final_report), [str(count)])
        self.assertEqual(re.findall(r"\((\d+) substanzielle\)", final_report), [str(count)])
        self.assertEqual(re.findall(r"durch\s+(\d+)\s+Tests", final_report), [str(count)])


if __name__ == "__main__":
    unittest.main()
