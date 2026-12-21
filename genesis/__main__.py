"""Command-line interface for the GENESIS ecosystem."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import time

from . import __version__, isa
from .asm import Assembler, AssemblyError, assemble
from .cli_args import GenesisArgumentParser
from .cpu import Machine, DEFAULT_LOAD_ADDR, SECTOR_SIZE
from .debug import Debugger, profile_executable
from .disasm import disassemble_executable, disassemble_object
from .formats import (
    FormatError, read_object, write_object, parse_executable, describe_executable, EXE_MAGIC, OBJ_MAGIC,
)
from .lang import Compiler, CompileError
from .linker import link_objects, LinkError
from .png import save_framebuffer_png

ROOT = Path(__file__).resolve().parent.parent


def _read_input(args) -> str | None:
    script = getattr(args, "script", None)
    inline = getattr(args, "input", None)
    if script:
        return Path(script).read_text(encoding="utf-8")
    if inline is not None:
        return inline.replace("\\n", "\n").replace("\\t", "\t")
    return None


def _finish_machine(m: Machine, args, *, show_output: bool = True) -> int:
    output = m.output_text()
    if show_output and not getattr(args, "quiet", False):
        sys.stdout.write(output)
        if output and not output.endswith("\n"):
            sys.stdout.write("\n")
    frame = getattr(args, "frame", None)
    if frame:
        if m.last_frame is None:
            print(f"warning: no frame was published; writing initial framebuffer to {frame}", file=sys.stderr)
            fb = bytes(m.vram)
        else:
            fb = m.last_frame
        try:
            save_framebuffer_png(frame, fb)
        except OSError as exc:
            print(f"frame error: {exc}", file=sys.stderr)
            return 1
        print(f"[frame saved: {frame}]")
    if m.fault:
        print(f"[fault] cause={m.fault['cause']} pc=0x{m.fault['pc']:08x}: {m.fault['message']}", file=sys.stderr)
        return 1
    if m.exit_code is None:
        print(f"[vm] {m.stop_reason.kind}: {m.stop_reason.detail}", file=sys.stderr)
        return 2
    return int(m.exit_code)


def cmd_run(args) -> int:
    try:
        data = Path(args.file).read_bytes()
    except OSError as exc:
        print(f"run error: {exc}", file=sys.stderr)
        return 1
    m = Machine(deterministic=True, trace=args.trace)
    if args.trace:
        m._trace_echo = True
    try:
        m.load_executable(data)
    except FormatError as exc:
        print(f"load error: {exc}", file=sys.stderr)
        return 1
    try:
        inp = _read_input(args)
    except OSError as exc:
        print(f"input error: {exc}", file=sys.stderr)
        return 1
    interactive = inp is None and args.script is None and sys.stdin.isatty()
    if inp is not None:
        m.feed(inp)
    elif interactive:
        def on_output(byte: int) -> None:
            sys.stdout.buffer.write(bytes([byte])); sys.stdout.buffer.flush()
        def on_input() -> int | None:
            ch = sys.stdin.buffer.read(1)
            return ch[0] if ch else None
        m.on_output = on_output
        m.on_input = on_input
    elif args.script is None:
        m.feed(sys.stdin.buffer.read())
    reason = m.run(args.max_steps)
    return _finish_machine(m, args, show_output=not interactive)


def cmd_boot(args) -> int:
    image = Path(args.image)
    if not image.is_file():
        print(f"boot error: image not found: {image}\nRun 'python3 -m genesis build' first.", file=sys.stderr)
        return 1
    try:
        disk = image.read_bytes()
    except OSError as exc:
        print(f"boot error: {exc}", file=sys.stderr)
        return 1
    m = Machine(disk=disk, deterministic=True, trace=args.trace)
    if args.trace:
        m._trace_echo = True
    try:
        inp = _read_input(args)
    except OSError as exc:
        print(f"input error: {exc}", file=sys.stderr)
        return 1
    interactive = inp is None and args.script is None and sys.stdin.isatty()
    if inp is not None:
        m.feed(inp)
    elif interactive:
        def on_output(byte: int) -> None:
            sys.stdout.buffer.write(bytes([byte])); sys.stdout.buffer.flush()
        def on_input() -> int | None:
            ch = sys.stdin.buffer.read(1)
            return ch[0] if ch else None
        m.on_output = on_output
        m.on_input = on_input
    elif args.script is None:
        m.feed(sys.stdin.buffer.read())
    try:
        m.boot_disk(disk)
    except ValueError as exc:
        print(f"boot error: {exc}", file=sys.stderr)
        return 1
    m.run(args.max_steps)
    return _finish_machine(m, args, show_output=not interactive)


def cmd_compile(args) -> int:
    started = time.perf_counter()
    try:
        source = Path(args.source).read_text(encoding="utf-8")
    except OSError as exc:
        print(f"compile error: cannot read {args.source}: {exc}", file=sys.stderr)
        return 1
    load = args.load
    entry_symbol = "_start"
    if args.app:
        entry_symbol = "fn_main"
        if load is None:
            load = 0x300000
    if load is None:
        load = DEFAULT_LOAD_ADDR
    compiler = Compiler(opt_level=args.opt, include_dirs=args.include, backend=args.backend)
    try:
        result = compiler.compile_source(source, str(args.source), load_addr=load, entry_symbol=entry_symbol)
    except CompileError as exc:
        print(exc, file=sys.stderr)
        return 1
    if args.asm:
        print(result.assembly)
    assert result.executable is not None
    try:
        if args.obj:
            Path(args.obj).write_bytes(write_object(result.object))
        if args.output:
            Path(args.output).write_bytes(result.executable.to_bytes())
        else:
            default_out = Path(args.source).with_suffix(".gex")
            default_out.write_bytes(result.executable.to_bytes())
            print(f"wrote {default_out}")
        if args.emit_asm:
            Path(args.emit_asm).write_text(result.assembly, encoding="utf-8")
    except OSError as exc:
        print(f"compile error: {exc}", file=sys.stderr)
        return 1
    exe = result.executable
    elapsed = time.perf_counter() - started
    if getattr(args, "json", False):
        payload = {
            "source": args.source, "backend": result.backend, "opt": args.opt,
            "code": exe.code_size, "data": exe.data_size, "entry": exe.entry,
            "folded": result.opt_stats.folded_expressions,
            "branches_removed": result.opt_stats.eliminated_branches,
        }
        if args.timing:
            payload["time_seconds"] = round(elapsed, 4)
        print(json.dumps(payload, sort_keys=True))
        return 0
    if not args.quiet:
        extra = ""
        if result.ir_opt_stats is not None:
            opt = result.ir_opt_stats
            extra = (f" ir_opt_folded={opt.folded} ir_opt_identities={opt.identities}"
                     f" ir_opt_dead_removed={opt.dead_removed}")
        print(f"compiled {args.source}: backend={result.backend} opt={args.opt} "
              f"code={exe.code_size} data={exe.data_size} "
              f"entry=0x{exe.entry:08x} folded={result.opt_stats.folded_expressions} "
              f"branches_removed={result.opt_stats.eliminated_branches}{extra}")
    if getattr(args, "timing", False):
        print(f"compile time: {elapsed:.4f} s")
    return 0


def cmd_asm(args) -> int:
    try:
        source = Path(args.source).read_text(encoding="utf-8")
        obj = Assembler().assemble(source, str(args.source), entry=args.entry)
        data = write_object(obj)
        Path(args.output).write_bytes(data)
    except (OSError, AssemblyError) as exc:
        print(f"assembly error: {exc}", file=sys.stderr)
        return 1
    print(f"assembled {args.source}: {len(obj.sections[0].data)} text bytes, {len(obj.sections[1].data)} data bytes -> {args.output}")
    return 0


def cmd_link(args) -> int:
    try:
        objects = [read_object(Path(path).read_bytes()) for path in args.objects]
        exe = link_objects(objects, entry=args.entry, load_addr=args.load)
        Path(args.output).write_bytes(exe.to_bytes())
    except (OSError, FormatError, LinkError) as exc:
        print(f"link error: {exc}", file=sys.stderr)
        return 1
    print(f"linked {len(objects)} object(s): entry=0x{exe.entry:08x} code={exe.code_size} data={exe.data_size} -> {args.output}")
    return 0


def cmd_disasm(args) -> int:
    start = getattr(args, "start", None)
    count = getattr(args, "count", None)
    try:
        data = Path(args.file).read_bytes()
        if data[:4] == EXE_MAGIC:
            text = disassemble_executable(data, start_addr=start, count=count)
            if args.info:
                print(json.dumps({"format": "GEX1", **describe_executable(data)}, sort_keys=True))
        elif data[:4] == OBJ_MAGIC:
            text = disassemble_object(read_object(data), start_addr=start, count=count)
        else:
            # Raw binary: treat as code at load address.
            from .disasm import disassemble_code
            text = disassemble_code(data, args.load, start_addr=start, count=count)
        if args.output:
            Path(args.output).write_text(text + "\n", encoding="utf-8")
    except (FormatError, ValueError, OSError) as exc:
        print(f"disassembly error: {exc}", file=sys.stderr)
        return 1
    if args.output:
        print(f"wrote {args.output}")
    else:
        print(text)
    return 0


def cmd_debug(args) -> int:
    m = Machine()
    try:
        data = Path(args.file).read_bytes()
        m.load_executable(data)
    except (OSError, FormatError) as exc:
        print(f"debug load error: {exc}", file=sys.stderr)
        return 1
    dbg = Debugger(m)
    print(f"GENESIS-DEBUG: {args.file} entry=0x{m.pc:08x}. Type 'h' for help.")
    print(dbg.registers())
    for line in dbg.disassemble():
        print(line)
    interactive = sys.stdin.isatty()
    if interactive:
        print("(genesis-dbg) ", end="", flush=True)
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            if interactive:
                print("(genesis-dbg) ", end="", flush=True)
            continue
        parts = line.split()
        cmd = parts[0].lower()
        try:
            if cmd in ("q", "quit"):
                break
            if cmd in ("h", "help"):
                print("b ADDR | bd ADDR | w ADDR | bl | p ADDR WORD | s [N] | c [N] | r | m ADDR [N] | d [ADDR [N]] | st | stk [N] | bt | hist [N] | q")
            elif cmd == "b":
                dbg.add_breakpoint(int(parts[1], 0)); print("breakpoint set")
            elif cmd == "bd":
                dbg.remove_breakpoint(int(parts[1], 0)); print("breakpoint removed")
            elif cmd == "w":
                dbg.add_watchpoint(int(parts[1], 0)); print("watchpoint set")
            elif cmd == "bl":
                print(" ".join(f"0x{x:08x}" for x in sorted(dbg.breakpoints)) or "no breakpoints")
            elif cmd == "p":
                addr = int(parts[1], 0)
                value = int(parts[2], 0) & 0xFFFFFFFF
                if addr < 0 or addr % 4 or addr + 4 > m.ram_size:
                    raise ValueError("patch address must be word aligned inside RAM")
                old = m.read_u32(addr)
                m.write_u32(addr, value)
                print(f"patched 0x{addr:08x}: 0x{old:08x} -> 0x{value:08x}")
            elif cmd == "s":
                count = int(parts[1], 0) if len(parts) > 1 else 1
                entry = None
                for _ in range(count):
                    if m.halted: break
                    entry = dbg.step()
                if entry:
                    print(f"0x{entry.pc:08x}: {entry.word:08x}  {entry.text}")
                print(dbg.registers())
                for dl in dbg.disassemble(count=3): print(dl)
            elif cmd == "c":
                limit = int(parts[1], 0) if len(parts) > 1 else 100000
                stop = dbg.run(limit)
                print(f"stop: {stop.reason} at pc=0x{stop.pc:08x} {stop.detail}")
                if stop.watch:
                    for change in stop.watch["changed"]:
                        print(f"  watch {change['address']}: {change['old']} -> {change['new']}")
                print(dbg.registers())
                for dl in dbg.disassemble(count=3): print(dl)
            elif cmd == "r":
                print(dbg.registers())
            elif cmd == "m":
                addr = int(parts[1], 0)
                count = int(parts[2], 0) if len(parts) > 2 else 8
                print(dbg.memory(addr, count))
            elif cmd == "d":
                if len(parts) == 1:
                    print("\n".join(dbg.disassemble()))
                elif len(parts) == 2:
                    print("\n".join(dbg.disassemble(int(parts[1], 0))))
                else:
                    print("\n".join(dbg.disassemble(int(parts[1], 0), int(parts[2], 0))))
            elif cmd == "st":
                st = dbg.state()
                print(f"pc=0x{st['pc']:08x} mode={st['mode']} cycles={st['cycles']} exit={st['exit_code']}")
            elif cmd in ("stk", "stack"):
                count = int(parts[1], 0) if len(parts) > 1 else 12
                print(dbg.stack(count))
            elif cmd == "bt":
                print("\n".join(dbg.backtrace()))
            elif cmd == "hist":
                count = int(parts[1], 0) if len(parts) > 1 else 10
                for entry in list(dbg.history)[-count:]:
                    print(f"#{entry.step} 0x{entry.pc:08x}: {entry.word:08x}  {entry.text}")
            else:
                print(f"unknown debugger command: {cmd}")
        except (IndexError, ValueError) as exc:
            print(f"error: {exc}")
        if interactive:
            print("(genesis-dbg) ", end="", flush=True)
    return 0


def cmd_profile(args) -> int:
    try:
        data = Path(args.file).read_bytes()
        result = profile_executable(data, max_steps=args.max_steps)
    except (OSError, FormatError) as exc:
        print(f"profile error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        import json
        try:
            Path(args.json).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"profile error: {exc}", file=sys.stderr)
            return 1
    print(f"steps={result['steps']} stop={result['stop']} exit={result['exit_code']} fault={result['fault']}")
    print("categories:", ", ".join(f"{k}={v}" for k, v in result["categories"].items()))
    print("top opcodes:")
    for name, count in list(result["opcodes"].items())[:args.top]:
        pct = (100.0 * count / result["steps"]) if result["steps"] else 0.0
        print(f"  {name:<8} {count:9d}  {pct:5.1f}%")
    print("hotspots:")
    for addr, count in result.get("hotspots", [])[:args.top]:
        pct = (100.0 * count / result["steps"]) if result["steps"] else 0.0
        print(f"  {addr}  {count:9d}  {pct:5.1f}%")
    return 0 if result["fault"] is None else 1


def cmd_isa_doc(args) -> int:
    text = isa.render_markdown()
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"wrote {args.output}")
    else:
        print(text)
    return 0


def _print_gfs_info(data: bytes, label: str) -> None:
    words = struct.unpack_from("<10I", data, 0)
    print(f"{label}: GFS1 filesystem")
    print(f"  magic      0x{words[0]:08x}")
    print(f"  version    {words[1]}")
    print(f"  block size {words[2]}")
    print(f"  blocks     {words[3]}")
    print(f"  inodes     {words[4]}")
    print(f"  data start {words[7]}")
    print(f"  hint       use 'genesis fsck <file>' to verify integrity")


def _object_info(obj) -> dict:
    return {
        "format": "GENO1",
        "entry": obj.entry,
        "sections": [{"name": sec.name, "size": len(sec.data)} for sec in obj.sections],
        "symbols": [{"name": sym.name, "section": sym.section, "value": sym.value,
                     "global": sym.global_} for sym in obj.symbols],
        "relocations": len(obj.relocations),
    }


def cmd_info(args) -> int:
    json_out = bool(getattr(args, "json", False))
    try:
        data = Path(args.file).read_bytes()
        if data[:4] == EXE_MAGIC:
            fields = describe_executable(data)
            if json_out:
                print(json.dumps({"format": "GEX1", **fields}, sort_keys=True))
                return 0
            for key, value in fields.items():
                print(f"{key:12s} {value}")
            return 0
        if data[:4] == OBJ_MAGIC:
            obj = read_object(data)
            if json_out:
                print(json.dumps(_object_info(obj), sort_keys=True))
                return 0
            print(f"object entry={obj.entry} sections={len(obj.sections)} symbols={len(obj.symbols)} relocations={len(obj.relocations)}")
            for sec in obj.sections:
                print(f"  section {sec.name}: {len(sec.data)} bytes")
            for sym in obj.symbols:
                print(f"  symbol {sym.name}: section={sym.section} value=0x{sym.value:x} global={sym.global_}")
            return 0
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from tools.mkfs import GFS_MAGIC, FS_BLOCKS, BLOCK, FS_LBA
        if json_out:
            raise FormatError("--json is only available for GEX1 and GENO1 files")
        if len(data) == FS_BLOCKS * BLOCK and len(data) >= 40 and \
                struct.unpack_from("<I", data, 0)[0] == GFS_MAGIC:
            _print_gfs_info(data, "filesystem")
            return 0
        fs_offset = FS_LBA * BLOCK
        if len(data) >= fs_offset + 4 and \
                struct.unpack_from("<I", data, fs_offset)[0] == GFS_MAGIC:
            if len(data) < fs_offset + 40:
                raise FormatError("truncated GFS1 superblock")
            _print_gfs_info(data[fs_offset:], f"disk image ({len(data)} bytes, GFS1 at LBA {FS_LBA})")
            return 0
    except (OSError, FormatError, ValueError, struct.error) as exc:
        print(f"info error: {exc}", file=sys.stderr)
        return 1
    print(f"unrecognized file format: {args.file}", file=sys.stderr)
    return 1


def cmd_objdump(args) -> int:
    try:
        data = Path(args.file).read_bytes()
        start = getattr(args, "start", None)
        count = getattr(args, "count", None)
        if data[:4] == EXE_MAGIC:
            fields = describe_executable(data)
            lines = ["GEX1 executable:"] + [f"  {k:12s} {v}" for k, v in fields.items()]
            text = disassemble_executable(data, start_addr=start, count=count)
        elif data[:4] == OBJ_MAGIC:
            obj = read_object(data)
            lines = ["GENO1 object:", f"  entry        {obj.entry}",
                     f"  sections     {len(obj.sections)}", f"  symbols      {len(obj.symbols)}",
                     f"  relocations  {len(obj.relocations)}"]
            for sec in obj.sections:
                lines.append(f"  section {sec.name}: {len(sec.data)} bytes")
            text = disassemble_object(obj, start_addr=start, count=count)
        else:
            print(f"objdump error: unrecognized file format: {args.file}", file=sys.stderr)
            return 1
    except (OSError, FormatError, ValueError) as exc:
        print(f"objdump error: {exc}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    print()
    print(text)
    return 0


def cmd_symtab(args) -> int:
    try:
        data = Path(args.file).read_bytes()
        if data[:4] != OBJ_MAGIC:
            raise FormatError("symtab export is only available for GENO1 object files")
        obj = read_object(data)
    except (OSError, FormatError, ValueError) as exc:
        print(f"symtab error: {exc}", file=sys.stderr)
        return 1
    symbols = [{"name": sym.name, "section": sym.section, "value": sym.value,
                "global": sym.global_} for sym in obj.symbols]
    if getattr(args, "json", False):
        print(json.dumps({"format": "GENO1", "symbols": symbols}, sort_keys=True))
    else:
        print("name section value global")
        for sym in symbols:
            print(f"{sym['name']} {sym['section']} 0x{sym['value']:08x} {int(sym['global'])}")
    return 0


def cmd_build(args) -> int:
    sys.path.insert(0, str(ROOT))
    from tools.build import build
    build(opt=args.opt, verbose=not args.quiet)
    return 0


def cmd_test(args) -> int:
    sys.path.insert(0, str(ROOT))
    from tools.test_runner import main as runner_main
    argv = []
    if args.output:
        argv += ["--json", args.output]
    if args.pattern:
        argv += ["--pattern", args.pattern]
    if args.filter:
        argv += ["--filter", args.filter]
    if args.fast:
        argv += ["--fast"]
    if args.list_tests:
        argv += ["--list"]
    if args.no_build:
        argv += ["--no-build"]
    if args.failfast:
        argv += ["--failfast"]
    if args.timeout is not None:
        argv += ["--timeout", str(args.timeout)]
    return runner_main(argv)


def cmd_clean(args) -> int:
    targets: set[Path] = set()
    for base in (ROOT / "genesis", ROOT / "tools", ROOT / "tests"):
        if base.is_dir():
            targets.update(path for path in base.rglob("__pycache__") if path.is_dir())
            targets.update(path for path in base.rglob("*.pyc")
                           if path.is_file() and "__pycache__" not in path.parts)
    for rel in ("build/genesis-src.tar.gz", "build/genesis-src.tar.gz.sha256", ".coverage"):
        path = ROOT / rel
        if path.exists():
            targets.add(path)
    targets = sorted(targets)
    if not targets:
        print("clean: nothing to remove")
        return 0
    dry_run = bool(getattr(args, "dry_run", False))
    for path in targets:
        label = str(path.relative_to(ROOT))
        if dry_run:
            print(f"would remove {label}")
        elif path.is_dir():
            shutil.rmtree(path)
            print(f"removed {label}")
        else:
            path.unlink()
            print(f"removed {label}")
    if dry_run:
        print(f"clean (dry-run): {len(targets)} target(s)")
    else:
        print(f"clean: removed {len(targets)} target(s)")
    return 0


def cmd_trace(args) -> int:
    run_args = argparse.Namespace(
        file=args.file, input=args.input, script=args.script, max_steps=args.max_steps,
        frame=None, trace=True, quiet=args.quiet,
    )
    return cmd_run(run_args)


_APP_TEMPLATE = """// Native GENESIS application: {name}.
use std;

