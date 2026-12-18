#!/usr/bin/env python3
"""Reproducible benchmark suite for the GENESIS ecosystem.

All values are measured on this host at run time; nothing is hardcoded.
Usage: python3 tools/bench.py [--json build/benchmarks.json] [--with-gui]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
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
            rows.append({
                "opt": opt, "compile_ms": wall * 1000.0,
                "code_size": exe.code_size, "data_size": exe.data_size,
                "total_size": len(exe.to_bytes()),
                "folded": res.opt_stats.folded_expressions,
                "branches_removed": res.opt_stats.eliminated_branches,
            })
        base = rows[0]
        for row in rows:
            row["size_delta_pct_vs_opt0"] = round((row["total_size"] - base["total_size"]) / base["total_size"] * 100, 2)
        out[name] = rows
    return out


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
    args = parser.parse_args(argv)

    disk_path = ROOT / "build" / "genesis.img"
    if not disk_path.is_file():
        from tools.build import build
        build(opt=1, verbose=False)
    disk = disk_path.read_bytes()

    data = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": {"python": sys.version.split()[0], "platform": sys.platform},
        "build_image_sha256": __import__("hashlib").sha256(disk).hexdigest(),
        "cpu_interpretation": bench_cpu(),
        "compiler": bench_compiler(["fib", "sort", "desktop", "shapes"]),
        "filesystem_gfs1": bench_fs(),
        "debug_profiler": bench_debug(),
        "boot": bench_boot(disk),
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
                    summary = ", ".join(f"O{r['opt']}: {r['total_size']} B / {r['compile_ms']:.1f} ms" for r in rows)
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
