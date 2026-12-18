# PROJECT GENESIS

GENESIS ist ein eigenständiges, vollständig selbst gebautes virtuelles Computerökosystem:
eigene 32-Bit-ISA, CPU-Emulator/VM, Assembler, Linker, Objekt- und Executable-Format,
Programmiersprache **Genesis**, Compiler, Standardbibliothek, Bootloader, Unikernel,
Dateisystem **GFS1**, Shell, Debugger, Profiler, Test-Runner und native Anwendungen.

Alles im Gast (Kernel, Shell, Dateisystemlogik, Apps, Grafik) läuft als **GENESIS-Maschincode
auf der eigenen VM**. Python ist nur die Host-Implementierung von VM, Werkzeugen und Build.

![GENESIS Desktop-Demo](build/desktop.png)

![3D-Software-Renderer](build/shapes.png)

## Schnellstart

Voraussetzungen: Python ≥ 3.10, keine Drittanbieter-Pakete.

```bash
# 1. Bootloader, Kernel, 8 Apps und bootfähiges Disketten-/Platten-Image bauen
python3 tools/build.py --opt 1

# 2. GENESIS im eigenen virtuellen Computer booten (interaktiv im Terminal)
python3 -m genesis boot build/genesis.img

# 3. Skriptgesteuerter Boot, z. B. Desktop-Demo rendern und Frame speichern
python3 -m genesis boot build/genesis.img \
  --input "run desktop.gx\nexit\n" --frame build/desktop.png

# 4. Automatisierte Tests (138 Tests; --fast überspringt die langen GUI-Frames)
python3 -m genesis test --json build/test_results.json

# 5. Benchmarks (ohne --with-gui schnell; mit GUI inkl. Desktop und 3D-Demo)
python3 tools/bench.py --json build/benchmarks.json --with-gui
```

Nützliche Shell-Befehle nach dem Boot: `help`, `ls`, `cat readme.txt`, `write`, `edit`,
`rm`, `mkdir`, `stat`, `run hello.gx|calc.gx|fib.gx|guess.gx|sort.gx|monitor.gx|desktop.gx|shapes.gx`,
`sh demo.sh`, `fsck`, `history`, `sysinfo`, `exit`.

Weitere Host-Werkzeuge:

```bash
python3 -m genesis compile apps/hello.gen -o build/hello.gex --app --asm
python3 -m genesis asm prog.asm -o prog.geno
python3 -m genesis link prog.geno -o prog.gex
python3 -m genesis disasm prog.gex --info
python3 -m genesis run prog.gex
python3 -m genesis debug prog.gex          # interaktiver Debugger
python3 -m genesis profile prog.gex --json build/profile.json
python3 -m genesis info build/genesis.img  # nur für GEX1/GENO1; fsck für Images
python3 -m genesis fsck build/genesis.img
python3 -m genesis isa-doc -o build/isa_reference.md
python3 tools/mkfs.py --help
```

## Was funktioniert (Stand 18.12.2026)

| Komponente | Status | Beleg |
|---|---|---|
| GENESIS-ISA (62 Einträge, 32 Bit, 16 Register) | implementiert, getestet | `spec/isa.json`, `genesis/isa.py`, 18 ISA-Tests |
| CPU/VM (4 MiB RAM, MMIO, Traps, CSRs, Atomics, Snapshots) | implementiert, getestet | `genesis/cpu.py`, 39 CPU/VM-Tests |
| Assembler/Disassembler | implementiert, getestet | `genesis/asm.py`, `genesis/disasm.py` |
| Linker + GENO1/GEX1-Formate | implementiert, getestet | `genesis/linker.py`, `genesis/formats.py` |
| Sprache Genesis + Compiler | implementiert (Kern), getestet | `genesis/lang/`, 23 Compiler-Tests |
| Standardbibliothek (`std`, `gfx`) | implementiert (Teilmenge), getestet | `lib/std.gen`, `lib/gfx.gen` |
| Bootloader | implementiert, getestet inkl. Fehlerfälle | `os/boot.asm` (435 B), `tests/test_boot.py` |
| Kernel (Unikernel) + Recovery-Shell | implementiert, getestet | `os/kernel.gen`, `os/shell.gen` |
| GFS1-Dateisystem + fsck/mkfs | implementiert, getestet | `os/fs.gen`, `tools/mkfs.py`, 19 FS-Tests |
| Shell + 8 native Apps | implementiert, getestet | `os/shell.gen`, `apps/` |
| GUI/Framebuffer + Desktop-Demo + 3D-Demo | Demo implementiert, getestet | `lib/gfx.gen`, `apps/desktop.gen`, `apps/shapes.gen` |
| Debugger, Profiler, Test-Runner, Benchmarks | implementiert, getestet | `genesis/debug.py`, `tools/test_runner.py`, `tools/bench.py` |
| Prozesse/Threads/Scheduler/MMU | **nicht implementiert** | nur Entwurf in `KERNEL_DESIGN.md` |
| Netzwerk, Paketverwaltung, IDE, DB, Hardware-Verilog | **nicht implementiert** | Entwürfe in `NETWORK_DESIGN.md`, `ROADMAP.md` |
| Self-Hosting-Compiler | **nicht implementiert** | erreicht Stage 0/1, nicht Stage 2–5 |

