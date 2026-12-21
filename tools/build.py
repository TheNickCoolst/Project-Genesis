#!/usr/bin/env python3
"""Build the complete bootable GENESIS disk image.

Usage: python3 tools/build.py [--opt 1] [--check-reproducible]
Outputs: build/genesis.img, build/kernel.gex, build/boot.bin, build/apps/*.gx

--check-reproducible builds twice into temporary directories and fails if the
two disk images differ byte for byte.  The manifest records the host Python and
platform so differences between environments can be traced.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import struct
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from genesis.asm import Assembler, AssemblyError
from genesis.linker import link_objects, LinkError
from genesis.lang import Compiler, CompileError
from genesis.formats import fnv1a32
from tools.mkfs import GFSImage, build_disk_image, text_to_words, FS_LBA, FS_BLOCKS, BLOCK

BUILD = ROOT / "build"
BOOT_LOAD = 0x1000
KERNEL_LOAD = 0x10000
APP_LOAD = 0x300000

APPS = [
    ("hello.gx", "apps/hello.gen"),
    ("calc.gx", "apps/calc.gen"),
    ("fib.gx", "apps/fib.gen"),
    ("guess.gx", "apps/guess.gen"),
    ("sort.gx", "apps/sort.gen"),
    ("monitor.gx", "apps/monitor.gen"),
    ("desktop.gx", "apps/desktop.gen"),
    ("shapes.gx", "apps/shapes.gen"),
]

README_TEXT = """GENESIS-OS 0.1.0
================
A virtual computer built from scratch: GENESIS-ISA, CPU emulator,
assembler, linker, the Genesis language and compiler, bootloader,
GFS1 filesystem, unikernel, shell and native applications.

Try these commands in the shell:
  help
  ls
  cat readme.txt
  run hello.gx
  run calc.gx
  run fib.gx
  run guess.gx
  run sort.gx
  run monitor.gx
  run desktop.gx
  run shapes.gx
  sh demo.sh
  write notes.txt hello from genesis
  cat notes.txt
  fsck

