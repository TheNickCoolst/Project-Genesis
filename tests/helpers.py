"""Shared helpers for the GENESIS test suite."""
from __future__ import annotations

from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from genesis.asm import Assembler
from genesis.cpu import Machine, DEFAULT_LOAD_ADDR, FB_BYTES
from genesis.formats import write_object
from genesis.lang import Compiler, CompileError
from genesis.linker import link_objects

FAST = bool(os.environ.get("GENESIS_FAST_TESTS"))


def assemble_object(source: str, name: str = "test.asm", entry: str = "_start"):
    return Assembler().assemble(source, name, entry=entry)


def run_assembly(source: str, *, max_steps: int = 200_000, entry: str = "_start",
                 setup=None, trace: bool = False) -> Machine:
    obj = assemble_object(source, entry=entry)
    exe = link_objects([obj], entry=entry, load_addr=DEFAULT_LOAD_ADDR)
    m = Machine(deterministic=True, trace=trace)
    m.load_executable(exe.to_bytes())
    if setup:
        setup(m)
    m.run(max_steps)
    return m


def run_program(source: str, inp: str | bytes = "", *, opt: int = 1,
                max_steps: int = 2_000_000, load_addr: int = DEFAULT_LOAD_ADDR,
                entry_symbol: str = "_start") -> tuple[Machine, object]:
    res = Compiler(opt_level=opt).compile_source(source, "test.gen", load_addr=load_addr,
                                                 entry_symbol=entry_symbol)
    if isinstance(inp, str):
        inp = inp.encode("utf-8")
    m = Machine(deterministic=True)
    m.feed(inp)
    m.load_executable(res.executable.to_bytes())
    m.run(max_steps)
    return m, res


def compile_error(source: str) -> CompileError:
    import unittest
    try:
        Compiler().compile_source(source, "bad.gen")
    except CompileError as exc:
        return exc
    raise AssertionError("source compiled unexpectedly")


def disk_path() -> Path:
    return ROOT / "build" / "genesis.img"


def load_disk() -> bytes:
    path = disk_path()
    if not path.is_file():
        from tools.build import build
        build(opt=1, verbose=False)
    return path.read_bytes()


def boot(script: str, *, disk: bytes | None = None, max_steps: int = 40_000_000) -> Machine:
    disk = load_disk() if disk is None else disk
    m = Machine(disk=disk, deterministic=True)
    m.feed(script)
    m.boot_disk(disk)
    m.run(max_steps)
    return m