Details, Einschränkungen und offene Punkte stehen in [FINAL_REPORT.md](FINAL_REPORT.md),
[LIMITATIONS.md](LIMITATIONS.md) und [project_state.json](project_state.json).

## Projektstruktur

```
genesis/            Host-Paket: isa, cpu, asm, linker, formats, disasm, debug, png, CLI
genesis/lang/       Lexer, Parser, AST, Sema, Optimizer, Codegen, Compiler-Treiber
lib/                Gast-Standardbibliothek std.gen und Grafikbibliothek gfx.gen
os/                 boot.asm, kernel.gen, fs.gen, shell.gen (laufen auf GENESIS)
apps/               8 native Anwendungen in Genesis
spec/isa.json       maschinenlesbare ISA-Wahrheitsquelle
tools/              build.py, mkfs.py, test_runner.py, bench.py
tests/              138 unittest-Tests (Unit, Integration, Fuzzing, Boot, GUI, CLI)
build/              erzeugte Artefakte: genesis.img, kernel.gex, apps/*.gx, PNGs, JSON-Berichte
```

## Dokumentation

Pflichtdokumente: [MISSION](MISSION.md), [PROJECT_STATE](PROJECT_STATE.md), [ARCHITECTURE](ARCHITECTURE.md),
[CPU_SPECIFICATION](CPU_SPECIFICATION.md), [ISA_SPECIFICATION](ISA_SPECIFICATION.md),
[LANGUAGE_SPECIFICATION](LANGUAGE_SPECIFICATION.md), [COMPILER_DESIGN](COMPILER_DESIGN.md),
[KERNEL_DESIGN](KERNEL_DESIGN.md), [FILESYSTEM_SPECIFICATION](FILESYSTEM_SPECIFICATION.md),
[ABI_SPECIFICATION](ABI_SPECIFICATION.md), [OBJECT_FORMAT](OBJECT_FORMAT.md), [MEMORY_MODEL](MEMORY_MODEL.md),
[SECURITY_MODEL](SECURITY_MODEL.md), [NETWORK_DESIGN](NETWORK_DESIGN.md), [GRAPHICS_DESIGN](GRAPHICS_DESIGN.md),
[RESEARCH](RESEARCH.md), [SOURCES](SOURCES.md), [HYPOTHESES](HYPOTHESES.md), [EXPERIMENTS](EXPERIMENTS.md),
[BENCHMARKS](BENCHMARKS.md), [TEST_RESULTS](TEST_RESULTS.md), [DECISIONS](DECISIONS.md), [ERRORS](ERRORS.md),
[FAILED_APPROACHES](FAILED_APPROACHES.md), [TECHNICAL_DEBT](TECHNICAL_DEBT.md), [LIMITATIONS](LIMITATIONS.md),
[CHANGELOG](CHANGELOG.md), [ROADMAP](ROADMAP.md), [NEXT_STEPS](NEXT_STEPS.md), [FINAL_REPORT](FINAL_REPORT.md),
[USER_GUIDE](USER_GUIDE.md), [DEVELOPER_GUIDE](DEVELOPER_GUIDE.md).
Maschinenlesbarer Zustand: [project_state.json](project_state.json).
