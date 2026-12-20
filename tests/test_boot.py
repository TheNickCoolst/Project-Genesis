"""End-to-end boot, kernel, shell, app, persistence and GUI tests."""
from __future__ import annotations

import re
import struct
import unittest

from tests.helpers import FAST, ROOT, load_disk, boot
from genesis.asm import Assembler
from genesis.cpu import FB_BYTES, FB_WIDTH, FB_HEIGHT, Machine
from genesis.lang import Compiler
from genesis.linker import link_objects
from genesis.png import save_framebuffer_png
from tools.mkfs import extract_fs, FS_LBA, BLOCK


def compile_guest(source: str, opt: int = 1) -> bytes:
    res = Compiler(opt_level=opt).compile_source(
        source, "test_guest.gen", load_addr=0x00300000, entry_symbol="fn_main")
    return res.executable.to_bytes()


def disk_with_apps(apps: dict[str, bytes]) -> bytes:
    disk = bytearray(load_disk())
    fs = extract_fs(bytes(disk))
    for name, data in apps.items():
        fs.add_file(name, data, parent=1)
    fs_start = FS_LBA * BLOCK
    disk[fs_start:fs_start + len(fs.data)] = fs.data
    return bytes(disk)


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

    def test_shell_copy_move_touch_and_multicat(self):
        script = (
            "write a.txt hello world\n"
            "cp a.txt b.txt\n"
            "cat b.txt\n"
            "mv b.txt c.txt\n"
            "touch empty.txt\n"
            "cat empty.txt a.txt\n"
            "cp missing.txt x.txt\n"
            "cat a.txt c.txt\n"
            "help\n"
            "rm a.txt\n"
            "rm c.txt\n"
            "rm empty.txt\n"
            "fsck\n"
            "exit\n"
        )
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        for expected in ("wrote 48 bytes to a.txt", "copied a.txt to b.txt",
                         "moved b.txt to c.txt", "created empty.txt",
                         "cp: source not found", "touch <file>", "cp <src> <dst>",
                         "mv <src> <dst>", "cat <file>...", "fsck: clean"):
            self.assertIn(expected, out, msg=f"missing {expected!r}")
        self.assertGreaterEqual(out.count("hello world"), 2)
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        names = {entry["name"] for entry in fs.list_dir()}
        for gone in ("a.txt", "b.txt", "c.txt", "empty.txt"):
            self.assertNotIn(gone, names)

    def test_guest_delete_directory_with_deleted_entries(self):
        disk = bytearray(load_disk())
        fs = extract_fs(bytes(disk))
        # Directory spanning two blocks: all 17 empty children are deleted.
        # Empty files keep the following block free so the directory can grow.
        big_ino = fs.add_dir("big")
        for i in range(17):
            fs.add_file(f"f{i:02d}", b"", parent=big_ino)
        for i in range(17):
            fs.delete(f"f{i:02d}", parent=big_ino)
        # Directory with one deleted child: its slot remains as a tombstone.
        docs_ino = fs.add_dir("docs")
        fs.add_file("old.txt", b"old", parent=docs_ino)
        fs.delete("old.txt", parent=docs_ino)
        # A directory with a live child must still be rejected.
        busy_ino = fs.add_dir("busy")
        fs.add_file("live.txt", b"live", parent=busy_ino)
        # Tombstones must not hide a live child in a mixed directory.
        mixed_ino = fs.add_dir("mixed")
        fs.add_file("old2.txt", b"", parent=mixed_ino)
        fs.delete("old2.txt", parent=mixed_ino)
        fs.add_file("keep.txt", b"k", parent=mixed_ino)
        self.assertEqual(fs.fsck(quiet=True), 0)
        big_inode = fs._read_inode(big_ino)
        big_blocks = (big_inode["size"] + 15) // 16
        self.assertEqual(big_blocks, 2)
        self.assertTrue(all(fs._bit_test(big_inode["first"] + i) for i in range(big_blocks)))
        fs_start = FS_LBA * BLOCK
        disk[fs_start:fs_start + len(fs.data)] = fs.data

        m = boot("rm docs\nrm big\nrm busy\nrm mixed\nmkdir fresh\nrm fresh\nls\nfsck\nexit\n",
                 disk=bytes(disk), max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        self.assertIn("removed docs", out)
        self.assertIn("removed big", out)
        self.assertEqual(out.count("rm: directory is not empty"), 2)
        self.assertIn("created directory inode", out)
        self.assertIn("removed fresh", out)
        self.assertIn("fsck: clean", out)
        fs2 = extract_fs(bytes(m.disk))
        self.assertEqual(fs2.fsck(quiet=True), 0)
        names = {e["name"] for e in fs2.list_dir()}
        self.assertNotIn("docs", names)
        self.assertNotIn("big", names)
        self.assertNotIn("fresh", names)
        self.assertIn("busy", names)
        self.assertIn("mixed", names)
        self.assertFalse(any(fs2._bit_test(big_inode["first"] + i) for i in range(big_blocks)))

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

    def test_user_isolation_fault_recovery_and_syscall_abi(self):
        rogue = compile_guest('''
        use std;
        fn main() -> int {
            write32(0x10000010, 99);
            return 0;
        }
        ''')
        low_mem = compile_guest('''
        use std;
        fn main() -> int {
            write32(0x00050000, 0xDEADBEEF);
            return 0;
        }
        ''')
        ill_obj = Assembler().assemble(
            ".text\n.global fn_main\nfn_main:\n  .word 0xEE000000\n", "ill.asm", entry="fn_main")
        illegal = link_objects([ill_obj], entry="fn_main", load_addr=0x00300000).to_bytes()
        abi = compile_guest('''
        use std;
        var msg: [int; 4] = [79, 75, 10, 0];
        fn main() -> int {
            let a: int = syscall(1234, 0, 0, 0, 0);
            let b: int = syscall(SYS_WRITE, 1, 0x00010000, 1, 0);
            let c: int = syscall(SYS_WRITE, 1, 0x0033FFFF, 1, 0);
            let d: int = syscall(SYS_WRITE, 1, 0x0033FFFC, 2, 0);
            let e: int = syscall(SYS_WRITE, 2, raw(addr(msg)), 3, 0);
            print_int(a); putc(32); print_int(b); putc(32); print_int(c);
            putc(32); print_int(d); putc(32); print_int(e); println();
            let f: int = syscall(SYS_WRITE, 1, raw(addr(msg)), 3, 0);
            let g: int = syscall(SYS_GETPID, 0, 0, 0, 0);
            print_int(f); putc(32); print_int(g); println();
            return syscall(SYS_EXIT, 7, 0, 0, 0);
        }
        ''')
        disk = disk_with_apps({"rogue.gx": rogue, "low.gx": low_mem,
                               "ill.gx": illegal, "abi.gx": abi})
        script = ("run rogue.gx\nrun low.gx\nrun ill.gx\nrun abi.gx\n"
                  "run hello.gx\nexit\n")
        m = boot(script, disk=disk, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0, msg=out[-1000:])
        self.assertEqual(m.stop_reason.kind, "exit")
        self.assertEqual(out.count("[program faulted: cause 10 at pc"), 2)
        self.assertIn("[program faulted: cause 2 at pc", out)
        abi_start = out.find("genesis> run abi.gx")
        hello_start = out.find("genesis> run hello.gx")
        self.assertGreaterEqual(abi_start, 0)
        self.assertGreater(hello_start, abi_start)
        abi_out = out[abi_start:hello_start]
        self.assertNotIn("program faulted", abi_out)
        self.assertIn("-1 -2 -2 -2 -3", abi_out)
        self.assertIn("3 1", abi_out)
        self.assertEqual(abi_out.count("OK\n"), 1)
        self.assertIn("[program returned 7]", abi_out)
        self.assertIn("Hello from a native Genesis application!", out)
        self.assertIn("169 = 12^2 + 5^2", out)
        self.assertEqual(m.read_ram(0x00050000, 4), b"\x00\x00\x00\x00")

    def test_round_robin_timer_preemption_and_process_table(self):
        def sched_app(init: int, increment: int, ch: int) -> bytes:
            return compile_guest(f'''
            use std;
            var own: int = {init};
            fn main() -> int {{
                own += {increment};
                let mut acc: int = 0;
                let mut i: int = 0;
                while i < 8 {{
                    let mut j: int = 0;
                    while j < 500 {{
                        acc += j & 7;
                        j += 1;
                    }}
                    putc({ch});
                    i += 1;
                }}
                return own & 255;
            }}
            ''')
        disk = disk_with_apps({"sched_a.gx": sched_app(11, 100, 65),
                               "sched_b.gx": sched_app(22, 200, 66)})
        script = ("spawn sched_a.gx\nspawn sched_b.gx\nps\nwait\nps\nsysinfo\nexit\n")
        m = boot(script, disk=disk, max_steps=25_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1500:])
        self.assertEqual(m.exit_code, 0, msg=out[-1500:])
        self.assertIn("spawned pid 1: sched_a.gx", out)
        self.assertIn("spawned pid 2: sched_b.gx", out)
        ps_before = out[out.find("genesis> ps\n"):out.find("genesis> wait\n")]
        self.assertIn("1   ready", ps_before)
        self.assertIn("2   ready", ps_before)
        wait_start = out.find("genesis> wait\n") + len("genesis> wait\n")
        wait_end = out.find("genesis> ps\n", wait_start)
        wait_out = out[wait_start:wait_end]
        letters = "".join(ch for ch in wait_out if ch in "AB")
        self.assertEqual(letters, "AB" * 8, msg=wait_out)
        self.assertIn("[program returned 111]", wait_out)
        self.assertIn("[program returned 222]", wait_out)
        ps_after = out[wait_end:out.find("genesis> sysinfo\n", wait_end)]
        self.assertNotIn("ready", ps_after)
        self.assertNotIn("exited", ps_after)
        self.assertIn("0   kernel", ps_after)
        sysinfo_out = out[out.find("genesis> sysinfo\n"):]
        self.assertIn("scheduler: round-robin, quantum 2000 timer ticks", sysinfo_out)
        self.assertIn("user processes: 0 (slots: 7, 256 KiB each)", sysinfo_out)
        irqs = int(re.search(r"timer IRQs: (\d+)", sysinfo_out).group(1))
        switches = int(re.search(r"context switches: (\d+)", sysinfo_out).group(1))
        self.assertGreater(irqs, 0)
        self.assertGreaterEqual(switches, 2)

    def test_user_yield_scheduling_and_per_pid_wait(self):
        def yield_app(ch: int, ret: int) -> bytes:
            return compile_guest(f'''
            use std;
            fn main() -> int {{
                let mut i: int = 0;
                while i < 4 {{
                    putc({ch});
                    sys_yield();
                    i += 1;
                }}
                return {ret};
            }}
            ''')
        disk = disk_with_apps({"yield_a.gx": yield_app(65, 11),
                               "yield_b.gx": yield_app(66, 22)})
        script = ("spawn yield_a.gx\nspawn yield_b.gx\nwait 1\nps\nwait 2\nps\nexit\n")
        m = boot(script, disk=disk, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1500:])
        self.assertEqual(m.exit_code, 0, msg=out[-1500:])
        self.assertIn("ABABABAB[program returned 11]", out)
        self.assertIn("genesis> wait 2\n[program returned 22]", out)
        ps1 = out[out.find("genesis> ps\n", out.find("genesis> wait 1\n")):out.find("genesis> wait 2\n")]
        self.assertRegex(ps1, r"2\s+exited\s+0x[0-9A-Fa-f]+\s+22\s+\d+")
        self.assertNotIn("1   exited", ps1)
        ps2 = out[out.find("genesis> ps\n", out.find("genesis> wait 2\n")):out.find("genesis> exit\n")]
        self.assertNotIn("ready", ps2)
        self.assertNotIn("exited", ps2)
        self.assertIn("0   kernel", ps2)

    def test_process_table_limits_seven_user_slots(self):
        script = "".join("spawn hello.gx\n" for _ in range(8)) + "ps\nexit\n"
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0, msg=out[-1000:])
        self.assertEqual(out.count("spawned pid "), 7)
        self.assertEqual(out.count("spawn: process table full"), 1)
        ps_out = out[out.find("genesis> ps\n"):out.find("genesis> exit\n")]
        self.assertEqual(ps_out.count("ready"), 7)
        for pid in range(1, 8):
            self.assertIn(f"{pid}   ready", ps_out)

    def test_slot_reuse_zeroes_previous_process_memory(self):
        # Two words per 2 KiB across most of the slot, skipping the 12-byte
        # trampoline page at 0x00330000/0x00331000 and 4 KiB above the stack.
        probe_template = '''
        use std;
        var magic: int = 0x13572468;
        fn main() -> int {
            let mut a: int = __START__;
            while a < 0x00330000 {
                write32(a, magic);
                write32(a + 4, magic ^ 0x0000FFFF);
                a += 2048;
            }
            a = 0x00331000;
            while a < 0x0033F000 {
                write32(a, magic);
                write32(a + 4, magic ^ 0x0000FFFF);
                a += 2048;
            }
            if read32(__START__) != magic { return 1; }
            if read32(__START__ + 4) != (magic ^ 0x0000FFFF) { return 2; }
            if read32(0x0032F800) != magic { return 3; }
            if read32(0x00331000) != magic { return 4; }
            if read32(0x0033E800) != magic { return 5; }
            csrw(0x104, 0x55AA1234);
            return 42;
        }
        '''
        # Place the probed range safely above the probe's own payload.
        first = compile_guest(probe_template.replace("__START__", "0x00306000"))
        code_size = struct.unpack_from("<I", first, 16)[0]
        data_size = struct.unpack_from("<I", first, 24)[0]
        payload_end = ((code_size + 15) & ~15) + data_size
        start = ((0x00300000 + payload_end + 0xFFF) & ~0xFFF) + 0x1000
        self.assertLess(start, 0x00330000)
        start_literal = f"0x{start:08X}"
        dirty = compile_guest(probe_template.replace("__START__", start_literal))
        checker = compile_guest(f'''
        use std;
        var marker: int = 77;
        fn main() -> int {{
            let mut r: int = 0;
            let mut a: int = {start_literal};
            while a < 0x00330000 {{
                r = r | read32(a);
                r = r | read32(a + 4);
                a += 2048;
            }}
            a = 0x00331000;
            while a < 0x0033F000 {{
                r = r | read32(a);
                r = r | read32(a + 4);
                a += 2048;
            }}
            puts("slot residual ");
            print_int(r);
            puts(" marker ");
            print_int(marker);
            puts(" scratch ");
            print_int(csrr(0x104));
            println();
            return 33;
        }}
        ''')
        disk = disk_with_apps({"dirty.gx": dirty, "clean.gx": checker})
        m = boot("run dirty.gx\nrun clean.gx\nexit\n", disk=disk,
                 max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0, msg=out[-1000:])
        # Both runs must get PID 1, so the second app reuses the first slot.
        self.assertEqual(out.count("(pid 1,"), 2, msg=out[-1000:])
        self.assertIn("[program returned 42]", out)
        self.assertIn("slot residual 0 marker 77 scratch 0", out)
        self.assertIn("[program returned 33]", out)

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
