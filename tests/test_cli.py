"""End-to-end command-line interface tests."""
from __future__ import annotations

import os
from pathlib import Path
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
            self.assertIn("magic", r.stdout)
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
            self.assertIn("steps=", r.stdout)
            # Scripted debugger session: list registers, single-step 3 times, continue, quit.
            commands = "r\ns\ns\ns\nc 100000\nq\n"
            r = cli("debug", str(exe), input_text=commands)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("GENESIS-DEBUG", r.stdout)
            self.assertIn("stop: halted", r.stdout)

    def test_fsck_cli_on_boot_image(self):
        image = ROOT / "build" / "genesis.img"
        if not image.is_file():
            self.skipTest("boot image not built")
        r = cli("fsck", str(image))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("fsck: clean", r.stdout)


if __name__ == "__main__":
    unittest.main()