fn main() -> int {{
    puts("Hello from {name}!\\n");
    return 0;
}}
"""


def cmd_new(args) -> int:
    name = args.name
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        print("new error: app name must match [a-z][a-z0-9_]*", file=sys.stderr)
        return 1
    out = Path(args.output) if args.output else ROOT / "apps" / f"{name}.gen"
    if out.exists() and not args.force:
        print(f"new error: {out} already exists (use --force to overwrite)", file=sys.stderr)
        return 1
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(_APP_TEMPLATE.format(name=name), encoding="utf-8")
    except OSError as exc:
        print(f"new error: {exc}", file=sys.stderr)
        return 1
    print(f"created {out}")
    return 0


def _doctor_checks() -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []
    py_ok = sys.version_info >= (3, 10)
    checks.append(("python", py_ok, f"Python {sys.version.split()[0]} (minimum 3.10)"))
    required = (
        "genesis/__main__.py", "genesis/cpu.py", "spec/isa.json", "lib/std.gen",
        "os/boot.asm", "os/kernel.gen", "apps/hello.gen", "tools/build.py", "tests/test_boot.py",
    )
    missing = [rel for rel in required if not (ROOT / rel).is_file()]
    checks.append(("source files", not missing,
                   "all required files present" if not missing
                   else "missing: " + ", ".join(missing)))
    try:
        spec = json.loads((ROOT / "spec" / "isa.json").read_text(encoding="utf-8"))
        ok = isinstance(spec.get("instructions"), list) and bool(spec["instructions"])
        checks.append(("isa spec", ok, f"{len(spec.get('instructions', []))} instructions"))
    except (OSError, ValueError, AttributeError) as exc:
        checks.append(("isa spec", False, str(exc)))
    image = ROOT / "build" / "genesis.img"
    manifest_path = ROOT / "build" / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        data = image.read_bytes()
        entry = manifest["artifacts"]["genesis.img"]
        ok = (entry["bytes"] == len(data)
              and entry["sha256"] == hashlib.sha256(data).hexdigest())
        detail = (f"genesis.img {len(data)} bytes, sha256 verified" if ok
                  else "build/genesis.img does not match build/manifest.json")
        checks.append(("build artifacts", ok, detail))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        checks.append(("build artifacts", False,
                       f"missing or invalid build artifacts ({exc}); run 'python3 -m genesis build'"))
    build_dir = ROOT / "build"
    writable = build_dir.is_dir() and os.access(build_dir, os.W_OK)
    checks.append(("build directory writable", writable, str(build_dir)))
    return checks


def cmd_doctor(args) -> int:
    checks = _doctor_checks()
    ok = all(item[1] for item in checks)
    if getattr(args, "json", False):
        print(json.dumps({"ok": ok, "checks": [
            {"name": name, "ok": passed, "detail": detail} for name, passed, detail in checks
        ]}, indent=2, sort_keys=True))
    else:
        for name, passed, detail in checks:
            print(f"[{'ok' if passed else 'FAIL'}] {name}: {detail}")
        print("doctor: " + ("all checks passed" if ok else "problems found"))
    return 0 if ok else 1


def _line_stats(patterns: tuple[str, ...]) -> dict[str, int]:
    files = sorted({path for pattern in patterns for path in ROOT.glob(pattern)
                    if path.is_file() and "__pycache__" not in path.parts})
    lines = 0
    for path in files:
        try:
            lines += len(path.read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            pass
    return {"files": len(files), "lines": lines}


def _stats_document() -> dict:
    tests = _line_stats(("tests/**/*.py",))
    test_files = [path for path in (ROOT / "tests").rglob("*.py")
                  if path.is_file() and "__pycache__" not in path.parts]
    test_functions = 0
    for path in test_files:
        try:
            test_functions += len(re.findall(r"^\s*def test_", path.read_text(encoding="utf-8", errors="replace"),
                                            re.MULTILINE))
        except OSError:
            pass
    tests["test_functions"] = test_functions
    image = ROOT / "build" / "genesis.img"
    kernel = ROOT / "build" / "kernel.gex"
    apps = list((ROOT / "build" / "apps").glob("*.gx"))
    return {
        "python": _line_stats(("genesis/**/*.py",)),
        "tools": _line_stats(("tools/**/*.py",)),
        "tests": tests,
        "guest": _line_stats(("os/*", "apps/*.gen", "lib/*.gen")),
        "docs": _line_stats(("*.md",)),
        "build": {
            "image_bytes": image.stat().st_size if image.is_file() else 0,
            "kernel_bytes": kernel.stat().st_size if kernel.is_file() else 0,
            "apps": len(apps),
        },
    }


def cmd_stats(args) -> int:
    stats = _stats_document()
    if getattr(args, "json", False):
        print(json.dumps(stats, indent=2, sort_keys=True))
        return 0
    print("GENESIS stats")
    for name in ("python", "tools", "tests", "guest", "docs"):
        item = stats[name]
        extra = f", {item['test_functions']} test functions" if "test_functions" in item else ""
        print(f"  {name:<8} {item['files']} files, {item['lines']} lines{extra}")
    build = stats["build"]
    print(f"  build    genesis.img {build['image_bytes']} bytes, "
          f"kernel.gex {build['kernel_bytes']} bytes, {build['apps']} apps")
    return 0


def cmd_fsck(args) -> int:
    sys.path.insert(0, str(ROOT))
    from tools.mkfs import GFSImage, extract_fs, FS_BLOCKS, BLOCK
    try:
        data = Path(args.image).read_bytes()
        if len(data) == FS_BLOCKS * BLOCK:
            img = GFSImage(data)
        else:
            img = extract_fs(data)
    except (OSError, ValueError, struct.error) as exc:
        print(f"fsck error: {exc}", file=sys.stderr)
        return 1
    return img.fsck()


def cmd_mkfs(args) -> int:
    sys.path.insert(0, str(ROOT))
    from tools.mkfs import main as mkfs_main
    return mkfs_main(args.mkfs_args)


def _add_subparser(sub, name: str, help_text: str, example: str) -> argparse.ArgumentParser:
    return sub.add_parser(
        name,
        help=help_text,
        epilog=f"examples:\n  {example}\n",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )


def build_parser() -> argparse.ArgumentParser:
    p = GenesisArgumentParser(
        prog="genesis",
        description="GENESIS virtual computer ecosystem",
        epilog=(
            "examples:\n"
            "  genesis build --opt 1\n"
            "  genesis boot build/genesis.img --input 'run fib.gx\\nexit\\n'\n"
            "  genesis compile apps/fib.gen --opt 3 --backend ir\n"
            "  genesis fsck build/genesis.img\n"
            "  genesis doctor --json\n"
            "  genesis trace build/apps/hello.gx\n"
            "  genesis new app demo --output apps/demo.gen\n"
            "  genesis test --json build/test_results.json\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version=f"GENESIS {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sp = _add_subparser(sub, "build", "build bootloader, kernel, apps and bootable disk",
                        "genesis build --opt 1")
    sp.add_argument("--opt", type=int, default=1, choices=[0, 1, 2, 3])
    sp.add_argument("--quiet", action="store_true")
    sp.set_defaults(func=cmd_build)

    sp = _add_subparser(sub, "boot", "boot the GENESIS OS from a disk image",
                        "genesis boot build/genesis.img --input 'run fib.gx\\nexit\\n'")
    sp.add_argument("image", nargs="?", default=str(ROOT / "build" / "genesis.img"))
    sp.add_argument("--input", help="scripted console input; \\n becomes a newline")
    sp.add_argument("--script", help="file with console input")
    sp.add_argument("--max-steps", type=int, default=100_000_000)
    sp.add_argument("--frame", help="save last published framebuffer as PNG")
    sp.add_argument("--trace", action="store_true")
    sp.add_argument("--quiet", action="store_true")
    sp.set_defaults(func=cmd_boot)

    sp = _add_subparser(sub, "run", "run a GEX1 executable on the virtual CPU",
                        "genesis run build/apps/hello.gx")
    sp.add_argument("file")
    sp.add_argument("--input")
    sp.add_argument("--script")
    sp.add_argument("--max-steps", type=int, default=5_000_000)
    sp.add_argument("--frame")
    sp.add_argument("--trace", action="store_true")
    sp.add_argument("--quiet", action="store_true")
    sp.set_defaults(func=cmd_run)

    sp = _add_subparser(sub, "compile", "compile a Genesis source file",
                        "genesis compile apps/fib.gen --opt 3 --backend ir")
    sp.add_argument("source")
    sp.add_argument("-o", "--output")
    sp.add_argument("--obj", help="also write GENO1 object file")
    sp.add_argument("--opt", type=int, default=1, choices=[0, 1, 2, 3])
    sp.add_argument("--backend", choices=["auto", "stack", "ir"], default="auto",
                    help="compiler backend: auto uses IR from O2, stack/ir force one")
    sp.add_argument("--load", type=lambda x: int(x, 0), default=None)
    sp.add_argument("--app", action="store_true", help="compile as loadable app (entry fn_main, load 0x300000)")
    sp.add_argument("-I", "--include", action="append", default=[])
    sp.add_argument("--asm", action="store_true", help="print generated assembly")
    sp.add_argument("--emit-asm", help="write generated assembly to file")
    sp.add_argument("--quiet", action="store_true")
    sp.add_argument("--timing", action="store_true", help="print elapsed compile time")
    sp.add_argument("--json", action="store_true", help="print the compile result as JSON")
    sp.set_defaults(func=cmd_compile)

    sp = _add_subparser(sub, "asm", "assemble a .asm file to a GENO1 object",
                        "genesis asm prog.asm -o prog.geno")
    sp.add_argument("source")
    sp.add_argument("-o", "--output", required=True)
    sp.add_argument("--entry", default="_start")
    sp.set_defaults(func=cmd_asm)

    sp = _add_subparser(sub, "link", "link GENO1 objects to a GEX1 executable",
                        "genesis link prog.geno -o prog.gex")
    sp.add_argument("objects", nargs="+")
    sp.add_argument("-o", "--output", required=True)
    sp.add_argument("--entry", default="_start")
    sp.add_argument("--load", type=lambda x: int(x, 0), default=DEFAULT_LOAD_ADDR)
    sp.set_defaults(func=cmd_link)

    sp = _add_subparser(sub, "disasm", "disassemble GEX1, GENO1 or raw code",
                        "genesis disasm build/apps/hello.gx --count 8")
    sp.add_argument("file")
    sp.add_argument("-o", "--output")
    sp.add_argument("--load", type=lambda x: int(x, 0), default=DEFAULT_LOAD_ADDR)
    sp.add_argument("--info", action="store_true")
    sp.add_argument("--start", type=lambda x: int(x, 0),
                   help="first address to disassemble")
    sp.add_argument("--count", type=int, help="maximum number of instructions")
    sp.set_defaults(func=cmd_disasm)

    sp = _add_subparser(sub, "info", "show executable or object metadata",
                        "genesis info build/apps/hello.gx --json")
    sp.add_argument("file")
    sp.add_argument("--json", action="store_true",
                   help="print executable/object metadata as JSON")
    sp.set_defaults(func=cmd_info)

    sp = _add_subparser(sub, "debug", "interactive instruction-level debugger",
                        "genesis debug build/apps/hello.gx")
    sp.add_argument("file")
    sp.set_defaults(func=cmd_debug)

    sp = _add_subparser(sub, "profile", "profile opcode execution of a GEX1 program",
                        "genesis profile build/apps/hello.gx --json build/profile.json")
    sp.add_argument("file")
    sp.add_argument("--max-steps", type=int, default=5_000_000)
    sp.add_argument("--top", type=int, default=12)
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_profile)

    sp = _add_subparser(sub, "objdump", "show headers and disassembly of a GEX1/GENO1 file",
                        "genesis objdump build/apps/hello.gx --count 8")
    sp.add_argument("file")
    sp.add_argument("--start", type=lambda x: int(x, 0),
                   help="first address to disassemble")
    sp.add_argument("--count", type=int, help="maximum number of instructions")
    sp.set_defaults(func=cmd_objdump)

    sp = _add_subparser(sub, "symtab", "export the symbol table of a GENO1 object",
                        "genesis symtab prog.geno --json")
    sp.add_argument("file")
    sp.add_argument("--json", action="store_true", help="print symbols as JSON")
    sp.set_defaults(func=cmd_symtab)

    sp = _add_subparser(sub, "trace", "run a GEX1 executable and print each instruction",
                        "genesis trace build/apps/hello.gx")
    sp.add_argument("file")
    sp.add_argument("--input")
    sp.add_argument("--script")
    sp.add_argument("--max-steps", type=int, default=5_000_000)
    sp.add_argument("--quiet", action="store_true")
    sp.set_defaults(func=cmd_trace)

    sp = _add_subparser(sub, "isa-doc", "generate ISA reference from spec/isa.json",
                        "genesis isa-doc -o build/isa_reference.md")
    sp.add_argument("-o", "--output")
    sp.set_defaults(func=cmd_isa_doc)

    sp = _add_subparser(sub, "fsck", "check a GENESIS disk or GFS1 image",
                        "genesis fsck build/genesis.img")
    sp.add_argument("image")
    sp.set_defaults(func=cmd_fsck)

    sp = sub.add_parser("mkfs", help="GFS1 filesystem tool (use: genesis mkfs --help)",
                        add_help=False)
    sp.add_argument("mkfs_args", nargs=argparse.REMAINDER)
    sp.set_defaults(func=cmd_mkfs)

    sp = _add_subparser(sub, "test", "run the automated test suite",
                        "genesis test --json build/test_results.json")
    sp.add_argument("--json", dest="output", help="write machine-readable results")
    sp.add_argument("--pattern", default="test_*.py")
    sp.add_argument("--fast", action="store_true", help="skip long GUI/3D integration tests")
    sp.add_argument("--list", dest="list_tests", action="store_true",
                    help="list discovered tests without running them")
    sp.add_argument("--no-build", action="store_true", help="do not rebuild a stale disk image")
    sp.add_argument("--failfast", action="store_true", help="stop after the first test failure")
    sp.add_argument("--filter", help="only run tests whose full name contains this text")
    sp.add_argument("--timeout", type=float, default=None,
                    help="timeout in seconds per test (0 = no timeout)")
    sp.set_defaults(func=cmd_test)

    sp = _add_subparser(sub, "clean", "remove Python caches and generated temporary files",
                        "genesis clean --dry-run")
    sp.add_argument("--dry-run", action="store_true", help="list targets without removing them")
    sp.set_defaults(func=cmd_clean)

    sp = _add_subparser(sub, "new", "create a new source file from a template",
                        "genesis new app demo --output apps/demo.gen")
    sp.add_argument("kind", choices=["app"])
    sp.add_argument("name")
    sp.add_argument("--output", help="target path (default: apps/<name>.gen)")
    sp.add_argument("--force", action="store_true", help="overwrite an existing file")
    sp.set_defaults(func=cmd_new)

    sp = _add_subparser(sub, "doctor", "check the local toolchain and build artifacts",
                        "genesis doctor --json")
    sp.add_argument("--json", action="store_true", help="print check results as JSON")
    sp.set_defaults(func=cmd_doctor)

    sp = _add_subparser(sub, "stats", "show source, test, docs and build statistics",
                        "genesis stats --json")
    sp.add_argument("--json", action="store_true", help="print statistics as JSON")
    sp.set_defaults(func=cmd_stats)
    return p


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv[1:] if argv is None else list(argv)
    if raw_argv and raw_argv[0] == "mkfs":
        sys.path.insert(0, str(ROOT))
        from tools.mkfs import main as mkfs_main
        return int(mkfs_main(raw_argv[1:], prog="genesis mkfs") or 0)
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
