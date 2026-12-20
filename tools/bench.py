#!/usr/bin/env python3
"""Reproducible benchmark suite for the GENESIS ecosystem.

All values are measured on this host at run time; nothing is hardcoded.
Usage: python3 tools/bench.py [--json build/benchmarks.json] [--with-gui]
       python3 tools/bench.py --ir-only [--ir-backend auto|stack|ir] [--ir-opt 2|3] [--ir-json DATEI]
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from genesis.asm import Assembler
from genesis.linker import link_objects
from genesis.cpu import Machine
from genesis.lang import Compiler
from genesis.debug import profile_executable
from tools.mkfs import GFSImage


def timed(fn):
    t0 = time.perf_counter()
    value = fn()
    return value, time.perf_counter() - t0


def bench_cpu(n: int = 200_000, repeats: int = 3) -> dict:
    src = f"""
    .global _start
    .text
    _start:
      movi t0, 0
      li t1, {n}
    loop:
      addi t0, t0, 1
      bne t0, t1, loop
      exit zero
    """
    obj = Assembler().assemble(src, "cpu_bench.asm")
    exe = link_objects([obj], entry="_start")
    data = exe.to_bytes()
    runs = []
    for _ in range(repeats):
        m = Machine(deterministic=True)
        m.load_executable(data)
        _, wall = timed(lambda: m.run(4_000_000))
        assert m.exit_code == 0, "cpu benchmark failed"
        runs.append({"wall_s": wall, "steps": m.retired, "cycles": m.cycles,
                     "steps_per_s": m.retired / wall, "mcycles_per_s": m.cycles / wall / 1e6})
    best = max(runs, key=lambda r: r["steps_per_s"])
    return {
        "iterations": n,
        "runs": runs,
        "best_steps_per_s": best["steps_per_s"],
        "best_mcycles_per_s": best["mcycles_per_s"],
        "median_wall_s": statistics.median(r["wall_s"] for r in runs),
        "steps": best["steps"],
        "cycles": best["cycles"],
        "cycles_per_instruction": best["cycles"] / best["steps"],
    }


def bench_compiler(apps: list[str], levels: tuple[int, ...] = (0, 1, 2, 3)) -> dict:
    out = {}
    for name in apps:
        path = ROOT / "apps" / f"{name}.gen"
        src = path.read_text(encoding="utf-8")
        rows = []
        for opt in levels:
            res, wall = timed(lambda: Compiler(opt_level=opt).compile_source(
                src, f"apps/{name}.gen", load_addr=0x300000, entry_symbol="fn_main"))
            exe = res.executable
            ir_stats = res.ir_stats
            regalloc = res.regalloc_stats
            rows.append({
                "opt": opt, "backend": res.backend, "compile_ms": wall * 1000.0,
                "code_size": exe.code_size, "data_size": exe.data_size,
                "total_size": len(exe.to_bytes()),
                "folded": res.opt_stats.folded_expressions,
                "branches_removed": res.opt_stats.eliminated_branches,
                "ir_functions": ir_stats.functions if ir_stats else 0,
                "ir_blocks": ir_stats.blocks if ir_stats else 0,
                "cfg_edges": ir_stats.cfg_edges if ir_stats else 0,
                "ir_instructions": ir_stats.instructions if ir_stats else 0,
                "ir_calls": ir_stats.calls if ir_stats else 0,
                "virtual_registers": regalloc.virtual_registers if regalloc else 0,
                "spilled": regalloc.spilled if regalloc else 0,
                "forced_spills": regalloc.forced_spills if regalloc else 0,
                "pressure_spills": regalloc.pressure_spills if regalloc else 0,
                "spill_slots": regalloc.spill_slots if regalloc else 0,
                "ir_opt": asdict(res.ir_opt_stats) if res.ir_opt_stats else None,
            })
        base = rows[0]
        for row in rows:
            row["size_delta_pct_vs_opt0"] = round((row["total_size"] - base["total_size"]) / base["total_size"] * 100, 2)
        out[name] = rows
    return out


def bench_ir_execution(apps: tuple[str, ...] = ("fib", "sort", "desktop", "shapes"),
                       opt: int = 2, backend: str = "auto",
                       max_steps: int = 60_000_000) -> dict:
    """Compile and execute apps on the VM; returns backend and per-app rows.

    Rows add backend, spill and IR-optimizer fields to the historical
    build/ir_before.json schema; the full-suite build/benchmarks.json does not
    include this section.
    """
    rows = {}
    for name in apps:
        path = ROOT / "apps" / f"{name}.gen"
        src = path.read_text(encoding="utf-8")
        res, compile_wall = timed(lambda: Compiler(opt_level=opt, backend=backend).compile_source(
            src, f"apps/{name}.gen", load_addr=0x300000, entry_symbol="fn_main"))
        exe = res.executable
        m = Machine(deterministic=True)
        m.load_executable(exe.to_bytes())
        def go():
            m.run(max_steps)
        _, wall = timed(go)
        output = m.output if isinstance(m.output, (bytes, bytearray)) else str(m.output).encode("utf-8")
        rows[name] = {
            "app": name, "opt": opt, "backend": res.backend,
            "code_size": exe.code_size, "data_size": exe.data_size,
            "total_size": len(exe.to_bytes()),
            "compile_ms": compile_wall * 1000.0,
            "retired": m.retired, "cycles": m.cycles, "wall_s": wall,
            "exit": m.exit_code, "stop": stop_kind(m), "fault": m.fault,
            "frames": m.frame_count,
            "out_len": len(output),
            "out_sha256": hashlib.sha256(bytes(output)).hexdigest(),
            "spilled": res.regalloc_stats.spilled if res.regalloc_stats else 0,
            "forced_spills": res.regalloc_stats.forced_spills if res.regalloc_stats else 0,
            "pressure_spills": res.regalloc_stats.pressure_spills if res.regalloc_stats else 0,
            "ir_opt": asdict(res.ir_opt_stats) if res.ir_opt_stats else None,
        }
    result_backend = next(iter(rows.values()))["backend"] if rows else backend
    return {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "opt": opt,
        "backend": result_backend,
        "rows": rows,
    }


def bench_fs() -> dict:
    payload = bytes((i * 131 + 17) & 0xFF for i in range(128 * 1024))
    img = GFSImage()
    ino, t_write = timed(lambda: img.add_file("bench.bin", payload))
    read, t_read = timed(lambda: img.read_file("bench.bin"))
    assert read == payload
    code, t_fsck = timed(lambda: img.fsck(quiet=True))
    assert code == 0
    _, t_delete = timed(lambda: img.delete("bench.bin"))
    t0 = time.perf_counter()
    for i in range(40):
        img.add_file(f"small_{i:02d}.txt", f"payload {i}".encode() * 8)
    t_small = time.perf_counter() - t0
    t0 = time.perf_counter()
    for i in range(40):
        img.read_file(f"small_{i:02d}.txt")
    t_small_read = time.perf_counter() - t0
    assert img.fsck(quiet=True) == 0
    mib = len(payload) / (1024 * 1024)
    return {
        "file_bytes": len(payload),
        "write_mib_s": mib / t_write,
        "read_mib_s": mib / t_read,
        "write_ms": t_write * 1000.0,
        "read_ms": t_read * 1000.0,
        "delete_ms": t_delete * 1000.0,
        "fsck_ms": t_fsck * 1000.0,
        "small_files_create_per_s": 40 / t_small,
        "small_files_read_per_s": 40 / t_small_read,
        "inode": ino,
    }


def stop_kind(m: Machine) -> str:
    return getattr(m.stop_reason, "kind", str(m.stop_reason))


def bench_boot(disk: bytes) -> dict:
    results = {}
    for label, script in (("boot_to_shell_exit", "exit\n"),
                          ("boot_and_run_fib", "run fib.gx\nexit\n")):
        m = Machine(disk=disk, deterministic=True)
        m.feed(script)

        def go():
            m.boot_disk(disk)
            m.run(40_000_000)

        _, wall = timed(go)
        results[label] = {
            "wall_s": wall, "cycles": m.cycles, "retired": m.retired,
            "mcycles_per_s": m.cycles / wall / 1e6,
            "exit_code": m.exit_code, "stop": stop_kind(m),
            "output_bytes": len(m.output),
        }
    return results


def bench_scheduler(disk: bytes, repeats: int = 3) -> dict:
    """Run two spawned fib.gx processes under the round-robin scheduler and
    read the scheduler counters from the guest's sysinfo output."""
    script = "spawn fib.gx\nspawn fib.gx\nwait\nsysinfo\nexit\n"
    runs = []
    for _ in range(repeats):
        m = Machine(disk=disk, deterministic=True)
        m.feed(script)

        def go():
            m.boot_disk(disk)
            m.run(80_000_000)

        _, wall = timed(go)
        out = m.output_text()
        assert m.exit_code == 0, "scheduler benchmark failed"
        switches = int(re.search(r"context switches: (\d+)", out).group(1))
        irqs = int(re.search(r"timer IRQs: (\d+)", out).group(1))
        yields = int(re.search(r"yields: (\d+)", out).group(1))
        runs.append({
            "wall_s": wall, "cycles": m.cycles, "retired": m.retired,
            "context_switches": switches, "timer_irqs": irqs, "yields": yields,
            "programs_completed": out.count("[program returned 25]"),
            "cycles_per_switch": m.cycles / switches if switches else None,
            "stop": stop_kind(m), "exit_code": m.exit_code,
        })
    first = runs[0]
    return {
        "script": script,
        "runs": runs,
        "median_wall_s": statistics.median(r["wall_s"] for r in runs),
        "context_switches": first["context_switches"],
        "timer_irqs": first["timer_irqs"],
        "yields": first["yields"],
        "programs_completed": first["programs_completed"],
        "cycles_per_switch": first["cycles_per_switch"],
        "quantum_timer_ticks": 2000,
        "priorities": "0 high (1000), 1 normal (2000), 2 low (4000) ticks",
    }


