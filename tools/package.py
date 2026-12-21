#!/usr/bin/env python3
"""Build a deterministic source archive with a SHA256 checksum.

Usage: python3 tools/package.py [--output build/genesis-src.tar.gz] [--quiet]

The archive contains the tracked source tree (top-level files plus genesis/,
tools/, tests/, os/, apps/, spec/, lib/ and .github/), sorted by name, with
fixed mtime, ownership and permissions.  Two runs produce identical bytes.
A sidecar file <output>.sha256 records the checksum.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "build" / "genesis-src.tar.gz"
INCLUDE_DIRS = ("genesis", "tools", "tests", "os", "apps", "spec", "lib", ".github")
EXCLUDE_NAMES = {"__pycache__"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo"}


def source_files(root: Path = ROOT) -> list[Path]:
    files: list[Path] = []
    for entry in sorted(root.iterdir()):
        if entry.is_file():
            files.append(entry)
    for dirname in INCLUDE_DIRS:
        base = root / dirname
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if any(part in EXCLUDE_NAMES for part in path.parts):
                continue
            if path.suffix in EXCLUDE_SUFFIXES:
                continue
            files.append(path)
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def build_archive(output: Path = DEFAULT_OUTPUT, root: Path = ROOT) -> tuple[Path, str, int]:
    files = source_files(root)
    raw = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
            for path in files:
                rel = path.relative_to(root).as_posix()
                data = path.read_bytes()
                info = tarfile.TarInfo(rel)
                info.size = len(data)
                info.mtime = 0
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                info.mode = 0o644
                tar.addfile(info, io.BytesIO(data))
    payload = raw.getvalue()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    output.with_name(output.name + ".sha256").write_text(
        f"{digest}  {output.name}\n", encoding="utf-8")
    return output, digest, len(files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a deterministic source archive")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT),
                        help="output tar.gz path (default: build/genesis-src.tar.gz)")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    path, digest, count = build_archive(Path(args.output))
    if not args.quiet:
        print(f"archive: {path} ({count} files, {path.stat().st_size} bytes)")
        print(f"sha256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
