"""End-to-end command-line interface tests."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent


def cli(*args: str, input_text: str | None = None, timeout: int = 60):
    return subprocess.run([sys.executable, "-m", "genesis", *args], cwd=ROOT,
                          input=input_text, capture_output=True, text=True, timeout=timeout)


class TestCLI(unittest.TestCase):
    def test_version_and_isa_doc(self):
        r = cli("--version")
        self.assertEqual(r.returncode, 0)
        self.assertIn("GENESIS", r.stdout)
        r = cli("isa-doc")
        self.assertEqual(r.returncode, 0)
        self.assertIn("# GENESIS-ISA", r.stdout)
        self.assertIn("| `0x13` | `div`", r.stdout)

    def test_compile_run_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "prog.gen"
            out = Path(tmp) / "prog.gex"
            obj = Path(tmp) / "prog.geno"
            src.write_text("""
            use std;
            fn main() -> int {
                print_int(6 * 7);
                println();
                return 42;
            }
            """)
            r = cli("compile", str(src), "-o", str(out), "--obj", str(obj), "--opt", "2")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(out.is_file() and obj.is_file())
            self.assertIn("compiled", r.stdout)
            r = cli("run", str(out))
            self.assertEqual(r.returncode, 42, r.stderr)
            self.assertEqual(r.stdout, "42\n")
            r = cli("info", str(out))
            self.assertIn("magic", r.stdout)
            r = cli("info", str(obj))
            self.assertIn("object entry", r.stdout)
            bad = Path(tmp) / "bad.gen"
            bad.write_text("fn main() -> int { let x: int = 1; x = 2; return x; }")
            r = cli("compile", str(bad), "-o", str(Path(tmp) / "bad.gex"))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("error[types]", r.stderr)
            self.assertIn("immutable", r.stderr)
            r = cli("compile", str(Path(tmp) / "missing.gen"))
            self.assertEqual(r.returncode, 1)
            self.assertIn("compile error", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_asm_link_disasm_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "p.asm"
            obj = Path(tmp) / "p.geno"
            exe = Path(tmp) / "p.gex"
            src.write_text("""
            .global _start
            .text
            _start:
              movi a0, 5
              addi a0, a0, 4
              call twice
              exit a0
            twice:
              add a0, a0, a0
              ret
            """)
            r = cli("asm", str(src), "-o", str(obj))
            self.assertEqual(r.returncode, 0, r.stderr)
            r = cli("link", str(obj), "-o", str(exe), "--entry", "_start")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = cli("disasm", str(exe), "--info")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("movi a0, 5", r.stdout)
            self.assertIn("jal lr", r.stdout)
            info_line = r.stdout.splitlines()[0]
            info = json.loads(info_line)
            self.assertEqual(info["format"], "GEX1")
            self.assertEqual(info["entry"], "0x00010000")
            r = cli("run", str(exe))
            self.assertEqual(r.returncode, 18, r.stderr)

    def test_debugger_and_profile_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "loop.gen"
            exe = Path(tmp) / "loop.gex"
            src.write_text("fn main() -> int { let mut s: int = 0; for i in 1..=5 { s += i; } return s; }")
            r = cli("compile", str(src), "-o", str(exe), "--quiet")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = cli("profile", str(exe))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("top opcodes", r.stdout)
            self.assertIn("hotspots:", r.stdout)
            self.assertIn("steps=", r.stdout)
            # Scripted debugger session: list registers, single-step 3 times, continue, quit.
            commands = "r\ns\ns\ns\nc 100000\nq\n"
            r = cli("debug", str(exe), input_text=commands)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("GENESIS-DEBUG", r.stdout)
            self.assertIn("stop: halted", r.stdout)
            patch = "p 0x20000 0x12345678\nm 0x20000 1\np 0x20002 1\nq\n"
            r = cli("debug", str(exe), input_text=patch)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("patched 0x00020000: 0x00000000 -> 0x12345678", r.stdout)
            self.assertIn("12345678", r.stdout)
            self.assertIn("error:", r.stdout)

    def test_fsck_cli_on_boot_image(self):
        image = ROOT / "build" / "genesis.img"
        if not image.is_file():
            self.skipTest("boot image not built")
        r = cli("fsck", str(image))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("fsck: clean", r.stdout)

    def test_info_json_for_executable_and_object(self):
        from tools.mkfs import GFSImage
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "prog.gen"
            src.write_text("fn main() -> int { return 1; }\n")
            exe = Path(tmp) / "prog.gex"
            obj = Path(tmp) / "prog.geno"
            r = cli("compile", str(src), "-o", str(exe), "--obj", str(obj), "--quiet")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = cli("info", str(exe), "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            exe_info = json.loads(r.stdout)
            self.assertEqual(exe_info["format"], "GEX1")
            self.assertEqual(exe_info["entry"], "0x00010000")
            self.assertGreater(exe_info["code_size"], 0)
            r = cli("info", str(obj), "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            obj_info = json.loads(r.stdout)
            self.assertEqual(obj_info["format"], "GENO1")
            self.assertEqual(obj_info["entry"], "_start")
            self.assertEqual([s["name"] for s in obj_info["sections"]], [".text", ".data"])
            self.assertEqual(obj_info["symbols"][0]["name"], "_start")
            fs = Path(tmp) / "fs.img"
            fs.write_bytes(bytes(GFSImage().data))
            r = cli("info", str(fs), "--json")
            self.assertEqual(r.returncode, 1)
            self.assertIn("only available for GEX1 and GENO1", r.stderr)
            self.assertEqual(r.stdout, "")

    def test_info_gfs_images_and_unknown_format(self):
        from tools.mkfs import GFSImage, build_disk_image
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "fs.img"
            raw.write_bytes(bytes(GFSImage().data))
            r = cli("info", str(raw))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("GFS1 filesystem", r.stdout)
            self.assertIn("genesis fsck", r.stdout)
            disk = Path(tmp) / "disk.img"
            kernel = b"GEX1" + b"\x00" * 28 + b"K" * 64
            disk.write_bytes(build_disk_image(b"B" * 16, kernel, GFSImage()))
            r = cli("info", str(disk))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("disk image", r.stdout)
            self.assertIn("GFS1 filesystem", r.stdout)
            self.assertIn("genesis fsck", r.stdout)
            unknown = Path(tmp) / "unknown.bin"
            unknown.write_bytes(b"not a genesis file")
            r = cli("info", str(unknown))
            self.assertEqual(r.returncode, 1)
            self.assertIn("unrecognized file format", r.stderr)
            self.assertEqual(r.stdout, "")
            r = cli("info", str(Path(tmp) / "missing.bin"))
            self.assertEqual(r.returncode, 1)
            self.assertIn("info error", r.stderr)
            for suffix, payload in (("bad.gex", b"GEX1" + b"\x00" * 10),
                                    ("bad.geno", b"GENO" + b"\x00" * 5)):
                broken = Path(tmp) / suffix
                broken.write_bytes(payload)
                r = cli("info", str(broken))
                self.assertEqual(r.returncode, 1, suffix)
                self.assertIn("info error", r.stderr)
                self.assertNotIn("Traceback", r.stderr)
                self.assertEqual(r.stdout, "")
            short_disk = Path(tmp) / "short_disk.img"
            short_disk.write_bytes(b"\x00" * (512 * 512) + struct.pack("<I", 0x31465347))
            r = cli("info", str(short_disk))
            self.assertEqual(r.returncode, 1)
            self.assertIn("info error", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_compile_backend_option_and_link_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "ok.gen"
            src.write_text("fn main() -> int { return 6 * 7; }")
            exe = Path(tmp) / "ok.gex"
            r = cli("compile", str(src), "-o", str(exe), "--opt", "3", "--backend", "ir")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("backend=ir", r.stdout)
            self.assertIn("opt=3", r.stdout)
            self.assertIn("ir_opt_", r.stdout)
            r = cli("run", str(exe))
            self.assertEqual(r.returncode, 42, r.stderr)
            r = cli("compile", str(src), "-o", str(exe), "--opt", "2", "--backend", "stack")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("backend=stack", r.stdout)
            bad_asm = Path(tmp) / "bad.asm"
            bad_obj = Path(tmp) / "bad.geno"
            bad_exe = Path(tmp) / "bad.gex"
            bad_asm.write_text("""
            .global _start
            .text
            _start:
              call missing_symbol
              exit zero
            """)
            r = cli("asm", str(bad_asm), "-o", str(bad_obj))
            self.assertEqual(r.returncode, 0, r.stderr)
            r = cli("link", str(bad_obj), "-o", str(bad_exe))
            self.assertEqual(r.returncode, 1)
            self.assertIn("link error", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_build_help_shows_example(self):
        r = cli("build", "--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("examples:", r.stdout)
        self.assertIn("genesis build --opt 1", r.stdout)

    def test_boot_help_shows_example(self):
        r = cli("boot", "--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("examples:", r.stdout)
        self.assertIn("genesis boot build/genesis.img --input", r.stdout)

    def test_compile_help_shows_example(self):
        r = cli("compile", "--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("examples:", r.stdout)
        self.assertIn("genesis compile apps/fib.gen --opt 3 --backend ir", r.stdout)

    def test_fsck_help_shows_example(self):
        r = cli("fsck", "--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("examples:", r.stdout)
        self.assertIn("genesis fsck build/genesis.img", r.stdout)

    def test_test_help_shows_example(self):
        r = cli("test", "--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("examples:", r.stdout)
        self.assertIn("genesis test --json build/test_results.json", r.stdout)

    def test_test_filter_selects_matching_tests(self):
        r = cli("test", "--no-build", "--pattern", "test_runner.py",
                "--filter", "test_list_discovers_without_running")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 passed", r.stdout)
        self.assertIn("1 total", r.stdout)
        r = cli("test", "--no-build", "--pattern", "test_runner.py",
                "--filter", "test_list", "--list", "--timeout", "5")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(),
                         "test_runner.TestTestRunner.test_list_discovers_without_running")
        r = cli("test", "--no-build", "--pattern", "test_runner.py",
                "--filter", "no_such_test_name", "--list")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no tests match filter", r.stderr)

    def test_doctor_reports_environment_and_artifacts(self):
        r = cli("doctor")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for marker in ("[ok] python:", "[ok] source files:", "[ok] isa spec:",
                       "[ok] build artifacts:", "doctor: all checks passed"):
            self.assertIn(marker, r.stdout)
        r = cli("doctor", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        report = json.loads(r.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual([c["name"] for c in report["checks"]],
                         ["python", "source files", "isa spec", "build artifacts",
                          "build directory writable"])
        self.assertTrue(all(c["ok"] for c in report["checks"]))

    def test_stats_reports_sources_tests_and_build(self):
        r = cli("stats")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("GENESIS stats", r.stdout)
        for name in ("python", "tools", "tests", "guest", "docs", "build"):
            self.assertIn(f"  {name}", r.stdout)
        self.assertIn("genesis.img", r.stdout)
        r = cli("stats", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        stats = json.loads(r.stdout)
        self.assertGreater(stats["python"]["files"], 0)
        self.assertGreater(stats["python"]["lines"], 0)
        self.assertGreater(stats["tests"]["test_functions"], 100)
        self.assertGreater(stats["build"]["image_bytes"], 0)
        self.assertEqual(stats["build"]["apps"], 8)

    def test_clean_dry_run_and_remove_generated_files(self):
        archive = ROOT / "build" / "genesis-src.tar.gz"
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(b"temporary archive")
        self.addCleanup(lambda: archive.unlink(missing_ok=True))
        r = cli("clean", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("would remove build/genesis-src.tar.gz", r.stdout)
        self.assertTrue(archive.exists())
        r = cli("clean")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("removed build/genesis-src.tar.gz", r.stdout)
        self.assertFalse(archive.exists())

    def test_trace_command_prints_execution_trace(self):
        r = cli("trace", str(ROOT / "build" / "apps" / "hello.gx"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Hello from a native Genesis application!", r.stdout)
        self.assertRegex(r.stdout, r"(?m)^[0-9a-f]{8}: [0-9a-f]{8} ")

    def test_new_app_template_compiles_and_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "demo.gen"
            exe = Path(tmp) / "demo.gex"
            r = cli("new", "app", "demo", "--output", str(src))
            self.assertEqual(r.returncode, 0, r.stderr)
            text = src.read_text(encoding="utf-8")
            self.assertIn("fn main() -> int", text)
            self.assertIn("Hello from demo!", text)
            r = cli("compile", str(src), "-o", str(exe), "--app", "--quiet")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = cli("run", str(exe))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Hello from demo!", r.stdout)
            r = cli("new", "app", "demo", "--output", str(src))
            self.assertEqual(r.returncode, 1)
            self.assertIn("already exists", r.stderr)
            r = cli("new", "app", "demo", "--output", str(src), "--force")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = cli("new", "app", "bad-name", "--output", str(Path(tmp) / "bad.gen"))
            self.assertEqual(r.returncode, 1)
            self.assertIn("must match", r.stderr)

    def test_compile_timing_flag_prints_elapsed_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "prog.gen"
            exe = Path(tmp) / "prog.gex"
            src.write_text("fn main() -> int { return 1; }\n", encoding="utf-8")
            r = cli("compile", str(src), "-o", str(exe), "--timing")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertRegex(r.stdout, r"compile time: \d+\.\d{4} s")
            self.assertTrue(exe.is_file())
            r = cli("compile", str(src), "-o", str(exe), "--timing", "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            payload = json.loads(r.stdout)
            self.assertEqual(payload["backend"], "stack")
            self.assertGreater(payload["code"], 0)
            self.assertGreater(payload["time_seconds"], 0.0)

    def test_objdump_and_symtab_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "prog.gen"
            exe = Path(tmp) / "prog.gex"
            asm_src = Path(tmp) / "prog.asm"
            obj = Path(tmp) / "prog.geno"
            src.write_text("fn main() -> int { return 1; }\n", encoding="utf-8")
            r = cli("compile", str(src), "-o", str(exe), "--quiet")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = cli("objdump", str(exe), "--count", "2")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("GEX1 executable:", r.stdout)
            self.assertIn("00010000:", r.stdout)
            asm_src.write_text("_start:\n  li a0, 1\n  exit a0\n", encoding="utf-8")
            r = cli("asm", str(asm_src), "-o", str(obj))
            self.assertEqual(r.returncode, 0, r.stderr)
            r = cli("objdump", str(obj))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("GENO1 object:", r.stdout)
            self.assertIn("_start:", r.stdout)
            r = cli("symtab", str(obj))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("_start", r.stdout)
            r = cli("symtab", str(obj), "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            payload = json.loads(r.stdout)
            self.assertEqual(payload["format"], "GENO1")
            self.assertTrue(any(sym["name"] == "_start" for sym in payload["symbols"]))
            r = cli("symtab", str(exe))
            self.assertEqual(r.returncode, 1)
            self.assertIn("GENO1", r.stderr)

    def test_help_shows_usage_examples(self):
        r = cli("--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("examples:", r.stdout)
        for example in (
            "genesis build --opt 1",
            "genesis boot build/genesis.img --input",
            "genesis compile apps/fib.gen --opt 3 --backend ir",
            "genesis fsck build/genesis.img",
            "genesis doctor --json",
            "genesis trace build/apps/hello.gx",
            "genesis new app demo --output apps/demo.gen",
            "genesis test --json build/test_results.json",
        ):
            self.assertIn(example, r.stdout)
        for command in ("build", "boot", "run", "compile", "fsck", "test",
                        "doctor", "trace", "new", "clean", "stats"):
            self.assertIn(command, r.stdout)
        for command, example in (
            ("run", "genesis run build/apps/hello.gx"),
            ("asm", "genesis asm prog.asm -o prog.geno"),
            ("link", "genesis link prog.geno -o prog.gex"),
            ("disasm", "genesis disasm build/apps/hello.gx --count 8"),
            ("info", "genesis info build/apps/hello.gx --json"),
            ("debug", "genesis debug build/apps/hello.gx"),
            ("profile", "genesis profile build/apps/hello.gx --json build/profile.json"),
            ("isa-doc", "genesis isa-doc -o build/isa_reference.md"),
            ("objdump", "genesis objdump build/apps/hello.gx --count 8"),
            ("symtab", "genesis symtab prog.geno --json"),
        ):
            h = cli(command, "--help")
            self.assertEqual(h.returncode, 0, (command, h.stderr))
            self.assertIn("examples:", h.stdout, command)
            self.assertIn(example, h.stdout, command)

    def test_disasm_start_and_count_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "prog.gen"
            src.write_text("fn main() -> int { return 1; }\n")
            exe = Path(tmp) / "prog.gex"
            r = cli("compile", str(src), "-o", str(exe), "--quiet")
            self.assertEqual(r.returncode, 0, r.stderr)
            full = cli("disasm", str(exe))
            self.assertEqual(full.returncode, 0, full.stderr)
            lines = [line for line in full.stdout.splitlines() if ":" in line and "0001" in line]
            self.assertGreater(len(lines), 2)
            r = cli("disasm", str(exe), "--start", "0x10008", "--count", "2")
            self.assertEqual(r.returncode, 0, r.stderr)
            limited = [line for line in r.stdout.splitlines() if line.startswith("  0001")]
            self.assertEqual(len(limited), 2)
            self.assertTrue(limited[0].startswith("  00010008:"))
            self.assertTrue(limited[1].startswith("  0001000c:"))
            r = cli("disasm", str(exe), "--count", "1")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(len([l for l in r.stdout.splitlines() if l.startswith("  0001")]), 1)
            for bad_args, message in (
                    (("--start", "0x10006"), "not word aligned"),
                    (("--start", "0x999999"), "outside the code range"),
                    (("--count", "-1"), "must not be negative")):
                r = cli("disasm", str(exe), *bad_args)
                self.assertEqual(r.returncode, 1, bad_args)
                self.assertIn(message, r.stderr)
                self.assertEqual(r.stdout, "")

    def test_cli_misc_outputs_and_test_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "prog.gen"
            src.write_text("fn main() -> int { return 42; }")
            exe = Path(tmp) / "prog.gex"
            r = cli("compile", str(src), "-o", str(exe), "--quiet")
            self.assertEqual(r.returncode, 0, r.stderr)
            profile_json = Path(tmp) / "profile.json"
            r = cli("profile", str(exe), "--json", str(profile_json))
            self.assertEqual(r.returncode, 0, r.stderr)
            prof = json.loads(profile_json.read_text(encoding="utf-8"))
            self.assertGreater(prof["steps"], 0)
            self.assertEqual(prof["exit_code"], 42)
            self.assertIn("opcodes", prof)
            raw = Path(tmp) / "raw.bin"
            raw.write_bytes(b"\x00\x00\x00\x00")
            r = cli("disasm", str(raw), "--load", "0x10000")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("00010000", r.stdout)
            doc = Path(tmp) / "isa.md"
            r = cli("isa-doc", "-o", str(doc))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(doc.read_text(encoding="utf-8").startswith("# GENESIS-ISA"))
            r = cli("mkfs", "--help")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("usage: genesis mkfs", r.stdout)
            for subcommand in ("new", "add", "add-text", "makedisk"):
                self.assertIn(subcommand, r.stdout)
            self.assertNotIn("mkfs_args", r.stdout)
            r = cli("test", "--help")
            self.assertEqual(r.returncode, 0, r.stderr)
            for flag in ("--no-build", "--list", "--failfast", "--filter", "--timeout"):
                self.assertIn(flag, r.stdout)
            r = cli("test", "--list", "--pattern", "test_cli.py")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("test_cli.TestCLI.test_version_and_isa_doc", r.stdout)
            self.assertNotIn("Ran ", r.stdout + r.stderr)
            missing = Path(tmp) / "missing.bin"
            for command in ("disasm", "profile", "fsck"):
                r = cli(command, str(missing))
                self.assertEqual(r.returncode, 1, command)
                self.assertNotIn("Traceback", r.stderr)
            r = subprocess.run([sys.executable, "tools/bench.py", "--help"], cwd=ROOT,
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("--ir-opt", r.stdout)

    def test_unknown_subcommand_error_is_one_line_with_hint(self):
        for args in (("bogus",), ("mkfs", "bogus")):
            r = cli(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(r.stdout, "", args)
            lines = r.stderr.strip().splitlines()
            self.assertEqual(len(lines), 1, (args, r.stderr))
            self.assertIn("error:", lines[0])
            self.assertIn("bogus", lines[0])
            self.assertIn("genesis --help", lines[0])

    def test_missing_argument_error_is_one_line_with_hint(self):
        for args, missing in ((("run",), "file"), (("mkfs", "new"), "output")):
            r = cli(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(r.stdout, "", args)
            lines = r.stderr.strip().splitlines()
            self.assertEqual(len(lines), 1, (args, r.stderr))
            self.assertIn("error:", lines[0])
            self.assertIn(missing, lines[0])
            self.assertIn("genesis --help", lines[0])

    def test_coverage_tool_reports_line_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "coverage.json"
            r = subprocess.run(
                [sys.executable, "tools/coverage.py", "--pattern", "test_isa.py",
                 "--json", str(out)],
                cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertRegex(r.stdout, r"TOTAL: \d+/\d+ lines \([\d.]+ %, \d+ tests, pattern test_isa\.py\)")
            self.assertIn("genesis/isa.py: ", r.stdout)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["pattern"], "test_isa.py")
            self.assertTrue(data["tests_ok"])
            self.assertGreaterEqual(data["tests_run"], 1)
            isa = data["files"]["genesis/isa.py"]
            self.assertGreater(isa["covered"], 0)
            self.assertLessEqual(isa["covered"], isa["total"])
            self.assertTrue(0.0 <= data["percent"] <= 100.0)
            self.assertEqual(data["covered_lines"], sum(f["covered"] for f in data["files"].values()))
            self.assertEqual(data["total_lines"], sum(f["total"] for f in data["files"].values()))

    def test_package_tool_builds_reproducible_archive(self):
        import tarfile
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "first.tar.gz"
            second = Path(tmp) / "second.tar.gz"
            summaries = []
            for out in (first, second):
                r = subprocess.run(
                    [sys.executable, "tools/package.py", "--output", str(out)],
                    cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("archive: ", r.stdout)
                self.assertIn("sha256: ", r.stdout)
                summaries.append(r.stdout)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            digest = hashlib.sha256(first.read_bytes()).hexdigest()
            self.assertIn(f"sha256: {digest}", summaries[0])
            self.assertEqual(summaries[0].replace(str(first), "OUT"),
                             summaries[1].replace(str(second), "OUT"))
            sidecar = Path(str(first) + ".sha256").read_text(encoding="utf-8")
            self.assertEqual(sidecar, f"{digest}  {first.name}\n")
            with tarfile.open(first) as tar:
                members = tar.getmembers()
            names = [m.name for m in members]
            self.assertEqual(names, sorted(names))
            for required in ("README.md", "genesis/__main__.py", "tools/build.py", "os/kernel.gen"):
                self.assertIn(required, names)
            self.assertFalse([n for n in names if n.startswith("build/") or "__pycache__" in n])
            self.assertTrue(all(m.mtime == 0 and m.uid == 0 and m.gid == 0 and m.mode == 0o644
                                for m in members))

    def test_build_check_reproducible_option(self):
        r = subprocess.run(
            [sys.executable, "tools/build.py", "--opt", "1", "--check-reproducible"],
            cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("[build] reproducible: ", r.stdout)
        self.assertIn("(2 identical builds, opt 1)", r.stdout)
        self.assertIn("c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32", r.stdout)

    def test_build_manifest_matches_artifacts(self):
        manifest_path = ROOT / "build" / "manifest.json"
        image_path = ROOT / "build" / "genesis.img"
        if not manifest_path.is_file() or not image_path.is_file():
            self.skipTest("build artifacts not present")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertIn(manifest["opt_level"], (0, 1, 2, 3))
        for key in ("python", "implementation", "system", "machine"):
            self.assertTrue(manifest["host"][key])
        data = image_path.read_bytes()
        entry = manifest["artifacts"]["genesis.img"]
        self.assertEqual(entry["bytes"], len(data))
        self.assertEqual(entry["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(entry["files"], 12)
        kernel = (ROOT / "build" / "kernel.gex").read_bytes()
        kentry = manifest["artifacts"]["kernel.gex"]
        self.assertEqual(kentry["bytes"], len(kernel))
        self.assertGreater(kentry["code"], 0)
        self.assertGreater(kentry["data"], 0)
        # Kernel payload starts at LBA 2 and must fit before GFS at LBA 512.
        max_payload = (512 - 2) * 512
        self.assertLessEqual(len(kernel) - 32, max_payload)
        for name, aentry in manifest["artifacts"].items():
            if name.startswith("apps/"):
                app_data = (ROOT / "build" / name).read_bytes()
                self.assertEqual(aentry["bytes"], len(app_data))


if __name__ == "__main__":
    unittest.main()
