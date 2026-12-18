"""End-to-end boot, kernel, shell, app, persistence and GUI tests."""
from __future__ import annotations

import os
import struct
import unittest

from tests.helpers import FAST, ROOT, load_disk, boot
from genesis.cpu import FB_BYTES, FB_WIDTH, FB_HEIGHT, CSR_STATUS, CSR_EPC
from genesis.png import save_framebuffer_png
from tools.mkfs import extract_fs, unpack_name


class TestBootIntegration(unittest.TestCase):
    def test_boot_shell_commands_persistence_and_fsck(self):
        script = (
            "echo boot-ok\n"
            "cat hello.txt\n"
            "run hello.gx\n"
            "write note.txt alpha beta\n"
            "cat note.txt\n"
            "stat note.txt\n"
            "rm note.txt\n"
            "mkdir docs\n"
            "ls\n"
            "sh demo.sh\n"
            "write kept.txt persisted data\n"
            "cat kept.txt\n"
            "fsck\n"
            "edit edited.txt\n"
            "hello editor\n"
            ".\n"
            "cat edited.txt\n"
            "history\n"
            "exit\n"
        )
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.stop_reason.kind, "exit")
        self.assertEqual(m.exit_code, 0)
        for expected in ("GENESIS-OS 0.1.0", "fsck: clean", "boot-ok", "Hello from GFS1!",
                         "Hello from a native Genesis application!", "169 = 12^2 + 5^2",
                         "wrote 44 bytes to note.txt", "kind     file", "removed note.txt",
                         "created directory inode", "docs/", "GENESIS shell script running",
                         "written by demo.sh", "edit: wrote 56 bytes",
                         "hello editor", "genesis> exit"):
            self.assertIn(expected, out, msg=f"missing {expected!r}")
        # Persisted state on the virtual disk, checked by the host tool.
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        names = {e["name"] for e in fs.list_dir()}
        self.assertIn("kept.txt", names)
        self.assertIn("edited.txt", names)
        self.assertIn("docs", names)
        self.assertIn("script_out.txt", names)
        self.assertNotIn("note.txt", names)
        kept = struct.unpack(f"<{fs._read_inode(fs.dir_find(1, 'kept.txt'))['size'] // 4}I",
                             fs.read_file("kept.txt"))
        self.assertEqual("".join(chr(w) for w in kept if w != 0), "persisted data")
        edited = "".join(chr(w) for w in struct.unpack(f"<{fs._read_inode(fs.dir_find(1, 'edited.txt'))['size'] // 4}I",
                                                         fs.read_file("edited.txt")) if w != 0)
        self.assertEqual(edited, "hello editor\n")

    def test_native_app_suite(self):
        script = (
            "run guess.gx\n64\n"
            "run calc.gx\n12 + 5\n100 / 7\n9 / 0\nq\n"
            "run fib.gx\n"
            "run sort.gx\n"
            "run monitor.gx\n"
            "exit\n"
        )
        m = boot(script, max_steps=30_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        for expected in ("Correct! You found it in 1 tries.", "= 17", "= 14",
                         "division by zero", "25 primes", "sorted = true",
                         "linear search index of element 40 = 40", "SYSTEM MONITOR",
                         "GENESIS-ISA v1.0 (32-bit virtual CPU)", "program returned 25"):
            self.assertIn(expected, out, msg=f"missing {expected!r}")

    def test_bootloader_rejects_corrupt_kernel_payload(self):
        disk = bytearray(load_disk())
        disk[2 * 512 + 64] ^= 0x5A  # payload byte seen by bootloader
        m = boot("", disk=bytes(disk), max_steps=2_000_000)
        self.assertEqual(m.exit_code, 1)
        self.assertIn("BOOT: kernel checksum mismatch", m.output_text())
        self.assertNotIn("GENESIS-OS", m.output_text())

    def test_bootloader_rejects_bad_magic(self):
        disk = bytearray(load_disk())
        disk[512] ^= 0xFF
        m = boot("", disk=bytes(disk), max_steps=2_000_000)
        self.assertEqual(m.exit_code, 1)
        self.assertIn("BOOT: invalid kernel header", m.output_text())

    def test_bootloader_rejects_truncated_header_version(self):
        disk = bytearray(load_disk())
        struct.pack_into("<I", disk, 512 + 4, 99)
        m = boot("", disk=bytes(disk), max_steps=2_000_000)
        self.assertEqual(m.exit_code, 1)
        self.assertIn("invalid kernel header", m.output_text())

    def test_kernel_enters_recovery_mode_on_bad_filesystem(self):
        disk = bytearray(load_disk())
        fs_off = 512 * 512
        disk[fs_off] ^= 0xFF  # GFS magic broken
        m = boot("echo alive\nexit\n", disk=bytes(disk), max_steps=3_000_000)
        out = m.output_text()
        self.assertEqual(m.exit_code, 0, msg=out[-500:])
        self.assertIn("filesystem mount failed with code 2", out)
        self.assertIn("recovery mode", out)
        self.assertIn("alive", out)

    def test_boot_snapshot_resume_matches_uninterrupted_run(self):
        script = "echo one\necho two\nexit\n"
        disk = load_disk()
        # Uninterrupted reference run, stopped to take a snapshot.
        from genesis.cpu import Machine
        m1 = Machine(disk=disk, deterministic=True)
        m1.feed(script)
        m1.boot_disk(disk)
        m1.run(500_000)
        snap = m1.snapshot()
        m1.run(5_000_000)
        self.assertEqual(m1.exit_code, 0)
        first = (m1.exit_code, m1.cycles, m1.output_text(), bytes(m1.ram), list(m1.regs))
        # Restore into a fresh machine and finish.
        m2 = Machine(disk=disk, deterministic=True)
        m2.boot_disk(disk)
        m2.restore(snap)
        m2.run(5_000_000)
        second = (m2.exit_code, m2.cycles, m2.output_text(), bytes(m2.ram), list(m2.regs))
        self.assertEqual(first, second)
        self.assertIn("one", m2.output_text())
        self.assertIn("two", m2.output_text())

    def test_host_loaded_app_entry_returns_via_trampoline(self):
        from genesis.cpu import Machine
        data = (ROOT / "build" / "apps" / "fib.gx").read_bytes()
        m = Machine(deterministic=True)
        m.load_executable(data)
        m.run(2_000_000)
        self.assertIsNone(m.fault)
        self.assertEqual(m.stop_reason.kind, "exit")
        self.assertEqual(m.exit_code, 25)
        out = m.output_text()
        self.assertEqual(out.count("25 primes"), 1)
        self.assertLess(m.retired, 120_000)  # no NOP slide after return from main

    @unittest.skipIf(FAST, "GUI framebuffer rendering is skipped in --fast mode")
    def test_desktop_gui_renders_native_framebuffer(self):
        m = boot("run desktop.gx\nexit\n", max_steps=40_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        self.assertGreaterEqual(m.frame_count, 1)
        self.assertIsNotNone(m.last_frame)
        frame = m.last_frame
        self.assertEqual(len(frame), FB_BYTES)
        # Many distinct colors and non-background pixels demonstrate real guest rendering.
        pixels = struct.unpack(f"<{FB_WIDTH * FB_HEIGHT}I", frame)
        colors = set(pixels)
        self.assertGreater(len(colors), 20)
        non_bg = sum(1 for px in pixels if px != 0x00101824)
        self.assertGreater(non_bg, 20000)
        out_png = ROOT / "build" / "desktop.png"
        save_framebuffer_png(out_png, frame)
        self.assertEqual(out_png.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    @unittest.skipIf(FAST, "3D software rendering is skipped in --fast mode")
    def test_3d_shapes_demo_renders_frames(self):
        m = boot("run shapes.gx\nexit\n", max_steps=60_000_000)
        self.assertIsNone(m.fault, msg=m.output_text()[-1000:])
        self.assertEqual(m.exit_code, 0)
        self.assertGreaterEqual(m.frame_count, 4)
        self.assertIsNotNone(m.last_frame)
        colors = set(struct.unpack(f"<{FB_WIDTH * FB_HEIGHT}I", m.last_frame))
        self.assertGreater(len(colors), 10)
        save_framebuffer_png(ROOT / "build" / "shapes.png", m.last_frame)


if __name__ == "__main__":
    unittest.main()
