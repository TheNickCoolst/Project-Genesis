"""End-to-end boot, kernel, shell, app, persistence and GUI tests."""
from __future__ import annotations

import hashlib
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
    def test_boot_output_and_cycles_stay_deterministic(self):
        expected = {
            "exit\n": (1_905_910, 596,
                       "2e556495c81b71d760f52a25153323da2dee821707e6cd9860aac40e63f78a34"),
            "run fib.gx\nexit\n": (2_385_768, 833,
                             "609d2b8b6308c4471e97425caf4080f0a23e22bf34e8a867300bb1e252e78bcb"),
        }
        for script, (cycles, out_len, out_sha) in expected.items():
            with self.subTest(script=script):
                m = boot(script)
                self.assertIsNone(m.fault)
                self.assertEqual(m.exit_code, 0)
                self.assertEqual(m.cycles, cycles)
                self.assertEqual(m.retired, cycles)
                output = bytes(m.output)
                self.assertEqual(len(output), out_len)
                self.assertEqual(hashlib.sha256(output).hexdigest(), out_sha)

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
            "edit lines.txt\n"
            "alpha one\n"
            "beta two\n"
            "gamma three\n"
            ".\n"
            "wc lines.txt missing.txt\n"
            "head lines.txt 2\n"
            "head lines.txt 0\n"
            "head missing.txt\n"
            "grep beta lines.txt\n"
            "grep zzz lines.txt\n"
            "grep\n"
            "tail lines.txt 2\n"
            "tail lines.txt 0\n"
            "tail missing.txt\n"
            "grep -n beta lines.txt\n"
            "grep -c two lines.txt\n"
            "grep -c zzz lines.txt\n"
            "grep -v beta lines.txt\n"
            "grep -v zzz lines.txt\n"
            "calc 12 + 5\n"
            "calc 7 - 9\n"
            "calc 6 * 7\n"
            "calc 22 / 7\n"
            "calc 22 % 7\n"
            "calc 5 / 0\n"
            "calc 5 ^ 2\n"
            "sleep 5\n"
            "help\n"
            "rm a.txt c.txt empty.txt\n"
            "touch t1.txt t2.txt\n"
            "rm t1.txt t2.txt lines.txt\n"
            "rm missing.txt\n"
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
                         "mv <src> <dst>", "cat <file>...", "fsck: clean",
                         "lines.txt 31 chars 6 words 3 lines 128 bytes",
                         "wc: cannot read file",
                         "head: cannot read file", "grep: no match",
                         "grep [-n|-c|-v] <text> <file>", "created t1.txt", "created t2.txt",
                         "tail: cannot read file", "2:beta two",
                         "calc: division by zero", "calc <a> <op> <b>",
                         "removed a.txt", "removed c.txt", "removed empty.txt",
                         "removed t1.txt", "removed t2.txt", "removed lines.txt",
                         "rm: file not found", "wc <file>...", "head <file> [lines]"):
            self.assertIn(expected, out, msg=f"missing {expected!r}")
        self.assertIn("head lines.txt 2\nalpha one\nbeta two\ngenesis>", out)
        zero_sec = out.split("genesis> head lines.txt 0\n", 1)[-1].split("genesis> head missing.txt", 1)[0]
        self.assertEqual(zero_sec, "")
        grep_sec = out.split("genesis> grep beta lines.txt\n", 1)[-1].split("genesis>", 1)[0]
        self.assertEqual(grep_sec, "beta two\n")
        tail_sec = out.split("genesis> tail lines.txt 2\n", 1)[-1].split("genesis>", 1)[0]
        self.assertEqual(tail_sec, "beta two\ngamma three\n")
        tail0_sec = out.split("genesis> tail lines.txt 0\n", 1)[-1].split("genesis> tail missing.txt", 1)[0]
        self.assertEqual(tail0_sec, "")
        grepn_sec = out.split("genesis> grep -n beta lines.txt\n", 1)[-1].split("genesis>", 1)[0]
        self.assertEqual(grepn_sec, "2:beta two\n")
        grepc_sec = out.split("genesis> grep -c two lines.txt\n", 1)[-1].split("genesis>", 1)[0]
        self.assertEqual(grepc_sec, "1\n")
        grepc0_sec = out.split("genesis> grep -c zzz lines.txt\n", 1)[-1].split("genesis>", 1)[0]
        self.assertEqual(grepc0_sec, "0\n")
        grepv_sec = out.split("genesis> grep -v beta lines.txt\n", 1)[-1].split("genesis>", 1)[0]
        self.assertEqual(grepv_sec, "alpha one\ngamma three\n")
        grepv0_sec = out.split("genesis> grep -v zzz lines.txt\n", 1)[-1].split("genesis>", 1)[0]
        self.assertEqual(grepv0_sec, "alpha one\nbeta two\ngamma three\n")
        calc_sec = out.split("genesis> calc 12 + 5\n", 1)[-1].split("genesis> help", 1)[0]
        self.assertEqual(calc_sec,
                         "17\ngenesis> calc 7 - 9\n-2\ngenesis> calc 6 * 7\n42\n"
                         "genesis> calc 22 / 7\n3\ngenesis> calc 22 % 7\n1\n"
                         "genesis> calc 5 / 0\ncalc: division by zero\n"
                         "genesis> calc 5 ^ 2\nusage: calc <a> <op> <b>  (op: + - * / %)\n"
                         "genesis> sleep 5\n")
        self.assertGreaterEqual(out.count("hello world"), 2)
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        names = {entry["name"] for entry in fs.list_dir()}
        for gone in ("a.txt", "b.txt", "c.txt", "empty.txt", "t1.txt", "t2.txt", "lines.txt"):
            self.assertNotIn(gone, names)

    def test_shell_which_and_redirection(self):
        script = (
            "write a.txt alpha beta\n"
            "which echo\n"
            "which which\n"
            "which nosuch\n"
            "which\n"
            "echo hello > out.txt\n"
            "cat out.txt\n"
            "echo second line >> out.txt\n"
            "cat out.txt\n"
            "cat a.txt > copy.txt\n"
            "grep beta a.txt > tmp.txt\n"
            "cat tmp.txt\n"
            "rm a.txt\n"
            "head out.txt 1 > tmp.txt\n"
            "cat tmp.txt\n"
            "rm tmp.txt\n"
            "ls > list.txt\n"
            "echo one > short.txt\n"
            "echo four >> short.txt\n"
            "cat short.txt\n"
            "echo replaced > short.txt\n"
            "cat short.txt\n"
            "rm short.txt\n"
            "echo x >\n"
            "cat missing.txt > tmp.txt\n"
            "cat tmp.txt\n"
            "rm tmp.txt\n"
            "echo fresh >> new.txt\n"
            "cat new.txt\n"
            "cat out.txt >> copy.txt\n"
            "cat copy.txt\n"
            "rm new.txt\n"
            "fsck\n"
            "exit\n"
        )
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        pairs = []
        for part in out.split("genesis> ")[1:]:
            cmd, _, body = part.partition("\n")
            pairs.append((cmd, body))

        def body_of(cmd, occurrence=0):
            hits = [body for c, body in pairs if c == cmd]
            self.assertGreater(len(hits), occurrence, msg=f"missing command {cmd!r}")
            return hits[occurrence]

        self.assertEqual(body_of("which echo"), "echo: shell builtin\n")
        self.assertEqual(body_of("which which"), "which: shell builtin\n")
        self.assertEqual(body_of("which nosuch"), "which: not found: nosuch\n")
        self.assertEqual(body_of("which"), "usage: which <command>\n")
        self.assertEqual(body_of("echo hello > out.txt"), "")
        self.assertEqual(body_of("cat out.txt"), "hello\n")
        self.assertEqual(body_of("echo second line >> out.txt"), "")
        self.assertEqual(body_of("cat out.txt", 1), "hello\nsecond line\n")
        self.assertEqual(body_of("cat a.txt > copy.txt"), "")
        self.assertEqual(body_of("grep beta a.txt > tmp.txt"), "")
        self.assertEqual(body_of("cat tmp.txt"), "alpha beta\n")
        self.assertEqual(body_of("head out.txt 1 > tmp.txt"), "")
        self.assertEqual(body_of("cat tmp.txt", 1), "hello\n")
        self.assertEqual(body_of("ls > list.txt"), "")
        self.assertEqual(body_of("echo one > short.txt"), "")
        self.assertEqual(body_of("echo four >> short.txt"), "")
        self.assertEqual(body_of("cat short.txt"), "one\nfour\n")
        self.assertEqual(body_of("echo replaced > short.txt"), "")
        self.assertEqual(body_of("cat short.txt", 1), "replaced\n")
        self.assertEqual(body_of("echo x >"), "redirect: missing file name\n")
        self.assertEqual(body_of("cat missing.txt > tmp.txt"), "")
        self.assertEqual(body_of("cat tmp.txt", 2), "cat: cannot read file\n")
        self.assertEqual(body_of("echo fresh >> new.txt"), "")
        self.assertEqual(body_of("cat new.txt"), "fresh\n")
        self.assertEqual(body_of("cat out.txt >> copy.txt"), "")
        self.assertEqual(body_of("cat copy.txt"), "alpha betahello\nsecond line\n")
        self.assertIn("fsck: clean", body_of("fsck"))
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)

        def read_text(name):
            ino = fs.dir_find(1, name)
            self.assertNotEqual(ino, 0, msg=f"missing file {name}")
            size = fs._read_inode(ino)["size"]
            words = struct.unpack(f"<{size // 4}I", fs.read_file(name))
            return "".join(chr(w) for w in words if w != 0)

        self.assertEqual(read_text("out.txt"), "hello\nsecond line\n")
        self.assertEqual(read_text("copy.txt"), "alpha betahello\nsecond line\n")
        listing = read_text("list.txt")
        self.assertIn("ino  kind  size  name", listing)
        self.assertIn("out.txt", listing)

    def test_shell_pipes(self):
        big_lines = "".join(f"line{i:02d} abcdefghijklmno\n" for i in range(60))
        script = (
            "write a.txt one two\n"
            "echo hello world | grep hello\n"
            "echo alpha beta | grep -n beta\n"
            "echo a b c | wc\n"
            "echo hello | grep -c zzz\n"
            "echo hello | grep -v hello\n"
            "cat a.txt | cat\n"
            "cat a.txt | grep two\n"
            "cat a.txt | grep -v two\n"
            "echo hello world | grep world > out.txt\n"
            "cat out.txt\n"
            "echo hello | grep h | wc\n"
            "ls | tail 2\n"
            "| grep x\n"
            "echo hi |\n"
            "echo hi | | wc\n"
            "echo hi > out.txt | grep x\n"
            "echo hi | grep\n"
            "rm a.txt out.txt\n"
            "edit big.txt\n"
            + big_lines +
            ".\n"
            "cat big.txt big.txt | wc\n"
            "rm big.txt\n"
            "fsck\n"
            "exit\n"
        )
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        pairs = []
        for part in out.split("genesis> ")[1:]:
            cmd, _, body = part.partition("\n")
            pairs.append((cmd, body))

        def body_of(cmd, occurrence=0):
            hits = [body for c, body in pairs if c == cmd]
            self.assertGreater(len(hits), occurrence, msg=f"missing command {cmd!r}")
            return hits[occurrence]

        self.assertEqual(body_of("echo hello world | grep hello"), "hello world\n")
        self.assertEqual(body_of("echo alpha beta | grep -n beta"), "1:alpha beta\n")
        self.assertEqual(body_of("echo a b c | wc"),
                         "stdin 6 chars 3 words 1 lines 28 bytes\n")
        self.assertEqual(body_of("echo hello | grep -c zzz"), "0\n")
        self.assertEqual(body_of("echo hello | grep -v hello"), "grep: no match\n")
        self.assertEqual(body_of("cat a.txt | cat"), "one two")
        self.assertEqual(body_of("cat a.txt | grep two"), "one two\n")
        self.assertEqual(body_of("cat a.txt | grep -v two"), "grep: no match\n")
        self.assertEqual(body_of("echo hello world | grep world > out.txt"), "")
        self.assertEqual(body_of("cat out.txt"), "hello world\n")
        self.assertEqual(body_of("echo hello | grep h | wc"),
                         "stdin 6 chars 1 words 1 lines 28 bytes\n")
        tail_body = body_of("ls | tail 2")
        tail_lines = tail_body.splitlines()
        self.assertEqual(len(tail_lines), 2, msg=tail_body)
        self.assertIn("a.txt", tail_body)
        self.assertIn("out.txt", tail_body)
        self.assertEqual(body_of("| grep x"), "pipe: missing command\n")
        self.assertEqual(body_of("echo hi |"), "pipe: missing command\n")
        self.assertEqual(body_of("echo hi | | wc"), "pipe: missing command\n")
        self.assertEqual(body_of("echo hi > out.txt | grep x"),
                         "pipe: redirect not supported before |\n")
        self.assertEqual(body_of("echo hi | grep"),
                         "usage: grep [-n|-c|-v] <text> <file>\n")
        self.assertEqual(body_of("cat big.txt big.txt | wc"), "pipe: output too large\n")
        self.assertIn("fsck: clean", body_of("fsck"))
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        names = {entry["name"] for entry in fs.list_dir()}
        for gone in ("a.txt", "out.txt", "big.txt"):
            self.assertNotIn(gone, names)

    def test_shell_sort_and_uniq(self):
        many_lines = "".join(f"l{i:02d}\n" for i in range(66))
        script = (
            "edit words.txt\n"
            "delta\n"
            "alpha\n"
            "charlie\n"
            "alpha\n"
            "bravo\n"
            "charlie\n"
            "charlie\n"
            ".\n"
            "sort words.txt\n"
            "cat words.txt | sort\n"
            "cat words.txt | sort | uniq\n"
            "sort words.txt | uniq | wc\n"
            "uniq words.txt\n"
            "echo zeta | sort\n"
            "echo solo | uniq\n"
            "touch empty.txt\n"
            "sort empty.txt\n"
            "uniq empty.txt\n"
            "cat empty.txt | sort\n"
            "sort missing.txt\n"
            "uniq missing.txt\n"
            "sort\n"
            "uniq\n"
            "cat words.txt | sort > sorted.txt\n"
            "cat sorted.txt\n"
            "rm sorted.txt empty.txt\n"
            "edit many.txt\n"
            + many_lines +
            ".\n"
            "sort many.txt\n"
            "uniq many.txt\n"
            "cat many.txt | sort\n"
            "rm many.txt words.txt\n"
            "fsck\n"
            "exit\n"
        )
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        pairs = []
        for part in out.split("genesis> ")[1:]:
            cmd, _, body = part.partition("\n")
            pairs.append((cmd, body))

        def body_of(cmd, occurrence=0):
            hits = [body for c, body in pairs if c == cmd]
            self.assertGreater(len(hits), occurrence, msg=f"missing command {cmd!r}")
            return hits[occurrence]

        sorted_lines = "alpha\nalpha\nbravo\ncharlie\ncharlie\ncharlie\ndelta\n"
        uniq_sorted = "alpha\nbravo\ncharlie\ndelta\n"
        self.assertEqual(body_of("sort words.txt"), sorted_lines)
        self.assertEqual(body_of("cat words.txt | sort"), sorted_lines)
        self.assertEqual(body_of("cat words.txt | sort | uniq"), uniq_sorted)
        self.assertEqual(body_of("sort words.txt | uniq | wc"),
                         "stdin 26 chars 4 words 4 lines 108 bytes\n")
        self.assertEqual(body_of("uniq words.txt"),
                         "delta\nalpha\ncharlie\nalpha\nbravo\ncharlie\n")
        self.assertEqual(body_of("echo zeta | sort"), "zeta\n")
        self.assertEqual(body_of("echo solo | uniq"), "solo\n")
        self.assertEqual(body_of("sort empty.txt"), "")
        self.assertEqual(body_of("uniq empty.txt"), "")
        self.assertEqual(body_of("cat empty.txt | sort"), "")
        self.assertEqual(body_of("sort missing.txt"), "sort: cannot read file\n")
        self.assertEqual(body_of("uniq missing.txt"), "uniq: cannot read file\n")
        self.assertEqual(body_of("sort"), "usage: sort [file]\n")
        self.assertEqual(body_of("uniq"), "usage: uniq [file]\n")
        self.assertEqual(body_of("cat words.txt | sort > sorted.txt"), "")
        self.assertEqual(body_of("cat sorted.txt"), sorted_lines)
        self.assertEqual(body_of("sort many.txt"), "sort: too many lines (max 64)\n")
        self.assertEqual(body_of("uniq many.txt"), "uniq: too many lines (max 64)\n")
        self.assertEqual(body_of("cat many.txt | sort"), "sort: too many lines (max 64)\n")
        self.assertIn("fsck: clean", body_of("fsck"))
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        names = {entry["name"] for entry in fs.list_dir()}
        for gone in ("words.txt", "empty.txt", "sorted.txt", "many.txt"):
            self.assertNotIn(gone, names)

    def test_shell_nested_paths_and_dotdot(self):
        script = (
            "mkdir docs\n"
            "write docs/a.txt hello nested\n"
            "cat docs/a.txt\n"
            "wc docs/a.txt\n"
            "stat docs/a.txt\n"
            "ls docs\n"
            "mkdir docs/sub\n"
            "write docs/sub/deep.txt deep value\n"
            "cat docs/sub/deep.txt\n"
            "cat ./docs/a.txt\n"
            "cat docs/./sub/deep.txt\n"
            "cat docs/sub/../a.txt\n"
            "cat docs/../docs/a.txt\n"
            "cat ../docs/a.txt\n"
            "cat /docs/a.txt\n"
            "ls docs/..\n"
            "ls docs/.\n"
            "ls ../..\n"
            "write missing/a.txt x\n"
            "touch missing/b.txt\n"
            "mkdir missing/sub\n"
            "cat missing/a.txt\n"
            "ls missing\n"
            "write root.txt top\n"
            "cat root.txt/x\n"
            "write root.txt/x y\n"
            "rm ..\n"
            "rm docs/..\n"
            "rm docs/.\n"
            "mkdir ..\n"
            "write ../root2.txt root escaped\n"
            "cat ../root2.txt\n"
            "cp docs/a.txt docs/copy.txt\n"
            "mv docs/copy.txt docs/sub/moved.txt\n"
            "cat docs/sub/moved.txt\n"
            "rm docs/sub/moved.txt\n"
            "rm docs\n"
            "mkdir docs/sub/../newdir\n"
            "ls docs\n"
            "write docs/newdir/x.txt nested new\n"
            "cat docs/newdir/x.txt\n"
            "rm docs/sub/deep.txt\n"
            "rm docs/a.txt\n"
            "rm docs/newdir/x.txt\n"
            "rm docs/sub\n"
            "rm docs/newdir\n"
            "rm docs\n"
            "rm root.txt root2.txt\n"
            "fsck\n"
            "exit\n"
        )
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        pairs = []
        for part in out.split("genesis> ")[1:]:
            cmd, _, body = part.partition("\n")
            pairs.append((cmd, body))

        def body_of(cmd, occurrence=0):
            hits = [body for c, body in pairs if c == cmd]
            self.assertGreater(len(hits), occurrence, msg=f"missing command {cmd!r}")
            return hits[occurrence]

        self.assertIn("created directory inode", body_of("mkdir docs"))
        self.assertEqual(body_of("write docs/a.txt hello nested"),
                         "wrote 52 bytes to docs/a.txt\n")
        self.assertEqual(body_of("cat docs/a.txt"), "hello nested")
        self.assertEqual(body_of("wc docs/a.txt"),
                         "docs/a.txt 12 chars 2 words 0 lines 52 bytes\n")
        stat_body = body_of("stat docs/a.txt")
        self.assertIn("kind     file", stat_body)
        self.assertIn("size     52", stat_body)
        self.assertIn("ino  kind  size  name", body_of("ls docs"))
        self.assertIn("a.txt", body_of("ls docs"))
        self.assertEqual(body_of("write docs/sub/deep.txt deep value"),
                         "wrote 44 bytes to docs/sub/deep.txt\n")
        self.assertEqual(body_of("cat docs/sub/deep.txt"), "deep value")
        self.assertEqual(body_of("cat ./docs/a.txt"), "hello nested")
        self.assertEqual(body_of("cat docs/./sub/deep.txt"), "deep value")
        self.assertEqual(body_of("cat docs/sub/../a.txt"), "hello nested")
        self.assertEqual(body_of("cat docs/../docs/a.txt"), "hello nested")
        self.assertEqual(body_of("cat ../docs/a.txt"), "hello nested")
        self.assertEqual(body_of("cat /docs/a.txt"), "hello nested")
        root_ls = body_of("ls docs/..")
        self.assertIn("docs/", root_ls)
        self.assertIn("hello.txt", root_ls)
        self.assertIn("a.txt", body_of("ls docs/."))
        self.assertIn("hello.txt", body_of("ls ../.."))
        self.assertEqual(body_of("write missing/a.txt x"), "write: directory not found\n")
        self.assertEqual(body_of("touch missing/b.txt"), "touch: directory not found\n")
        self.assertEqual(body_of("mkdir missing/sub"), "mkdir: directory not found\n")
        self.assertEqual(body_of("cat missing/a.txt"), "cat: cannot read file\n")
        self.assertEqual(body_of("ls missing"), "ls: not found\n")
        self.assertEqual(body_of("write root.txt top"), "wrote 16 bytes to root.txt\n")
        self.assertEqual(body_of("cat root.txt/x"), "cat: cannot read file\n")
        self.assertEqual(body_of("write root.txt/x y"), "write: directory not found\n")
        self.assertEqual(body_of("rm .."), "rm: invalid path\n")
        self.assertEqual(body_of("rm docs/.."), "rm: invalid path\n")
        self.assertEqual(body_of("rm docs/."), "rm: invalid path\n")
        self.assertEqual(body_of("mkdir .."), "mkdir: invalid directory name\n")
        self.assertEqual(body_of("write ../root2.txt root escaped"),
                         "wrote 52 bytes to ../root2.txt\n")
        self.assertEqual(body_of("cat ../root2.txt"), "root escaped")
        self.assertEqual(body_of("cp docs/a.txt docs/copy.txt"),
                         "copied docs/a.txt to docs/copy.txt\n")
        self.assertEqual(body_of("mv docs/copy.txt docs/sub/moved.txt"),
                         "moved docs/copy.txt to docs/sub/moved.txt\n")
        self.assertEqual(body_of("cat docs/sub/moved.txt"), "hello nested")
        self.assertEqual(body_of("rm docs/sub/moved.txt"),
                         "removed docs/sub/moved.txt\n")
        self.assertEqual(body_of("rm docs"), "rm: directory is not empty\n")
        self.assertIn("created directory inode",
                      body_of("mkdir docs/sub/../newdir"))
        docs_ls = body_of("ls docs", 1)
        self.assertIn("sub/", docs_ls)
        self.assertIn("newdir/", docs_ls)
        self.assertIn("a.txt", docs_ls)
        self.assertEqual(body_of("write docs/newdir/x.txt nested new"),
                         "wrote 44 bytes to docs/newdir/x.txt\n")
        self.assertEqual(body_of("cat docs/newdir/x.txt"), "nested new")
        for removed in ("docs/sub/deep.txt", "docs/a.txt", "docs/newdir/x.txt",
                        "docs/sub", "docs/newdir", "docs"):
            occurrence = 1 if removed == "docs" else 0
            self.assertEqual(body_of("rm " + removed, occurrence),
                             "removed " + removed + "\n")
        self.assertEqual(body_of("rm root.txt root2.txt"),
                         "removed root.txt\nremoved root2.txt\n")
        self.assertIn("fsck: clean", body_of("fsck"))
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        names = {entry["name"] for entry in fs.list_dir()}
        for gone in ("docs", "root.txt", "root2.txt"):
            self.assertNotIn(gone, names)

    def test_shell_variables_and_aliases(self):
        long70 = "a" * 70
        script = (
            "set greeting hello\n"
            "echo $greeting world\n"
            "set name one two\n"
            "echo $name\n"
            "set name changed\n"
            "echo $name\n"
            "unset name\n"
            "echo $name done\n"
            "echo $UNKNOWN end\n"
            "echo plain\n"
            "set\n"
            "set greeting\n"
            "set bad-name x\n"
            "set A ok\n"
            f"set A {long70}\n"
            "echo $A\n"
            "unset\n"
            "unset missing\n"
            "set v1 1\n"
            "set v2 2\n"
            "set v3 3\n"
            "set v4 4\n"
            "set v5 5\n"
            "set v6 6\n"
            "set v7 7\n"
            "alias\n"
            "alias ll=ls\n"
            "ll | head 2\n"
            "alias g=echo hello\n"
            "g world\n"
            "alias say=echo piped\n"
            "say hi | grep hi\n"
            "alias\n"
            "alias badtoken\n"
            "alias bad-name=echo x\n"
            f"alias t={long70}\n"
            "alias a1=echo 1\n"
            "alias a2=echo 2\n"
            "alias a3=echo 3\n"
            "alias a4=echo 4\n"
            "alias a5=echo 5\n"
            "alias a6=echo 6\n"
            "unalias a1\n"
            "unalias a2\n"
            "unalias a3\n"
            "unalias a4\n"
            "unalias a5\n"
            "unalias g\n"
            "g\n"
            "unalias missing\n"
            "unalias\n"
            "alias loop=loop\n"
            "loop\n"
            "alias p=q\n"
            "alias q=p\n"
            "p\n"
            "fsck\n"
            "exit\n"
        )
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        pairs = []
        for part in out.split("genesis> ")[1:]:
            cmd, _, body = part.partition("\n")
            pairs.append((cmd, body))

        def body_of(cmd, occurrence=0):
            hits = [body for c, body in pairs if c == cmd]
            self.assertGreater(len(hits), occurrence, msg=f"missing command {cmd!r}")
            return hits[occurrence]

        self.assertEqual(body_of("set greeting hello"), "")
        self.assertEqual(body_of("echo $greeting world"), "hello world\n")
        self.assertEqual(body_of("set name one two"), "")
        self.assertEqual(body_of("echo $name"), "one two\n")
        self.assertEqual(body_of("echo $name", 1), "changed\n")
        self.assertEqual(body_of("unset name"), "")
        self.assertEqual(body_of("echo $name done"), "done\n")
        self.assertEqual(body_of("echo $UNKNOWN end"), "end\n")
        self.assertEqual(body_of("echo plain"), "plain\n")
        self.assertEqual(body_of("set"), "usage: set <name> <value...>\n")
        self.assertEqual(body_of("set greeting"), "usage: set <name> <value...>\n")
        self.assertEqual(body_of("set bad-name x"), "set: invalid variable name\n")
        self.assertEqual(body_of("set A ok"), "")
        self.assertEqual(body_of(f"set A {long70}"), "set: value too long (max 63)\n")
        self.assertEqual(body_of("echo $A"), "ok\n")
        self.assertEqual(body_of("unset"), "usage: unset <name>\n")
        self.assertEqual(body_of("unset missing"), "unset: not found: missing\n")
        self.assertEqual(body_of("set v7 7"), "set: too many variables (max 8)\n")
        self.assertEqual(body_of("alias"), "alias: no aliases\n")
        self.assertEqual(body_of("alias ll=ls"), "")
        pipe_out = body_of("ll | head 2")
        pipe_lines = pipe_out.splitlines()
        self.assertEqual(len(pipe_lines), 2, msg=pipe_out)
        self.assertIn("ino  kind  size  name", pipe_lines[0])
        self.assertIn("hello.txt", pipe_lines[1])
        self.assertEqual(body_of("alias g=echo hello"), "")
        self.assertEqual(body_of("g world"), "hello world\n")
        self.assertEqual(body_of("alias say=echo piped"), "")
        self.assertEqual(body_of("say hi | grep hi"), "piped hi\n")
        self.assertEqual(body_of("alias", 1),
                         "ll=ls\ng=echo hello\nsay=echo piped\n")
        self.assertEqual(body_of("alias badtoken"), "usage: alias <name>=<command>\n")
        self.assertEqual(body_of("alias bad-name=echo x"), "alias: invalid name\n")
        self.assertEqual(body_of(f"alias t={long70}"),
                         "alias: value too long (max 63)\n")
        self.assertEqual(body_of("alias a6=echo 6"),
                         "alias: too many aliases (max 8)\n")
        self.assertEqual(body_of("unalias g"), "")
        self.assertEqual(body_of("g"), "unknown command: g (type 'help')\n")
        self.assertEqual(body_of("unalias missing"), "unalias: not found: missing\n")
        self.assertEqual(body_of("unalias"), "usage: unalias <name>\n")
        self.assertEqual(body_of("alias loop=loop"), "")
        self.assertEqual(body_of("loop"), "alias: expansion too deep (cycle?)\n")
        self.assertEqual(body_of("alias p=q"), "")
        self.assertEqual(body_of("alias q=p"), "")
        self.assertEqual(body_of("p"), "alias: expansion too deep (cycle?)\n")
        self.assertIn("fsck: clean", body_of("fsck"))
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)

    def test_shell_which_kinds_rmdir_and_rename(self):
        script = (
            "mkdir src\n"
            "mkdir dst\n"
            "write src/a.txt hello data\n"
            "stat src/a.txt\n"
            "rename src/a.txt dst/b.txt\n"
            "stat dst/b.txt\n"
            "cat dst/b.txt\n"
            "cat src/a.txt\n"
            "ls src\n"
            "ls dst\n"
            "rename dst/b.txt dst/b.txt\n"
            "rename missing.txt x.txt\n"
            "rename dst/b.txt nodir/x.txt\n"
            "rename dst/b.txt ..\n"
            "mkdir dst/sub\n"
            "mv dst/b.txt dst/sub/c.txt\n"
            "stat dst/sub/c.txt\n"
            "rename dst/sub cdir\n"
            "ls cdir\n"
            "rename cdir cdir/inner\n"
            "rename cdir dst/back\n"
            "cat dst/back/c.txt\n"
            "stat cdir\n"
            "rmdir dst/back/c.txt\n"
            "rmdir dst/back\n"
            "rmdir missing\n"
            "rmdir nodir/x\n"
            "rmdir ..\n"
            "rmdir\n"
            "rm dst/back/c.txt\n"
            "rmdir dst/back\n"
            "rmdir dst\n"
            "rmdir src\n"
            "which echo\n"
            "which set\n"
            "which rmdir\n"
            "which rename\n"
            "which hello.gx\n"
            "which hello.txt\n"
            "alias ll=ls\n"
            "which ll\n"
            "which nosuch\n"
            "which\n"
            "fsck\n"
            "exit\n"
        )
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        pairs = []
        for part in out.split("genesis> ")[1:]:
            cmd, _, body = part.partition("\n")
            pairs.append((cmd, body))

        def body_of(cmd, occurrence=0):
            hits = [body for c, body in pairs if c == cmd]
            self.assertGreater(len(hits), occurrence, msg=f"missing command {cmd!r}")
            return hits[occurrence]

        def inode_of(body):
            for line in body.splitlines():
                if line.startswith("inode"):
                    return line.split()[-1]
            return None

        before_ino = inode_of(body_of("stat src/a.txt"))
        after_ino = inode_of(body_of("stat dst/b.txt"))
        self.assertIsNotNone(before_ino)
        self.assertEqual(before_ino, after_ino)
        self.assertEqual(body_of("rename src/a.txt dst/b.txt"),
                         "renamed src/a.txt to dst/b.txt\n")
        self.assertEqual(body_of("cat dst/b.txt"), "hello data")
        self.assertEqual(body_of("cat src/a.txt"), "cat: cannot read file\n")
        self.assertNotIn("a.txt", body_of("ls src"))
        self.assertIn("b.txt", body_of("ls dst"))
        self.assertEqual(body_of("rename dst/b.txt dst/b.txt"),
                         "rename: destination exists\n")
        self.assertEqual(body_of("rename missing.txt x.txt"),
                         "rename: source not found\n")
        self.assertEqual(body_of("rename dst/b.txt nodir/x.txt"),
                         "rename: destination directory not found\n")
        self.assertEqual(body_of("rename dst/b.txt .."),
                         "rename: invalid destination name\n")
        self.assertEqual(body_of("mv dst/b.txt dst/sub/c.txt"),
                         "moved dst/b.txt to dst/sub/c.txt\n")
        self.assertEqual(inode_of(body_of("stat dst/sub/c.txt")), before_ino)
        self.assertEqual(body_of("rename dst/sub cdir"),
                         "renamed dst/sub to cdir\n")
        self.assertIn("c.txt", body_of("ls cdir"))
        self.assertEqual(body_of("rename cdir cdir/inner"),
                         "rename: cannot move a directory into itself\n")
        self.assertEqual(body_of("rename cdir dst/back"),
                         "renamed cdir to dst/back\n")
        self.assertEqual(body_of("cat dst/back/c.txt"), "hello data")
        self.assertEqual(body_of("stat cdir"), "stat: not found\n")
        self.assertEqual(body_of("rmdir dst/back/c.txt"),
                         "rmdir: not a directory\n")
        self.assertEqual(body_of("rmdir dst/back"),
                         "rmdir: directory is not empty\n")
        self.assertEqual(body_of("rmdir missing"), "rmdir: not found\n")
        self.assertEqual(body_of("rmdir nodir/x"),
                         "rmdir: directory not found\n")
        self.assertEqual(body_of("rmdir .."), "rmdir: invalid path\n")
        self.assertEqual(body_of("rmdir"), "usage: rmdir <directory>...\n")
        self.assertEqual(body_of("rmdir dst/back", 1),
                         "removed directory dst/back\n", msg=out[-800:])
        self.assertEqual(body_of("rmdir dst"), "removed directory dst\n")
        self.assertEqual(body_of("rmdir src"), "removed directory src\n")
        self.assertEqual(body_of("which echo"), "echo: shell builtin\n")
        self.assertEqual(body_of("which set"), "set: shell builtin\n")
        self.assertEqual(body_of("which rmdir"), "rmdir: shell builtin\n")
        self.assertEqual(body_of("which rename"), "rename: shell builtin\n")
        self.assertEqual(body_of("which hello.gx"), "hello.gx: program\n")
        self.assertEqual(body_of("which hello.txt"), "hello.txt: program\n")
        self.assertEqual(body_of("which ll"), "ll: alias\n")
        self.assertEqual(body_of("which nosuch"), "which: not found: nosuch\n")
        self.assertEqual(body_of("which"), "usage: which <command>\n")
        self.assertIn("fsck: clean", body_of("fsck"))
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        names = {entry["name"] for entry in fs.list_dir()}
        for gone in ("src", "dst", "cdir"):
            self.assertNotIn(gone, names)

    def test_shell_seq_printf_and_source(self):
        chain_cmds = ""
        for i in range(8):
            chain_cmds += f"edit d/f{i}.sh\nsource d/f{i + 1}.sh\n.\n"
        chain_cmds += "edit d/f8.sh\necho depth-end\n.\n"
        script = (
            "seq 3\n"
            "seq 2 5\n"
            "seq 1 2 7\n"
            "seq 5 -2 1\n"
            "seq 3 1\n"
            "seq 1 0 3\n"
            "seq\n"
            "seq 1 2 3 4\n"
            "seq abc\n"
            "seq 1 2 1000\n"
            "seq 3 | grep 2\n"
            "seq 3 > nums.txt\n"
            "cat nums.txt\n"
            "printf %s-%d hello 42\n"
            "printf %d\\n 7\n"
            "printf [%x] 255\n"
            "printf %d-%x-%s 10 255 hi\n"
            "printf <%c> abc\n"
            "printf 100%%\n"
            "printf %s-%d only\n"
            "printf %d abc\n"
            "printf\n"
            "printf %q x\n"
            "printf %s\\n hello > fmt.txt\n"
            "cat fmt.txt\n"
            "mkdir d\n"
            "mkdir sd\n"
            "edit d/inner.sh\n"
            "echo inner-ok\n"
            ".\n"
            "edit d/lib.sh\n"
            "set shared hello\n"
            "echo lib $shared\n"
            "source d/inner.sh\n"
            ".\n"
            "source d/lib.sh\n"
            "echo $shared\n"
            "sh d/lib.sh\n"
            "source\n"
            "source missing.sh\n"
            "source sd\n"
            "edit d/a.sh\n"
            "source d/b.sh\n"
            ".\n"
            "edit d/b.sh\n"
            "source d/a.sh\n"
            ".\n"
            "source d/a.sh\n"
            "echo after-cycle\n"
            + chain_cmds +
            "source d/f0.sh\n"
            "echo after-depth\n"
            "which seq\n"
            "which printf\n"
            "which source\n"
            "rm d/inner.sh d/lib.sh d/a.sh d/b.sh\n"
            "rm d/f0.sh d/f1.sh d/f2.sh d/f3.sh d/f4.sh\n"
            "rm d/f5.sh d/f6.sh d/f7.sh d/f8.sh\n"
            "rmdir d sd\n"
            "rm nums.txt fmt.txt\n"
            "fsck\n"
            "exit\n"
        )
        m = boot(script, max_steps=30_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        pairs = []
        for part in out.split("genesis> ")[1:]:
            cmd, _, body = part.partition("\n")
            pairs.append((cmd, body))

        def body_of(cmd, occurrence=0):
            hits = [body for c, body in pairs if c == cmd]
            self.assertGreater(len(hits), occurrence, msg=f"missing command {cmd!r}")
            return hits[occurrence]

        self.assertEqual(body_of("seq 3"), "1\n2\n3\n")
        self.assertEqual(body_of("seq 2 5"), "2\n3\n4\n5\n")
        self.assertEqual(body_of("seq 1 2 7"), "1\n3\n5\n7\n")
        self.assertEqual(body_of("seq 5 -2 1"), "5\n3\n1\n")
        self.assertEqual(body_of("seq 3 1"), "")
        seq_usage = "usage: seq <last> | seq <first> <last> | seq <first> <step> <last>\n"
        self.assertEqual(body_of("seq 1 0 3"), "seq: step must not be zero\n")
        self.assertEqual(body_of("seq"), seq_usage)
        self.assertEqual(body_of("seq 1 2 3 4"), seq_usage)
        self.assertEqual(body_of("seq abc"), "seq: invalid number: abc\n")
        self.assertEqual(body_of("seq 1 2 1000"),
                         "seq: range too large (max 256)\n")
        self.assertEqual(body_of("seq 3 | grep 2"), "2\n")
        self.assertEqual(body_of("seq 3 > nums.txt"), "")
        self.assertEqual(body_of("cat nums.txt"), "1\n2\n3\n")
        self.assertEqual(body_of("printf %s-%d hello 42"), "hello-42")
        self.assertEqual(body_of("printf %d\\n 7"), "7\n")
        self.assertEqual(body_of("printf [%x] 255"), "[ff]")
        self.assertEqual(body_of("printf %d-%x-%s 10 255 hi"), "10-ff-hi")
        self.assertEqual(body_of("printf <%c> abc"), "<a>")
        self.assertEqual(body_of("printf 100%%"), "100%")
        self.assertEqual(body_of("printf %s-%d only"), "only-0")
        self.assertEqual(body_of("printf %d abc"), "0")
        self.assertEqual(body_of("printf"), "usage: printf <format> [args...]\n")
        self.assertEqual(body_of("printf %q x"), "%q")
        self.assertEqual(body_of("printf %s\\n hello > fmt.txt"), "")
        self.assertEqual(body_of("cat fmt.txt"), "hello\n")
        self.assertEqual(body_of("source d/lib.sh"), "lib hello\ninner-ok\n")
        self.assertEqual(body_of("echo $shared"), "hello\n")
        self.assertEqual(body_of("sh d/lib.sh"), "lib hello\ninner-ok\n")
        self.assertEqual(body_of("source"), "usage: source <script>\n")
        self.assertEqual(body_of("source missing.sh"),
                         "source: not found: missing.sh\n")
        self.assertEqual(body_of("source sd"), "source: not a file: sd\n")
        self.assertEqual(body_of("source d/a.sh"),
                         "source: cycle detected: d/a.sh\n")
        self.assertEqual(body_of("echo after-cycle"), "after-cycle\n")
        self.assertEqual(body_of("source d/f0.sh"),
                         "source: too deep (cycle?)\n")
        self.assertEqual(body_of("echo after-depth"), "after-depth\n")
        self.assertEqual(body_of("which seq"), "seq: shell builtin\n")
        self.assertEqual(body_of("which printf"), "printf: shell builtin\n")
        self.assertEqual(body_of("which source"), "source: shell builtin\n")
        self.assertIn("fsck: clean", body_of("fsck"))
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        names = {entry["name"] for entry in fs.list_dir()}
        for gone in ("nums.txt", "fmt.txt", "sd", "d"):
            self.assertNotIn(gone, names)

    def test_shell_seq_printf_source_edges(self):
        script = (
            "seq -2 2\n"
            "seq 2 -1 -1\n"
            "seq 0\n"
            "seq 5 abc 9\n"
            "seq 1 0 -1\n"
            "printf %d:%x -42 -255\n"
            "printf a\\tb\n"
            "printf a\\\\b\n"
            "printf a\\qb\n"
            "printf %c\n"
            "printf %s\n"
            "printf %s-%s x\n"
            "seq 2 4 >> app.txt\n"
            "cat app.txt\n"
            "seq 5 6 >> app.txt\n"
            "cat app.txt\n"
            "printf %d\\n 9 >> app.txt\n"
            "cat app.txt\n"
            "rm app.txt\n"
            "fsck\n"
            "exit\n"
        )
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        pairs = []
        for part in out.split("genesis> ")[1:]:
            cmd, _, body = part.partition("\n")
            pairs.append((cmd, body))

        def body_of(cmd, occurrence=0):
            hits = [body for c, body in pairs if c == cmd]
            self.assertGreater(len(hits), occurrence, msg=f"missing command {cmd!r}")
            return hits[occurrence]

        self.assertEqual(body_of("seq -2 2"), "-2\n-1\n0\n1\n2\n")
        self.assertEqual(body_of("seq 2 -1 -1"), "2\n1\n0\n-1\n")
        self.assertEqual(body_of("seq 0"), "")
        self.assertEqual(body_of("seq 5 abc 9"), "seq: invalid number: abc\n")
        self.assertEqual(body_of("seq 1 0 -1"), "seq: step must not be zero\n")
        self.assertEqual(body_of("printf %d:%x -42 -255"), "-42:-ff")
        self.assertEqual(body_of("printf a\\tb"), "a\tb")
        self.assertEqual(body_of("printf a\\\\b"), "a\\b")
        self.assertEqual(body_of("printf a\\qb"), "a\\qb")
        self.assertEqual(body_of("printf %c"), "")
        self.assertEqual(body_of("printf %s"), "")
        self.assertEqual(body_of("printf %s-%s x"), "x-")
        self.assertEqual(body_of("seq 2 4 >> app.txt"), "")
        self.assertEqual(body_of("cat app.txt"), "2\n3\n4\n")
        self.assertEqual(body_of("seq 5 6 >> app.txt"), "")
        self.assertEqual(body_of("cat app.txt", 1), "2\n3\n4\n5\n6\n")
        self.assertEqual(body_of("printf %d\\n 9 >> app.txt"), "")
        self.assertEqual(body_of("cat app.txt", 2), "2\n3\n4\n5\n6\n9\n")
        self.assertEqual(body_of("rm app.txt"), "removed app.txt\n")
        self.assertIn("fsck: clean", body_of("fsck"))
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        self.assertNotIn("app.txt", {e["name"] for e in fs.list_dir()})

    def test_shell_source_rejects_oversized_script(self):
        disk = bytearray(load_disk())
        fs = extract_fs(bytes(disk))
        big = b"echo x\n" * 2000
        self.assertGreater(len(big), 2304 * 4)
        fs.add_file("big.sh", big, parent=1)
        fs_start = FS_LBA * BLOCK
        disk[fs_start:fs_start + len(fs.data)] = fs.data
        m = boot("source big.sh\nsh big.sh\nfsck\nexit\n",
                 disk=bytes(disk), max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        self.assertEqual(out.count("source: script too large\n"), 2)
        self.assertIn("fsck: clean", out)
        fs2 = extract_fs(bytes(m.disk))
        self.assertEqual(fs2.fsck(quiet=True), 0)

    def test_shell_df_blocks_and_recovery_error(self):
        script = (
            "fsck\n"
            "df\n"
            "df | grep GFS1\n"
            "df | head 1\n"
            "df extra\n"
            "seq 2 3 > a.txt\n"
            "df\n"
            "write df.txt hello world\n"
            "df\n"
            "touch empty.txt\n"
            "df\n"
            "mkdir d\n"
            "df\n"
            "rmdir d\n"
            "df\n"
            "rm a.txt df.txt empty.txt\n"
            "df\n"
            "fsck\n"
            "exit\n"
        )
        m = boot(script, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1000:])
        self.assertEqual(m.exit_code, 0)
        pairs = []
        for part in out.split("genesis> ")[1:]:
            cmd, _, body = part.partition("\n")
            pairs.append((cmd, body))

        def body_of(cmd, occurrence=0):
            hits = [body for c, body in pairs if c == cmd]
            self.assertGreater(len(hits), occurrence, msg=f"missing command {cmd!r}")
            return hits[occurrence]

        header = "filesystem  data_blocks  used  free  block_bytes\n"

        def df_body(used):
            return header + f"GFS1        2032  {used}  {2032 - used}  512\n"

        base_blocks = int(re.search(r"blocks=(\d+)", body_of("fsck")).group(1))
        self.assertEqual(body_of("df"), df_body(base_blocks))
        self.assertEqual(body_of("df | grep GFS1"),
                         f"GFS1        2032  {base_blocks}  {2032 - base_blocks}  512\n")
        self.assertEqual(body_of("df | head 1"), header)
        self.assertEqual(body_of("df extra"), "usage: df\n")
        self.assertEqual(body_of("df", 1), df_body(base_blocks + 1))
        self.assertEqual(body_of("df", 2), df_body(base_blocks + 2))
        self.assertEqual(body_of("df", 3), df_body(base_blocks + 2))
        self.assertEqual(body_of("df", 4), df_body(base_blocks + 2))
        self.assertEqual(body_of("df", 5), df_body(base_blocks + 2))
        self.assertIn("fsck: clean", body_of("fsck", 1))
        fsck_blocks = int(re.search(r"blocks=(\d+)", body_of("fsck", 1)).group(1))
        self.assertEqual(fsck_blocks, base_blocks)
        self.assertEqual(body_of("df", 6), df_body(fsck_blocks))
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        names = {entry["name"] for entry in fs.list_dir()}
        for gone in ("a.txt", "df.txt", "empty.txt", "d"):
            self.assertNotIn(gone, names)

    def test_sys_getppid_time_clock_and_sleep(self):
        timer_app = compile_guest('''
        use std;
        fn main() -> int {
            let mut ppid: int = sys_getppid();
            let mut t0: int = sys_time();
            let mut c0: int = sys_clock();
            let mut z: int = sys_sleep(0);
            let mut bad: int = sys_sleep(0 - 5);
            let mut t1: int = sys_time();
            let mut c1: int = sys_clock();
            let mut r: int = sys_sleep(3000);
            let mut t2: int = sys_time();
            let mut c2: int = sys_clock();
            puts("proc: "); print_int(ppid); println();
            puts("time: "); print_bool(t1 >= t0); putc(32);
            print_bool(c1 >= c0); putc(32); print_bool(c2 >= c1); println();
            puts("sleep: "); print_int(z); putc(32); print_int(bad); putc(32);
            print_int(r); putc(32); print_bool(t2 - t1 >= 3000); putc(32);
            print_bool(c2 - c1 >= 3000); println();
            return 0;
        }
        ''')
        sleeper = compile_guest('''
        use std;
        fn main() -> int {
            puts("slp-start ");
            let mut start: int = sys_time();
            let mut r: int = sys_sleep(200000);
            let mut end: int = sys_clock();
            puts("slp-end "); print_int(r); putc(32);
            print_bool(end - start >= 200000); println();
            return 0;
        }
        ''')
        fast = compile_guest('''
        use std;
        fn main() -> int {
            puts("fast-run"); println();
            return 0;
        }
        ''')
        disk = disk_with_apps({"timer.gx": timer_app, "sleeper.gx": sleeper,
                               "fast.gx": fast})
        script = ("run timer.gx\n"
                  "spawn sleeper.gx\n"
                  "spawn fast.gx\n"
                  "ps\n"
                  "wait 2\n"
                  "ps\n"
                  "wait 1\n"
                  "ps\n"
                  "exit\n")
        m = boot(script, disk=disk, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1500:])
        self.assertEqual(m.exit_code, 0, msg=out[-1500:])
        self.assertEqual(out.count("KERNEL PANIC"), 0)
        self.assertIn("proc: 0\n", out)
        self.assertIn("time: true true true\n", out)
        self.assertIn("sleep: 0 -1 0 true true\n", out)
        self.assertIn("slp-end 0 true\n", out)
        start = out.find("slp-start ")
        run_fast = out.find("fast-run\n")
        end = out.find("slp-end ")
        self.assertGreaterEqual(start, 0, msg=out[-1000:])
        self.assertGreater(run_fast, start, msg=out[-1000:])
        self.assertGreater(end, run_fast, msg=out[-1000:])
        ps_ready = out[out.find("genesis> ps\n"):out.find("genesis> wait 2\n")]
        self.assertRegex(ps_ready, r"1\s+ready\s+0x[0-9A-Fa-f]+\s+0\s+\d+\s+1\s+0\s+0")
        self.assertRegex(ps_ready, r"2\s+ready\s+0x[0-9A-Fa-f]+\s+0\s+\d+\s+1\s+0\s+0")
        ps_sleep = out[out.find("genesis> ps\n", out.find("genesis> wait 2\n")):
                       out.find("genesis> wait 1\n")]
        self.assertRegex(ps_sleep, r"1\s+waiting\s+0x[0-9A-Fa-f]+\s+0\s+\d+\s+1\s+0\s+0")
        self.assertNotIn("2   exited", ps_sleep)
        ps_done = out[out.find("genesis> ps\n", out.find("genesis> wait 1\n")):]
        self.assertNotIn("waiting", ps_done)
        self.assertNotIn("ready", ps_done)
        self.assertIn("[program returned 0]", out)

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
        m = boot("df\necho alive\nexit\n", disk=bytes(disk), max_steps=3_000_000)
        out = m.output_text()
        self.assertEqual(m.exit_code, 0, msg=out[-500:])
        self.assertIn("filesystem mount failed with code 2", out)
        self.assertIn("recovery mode", out)
        self.assertIn("df: filesystem not mounted (code 2)", out)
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

    def test_user_file_syscalls_heap_and_error_codes(self):
        fileio = compile_guest('''
        use std;
        var rbuf: [int; 200];
        var chunk: [int; 128];
        fn main() -> int {
            // Error paths: missing file, bad flags, kernel pointer, closed fd,
            // bad close, write on read fd, valid close.
            let mut e1: int = sys_open("missing.txt", OPEN_READ);
            let mut e2: int = sys_open("out.txt", 2);
            let mut e3: int = sys_open(as_ptr(0x00010000), OPEN_READ);
            let mut e4: int = sys_read(3, addr(rbuf), 4);
            let mut e5: int = sys_close(9);
            let mut e6: int = sys_open("readme.txt", OPEN_READ);
            let mut e7: int = sys_write(e6, "x", 1);
            let mut e8: int = sys_close(e6);
            puts("errors: ");
            print_int(e1); putc(32); print_int(e2); putc(32);
            print_int(e3); putc(32); print_int(e4); putc(32);
            print_int(e5); putc(32); print_int(e7); putc(32);
            print_int(e8); println();

            // Multi-block write in two chunks, then read back in 17-word pieces.
            let mut i: int = 0;
            while i < 128 {
                chunk[i] = 65 + (i % 26);
                i += 1;
            }
            let mut fd: int = sys_open("big.txt", OPEN_WRITE);
            let mut e9: int = sys_open("other.txt", OPEN_WRITE);
            let mut n1: int = sys_write(fd, addr(chunk), 128);
            let mut n2: int = sys_write(fd, addr(chunk), 20);
            let mut e10: int = sys_read(fd, addr(rbuf), 4);
            let mut c0: int = sys_close(fd);
            puts("write: ");
            print_int(fd); putc(32); print_int(e9); putc(32);
            print_int(n1); putc(32); print_int(n2); putc(32);
            print_int(e10); putc(32); print_int(c0); println();

            let mut fd2: int = sys_open("big.txt", OPEN_READ);
            let mut ok: bool = true;
            let mut idx: int = 0;
            let mut r: int = sys_read(fd2, addr(rbuf), 17);
            while r > 0 {
                let mut j: int = 0;
                while j < r {
                    if rbuf[j] != 65 + (((idx + j) % 128) % 26) {
                        ok = false;
                    }
                    j += 1;
                }
                idx += r;
                r = sys_read(fd2, addr(rbuf), 17);
            }
            puts("read: ");
            print_int(idx); putc(32); print_bool(ok); putc(32);
            print_int(r); putc(32); print_int(sys_close(fd2)); println();

            // Leaving a write fd open: exit must close and commit it.
            let mut fd3: int = sys_open("auto.txt", OPEN_WRITE);
            let mut aw: int = sys_write(fd3, "auto", 4);
            puts("auto: "); print_int(fd3); putc(32); print_int(aw); println();

            // Heap: brk-backed bump allocator, zeroed and 8-byte aligned.
            let mut base: int = heap_init();
            let mut p1: ptr = heap_alloc(16);
            let mut p2: ptr = heap_alloc(32);
            let mut q1: int = raw(p1);
            let mut q2: int = raw(p2);
            let mut zero_ok: bool = read32(q1) == 0 && read32(q2 + 28) == 0;
            let mut aligned_ok: bool = (q1 & 7) == 0 && (q2 & 7) == 0;
            write32(q1, 0x11223344);
            write32(q2 + 28, 0x55667788);
            puts("heap: ");
            print_int(base & 15); putc(32); print_int(q1 - base); putc(32);
            print_int(q2 - q1); putc(32); print_bool(aligned_ok); putc(32);
            print_bool(zero_ok); putc(32); print_hex(read32(q1)); putc(32);
            print_hex(read32(q2 + 28)); println();

            // Oversized allocation and invalid brk requests fail cleanly.
            let mut big: ptr = heap_alloc(300000);
            let mut b1: int = sys_brk(base - 16);
            let mut b2: int = sys_brk(base + 3);
            let mut b3: int = sys_brk(0x0033FFF0);
            puts("brk: ");
            print_int(raw(big)); putc(32); print_int(b1); putc(32);
            print_int(b2); putc(32); print_int(b3); println();

            // Shrinking and growing again rewrites the region with zeros.
            let mut cur_end: int = sys_brk(0);
            let mut back: int = sys_brk(base);
            let mut regrow: int = sys_brk(cur_end);
            puts("regrow: ");
            print_bool(back == base); putc(32); print_bool(regrow == cur_end);
            putc(32); print_int(read32(base)); println();
            return 0;
        }
        ''')
        second = compile_guest('''
        use std;
        fn main() -> int {
            let mut fd: int = sys_open("auto.txt", OPEN_WRITE);
            let mut w: int = sys_write(fd, "ok\\n", 3);
            let mut c: int = sys_close(fd);
            puts("second: ");
            print_int(fd); putc(32); print_int(w); putc(32); print_int(c); println();
            return 0;
        }
        ''')
        disk = disk_with_apps({"fileio.gx": fileio, "second.gx": second})
        script = "run fileio.gx\nrun second.gx\ncat auto.txt\nfsck\nexit\n"
        m = boot(script, disk=disk, max_steps=30_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1500:])
        self.assertEqual(m.exit_code, 0, msg=out[-1500:])
        self.assertEqual(out.count("KERNEL PANIC"), 0)
        self.assertEqual(out.count("program faulted"), 0, msg=out[-1500:])
        self.assertIn("errors: -4 -6 -2 -3 -3 -9 0", out)
        self.assertIn("write: 3 -10 128 20 -9 0", out)
        self.assertIn("read: 148 true 0 0", out)
        self.assertIn("auto: 3 4", out)
        self.assertIn("heap: 0 8 24 true true 0x11223344 0x55667788", out)
        self.assertIn("brk: 0 -1 -1 -1", out)
        self.assertIn("regrow: true true 0", out)
        # Second process opens and writes its own file after the first exited.
        self.assertIn("second: 3 3 0", out)
        self.assertIn("[program returned 0]", out)
        tail = out[out.find("genesis> cat auto.txt"):]
        self.assertIn("genesis> cat auto.txt\nok\n", tail)
        self.assertIn("fsck: clean", tail)
        fs = extract_fs(bytes(m.disk))
        self.assertEqual(fs.fsck(quiet=True), 0)
        names = {e["name"] for e in fs.list_dir()}
        for created in ("big.txt", "auto.txt"):
            self.assertIn(created, names)
        self.assertNotIn("out.txt", names)
        self.assertNotIn("other.txt", names)
        big_data = fs.read_file("big.txt")
        self.assertEqual(len(big_data), 148 * 4)
        words = struct.unpack(f"<{148}I", big_data)
        self.assertEqual(words, tuple(65 + ((i % 128) % 26) for i in range(148)))
        auto_words = struct.unpack("<3I", fs.read_file("auto.txt"))
        self.assertEqual(auto_words, tuple(b"ok\n"))

    def test_scheduler_priorities_time_limits_and_mailbox_ipc(self):
        def tag_app(ch: int, ret: int) -> bytes:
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
        prio_app = compile_guest('''
        use std;
        fn main() -> int {
            let mut bad: int = sys_setprio(5);
            let mut def: int = sys_getprio();
            let mut set: int = sys_setprio(PRIO_HIGH);
            let mut now: int = sys_getprio();
            let mut bad2: int = sys_setprio(0 - 1);
            puts("prio: "); print_int(bad); putc(32); print_int(def); putc(32);
            print_int(set); putc(32); print_int(now); putc(32); print_int(bad2); println();
            return 0;
        }
        ''')
        spin_app = compile_guest('''
        use std;
        fn main() -> int {
            let mut i: int = 0;
            while true {
                i += 1;
            }
            return 0;
        }
        ''')
        quick_app = compile_guest('''
        use std;
        fn main() -> int {
            sys_yield();
            return 7;
        }
        ''')
        receiver = compile_guest('''
        use std;
        var buf: [int; 8];
        fn main() -> int {
            let mut small: int = 0;
            while true {
                small = sys_recv(addr(buf), 2);
                if small != 0 {
                    break;
                }
                sys_yield();
            }
            puts("small "); print_int(small); println();
            let mut n: int = sys_recv(addr(buf), 8);
            puts("recv "); print_int(n); putc(32);
            let mut i: int = 0;
            while i < n {
                putc(buf[i]);
                i += 1;
            }
            println();
            let mut more: int = 0;
            let mut ok: bool = true;
            while true {
                let mut r: int = sys_recv(addr(buf), 8);
                if r <= 0 {
                    break;
                }
                more += 1;
                if r != 4 || buf[0] != 112 || buf[3] != 103 {
                    ok = false;
                }
            }
            puts("drain "); print_int(more); putc(32); print_bool(ok); println();
            let mut empty: int = sys_recv(addr(buf), 8);
            puts("empty "); print_int(empty); println();
            let mut badp: int = sys_recv(as_ptr(0x00010000), 8);
            puts("badp "); print_int(badp); println();
            return n;
        }
        ''')
        sender = compile_guest('''
        use std;
        var msg: [int; 4] = [112, 105, 110, 103];
        fn main() -> int {
            let mut e0: int = sys_send(1, as_ptr(0x00010000), 1);
            let mut e1: int = sys_send(99, addr(msg), 4);
            let mut e2: int = sys_send(1, addr(msg), 33);
            let mut e3: int = sys_send(1, addr(msg), 4);
            let mut e4: int = sys_send(1, addr(msg), 4);
            let mut e5: int = sys_send(1, addr(msg), 4);
            let mut e6: int = sys_send(1, addr(msg), 4);
            let mut e7: int = sys_send(1, addr(msg), 4);
            puts("send "); print_int(e0); putc(32); print_int(e1); putc(32);
            print_int(e2); putc(32); print_int(e3); putc(32); print_int(e4); putc(32);
            print_int(e5); putc(32); print_int(e6); putc(32); print_int(e7); println();
            return 0;
        }
        ''')

        # Priorities: low-priority A is spawned first, but high-priority B (default)
        # runs first. SYS_SETPRIO/GETPRIO validation in a separate run.
        disk_a = disk_with_apps({"low.gx": tag_app(65, 11), "high.gx": tag_app(66, 22),
                                 "prio.gx": prio_app})
        script = ("run prio.gx\nspawn low.gx\nprio 1 2\nspawn high.gx\nps\nwait\nps\n"
                  "prio 99 0\nprio 1 5\nprio\nprio 1\nexit\n")
        m = boot(script, disk=disk_a, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1500:])
        self.assertEqual(m.exit_code, 0, msg=out[-1500:])
        self.assertEqual(out.count("KERNEL PANIC"), 0)
        self.assertIn("prio: -1 1 0 0 -1", out)
        self.assertIn("pid 1 priority 2", out)
        self.assertIn("prio: invalid pid or level", out)
        self.assertEqual(out.count("usage: prio <pid> <0..2>"), 2)
        ps_before = out[out.find("genesis> ps\n", out.find("spawn high.gx")):out.find("genesis> wait\n")]
        self.assertRegex(ps_before, r"1\s+ready\s+0x[0-9A-Fa-f]+\s+0\s+\d+\s+2\s+0")
        self.assertRegex(ps_before, r"2\s+ready\s+0x[0-9A-Fa-f]+\s+0\s+\d+\s+1\s+0")
        wait_start = out.find("genesis> wait\n", out.find("spawn high.gx")) + len("genesis> wait\n")
        wait_out = out[wait_start:out.find("genesis> ps\n", wait_start)]
        letters = "".join(ch for ch in wait_out if ch in "AB")
        self.assertEqual(letters, "BBBBAAAA", msg=wait_out[:400])
        self.assertIn("[program returned 11]", wait_out)
        self.assertIn("[program returned 22]", wait_out)

        # Time limit: spin.gx is killed after its first quantum; quick.gx within limit.
        disk_b = disk_with_apps({"spin.gx": spin_app, "quick.gx": quick_app})
        script_b = ("spawn spin.gx\nlimit 1 1\nlimit 99 1\nlimit 1\nps\nwait\nps\n"
                    "spawn quick.gx\nlimit 2 5\nwait\nsysinfo\nexit\n")
        m2 = boot(script_b, disk=disk_b, max_steps=20_000_000)
        out2 = m2.output_text()
        self.assertIsNone(m2.fault, msg=out2[-1500:])
        self.assertEqual(m2.exit_code, 0, msg=out2[-1500:])
        self.assertIn("pid 1 time limit 1 quanta", out2)
        self.assertIn("limit: invalid pid or quantum count", out2)
        self.assertIn("usage: limit <pid> <quanta>", out2)
        ps_limit = out2[out2.find("genesis> ps\n", out2.find("spawn spin.gx")):out2.find("genesis> wait\n", out2.find("spawn spin.gx"))]
        self.assertRegex(ps_limit, r"1\s+ready\s+0x[0-9A-Fa-f]+\s+0\s+\d+\s+1\s+1")
        self.assertIn("[program timed out after 1 quanta]", out2)
        self.assertIn("[program returned 7]", out2)
        sysinfo = out2[out2.find("genesis> sysinfo\n"):]
        self.assertIn("priorities: 0 high (1000), 1 normal (2000), 2 low (4000) ticks", sysinfo)
        self.assertIn("ipc: 4 queued messages x 32 words per process (SEND/RECV non-blocking, RECV_WAIT blocking)", sysinfo)
        self.assertIn("user processes: 0 (slots: 7, 256 KiB each)", sysinfo)

        # IPC: mailbox sender -> receiver with error codes and empty read.
        disk_c = disk_with_apps({"receiver.gx": receiver, "sender.gx": sender})
        # Receiver runs at low priority so the sender finishes its print first.
        m3 = boot("spawn receiver.gx\nprio 1 2\nspawn sender.gx\nwait\nexit\n",
                  disk=disk_c, max_steps=20_000_000)
        out3 = m3.output_text()
        self.assertIsNone(m3.fault, msg=out3[-1500:])
        self.assertEqual(m3.exit_code, 0, msg=out3[-1500:])
        self.assertIn("send -2 -11 -13 4 4 4 4 -12", out3)
        self.assertIn("small -13\nrecv 4 ping\ndrain 3 true\nempty 0\nbadp -2\n", out3)
        self.assertIn("[program returned 4]", out3)
        self.assertIn("[program returned 0]", out3)

    def test_signals_blocking_ipc_and_heap_free(self):
        spin = compile_guest('''
        use std;
        fn main() -> int {
            let mut i: int = 0;
            while true {
                i += 1;
            }
            return 0;
        }
        ''')
        killer = compile_guest('''
        use std;
        fn main() -> int {
            let mut badp: int = sys_kill(99, SIG_TERM);
            let mut bads: int = sys_kill(1, 0);
            let mut bads2: int = sys_kill(1, 32);
            let mut ok: int = sys_kill(1, SIG_KILL);
            let mut again: int = sys_kill(1, SIG_KILL);
            puts("kill: "); print_int(badp); putc(32); print_int(bads); putc(32);
            print_int(bads2); putc(32); print_int(ok); putc(32); print_int(again); println();
            return 0;
        }
        ''')
        disk_a = disk_with_apps({"spin.gx": spin, "killer.gx": killer})
        script_a = ("spawn spin.gx\nkill 1\nwait\nkill 99\nkill 1 0\nkill 1 32\nkill\n"
                    "spawn spin.gx\nspawn killer.gx\nwait\nps\nexit\n")
        m = boot(script_a, disk=disk_a, max_steps=25_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1500:])
        self.assertEqual(m.exit_code, 0, msg=out[-1500:])
        self.assertEqual(out.count("KERNEL PANIC"), 0)
        self.assertIn("sent signal 15 to pid 1", out)
        self.assertIn("[program killed by signal 15]", out)
        self.assertEqual(out.count("kill: invalid pid or signal (1..31)"), 3)
        self.assertIn("usage: kill <pid> [signal]", out)
        self.assertIn("kill: -11 -14 -14 0 -11", out)
        self.assertIn("[program killed by signal 9]", out)
        self.assertIn("[program returned 0]", out)
        ps_end = out[out.find("genesis> ps\n", out.find("kill: -11")):out.find("genesis> exit\n")]
        self.assertNotIn("ready", ps_end)
        self.assertNotIn("exited", ps_end)
        self.assertIn("0   kernel", ps_end)

        # Blocking receive: waiter blocks in RECV_WAIT until the sender wakes it.
        waiter = compile_guest('''
        use std;
        var buf: [int; 8];
        fn main() -> int {
            let mut r: int = sys_recv_wait(addr(buf), 8);
            puts("waited "); print_int(r); putc(32);
            let mut i: int = 0;
            while i < r {
                putc(buf[i]);
                i += 1;
            }
            println();
            let mut r2: int = sys_recv(addr(buf), 8);
            puts("after "); print_int(r2); println();
            return r;
        }
        ''')
        sender_w = compile_guest('''
        use std;
        var msg: [int; 4] = [119, 97, 107, 101];
        fn main() -> int {
            let mut i: int = 0;
            while i < 5 {
                sys_yield();
                i += 1;
            }
            let mut s: int = sys_send(1, addr(msg), 4);
            puts("sent "); print_int(s); println();
            return 0;
        }
        ''')
        disk_b = disk_with_apps({"waiter.gx": waiter, "sender.gx": sender_w})
        # Sender runs at low priority, waiter at normal: the waiter blocks first.
        script_b = "spawn waiter.gx\nspawn sender.gx\nprio 2 2\nwait\nps\nexit\n"
        m2 = boot(script_b, disk=disk_b, max_steps=20_000_000)
        out2 = m2.output_text()
        self.assertIsNone(m2.fault, msg=out2[-1500:])
        self.assertEqual(m2.exit_code, 0, msg=out2[-1500:])
        self.assertIn("sent 4", out2)
        self.assertIn("waited 4 wake", out2)
        self.assertIn("after 0", out2)
        self.assertIn("[program returned 4]", out2)
        self.assertIn("[program returned 0]", out2)
        self.assertLess(out2.find("sent 4"), out2.find("waited 4 wake"))

        # Heap free-list: freed blocks are reused first-fit and zeroed again,
        # double free is ignored, large blocks still bump-grow.
        heapfree = compile_guest('''
        use std;
        fn main() -> int {
            let mut base: int = heap_init();
            let mut a: ptr = heap_alloc(16);
            let mut b: ptr = heap_alloc(32);
            let mut c: ptr = heap_alloc(16);
            let mut ra: int = raw(a);
            let mut rb: int = raw(b);
            let mut rc: int = raw(c);
            let mut layout_ok: bool = (rb - ra == 24) && (rc - rb == 40);
            write32(ra, 0xAA);
            write32(rb, 0xBB);
            write32(rc, 0xCC);
            heap_free(a);
            let mut a2: ptr = heap_alloc(16);
            let mut ok_a: bool = raw(a2) == ra && read32(ra) == 0;
            heap_free(b);
            heap_free(c);
            heap_free(c);
            let mut b2: ptr = heap_alloc(32);
            let mut ok_b: bool = raw(b2) == rb && read32(rb) == 0;
            let mut c2: ptr = heap_alloc(16);
            let mut ok_c: bool = raw(c2) == rc && read32(rc) == 0;
            let mut d: ptr = heap_alloc(64);
            let mut ok_d: bool = raw(d) != 0 && (raw(d) & 7) == 0 && read32(raw(d)) == 0;
            heap_free(d);
            heap_free(as_ptr(0));
            puts("heapfree: "); print_bool(layout_ok); putc(32); print_bool(ok_a); putc(32);
            print_bool(ok_b); putc(32); print_bool(ok_c); putc(32); print_bool(ok_d); println();
            return 0;
        }
        ''')
        disk_c = disk_with_apps({"heapfree.gx": heapfree})
        m3 = boot("run heapfree.gx\nexit\n", disk=disk_c, max_steps=20_000_000)
        out3 = m3.output_text()
        self.assertIsNone(m3.fault, msg=out3[-1500:])
        self.assertEqual(m3.exit_code, 0, msg=out3[-1500:])
        self.assertIn("heapfree: true true true true true", out3)
        self.assertIn("[program returned 0]", out3)

    def test_heap_coalesce_split_calloc_stats(self):
        app = compile_guest('''
        use std;
        var st: [int; 4];
        fn main() -> int {
            let mut base: int = heap_init();
            heap_stats(addr(st));
            let mut init_ok: bool = st[0] == 0 && st[1] == 0 && st[2] == 0 && st[3] == 0;
            let mut a: ptr = heap_alloc(16);
            let mut b: ptr = heap_alloc(32);
            let mut c: ptr = heap_alloc(16);
            let mut ra: int = raw(a);
            let mut rb: int = raw(b);
            let mut rc: int = raw(c);
            heap_stats(addr(st));
            let mut alloc_ok: bool = st[0] == 0 && st[1] == 64 && st[2] == 0 && st[3] == 3;
            write32(ra, 0x11);
            write32(rb, 0x22);
            write32(rc, 0x33);
            heap_free(a);
            heap_stats(addr(st));
            let mut one_ok: bool = st[0] == 16 && st[1] == 48 && st[2] == 1 && st[3] == 2;
            heap_free(b);
            heap_stats(addr(st));
            let mut merge_ok: bool = st[0] == 56 && st[1] == 16 && st[2] == 1 && st[3] == 1;
            heap_free(c);
            heap_stats(addr(st));
            let mut free_ok: bool = st[0] == 80 && st[1] == 0 && st[2] == 1 && st[3] == 0;
            heap_free(c);
            heap_stats(addr(st));
            let mut double_ok: bool = st[0] == 80 && st[1] == 0 && st[2] == 1 && st[3] == 0;
            let mut d: ptr = heap_calloc(32);
            let mut calloc_ok: bool = raw(d) == ra && read32(ra) == 0 && read32(ra + 28) == 0;
            heap_stats(addr(st));
            let mut split_ok: bool = st[0] == 40 && st[1] == 32 && st[2] == 1 && st[3] == 1;
            write32(ra, 0xABCD);
            write32(ra + 28, 0x1234);
            heap_free(d);
            heap_stats(addr(st));
            let mut remerge_ok: bool = st[0] == 80 && st[1] == 0 && st[2] == 1 && st[3] == 0;
            let mut e: ptr = heap_calloc(32);
            let mut reuse_ok: bool = raw(e) == ra && read32(ra) == 0 && read32(ra + 28) == 0;
            heap_free(e);

            heap_init();
            let mut f1: ptr = heap_alloc(32);
            let mut f2: ptr = heap_alloc(32);
            let mut f3: ptr = heap_alloc(32);
            let mut rf1: int = raw(f1);
            heap_free(f2);
            heap_free(f1);
            let mut m1: ptr = heap_alloc(64);
            let mut fwd_ok: bool = raw(m1) == rf1 && read32(rf1) == 0;
            heap_free(f3);
            heap_free(m1);
            let mut m2: ptr = heap_alloc(88);
            let mut triple_ok: bool = raw(m2) == rf1 && read32(rf1) == 0;

            heap_init();
            let mut g1: ptr = heap_alloc(32);
            let mut g2: ptr = heap_alloc(32);
            let mut g3: ptr = heap_alloc(32);
            let mut rg1: int = raw(g1);
            heap_free(g1);
            heap_free(g2);
            let mut m3: ptr = heap_alloc(64);
            let mut bwd_ok: bool = raw(m3) == rg1 && read32(rg1) == 0;
            heap_free(g3);
            heap_free(m3);

            let mut oom: ptr = heap_alloc(300000);
            let mut oom_ok: bool = raw(oom) == 0;
            let mut after: ptr = heap_alloc(16);
            let mut after_ok: bool = raw(after) != 0 && read32(raw(after)) == 0;
            heap_free(after);
            heap_stats(addr(st));
            let mut oom_stats_ok: bool = st[1] == 0 && st[3] == 0;
            puts("heapstats: "); print_bool(init_ok); putc(32); print_bool(alloc_ok);
            putc(32); print_bool(one_ok); putc(32); print_bool(merge_ok); putc(32);
            print_bool(free_ok); putc(32); print_bool(double_ok); println();
            puts("heapcalloc: "); print_bool(calloc_ok); putc(32); print_bool(split_ok);
            putc(32); print_bool(remerge_ok); putc(32); print_bool(reuse_ok); println();
            puts("heapmerge: "); print_bool(fwd_ok); putc(32); print_bool(triple_ok);
            putc(32); print_bool(bwd_ok); println();
            puts("heapoom: "); print_bool(oom_ok); putc(32); print_bool(after_ok);
            putc(32); print_bool(oom_stats_ok); println();
            return 0;
        }
        ''')
        disk = disk_with_apps({"heap2.gx": app})
        m = boot("run heap2.gx\nexit\n", disk=disk, max_steps=20_000_000)
        out = m.output_text()
        self.assertIsNone(m.fault, msg=out[-1500:])
        self.assertEqual(m.exit_code, 0, msg=out[-1500:])
        self.assertEqual(out.count("KERNEL PANIC"), 0)
        self.assertIn("heapstats: true true true true true true\n", out)
        self.assertIn("heapcalloc: true true true true\n", out)
        self.assertIn("heapmerge: true true true\n", out)
        self.assertIn("heapoom: true true true\n", out)
        self.assertIn("[program returned 0]", out)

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
