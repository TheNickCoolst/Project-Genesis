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
# optional: zwei Builds vergleichen und identischen SHA256 prüfen
python3 tools/build.py --opt 1 --check-reproducible

# 2. GENESIS im eigenen virtuellen Computer booten (interaktiv im Terminal)
python3 -m genesis boot build/genesis.img

# 3. Skriptgesteuerter Boot, z. B. Desktop-Demo rendern und Frame speichern
python3 -m genesis boot build/genesis.img \
  --input "run desktop.gx\nexit\n" --frame build/desktop.png

# 4. Automatisierte Tests (248 Tests; --fast überspringt die langen GUI-Frames)
python3 -m genesis test --json build/test_results.json

# 5. Benchmarks (ohne --with-gui schnell; mit GUI inkl. Desktop und 3D-Demo)
python3 tools/bench.py --json build/benchmarks.json --with-gui
python3 tools/bench.py --ir-only --ir-opt 2 --ir-json build/ir_o2.json   # O2-Baseline
python3 tools/bench.py --ir-only --ir-opt 3 --ir-json build/ir_o3.json   # O3 gegen O2 (BENCHMARKS.md Abschnitt 5)
```

Nützliche Shell-Befehle nach dem Boot: `help`, `ls`, `cat readme.txt [datei2 …]`, `write`,
`touch`, `cp`, `mv`, `edit`, `rm`, `mkdir`, `stat`,
`run hello.gx|calc.gx|fib.gx|guess.gx|sort.gx|monitor.gx|desktop.gx|shapes.gx`,
`spawn <app.gx>`, `wait [pid]`, `ps`, `prio <pid> <0..2>`, `limit <pid> <n>`,
`kill <pid> [sig]`, `wc`, `head`, `tail`, `grep [-n|-c|-v]`, `calc`, `sleep`, `sh demo.sh`, `fsck`,
`history`, `sysinfo`, `exit`.
Apps laufen im User-Modus in eigenen 256-KiB-Slots; die Shell ist PID 0 und der
Prioritäts-Round-Robin-Scheduler präemptiert User-Prozesse per Timer (Quantum 1000/2000/4000
Timer-Ticks für Priorität 0/1/2; Zeitlimit in Quanten, Timeout mit Exit 124; IPC-FIFO mit
4 Nachrichten und blockierendem `RECV_WAIT`; Signale per `kill`/`SYS_KILL`).
Vor jeder Slot-Wiederverwendung wird der Slot vollständig genullt; `SCRATCH` wird bei
jedem Prozesswechsel genullt.

Weitere Host-Werkzeuge:

```bash
python3 -m genesis compile apps/hello.gen -o build/hello.gex --app --asm
python3 -m genesis compile prog.gen -o prog.gex --opt 3 --backend ir
python3 -m genesis asm prog.asm -o prog.geno
python3 -m genesis link prog.geno -o prog.gex
python3 -m genesis disasm prog.gex --info
python3 -m genesis run prog.gex
python3 -m genesis debug prog.gex          # interaktiver Debugger (p ADDR WORD patcht RAM)
python3 -m genesis profile prog.gex --json build/profile.json  # opcodes + PC hotspots
python3 -m genesis info build/genesis.img  # GEX1/GENO1/GFS1/Disk-Image
python3 -m genesis fsck build/genesis.img
python3 -m genesis doctor                  # toolchain and build artifacts check
python3 -m genesis stats --json            # source, test and build statistics
python3 -m genesis clean --dry-run         # show cache/temp cleanup targets
python3 -m genesis new app demo --output /tmp/demo.gen  # app template
python3 -m genesis trace build/apps/hello.gx  # instruction execution trace
python3 -m genesis objdump build/apps/hello.gx --count 8  # headers and disassembly
python3 -m genesis symtab prog.geno --json  # symbol table of a GENO1 object
python3 -m genesis compile apps/hello.gen -o /tmp/hello.gex --json  # compile result as JSON
python3 -m genesis test --list --filter desktop  # filter tests by name
python3 -m genesis test --timeout 60 --pattern test_cli.py  # per-test timeout
python3 -m genesis isa-doc -o build/isa_reference.md
python3 tools/mkfs.py --help
```

## Was funktioniert (Stand 20.12.2026)

| Komponente | Status | Beleg |
|---|---|---|
| GENESIS-ISA (62 Einträge, 32 Bit, 16 Register, 11 CSRs, 13 Exception-Codes) | implementiert, getestet | `spec/isa.json`, `genesis/isa.py`, 29 ISA-Tests |
| CPU/VM (4 MiB RAM, MMIO, Traps, CSRs, Atomics, Snapshots, User-Fenster, Kontext-Hardware, Timer-IRQ) | implementiert, getestet | `genesis/cpu.py`, 50 CPU/VM-Tests |
| Assembler/Disassembler, `objdump`/`symtab` | implementiert, getestet | `genesis/asm.py`, `genesis/disasm.py`, `genesis/__main__.py` |
| Linker + GENO1/GEX1-Formate | implementiert, getestet | `genesis/linker.py`, `genesis/formats.py` |
| Sprache Genesis + Compiler (inkl. IR/CFG + lineare Regalloc ab O2, IR-Optimierer ab O3, System-Builtins) | implementiert (Kern), getestet | `genesis/lang/`, 49 Compiler-Tests |
| Standardbibliothek (`std`, `gfx`) | implementiert (Teilmenge), getestet | `lib/std.gen`, `lib/gfx.gen` |
| Bootloader | implementiert, getestet inkl. Fehlerfälle | `os/boot.asm` (435 B), `tests/test_boot.py` |
| Kernel (Unikernel mit User-Mode) + Recovery-Shell | implementiert, getestet | `os/kernel.gen`, `os/proc.gen`, `os/shell.gen` |
| Prozessverwaltung + Syscall-ABI + Scheduler | implementiert, getestet (8 PIDs, 7 User-Slots, 3 Prioritäten mit Quantum 1000/2000/4000 Timer-Ticks, Timer-Präemption, Zeitlimits in Quanten (Exit 124), `spawn`/`wait`/`ps`/`prio`/`limit`, Slot-Nullung bei Wiederverwendung, Syscalls 0–18 inkl. Datei-fds, `BRK` und IPC-Mailboxen) | `os/proc.gen`, `ABI_SPECIFICATION.md`, Boot-Tests |
| IPC, Signale, Zeitlimits | implementiert, getestet (FIFO-Warteschlange mit 4 Nachrichten à 32 Wörtern pro Prozess, `SEND`/`RECV` nicht blockierend, `RECV_WAIT` blockierend; `KILL`/Shell `kill` mit Signalen 1..31, Exit `128+sig`; Shell-Limit in Timer-Quanten, Timeout mit Exit 124) | `os/proc.gen`, `os/shell.gen`, `lib/std.gen`, Boot-Tests |
| Dateisyscalls + Heap | teilweise implementiert, getestet (`OPEN`/`READ`/`CLOSE`/`WRITE` auf Root-Wortdateien, 4 fds/Prozess, 1 Writer global; Heap `heap_alloc`/`heap_free` mit 8-Byte-Header, First-Fit-Frei-Liste und `SYS_BRK`-Wachstum, genullte Nutzdaten; kein `realloc`, kein Paging) | `os/proc.gen`, `lib/std.gen`, `ABI_SPECIFICATION.md`, Boot-Tests |
| Speicherisolation | Base-and-Bound-Fenster 256 KiB/Slot, MMIO-Sperre, getrennte Stacks, privilegierte Instruktionen/CSRs, Slot-Nullung bei Wiederverwendung, `SCRATCH` beim Wechsel genullt; keine MMU/Paging | `genesis/cpu.py`, `tests/test_cpu.py`, Boot-Tests |
| GFS1-Dateisystem + fsck/mkfs | implementiert, getestet | `os/fs.gen`, `tools/mkfs.py`, 22 FS-Tests |
| Shell (31 Befehle) + 8 native Apps im User-Modus | implementiert, getestet | `os/shell.gen`, `apps/` |
| GUI/Framebuffer + Desktop-Demo + 3D-Demo | Demo implementiert, getestet | `lib/gfx.gen`, `apps/desktop.gen`, `apps/shapes.gen` |
| Debugger, Profiler, Test-Runner (`--filter`), `doctor`/`stats`, Benchmarks | implementiert, getestet | `genesis/debug.py`, `genesis/__main__.py`, `tools/test_runner.py`, `tools/bench.py` |
| Threads, MLFQ/Fairness, MMU/Paging, Heap-Koaleszenz/`realloc` | **nicht implementiert** | Entwürfe in `KERNEL_DESIGN.md`, `ROADMAP.md` |
| Netzwerk, Paketverwaltung, IDE, DB, Hardware-Verilog | **nicht implementiert** | Entwürfe in `NETWORK_DESIGN.md`, `ROADMAP.md` |
| Self-Hosting-Compiler | **nicht implementiert** | erreicht Stage 0/1, nicht Stage 2–5 |

Details, Einschränkungen und offene Punkte stehen in [FINAL_REPORT.md](FINAL_REPORT.md),
[LIMITATIONS.md](LIMITATIONS.md) und [project_state.json](project_state.json).

## Ideen-Backlog

- `IDEAS_500.md` enthält 500 nummerierte Ideen in 25 Gruppen (Stand 21.12.2026).
  Davon umgesetzt: 12 Ideen (Shell-Werkzeuge `wc`, `head`, `tail`, `grep` mit `-n`/`-c`,
  `rm`/`touch` mit mehreren Argumenten, `calc`, `sleep`); die übrigen Punkte sind offen.

## Projektstruktur

```
genesis/            Host-Paket: isa, cpu, asm, linker, formats, disasm, debug, png, CLI
genesis/lang/       Lexer, Parser, AST, Sema, Optimizer, IR/CFG, Regalloc, Codegen, Compiler-Treiber
lib/                Gast-Standardbibliothek std.gen und Grafikbibliothek gfx.gen
os/                 boot.asm, kernel.gen, proc.gen, fs.gen, shell.gen (laufen auf GENESIS)
apps/               8 native Anwendungen in Genesis
spec/isa.json       maschinenlesbare ISA-Wahrheitsquelle
tools/              build.py, mkfs.py, package.py, coverage.py, test_runner.py, bench.py, sync_doc_counts.py
tests/              248 unittest-Tests (Unit, Integration, Isolation/Syscall/Scheduler/Prioritäten/Zeitlimits/IPC/Signale/Heap-free, Datei-Syscalls, Fuzzing, IR-Differential/O3, Boot, GUI, CLI, Runner)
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
[USER_GUIDE](USER_GUIDE.md), [DEVELOPER_GUIDE](DEVELOPER_GUIDE.md),
[REGRESSION_TESTS](REGRESSION_TESTS.md), [SPRINT_100](SPRINT_100.md).
Maschinenlesbarer Zustand: [project_state.json](project_state.json).