def bench_gui(disk: bytes) -> dict:
    results = {}
    for app, limit in (("desktop.gx", 60_000_000), ("shapes.gx", 90_000_000)):
        m = Machine(disk=disk, deterministic=True)
        m.feed(f"run {app}\nexit\n")

        def go():
            m.boot_disk(disk)
            m.run(limit)

        _, wall = timed(go)
        results[app] = {
            "wall_s": wall, "cycles": m.cycles, "retired": m.retired,
            "frames": m.frame_count,
            "fps_wall": m.frame_count / wall if wall else 0.0,
            "cycles_per_frame": m.cycles / m.frame_count if m.frame_count else None,
            "exit_code": m.exit_code, "stop": stop_kind(m),
        }
    return results


def bench_debug() -> dict:
    fib = (ROOT / "build" / "apps" / "fib.gx").read_bytes()
    result, wall = timed(lambda: profile_executable(fib, max_steps=5_000_000))
    top = sorted(result["opcodes"].items(), key=lambda kv: -kv[1])[:8]
    return {
        "program": "build/apps/fib.gx",
        "wall_s": wall,
        "steps": result["steps"],
        "exit_code": result["exit_code"],
        "steps_per_s": result["steps"] / wall,
        "top_opcodes": top,
        "categories": result["categories"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GENESIS benchmark suite")
    parser.add_argument("--json", help="write benchmark results as JSON")
    parser.add_argument("--with-gui", action="store_true", help="include long desktop/3D frame benchmarks")
    parser.add_argument("--ir-only", action="store_true", help="only run the IR/stack app execution benchmark")
    parser.add_argument("--ir-backend", choices=["auto", "stack", "ir"], default="auto",
                        help="compiler backend for --ir-only (default: auto -> IR at O2/O3)")
    parser.add_argument("--ir-opt", type=int, choices=[2, 3], default=2,
                        help="optimization level for --ir-only (default: 2)")
    parser.add_argument("--ir-json", help="write IR/stack app execution benchmark JSON")
    args = parser.parse_args(argv)

    if args.ir_only:
        result = bench_ir_execution(opt=args.ir_opt, backend=args.ir_backend)
        print("== ir_execution ==")
        for app, row in result["rows"].items():
            opt_extra = ""
            if row["ir_opt"]:
                opt_extra = f", ir_opt_folded={row['ir_opt']['folded']}, ir_opt_rounds={row['ir_opt']['rounds']}"
            print(f"  {app} [O{row['opt']} {row['backend']}]: size={row['total_size']} B, retired={row['retired']}, "
                  f"cycles={row['cycles']}, wall={row['wall_s']:.3f} s, exit={row['exit']}, "
                  f"stop={row['stop']}, frames={row['frames']}, out_len={row['out_len']}{opt_extra}")
        if args.ir_json:
            out = Path(args.ir_json)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            print(f"wrote {out}")
        return 0

    disk_path = ROOT / "build" / "genesis.img"
    if not disk_path.is_file():
        from tools.build import build
        build(opt=1, verbose=False)
    disk = disk_path.read_bytes()

    data = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": {"python": sys.version.split()[0], "platform": sys.platform},
        "build_image_sha256": hashlib.sha256(disk).hexdigest(),
        "cpu_interpretation": bench_cpu(),
        "compiler": bench_compiler(["fib", "sort", "desktop", "shapes"]),
        "filesystem_gfs1": bench_fs(),
        "debug_profiler": bench_debug(),
        "boot": bench_boot(disk),
        "scheduler": bench_scheduler(disk),
    }
    if args.with_gui:
        data["gui"] = bench_gui(disk)

    for section, value in data.items():
        if isinstance(value, dict):
            print(f"== {section} ==")
            if section == "cpu_interpretation":
                print(f"  {value['best_steps_per_s']/1e6:.2f} M instr/s, "
                      f"{value['best_mcycles_per_s']:.2f} M cycles/s (host wall), "
                      f"median {value['median_wall_s']*1000:.1f} ms, steps={value['steps']}")
            elif section == "compiler":
                for app, rows in value.items():
                    summary = ", ".join(f"O{r['opt']}[{r['backend']}]: {r['total_size']} B / {r['compile_ms']:.1f} ms" for r in rows)
                    print(f"  {app}: {summary}")
            elif section == "filesystem_gfs1":
                print(f"  write {value['write_mib_s']:.2f} MiB/s, read {value['read_mib_s']:.2f} MiB/s, "
                      f"fsck {value['fsck_ms']:.2f} ms, small create {value['small_files_create_per_s']:.0f}/s")
            elif section == "debug_profiler":
                print(f"  {value['steps']} steps in {value['wall_s']:.3f}s = {value['steps_per_s']/1e6:.2f} M steps/s; "
                      f"top: {value['top_opcodes'][:4]}")
            elif section == "boot":
                for k, v in value.items():
                    print(f"  {k}: {v['wall_s']:.2f}s, {v['cycles']/1e6:.2f} M cycles, {v['mcycles_per_s']:.2f} M cycles/s")
            elif section == "scheduler":
                print(f"  {value['script']!r}: {value['programs_completed']} programs, "
                      f"{value['context_switches']} switches, {value['timer_irqs']} timer IRQs, "
                      f"{value['yields']} yields, median {value['median_wall_s']:.3f}s, "
                      f"cycles/switch={value['cycles_per_switch']:.0f}")
            elif section == "gui":
                for k, v in value.items():
                    print(f"  {k}: {v['frames']} frames, {v['wall_s']:.1f}s, {v['fps_wall']:.3f} fps, "
                          f"{v['cycles']/1e6:.1f} M cycles")

    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
