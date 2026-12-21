"""GFS1 filesystem tooling, integrity and disk image tests."""
from __future__ import annotations

import random
import struct
import unittest

from tests.helpers import ROOT  # noqa: F401
from tools.mkfs import (
    GFSImage, FsError, build_disk_image, extract_fs, text_to_words, pack_name, unpack_name,
    FS_BLOCKS, BLOCK, FS_LBA, ROOT_INODE, INODE_TABLE_OFFSET, BITMAP_OFFSET, DATA_START,
    GFS_MAGIC, INODE_SIZE,
)


def decode_text(raw: bytes) -> str:
    words = struct.unpack(f"<{len(raw) // 4}I", raw)
    return "".join(chr(w) for w in words if w != 0)


class TestGFSImage(unittest.TestCase):
    def test_empty_image_and_superblock(self):
        img = GFSImage()
        self.assertEqual(img.fsck(quiet=True), 0)
        words = struct.unpack_from("<10I", img.data, 0)
        self.assertEqual(words[0], GFS_MAGIC)
        self.assertEqual(words[1], 1)
        self.assertEqual(words[2], BLOCK)
        self.assertEqual(words[3], FS_BLOCKS)
        self.assertEqual(words[9], sum(words[:9]) & 0xFFFFFFFF)
        self.assertEqual(img.list_dir(), [])

    def test_file_roundtrip_binary_and_text(self):
        img = GFSImage()
        payload = bytes(range(256)) * 3 + b"\x00\xfftail"
        ino = img.add_file("blob.bin", payload)
        self.assertEqual(img.read_file("blob.bin"), payload)
        text_ino = img.add_text("note.txt", "Hello GFS1\nSecond line\n")
        raw = img.read_file("note.txt")
        self.assertEqual(decode_text(raw), "Hello GFS1\nSecond line\n")
        self.assertEqual(len(raw), len("Hello GFS1\nSecond line\n") * 4 + 4)
        listing = img.list_dir()
        names = {entry["name"]: entry for entry in listing}
        self.assertEqual(names["blob.bin"]["inode"], ino)
        self.assertEqual(names["blob.bin"]["size"], len(payload))
        self.assertEqual(names["note.txt"]["inode"], text_ino)
        self.assertEqual(len(listing), 2)
        self.assertEqual(img.fsck(quiet=True), 0)

    def test_empty_file(self):
        img = GFSImage()
        ino = img.add_file("empty", b"")
        self.assertGreater(ino, 1)
        self.assertEqual(img.read_file("empty"), b"")
        self.assertEqual(img.fsck(quiet=True), 0)

    def test_many_small_files_and_readback(self):
        img = GFSImage()
        expected = {}
        for i in range(12):
            data = f"file-{i}-".encode() * (i + 1)
            name = f"f{i:02d}.dat"
            img.add_file(name, data)
            expected[name] = data
        for name, data in expected.items():
            self.assertEqual(img.read_file(name), data)
        self.assertEqual(img.fsck(quiet=True), 0)

    def test_directories_and_nested_entries(self):
        img = GFSImage()
        d = img.add_dir("etc")
        f = img.add_file("config", b"abc", parent=d)
        self.assertEqual(img.dir_find(d, "config"), f)
        self.assertEqual(img.read_file("config", parent=d), b"abc")
        entries = img.list_dir(d)
        self.assertEqual([(e["name"], e["inode"]) for e in entries], [("config", f)])
        self.assertEqual(img.fsck(quiet=True), 0)
        with self.assertRaises(FsError):
            img.delete("etc")  # not empty
        img.delete("config", parent=d)
        img.delete("etc")
        self.assertEqual(img.list_dir(), [])
        self.assertEqual(img.fsck(quiet=True), 0)

    def test_delete_frees_inode_and_blocks_for_reuse(self):
        img = GFSImage()
        ino1 = img.add_file("first", b"A" * 2000)
        blocks_used_first = (2000 + 511) // 512
        ino2 = img.add_file("second", b"B" * 100)
        img.delete("first")
        self.assertEqual(img._read_inode(ino1)["kind"], 0)
        ino3 = img.add_file("third", b"C" * 1500)
        self.assertEqual(ino3, ino1)  # first free inode reused
        self.assertEqual(img.read_file("third"), b"C" * 1500)
        self.assertEqual(img.read_file("second"), b"B" * 100)
        self.assertEqual(img.fsck(quiet=True), 0)
        self.assertGreaterEqual(blocks_used_first, 4)
        with self.assertRaises(FsError):
            img.read_file("missing")

    def test_duplicate_names_and_invalid_names(self):
        img = GFSImage()
        img.add_file("dup", b"x")
        with self.assertRaises(FsError):
            img.add_file("dup", b"y")
        with self.assertRaises(FsError):
            img.add_text("dup", "y")
        for name in ("", "a/b", "x" * 24, "nul\x00name", "ümlaut"):
            with self.subTest(name=name):
                with self.assertRaises(FsError):
                    img.add_file(name, b"z")
        self.assertEqual(pack_name("ABC"), [0x00434241, 0, 0, 0, 0, 0])
        self.assertEqual(unpack_name(pack_name("hello.txt")), "hello.txt")
        self.assertEqual(pack_name("12345678901234567890123")[5], 0x00333231)
        for name in ("x" * 24, "x" * 100):
            with self.assertRaises(FsError):
                pack_name(name)

    def test_root_directory_grows_contiguously(self):
        img = GFSImage()
        for i in range(20):
            img.add_dir(f"d{i:02d}")
        entries = img.list_dir()
        self.assertEqual(len(entries), 20)
        self.assertEqual(img.fsck(quiet=True), 0)
        root = img._read_inode(ROOT_INODE)
        self.assertEqual(root["size"], 20)

    def test_full_disk_reports_error_without_corruption(self):
        img = GFSImage()
        img.add_file("big", b"Z" * 1_000_000)
        self.assertEqual(img.fsck(quiet=True), 0)
        with self.assertRaises(FsError):
            img.add_file("more", b"Y" * 100_000)
        self.assertEqual(img.fsck(quiet=True), 0)
        self.assertEqual(len(img.read_file("big")), 1_000_000)

    def test_bitmap_block_accounting(self):
        img = GFSImage()

        def used_blocks():
            count = 0
            for block in range(DATA_START, FS_BLOCKS):
                bit = block - DATA_START
                if img.data[BITMAP_OFFSET + bit // 8] & (1 << (bit % 8)):
                    count += 1
            return count

        base = used_blocks()
        img.add_file("a", b"x" * 512)
        # First entry allocates the root directory block plus one file block.
        self.assertEqual(used_blocks(), base + 2)
        img.add_file("b", b"y" * 1025)
        self.assertEqual(used_blocks(), base + 5)
        img.delete("a")
        self.assertEqual(used_blocks(), base + 4)
        img.delete("b")
        # The root directory block stays allocated after deleting both files.
        self.assertEqual(used_blocks(), base + 1)
        self.assertEqual(img.fsck(quiet=True), 0)

    def test_multiblock_files_and_content_integrity(self):
        img = GFSImage()
        for size in (1, 511, 512, 513, 1024, 4097):
            data = bytes((i * 37 + size) & 0xFF for i in range(size))
            name = f"size_{size}"
            img.add_file(name, data)
            self.assertEqual(img.read_file(name), data)
        self.assertEqual(img.fsck(quiet=True), 0)


class TestGFSCorruptionAndTools(unittest.TestCase):
    def make_image(self) -> GFSImage:
        img = GFSImage()
        img.add_text("hello.txt", "abc")
        img.add_file("bin", b"\x01\x02\x03" * 300)
        return img

    def test_fsck_fuzz_never_crashes(self):
        img = self.make_image()
        rng = random.Random(0xF5C0)
        for _ in range(60):
            data = bytearray(img.data)
            for _ in range(rng.randint(1, 4)):
                data[rng.randrange(len(data))] = rng.randrange(256)
            try:
                GFSImage(bytes(data), validate=False).fsck(quiet=True)
            except (ValueError, FsError, struct.error):
                pass
        for size in (0, 3, 40, 100, 512):
            blob = bytes(rng.randrange(256) for _ in range(size))
            try:
                GFSImage(blob, validate=False).fsck(quiet=True)
            except (ValueError, FsError, struct.error):
                pass

    def test_superblock_checksum_detected(self):
        img = self.make_image()
        data = bytearray(img.data)
        struct.pack_into("<I", data, 36, 0xDEADBEEF)  # word 9 checksum
        bad = GFSImage(bytes(data), validate=False)
        self.assertNotEqual(bad.fsck(quiet=True), 0)
        with self.assertRaises(FsError):
            GFSImage(bytes(data))

    def test_inode_checksum_detected(self):
        img = self.make_image()
        data = bytearray(img.data)
        ino = img.dir_find(1, "bin")
        off = INODE_TABLE_OFFSET + ino * INODE_SIZE
        struct.pack_into("<I", data, off + 16, 0x12345678)  # checksum word
        bad = GFSImage(bytes(data), validate=False)
        self.assertNotEqual(bad.fsck(quiet=True), 0)
        # Guest-style inode_read would return -2 for a bad inode checksum.

    def test_bitmap_inconsistency_detected(self):
        img = self.make_image()
        ino = img.dir_find(1, "bin")
        first = img._read_inode(ino)["first"]
        data = bytearray(img.data)
        bit = first - DATA_START
        idx = BITMAP_OFFSET + bit // 8
        data[idx] &= ~(1 << (bit % 8))
        bad = GFSImage(bytes(data), validate=False)
        self.assertNotEqual(bad.fsck(quiet=True), 0)

    def test_bad_root_kind_detected(self):
        img = self.make_image()
        data = bytearray(img.data)
        off = INODE_TABLE_OFFSET + ROOT_INODE * INODE_SIZE
        kind, size, first, reserved, checksum = struct.unpack_from("<5I", data, off)
        struct.pack_into("<I", data, off, 1)
        struct.pack_into("<I", data, off + 16, (1 + size + first + reserved) & 0xFFFFFFFF)
        bad = GFSImage(bytes(data), validate=False)
        self.assertNotEqual(bad.fsck(quiet=True), 0)

    def test_truncated_image_rejected(self):
        img = self.make_image()
        with self.assertRaises(FsError):
            GFSImage(bytes(img.data[:-100]))
        with self.assertRaises(FsError):
            GFSImage(bytes(img.data) + b"\x00")

    def test_disk_image_layout_and_extraction(self):
        fs = self.make_image()
        boot = b"BOOT" * 10
        kernel = b"GEX1" + b"\x00" * 28 + b"K" * 600
        disk = build_disk_image(boot, kernel, fs)
        self.assertEqual(len(disk), (FS_LBA + FS_BLOCKS) * BLOCK)
        self.assertEqual(disk[:40], boot)
        self.assertEqual(disk[512:516], b"GEX1")
        self.assertEqual(disk[1024:1024 + 600], b"K" * 600)
        extracted = extract_fs(disk)
        self.assertEqual(extracted.read_file("bin"), fs.read_file("bin"))
        self.assertEqual(extracted.fsck(quiet=True), 0)

    def test_disk_builder_rejects_oversized_parts(self):
        fs = self.make_image()
        with self.assertRaises(FsError):
            build_disk_image(b"x" * 513, b"GEX1" + b"\x00" * 28, fs)
        huge_kernel = b"GEX1" + b"\x00" * 28 + b"K" * (FS_LBA * 512)
        with self.assertRaises(FsError):
            build_disk_image(b"x" * 10, huge_kernel, fs)
        with self.assertRaises(FsError):
            build_disk_image(b"x" * 10, b"short", fs)

    def test_text_word_encoding(self):
        raw = text_to_words("A\n")
        self.assertEqual(struct.unpack("<3I", raw), (65, 10, 0))

    def test_fsck_detects_structural_corruption(self):
        # Overlapping block extent: second file points at the first file's block.
        img = self.make_image()
        hello = img._read_inode(img.dir_find(1, "hello.txt"))
        bin_ino = img.dir_find(1, "bin")
        bin_inode = img._read_inode(bin_ino)
        img._write_inode(bin_ino, 1, bin_inode["size"], hello["first"])
        self.assertNotEqual(GFSImage(bytes(img.data), validate=False).fsck(quiet=True), 0)

        # Duplicate directory name in the root directory.
        img = self.make_image()
        root = img._read_inode(ROOT_INODE)
        block = root["first"]
        raw = bytearray(img._read_block(block))
        raw[32:32 + 24] = raw[0:24]
        img._write_block(block, bytes(raw))
        self.assertNotEqual(GFSImage(bytes(img.data), validate=False).fsck(quiet=True), 0)

        # Entry kind does not match the child inode kind.
        img = self.make_image()
        root = img._read_inode(ROOT_INODE)
        block = root["first"]
        raw = bytearray(img._read_block(block))
        struct.pack_into("<I", raw, 28, 2)
        img._write_block(block, bytes(raw))
        self.assertNotEqual(GFSImage(bytes(img.data), validate=False).fsck(quiet=True), 0)

        # Directory entry references an out-of-range inode number.
        img = self.make_image()
        root = img._read_inode(ROOT_INODE)
        block = root["first"]
        raw = bytearray(img._read_block(block))
        struct.pack_into("<I", raw, 24, 500)
        img._write_block(block, bytes(raw))
        self.assertNotEqual(GFSImage(bytes(img.data), validate=False).fsck(quiet=True), 0)

        # Huge directory size with an invalid extent must fail fast, not iterate 2^32 entries.
        img = self.make_image()
        root = img._read_inode(ROOT_INODE)
        img._write_inode(ROOT_INODE, 2, 0xFFFFFFFF, root["first"])
        self.assertNotEqual(GFSImage(bytes(img.data), validate=False).fsck(quiet=True), 0)

    def test_power_loss_like_truncation_fails_cleanly(self):
        fs = self.make_image()
        boot = b"B" * 16
        kernel = b"GEX1" + b"\x00" * 28 + b"K" * 100
        disk = build_disk_image(boot, kernel, fs)
        truncated = disk[:FS_LBA * 512 + 10000]
        with self.assertRaises(FsError):
            extract_fs(truncated)


if __name__ == "__main__":
    unittest.main()