Native applications are GEX1 executables stored in GFS1. The shell
loads them into application memory, checks the FNV-1a integrity tag,
and calls their entry point on the GENESIS CPU.
"""

DEMO_SCRIPT = """echo GENESIS shell script running
ls
run hello.gx
run fib.gx
write script_out.txt written by demo.sh
cat script_out.txt
"""

BENCH_SCRIPT = """echo running benchmarks
run sort.gx
run fib.gx
run monitor.gx
"""


def compile_boot(out_dir: Path = BUILD) -> bytes:
    source = (ROOT / "os" / "boot.asm").read_text(encoding="utf-8")
    obj = Assembler().assemble(source, "os/boot.asm", entry="_start")
    exe = link_objects([obj], entry="_start", load_addr=BOOT_LOAD)
    payload = exe.payload()
    (out_dir / "boot.bin").write_bytes(payload)
    if len(payload) > 512:
        raise RuntimeError(f"bootloader too large: {len(payload)} > 512 bytes")
    return payload


def compile_program(path: Path, load_addr: int, entry_symbol: str, opt: int):
    return Compiler(opt_level=opt).compile_file(path, load_addr=load_addr, entry_symbol=entry_symbol)


def build(opt: int = 1, verbose: bool = True, out_dir: Path | None = None) -> dict:
    out = BUILD if out_dir is None else Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "apps").mkdir(exist_ok=True)
    manifest: dict = {
        "opt_level": opt,
        "host": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "system": platform.system(),
            "machine": platform.machine(),
        },
        "artifacts": {},
    }

    boot_payload = compile_boot(out)
    if verbose:
        print(f"[build] bootloader: {len(boot_payload)} bytes (limit 512)")

    kernel_res = compile_program(ROOT / "os" / "kernel.gen", KERNEL_LOAD, "_start", opt)
    kernel_exe = kernel_res.executable
    kernel_bytes = kernel_exe.to_bytes()
    (out / "kernel.gex").write_bytes(kernel_bytes)
    manifest["artifacts"]["kernel.gex"] = {
        "bytes": len(kernel_bytes), "code": kernel_exe.code_size, "data": kernel_exe.data_size,
        "entry": f"0x{kernel_exe.entry:08x}", "fnv1a": f"0x{fnv1a32(kernel_bytes[32:]):08x}",
    }
    if verbose:
        print(f"[build] kernel: code={kernel_exe.code_size} data={kernel_exe.data_size} total={len(kernel_bytes)}")

    fs = GFSImage()
    fs.add_text("hello.txt", "Hello from GFS1! This text is stored as 32-bit character words.\n")
    fs.add_text("readme.txt", README_TEXT)
    fs.add_text("demo.sh", DEMO_SCRIPT)
    fs.add_text("bench.sh", BENCH_SCRIPT)

    for disk_name, source_rel in APPS:
        source_path = ROOT / source_rel
        res = compile_program(source_path, APP_LOAD, "fn_main", opt)
        exe = res.executable
        data = exe.to_bytes()
        (out / "apps" / disk_name).write_bytes(data)
        # Verify with the host loader before putting it on the disk.
        from genesis.formats import parse_executable
        parsed = parse_executable(data)
        assert parsed.entry == exe.entry
        ino = fs.add_file(disk_name, data, parent=1)
        manifest["artifacts"][f"apps/{disk_name}"] = {
            "bytes": len(data), "code": exe.code_size, "data": exe.data_size,
            "entry": f"0x{exe.entry:08x}", "inode": ino, "fnv1a": f"0x{exe.checksum():08x}",
            "folded": res.opt_stats.folded_expressions,
        }
        if verbose:
            print(f"[build] app {disk_name}: inode={ino} code={exe.code_size} data={exe.data_size} total={len(data)}")

    # Verify FS before combining.
    fsck_code = fs.fsck(quiet=not verbose)
    if fsck_code != 0:
        raise RuntimeError("generated filesystem failed fsck")
    disk = build_disk_image(boot_payload, kernel_bytes, fs)
    image_path = out / "genesis.img"
    image_path.write_bytes(disk)
    manifest["artifacts"]["genesis.img"] = {
        "bytes": len(disk), "sha256": hashlib.sha256(disk).hexdigest(),
        "fs_lba": FS_LBA, "fs_blocks": FS_BLOCKS, "block_size": BLOCK,
        "files": len(fs.list_dir()),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    if verbose:
        print(f"[build] disk: {image_path} ({len(disk)} bytes, {len(fs.list_dir())} files in GFS1)")
        print(f"[build] sha256: {hashlib.sha256(disk).hexdigest()}")
    return manifest


def check_reproducible(opt: int = 1, verbose: bool = True) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        first = build(opt=opt, verbose=False, out_dir=Path(tmp) / "first")
        second = build(opt=opt, verbose=False, out_dir=Path(tmp) / "second")
        sha1 = first["artifacts"]["genesis.img"]["sha256"]
        sha2 = second["artifacts"]["genesis.img"]["sha256"]
        if sha1 != sha2:
            print(f"reproducibility check FAILED: {sha1} != {sha2}", file=sys.stderr)
            return 1
        if verbose:
            print(f"[build] reproducible: {sha1} (2 identical builds, opt {opt})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build GENESIS disk image")
    parser.add_argument("--opt", type=int, default=1, choices=[0, 1, 2, 3])
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--check-reproducible", action="store_true",
                        help="build twice into temporary directories and compare the disk image hash")
    args = parser.parse_args(argv)
    try:
        if args.check_reproducible:
            return check_reproducible(opt=args.opt, verbose=not args.quiet)
        build(opt=args.opt, verbose=not args.quiet)
    except (CompileError, AssemblyError, LinkError, RuntimeError, ValueError) as exc:
        print(f"BUILD FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
