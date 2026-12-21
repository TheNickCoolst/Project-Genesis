"""Host tooling for GENESIS disk images and the GFS1 filesystem.

Layout:
  sectors 0..511       boot area (LBA0 stage-1 bootloader, LBA1 GEX header,
                       LBA2.. kernel payload)
  sectors 512..2559    GFS1 filesystem (2048 blocks of 512 bytes)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

BLOCK = 512
SECTOR = 512
FS_LBA = 512
FS_BLOCKS = 2048
INODE_COUNT = 128
INODE_TABLE_START = 1
BITMAP_BLOCK = 9
DATA_START = 16
ROOT_INODE = 1
ENTRIES_PER_BLOCK = 16
ENTRY_WORDS = 8
GFS_MAGIC = 0x31465347
GFS_VERSION = 1
ENTRY_SIZE = 32
INODE_TABLE_OFFSET = INODE_TABLE_START * BLOCK
INODE_SIZE = 32
BITMAP_OFFSET = BITMAP_BLOCK * BLOCK
DATA_OFFSET = DATA_START * BLOCK


class FsError(ValueError):
    pass


def pack_name(name: str) -> list[int]:
    try:
        raw = name.encode("ascii", errors="strict")
    except UnicodeEncodeError:
        raise FsError(f"file name must be ASCII: {name!r}") from None
    if not raw or len(raw) > 23:
        raise FsError(f"file name must be 1..23 ASCII characters: {name!r}")
    if b"\x00" in raw or b"/" in raw:
        raise FsError(f"invalid file name: {name!r}")
    padded = raw + b"\x00" * (24 - len(raw))
    return [int.from_bytes(padded[i:i + 4], "little") for i in range(0, 24, 4)]


def unpack_name(words: list[int]) -> str:
    raw = b"".join(int(w).to_bytes(4, "little") for w in words[:6])
    return raw.split(b"\x00", 1)[0].decode("ascii", errors="replace")


def text_to_words(text: str) -> bytes:
    """Encode text as NUL-terminated 32-bit character words (Genesis convention)."""
    if text.endswith("\x00"):
        chars = text
    else:
        chars = text + "\x00"
    return b"".join(struct.pack("<I", ord(ch)) for ch in chars)


class GFSImage:
    def __init__(self, data: bytes | bytearray | None = None, *, validate: bool = True):
        if data is None:
            self.data = bytearray(FS_BLOCKS * BLOCK)
            self._format()
        else:
            if len(data) != FS_BLOCKS * BLOCK:
                raise FsError(f"filesystem size is {len(data)}, expected {FS_BLOCKS * BLOCK}")
            self.data = bytearray(data)
            if validate:
                code = self.fsck(quiet=True)
                if code != 0:
                    raise FsError("filesystem failed validation")

    # ---- low-level fields -------------------------------------------
    def _format(self) -> None:
        sb = [0] * 128
        sb[0] = GFS_MAGIC
        sb[1] = GFS_VERSION
        sb[2] = BLOCK
        sb[3] = FS_BLOCKS
        sb[4] = INODE_COUNT
        sb[5] = INODE_TABLE_START
        sb[6] = BITMAP_BLOCK
        sb[7] = DATA_START
        sb[8] = ROOT_INODE
        sb[9] = sum(sb[:9]) & 0xFFFFFFFF
        self._write_block(0, b"".join(struct.pack("<I", w) for w in sb))
        self._write_inode(ROOT_INODE, 2, 0, 0)  # root directory

    def _read_block(self, block: int) -> bytes:
        if not 0 <= block < FS_BLOCKS:
            raise FsError(f"block out of range: {block}")
        start = block * BLOCK
        return bytes(self.data[start:start + BLOCK])

    def _write_block(self, block: int, content: bytes) -> None:
        if not 0 <= block < FS_BLOCKS:
            raise FsError(f"block out of range: {block}")
        if len(content) != BLOCK:
            raise FsError("block content must be 512 bytes")
        start = block * BLOCK
        self.data[start:start + BLOCK] = content

    def _read_inode(self, ino: int) -> dict[str, int]:
        if not 0 <= ino < INODE_COUNT:
            raise FsError(f"inode out of range: {ino}")
        off = INODE_TABLE_OFFSET + ino * INODE_SIZE
        words = list(struct.unpack_from("<8I", self.data, off))
        return {"kind": words[0], "size": words[1], "first": words[2],
                "reserved": words[3], "checksum": words[4]}

    def _write_inode(self, ino: int, kind: int, size: int, first: int, reserved: int = 0) -> None:
        if not 1 <= ino < INODE_COUNT:
            raise FsError(f"inode out of range: {ino}")
        checksum = (kind + size + first + reserved) & 0xFFFFFFFF
        off = INODE_TABLE_OFFSET + ino * INODE_SIZE
        struct.pack_into("<8I", self.data, off, kind, size, first, reserved, checksum, 0, 0, 0)

    def _bit_test(self, block: int) -> bool:
        bit = block - DATA_START
        return bool(self.data[BITMAP_OFFSET + bit // 8] & (1 << (bit % 8)))

    def _bit_set(self, block: int, used: bool = True) -> None:
        bit = block - DATA_START
        mask = 1 << (bit % 8)
        idx = BITMAP_OFFSET + bit // 8
        if used:
            self.data[idx] |= mask
        else:
            self.data[idx] &= ~mask

    # ---- allocation --------------------------------------------------
    def alloc_contiguous(self, count: int) -> int:
        if count <= 0 or count > FS_BLOCKS - DATA_START:
            raise FsError("invalid allocation size")
        start = DATA_START
        while start + count <= FS_BLOCKS:
            if all(not self._bit_test(start + i) for i in range(count)):
                for i in range(count):
                    self._bit_set(start + i)
                return start
            start += 1
        raise FsError("filesystem full: no contiguous extent available")

    def alloc_exact(self, block: int) -> None:
        if block < DATA_START or block >= FS_BLOCKS:
            raise FsError("block outside data area")
        if self._bit_test(block):
            raise FsError(f"block {block} already allocated")
        self._bit_set(block)

    def free_run(self, start: int, count: int) -> None:
        if count <= 0:
            return
        for i in range(count):
            if start < DATA_START or start + i >= FS_BLOCKS:
                raise FsError("free extent out of range")
            self._bit_set(start + i, False)

    def alloc_inode(self, kind: int, size: int, first: int) -> int:
        for ino in range(2, INODE_COUNT):
            if self._read_inode(ino)["kind"] == 0:
                self._write_inode(ino, kind, size, first)
                return ino
        raise FsError("inode table full")

    # ---- directories ------------------------------------------------
    def dir_find(self, dir_ino: int, name: str) -> int:
        inode = self._read_inode(dir_ino)
        if inode["kind"] != 2:
            raise FsError("not a directory")
        first, count = inode["first"], inode["size"]
        packed = pack_name(name)
        for e in range(count):
            block = first + e // ENTRIES_PER_BLOCK
            base = (e % ENTRIES_PER_BLOCK) * ENTRY_SIZE
            raw = self._read_block(block)
            words = list(struct.unpack_from("<8I", raw, base))
            if words[6] != 0 and words[:6] == packed:
                return words[6]
        return 0

    def dir_add(self, dir_ino: int, name: str, child_ino: int, kind: int) -> None:
        inode = self._read_inode(dir_ino)
        if inode["kind"] != 2:
            raise FsError("not a directory")
        first, count = inode["first"], inode["size"]
        packed = pack_name(name)
        slot = None
        for e in range(count):
            block = first + e // ENTRIES_PER_BLOCK
            base = (e % ENTRIES_PER_BLOCK) * ENTRY_SIZE
            raw = self._read_block(block)
            words = list(struct.unpack_from("<8I", raw, base))
            if words[6] == 0:
                slot = e
                break
        new_count = count
        if slot is None:
            slot = count
            block_index = count // ENTRIES_PER_BLOCK
            if count % ENTRIES_PER_BLOCK == 0:
                if first == 0:
                    first = self.alloc_contiguous(1)
                else:
                    self.alloc_exact(first + block_index)
            new_count = count + 1
        block = first + slot // ENTRIES_PER_BLOCK
        base = (slot % ENTRIES_PER_BLOCK) * ENTRY_SIZE
        raw = bytearray(self._read_block(block))
        struct.pack_into("<8I", raw, base, *packed, child_ino, kind)
        self._write_block(block, bytes(raw))
        if new_count != count:
            self._write_inode(dir_ino, 2, new_count, first)

    def _make_entry(self, parent_ino: int, name: str, data: bytes, kind: int) -> int:
        if self.dir_find(parent_ino, name) != 0:
            raise FsError(f"name already exists: {name}")
        if kind == 1:
            blocks = (len(data) + BLOCK - 1) // BLOCK
            first = 0
            if blocks:
                first = self.alloc_contiguous(blocks)
                padded = data + b"\x00" * (blocks * BLOCK - len(data))
                start = first * BLOCK
                self.data[start:start + len(padded)] = padded
            ino = self.alloc_inode(1, len(data), first)
            self.dir_add(parent_ino, name, ino, 1)
            return ino
        if kind == 2:
            ino = self.alloc_inode(2, 0, 0)
            self.dir_add(parent_ino, name, ino, 2)
            return ino
        raise FsError("invalid kind")

    def add_file(self, name: str, data: bytes, parent: int = ROOT_INODE) -> int:
        return self._make_entry(parent, name, bytes(data), 1)

    def add_text(self, name: str, text: str, parent: int = ROOT_INODE) -> int:
        return self._make_entry(parent, name, text_to_words(text), 1)

    def add_dir(self, name: str, parent: int = ROOT_INODE) -> int:
        return self._make_entry(parent, name, b"", 2)

    def read_file(self, name: str, parent: int = ROOT_INODE) -> bytes:
        ino = self.dir_find(parent, name)
        if ino == 0:
            raise FsError(f"file not found: {name}")
        inode = self._read_inode(ino)
        if inode["kind"] != 1:
            raise FsError(f"not a file: {name}")
        size = inode["size"]
        if size == 0:
            return b""
        start = inode["first"] * BLOCK
        return bytes(self.data[start:start + size])

    def list_dir(self, dir_ino: int = ROOT_INODE) -> list[dict[str, object]]:
        inode = self._read_inode(dir_ino)
        if inode["kind"] != 2:
            raise FsError("not a directory")
        first, count = inode["first"], inode["size"]
        result = []
        for e in range(count):
            block = first + e // ENTRIES_PER_BLOCK
            base = (e % ENTRIES_PER_BLOCK) * ENTRY_SIZE
            raw = self._read_block(block)
            words = list(struct.unpack_from("<8I", raw, base))
            if words[6] != 0:
                child = self._read_inode(words[6])
                result.append({"name": unpack_name(words), "inode": words[6],
                               "kind": words[7], "size": child["size"],
                               "first": child["first"]})
        return result

    def delete(self, name: str, parent: int = ROOT_INODE) -> None:
        inode = self._read_inode(parent)
        first, count = inode["first"], inode["size"]
        packed = pack_name(name)
        for e in range(count):
            block = first + e // ENTRIES_PER_BLOCK
            base = (e % ENTRIES_PER_BLOCK) * ENTRY_SIZE
            raw = bytearray(self._read_block(block))
            words = list(struct.unpack_from("<8I", raw, base))
            if words[6] != 0 and words[:6] == packed:
                child_ino = words[6]
                child = self._read_inode(child_ino)
                if child["kind"] == 2:
                    live = 0
                    for ci in range(child["size"]):
                        cblock = child["first"] + ci // ENTRIES_PER_BLOCK
                        cbase = (ci % ENTRIES_PER_BLOCK) * ENTRY_SIZE
                        cwords = struct.unpack_from("<8I", self._read_block(cblock), cbase)
                        if cwords[6] != 0:
                            live += 1
                    if live > 0:
                        raise FsError("directory not empty")
                if child["kind"] == 1 and child["size"] > 0:
                    blocks = (child["size"] + BLOCK - 1) // BLOCK
                    self.free_run(child["first"], blocks)
                if child["kind"] == 2 and child["first"] >= DATA_START:
                    blocks = max(1, (child["size"] + ENTRIES_PER_BLOCK - 1) // ENTRIES_PER_BLOCK)
                    self.free_run(child["first"], blocks)
                struct.pack_into("<II", raw, base + 24, 0, 0)
                self._write_block(block, bytes(raw))
                self._write_inode(child_ino, 0, 0, 0)
                return
        raise FsError(f"file not found: {name}")

    # ---- checking ----------------------------------------------------
    def fsck(self, quiet: bool = False) -> int:
        errors: list[str] = []
        sb = list(struct.unpack_from("<128I", self.data, 0))
        if sb[0] != GFS_MAGIC:
            errors.append(f"bad superblock magic 0x{sb[0]:08x}")
        if sb[1] != GFS_VERSION:
            errors.append(f"unsupported version {sb[1]}")
        if [sb[2], sb[3], sb[4], sb[5], sb[6], sb[7]] != [BLOCK, FS_BLOCKS, INODE_COUNT, INODE_TABLE_START, BITMAP_BLOCK, DATA_START]:
            errors.append("superblock geometry does not match GFS1")
        if sum(sb[:9]) & 0xFFFFFFFF != sb[9]:
            errors.append("superblock checksum mismatch")
        root = self._read_inode(ROOT_INODE)
        if root["kind"] != 2:
            errors.append("root inode is not a directory")
        files = dirs = blocks_used = 0
        block_owner: dict[int, int] = {}
        for ino in range(1, INODE_COUNT):
            inode = self._read_inode(ino)
            kind, size, first, reserved = inode["kind"], inode["size"], inode["first"], inode["reserved"]
            if kind == 0:
                continue
            if kind not in (1, 2):
                errors.append(f"inode {ino}: invalid kind {kind}")
                continue
            checksum = (kind + size + first + reserved) & 0xFFFFFFFF
            if checksum != inode["checksum"]:
                errors.append(f"inode {ino}: checksum mismatch")
            if kind == 1:
                files += 1
                blocks = (size + BLOCK - 1) // BLOCK
                if blocks:
                    if first < DATA_START or first + blocks > FS_BLOCKS:
                        errors.append(f"inode {ino}: extent out of range")
                    else:
                        for j in range(blocks):
                            blk = first + j
                            if not self._bit_test(blk):
                                errors.append(f"inode {ino}: block {blk} not marked used")
                            if blk in block_owner:
                                errors.append(f"inode {ino}: block {blk} overlaps inode {block_owner[blk]}")
                            else:
                                block_owner[blk] = ino
                        blocks_used += blocks
            else:
                dirs += 1
                blocks = (size + ENTRIES_PER_BLOCK - 1) // ENTRIES_PER_BLOCK
                extent_ok = True
                if blocks:
                    if first < DATA_START or first + blocks > FS_BLOCKS:
                        errors.append(f"inode {ino}: directory extent out of range")
                        extent_ok = False
                    else:
                        for j in range(blocks):
                            blk = first + j
                            if not self._bit_test(blk):
                                errors.append(f"inode {ino}: directory block {blk} not marked used")
                            if blk in block_owner:
                                errors.append(f"inode {ino}: block {blk} overlaps inode {block_owner[blk]}")
                            else:
                                block_owner[blk] = ino
                        blocks_used += blocks
                if not extent_ok:
                    continue
                seen_names: set[str] = set()
                for e in range(size):
                    block = first + e // ENTRIES_PER_BLOCK
                    base = (e % ENTRIES_PER_BLOCK) * ENTRY_SIZE
                    if block < 0 or block >= FS_BLOCKS:
                        errors.append(f"directory inode {ino}: entry block {block} out of range")
                        continue
                    raw = self._read_block(block)
                    words = list(struct.unpack_from("<8I", raw, base))
                    if words[6] != 0:
                        child_ino = words[6]
                        name = unpack_name(words)
                        if name in seen_names:
                            errors.append(f"directory inode {ino}: duplicate name '{name}'")
                        else:
                            seen_names.add(name)
                        if child_ino <= 0 or child_ino >= INODE_COUNT:
                            errors.append(f"directory inode {ino}: entry references invalid inode {child_ino}")
                            continue
                        child = self._read_inode(child_ino)
                        if child["kind"] == 0:
                            errors.append(f"directory inode {ino}: entry points to free inode {child_ino}")
                        elif words[7] != child["kind"]:
                            errors.append(f"directory inode {ino}: entry kind {words[7]} does not match inode kind {child['kind']}")
        if not quiet:
            print(f"fsck: files={files} dirs={dirs} blocks={blocks_used} errors={len(errors)}")
            for error in errors[:20]:
                print("  ERROR:", error)
            if not errors:
                print("fsck: clean")
        return 0 if not errors else 1


def build_disk_image(boot_payload: bytes, kernel_gex: bytes, fs_image: GFSImage) -> bytes:
    if len(boot_payload) > SECTOR:
        raise FsError(f"stage-1 bootloader is {len(boot_payload)} bytes; limit is 512")
    if len(kernel_gex) < 32:
        raise FsError("kernel GEX image is too short")
    payload = kernel_gex[32:]
    payload_sectors = (len(payload) + SECTOR - 1) // SECTOR
    if 2 + payload_sectors > FS_LBA:
        raise FsError(f"kernel payload ({payload_sectors} sectors) does not fit before filesystem at LBA {FS_LBA}")
    fs_bytes = bytes(fs_image.data)
    if len(fs_bytes) != FS_BLOCKS * BLOCK:
        raise FsError("filesystem image has wrong size")
    disk = bytearray((FS_LBA + FS_BLOCKS) * SECTOR)
    disk[0:SECTOR] = boot_payload + b"\x00" * (SECTOR - len(boot_payload))
    disk[SECTOR:2 * SECTOR] = kernel_gex[:32] + b"\x00" * (SECTOR - 32)
    start = 2 * SECTOR
    disk[start:start + len(payload)] = payload
    fs_start = FS_LBA * SECTOR
    disk[fs_start:fs_start + len(fs_bytes)] = fs_bytes
    return bytes(disk)


def extract_fs(disk: bytes) -> GFSImage:
    start = FS_LBA * SECTOR
    return GFSImage(disk[start:start + FS_BLOCKS * BLOCK])


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    from genesis.cli_args import GenesisArgumentParser
    parser = GenesisArgumentParser(prog=prog, description="GFS1 filesystem tool")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_new = sub.add_parser("new", help="create and format a filesystem image")
    p_new.add_argument("output")
    p_add = sub.add_parser("add", help="add a host file to an existing image")
    p_add.add_argument("image")
    p_add.add_argument("host_file")
    p_add.add_argument("name")
    p_text = sub.add_parser("add-text", help="add text as word-encoded file")
    p_text.add_argument("image")
    p_text.add_argument("text")
    p_text.add_argument("name")
    p_mkdir = sub.add_parser("mkdir", help="create a directory")
    p_mkdir.add_argument("image")
    p_mkdir.add_argument("name")
    p_ls = sub.add_parser("ls")
    p_ls.add_argument("image")
    p_cat = sub.add_parser("cat")
    p_cat.add_argument("image")
    p_cat.add_argument("name")
    p_rm = sub.add_parser("rm")
    p_rm.add_argument("image")
    p_rm.add_argument("name")
    p_fsck = sub.add_parser("fsck")
    p_fsck.add_argument("image")
    p_info = sub.add_parser("info")
    p_info.add_argument("image")
    p_mkimg = sub.add_parser("makedisk", help="combine bootloader, kernel and GFS1 into a disk image")
    p_mkimg.add_argument("--boot", required=True)
    p_mkimg.add_argument("--kernel", required=True)
    p_mkimg.add_argument("--fs", required=True)
    p_mkimg.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    def load(path: str) -> GFSImage:
        return GFSImage(Path(path).read_bytes())

    def save(img: GFSImage, path: str) -> None:
        Path(path).write_bytes(img.data)

    try:
        if args.cmd == "new":
            save(GFSImage(), args.output)
            print(f"created GFS1 filesystem: {args.output} ({FS_BLOCKS} blocks)")
        elif args.cmd == "add":
            img = load(args.image)
            ino = img.add_file(args.name, Path(args.host_file).read_bytes())
            save(img, args.image)
            print(f"added {args.name} as inode {ino}")
        elif args.cmd == "add-text":
            img = load(args.image)
            text = Path(args.text).read_text() if Path(args.text).is_file() else args.text
            ino = img.add_text(args.name, text)
            save(img, args.image)
            print(f"added text {args.name} as inode {ino}")
        elif args.cmd == "mkdir":
            img = load(args.image)
            ino = img.add_dir(args.name)
            save(img, args.image)
            print(f"created directory {args.name} as inode {ino}")
        elif args.cmd == "ls":
            img = load(args.image)
            for entry in img.list_dir():
                print(f"{entry['inode']:4d} {'dir ' if entry['kind'] == 2 else 'file'} {entry['size']:7d}  {entry['name']}")
        elif args.cmd == "cat":
            img = load(args.image)
            data = img.read_file(args.name)
            if len(data) % 4 == 0:
                words = struct.unpack(f"<{len(data)//4}I", data)
                text = "".join(chr(w) for w in words if 0 < w < 0x110000)
                sys.stdout.write(text)
            else:
                sys.stdout.buffer.write(data)
        elif args.cmd == "rm":
            img = load(args.image)
            img.delete(args.name)
            save(img, args.image)
            print(f"removed {args.name}")
        elif args.cmd == "fsck":
            img = load(args.image)
            return img.fsck()
        elif args.cmd == "info":
            img = load(args.image)
            sb = list(struct.unpack_from("<10I", img.data, 0))
            print(json.dumps({"magic": hex(sb[0]), "version": sb[1], "block_size": sb[2],
                              "blocks": sb[3], "inodes": sb[4], "data_start": sb[7],
                              "checksum": sb[9]}, indent=2))
            for entry in img.list_dir():
                print(f"  {entry['inode']:4d} {'dir ' if entry['kind'] == 2 else 'file'} {entry['size']:7d}  {entry['name']}")
        elif args.cmd == "makedisk":
            boot = Path(args.boot).read_bytes()
            kernel = Path(args.kernel).read_bytes()
            img = load(args.fs)
            disk = build_disk_image(boot, kernel, img)
            Path(args.output).write_bytes(disk)
            print(f"built bootable disk: {args.output} ({len(disk)} bytes, FS at LBA {FS_LBA})")
    except (FsError, OSError) as exc:
        print(f"mkfs error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
