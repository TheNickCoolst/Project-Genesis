# PROJEKTZUSTAND (menschenlesbar)

Maschinenlesbare Fassung: `project_state.json`. Stand: **20.12.2026**, Version 0.1.0.
Arbeitsbranch `freebuff/01eb983c48590307f5fbc2ee`; alle Änderungen sind uncommittet,
nichts wurde gepusht.

## Letzte funktionierende Version

- Build: `build/genesis.img`, 1.310.720 Byte, SHA256
  `422d86aa39c53c87a7dfd4706de0d8c65fb96cfe3bc91b7c6ed1300539b4b08e` (`opt_level 1`).
- Kernel: 123.232 Byte (Code 74.684, Daten 48.512), Entry `0x00010000`.
- Bootloader: 435 Byte (Limit 512). Apps: 8 (Inodes 6–13), Root: 12 Dateien, GFS1 fsck clean.
- Tests: **176/176 bestanden**, 0 fehlgeschlagen, 0 Fehler, 0 übersprungen,
  323,439 s im vollständigen Lauf inkl. Auto-Rebuild (`build/test_results.json`,
  20.12.2026, Summe der Einzeltests 323,433 s; Host-Last/Timerprüfung/Slot-Scan schwanken).
- Fast-Lauf: **174 bestanden, 2 übersprungen** (GUI/3D), 163,132 s
  (`build/test_results_fast.json`, 20.12.2026).
- Benchmarks: `build/benchmarks.json` (Vollsuite, Messstand 18.12.2026: CPU 0,514
  Mio. Inst./s, Boot 1,383 s, Desktop 24,57 s/Frame, Shapes 47,49 s/6 Frames,
  GFS-Host-Write 484 MiB/s); IR-Vorher/Nachher in `build/ir_before.json`/
  `build/ir_after.json` (`BENCHMARKS.md` Abschnitt 4). Compiler/IR (19.12.2026):
  `build/compiler_bench.json`, `build/ir_o2.json`, `build/ir_o3.json` (O3 gegen O2:
  Größe −0,53 bis −1,05 %, dynamische Instruktionen −0,24 bis −1,44 %). **Nach den
  User-Mode-/Scheduler-Änderungen und die Review-Härtung (20.12.2026) wurde kein
  Benchmark neu gemessen**;
  die alten Messstände bleiben datierte Vergleichsbasis, es gibt keine neuen
  Performance-Behauptungen und keine Scheduler-/Kontextwechsel-Benchmarks.
- Screenshots: `build/desktop.png`, `build/shapes.png` (Gast-Framebuffer).
- Letzter Commit: siehe `git log -1`.

## Abgeschlossen (implementiert + getestet)

- **User-Mode-Erzwingung (20.12.2026):** Base-and-Bound-Fenster virtuell
  `0x00300000`–`0x0033FFFF` (256 KiB) auf 7 physischen Slots ab `0x00100000`; MMIO und
  Kernel-RAM gesperrt, Framebuffer `0x20000000` gemeinsam beschreibbar; User-`csrr` nur
  `STATUS`/`SCRATCH`/`CYCLE`, User-`csrw` nur `SCRATCH`; `halt`/`exit`/`iret`/`wfi`
  privilegiert; neue CSRs `UBASE/USIZE/TIMECMP/KSP/CTXPTR`; 16-Wort-Kontext-Hardware
  und Trap-Stack; LR/SC-Reservierung wird bei Trap/Kontextwechsel gelöscht.
- **Syscall-ABI + Prozessverwaltung (20.12.2026):** `a7`=Nummer, `a0..a3`=Argumente,
  `a0`=Ergebnis; 11 Aufrufe 0–10 (`YIELD`, `EXIT`, `PUTC`, `GETC`, `TICKS`, `RANDOM`,
  `GETPID`, `GFX_FLUSH`, `GFX_INFO`, `WRITE(fd,ptr,words)`, `TIMER_HI`); Fehler `-1`
  unbekannt, `-2` Pointer, `-3` fd; Pointerprüfung auf Ausrichtung/Fenster/Überlauf.
  `os/proc.gen`: 8 PCBs (PID 0 Shell, 1..7 User), Loader validiert GEX1/FNV im
  Staging `0x80000` und kopiert Payload in den Slot (`USER_IMAGE_MAX=0x2F000`),
  Trampolin `0x330000`, User-Stack `0x33FFF0`; Fault-Recovery pro User-Prozess
  (Exit `128+cause`, Fault-PC/-Ursache im PCB, Shell wird geweckt), Kernel-Fault (auch
  im Trap-Handler, erkannt am gesicherten vorherigen Modus) panikt mit `exit(1)` und
  druckt `EPC`.
- **Review-Härtung Slot/SCRATCH (20.12.2026):** Vor jeder Wiederverwendung wird der
  gesamte 256-KiB-Slot per `proc_zero_slot` genullt (Erstnutzung auf initial genulltem
  RAM); `SCRATCH` wird bei jedem Prozesswechsel und in `proc_init` genullt; tote Helfer
  (`proc_mark_ready`, `proc_any_user_active`) entfernt.
- **Round-Robin-Scheduler (20.12.2026):** Quantum 2000 Timer-Ticks, Timer-IRQ
  `EXC_TIMER=12`; `TIMECMP = ticks() + quantum` nutzt dieselbe Uhrbasis wie die
  CPU-Timerprüfung (deterministisch Zyklen, sonst Host-Mikrosekunden); User-Prozesse
  präemptiv, Shell (PID 0) mit IE aus und `SYS_YIELD` beim Warten; ringförmige Auswahl
  ab `current+1`; Zähler für Context-Switches, Timer-IRQs, Yields, Faults.
- **Shell/Stdlib (20.12.2026):** 22 Befehle inkl. `spawn <file.gx>`, `wait [pid]`,
  `ps`; `sysinfo` zeigt Scheduler-Quantum, Context-Switches, Timer-IRQs, Yields, Faults
  und User-Slots; `lib/std.gen`/`lib/gfx.gen`/`apps/monitor.gen` modusabhängig
  (Syscall-Wrapper statt MMIO); Monitor-Stackzeile modusabhängig.
- ISA-Spezifikation + Encoder/Decoder/Validierung/Doku-Generator (18 Tests; 11 CSRs,
  Exceptions 0–12).
- CPU/VM mit MMIO, Traps, CSRs, Atomics, Snapshots, Determinismus (46 Tests, neu
  `TestUserModeContextAndTimer`: Kontext/KSP inkl. gesicherter Modus-Bits,
  Fenster/Grenzen/User-FB, CSR-/Instruktionsprivilegien, Timer-IRQ, Timer-Uhrbasis
  im nicht-deterministischen Modus).
- Assembler, Disassembler, Linker, GENO1/GEX1, FNV-1a-32, Fuzzing (20 Tests).
- Sprache Genesis + Compiler (Lexer→Parser→Sema→AST-Optimizer→Stack- oder
  IR-Backend→ASM/Link), **40 Tests** inkl. neuer Builtins `syscall`, `csrr`, `csrw`,
  `trap_return`, `fnptr` (5-Arg-Syscall-Shuffle, CSR-Konstanten, Stack/O2/O3).
  - IR/CFG/Registerallokation (18.12.2026): 3-Adress-IR mit CFG/Liveness, lineare
    Scan-Allokation auf `a0..a7,t0`, `t1,t2` Scratch, Stack-Spills; IR-Codegen mit
    Peepholes, Parallel-Moves, Bounds-Check-Elimination für konstante Indizes.
  - O3-IR-Optimierer (19.12.2026, nur O3): Falten, Identitäten, Branch-Falten, lokale
    Copy-/Konstanten-Propagation, DCE, unreachable-Blöcke, Jump-Threading.
  - Review-Fixes (19.12.2026): gemeinsame 32-Bit-Faltregeln, Regalloc-Liveness über
    Calls, Runner-Subtestzählung, fsck-Abbruch bei übergroßem Extent, CLI-Fehler ohne
    Traceback; 9 feste + 24 generierte IR-Differentialprogramme, O3-Differentialtests,
    Apps `fib`/`sort`, Kernel-Boot mit IR und `call_ptr`.
- Standardbibliothek `std`/`gfx`, 8 native Apps (`hello`, `calc`, `fib`, `guess`,
  `sort`, `monitor`, `desktop`, `shapes`); GUI-Demos mit PNG-Export.
- Bootloader, Unikernel mit Recovery-Shell, GFS1 (Gast+Host, 20 FS-Tests inkl.
  überlappender Extents/doppelter Namen/Inode-Referenzen), GUI-Framebuffer.
- Debugger (4), Test-Runner (2; JSON, `--fast`, `--list`, `--no-build`, `--failfast`,
  Auto-Rebuild), Benchmark-Suite (`--ir-only`, `--ir-backend`, `--ir-opt {2,3}`).
- CLI (9 Tests; 14 Unterbefehle), Datei-/Format-/Compile-/Link-/Fsck-Fehler ohne
  Traceback.
- **Tests gesamt 176:** ISA 18, CPU 46, Toolchain 20, Sprache 40, FS 20, Debugger 4,
  Boot 17 (neu: Isolation/Fault-Recovery/Syscall-ABI, Round-Robin-Timer-Präemption
  inkl. `sysinfo`-Faults, Yield/`wait PID`/Reap, 7-Slot-Grenze, Slot-Wiederverwendung
  mit Nullung und `SCRATCH=0`), CLI 9, Runner 2.
- 30 Pflichtdokumente + Benutzer-/Entwicklerhandbuch + Projektzustand +
  `WORK_ITEMS_100.md` (100/100 Punkte erledigt); Doku am 20.12.2026 auf User-Mode/
  Scheduler/Review-Härtung/176 Tests synchronisiert.

## Offen / nicht implementiert (priorisiert)

1. **MMU/Paging, COW, NX/W^X, Guard Pages, Heap, Stackschutz** (Isolation/Sicherheit;
   Slot-Wiederverwendung und `SCRATCH` werden genullt, aktive Slots haben keinen Guard).
2. **Prozess-/Syscall-Ausbau:** Dateisyscalls (`open/read/write` auf GFS, `brk`),
   Threads, IPC, Signale, Prioritäten/MLFQ/Fairness, Zeitlimits, Rechte/Capabilities;
   Kernel-Shell kooperativ (IE aus), nur User-Prozesse präemptiv.
3. **GFS2:** Journal/COW, Extents, Power-Loss-Tests, Reparatur.
4. **Sprache/Stdlib:** Structs, Enums, Byte-Strings, dynamische Arrays, Testframework.
5. **Compiler-Ausbau:** CSE/LICM/Inlining/globale Propagation, SSA,
   Intervall-Splitting/Coalescing, Bounds-Check-Elimination für dynamische Indizes,
   Stage-2-Self-Hosting.
6. **Netzwerk** (isoliert), **Paketverwaltung**, **Datenbank**, **IDE/Werkzeuge**.
7. **Interaktive GUI** (Events, Fenstermanager, Widgets, Desktop-Apps).
8. **Self-Hosting Stage 2–5**, 1.000+ Tests, Property-/Coverage-Fuzzing, formale Methoden.
9. **Verilog/SystemVerilog + Testbench + FPGA-Plan**, zweite ISA als Portierungstest.
10. **Sicherheit:** kryptografische Signaturen, Stackschutz, Capability-Rechte.

## Bekannte Fehler / Einschränkungen

- Keine fehlschlagenden Tests (176/176 voll, 174+2 übersprungen fast); bekannte
  funktionale Grenzen (Details `LIMITATIONS.md`, `TECHNICAL_DEBT.md`, `ERRORS.md`):
  Gast-Verzeichnisoperationen nur auf Root-Ebene; Root im Boot-Image nach 16 Einträgen
  voll; keine MMU/Heap/Threads/IPC/Signale/Dateisyscalls; Kernel-Fault (auch im
  Trap-Handler) panikt mit `exit(1)`; Scheduler ohne Prioritäten/MLFQ/Zeitlimits und ohne
  Benchmark; GUI-Demos im O1-Image langsam; O2 ohne IR-Pässe (Baseline), O3 mit lokalen
  IR-Pässen (kein CSE/LICM/Inlining/SSA); alle allokablen Register caller-saved →
  Spill-Everywhere über Calls; keine Bounds-Check-Elimination für dynamische Indizes;
  `genesis mkfs --help` zeigt die äußere Argparse-Hilfe; Benchmarks nach User-Mode
  und Review-Härtung nicht neu gemessen.

## Aktuelle Experimente

Keine laufenden Hintergrundprozesse/Experimente. Letzte abgeschlossene Experimente:
E1–E14 in `EXPERIMENTS.md` (u. a. NOP-Slide-Analyse, Optimierungsstufen, Fuzzing,
GUI-Framerate, Instruction-Mix `fib`, IR-Backend vorher/nachher, O3 gegen O2, User-Mode/
Round-Robin am 20.12.2026 mit `ABAB…`-Präemption und Fault-Recovery).

## Nächste konkrete Entwicklungsaufgabe

**Level-5-Härtung:** Dateisyscalls/`brk` und Heap-Allokator oder MMU/Paging sowie
Guard-Schutz; danach Threads/IPC/Prioritäten und ein Scheduler-Benchmark.
Die vorherige Aufgabe (User-Mode-Erzwingung, Syscall-ABI, Prozessverwaltung,
Round-Robin-Scheduler inklusive Isolations-/Scheduling-Tests und Review-Härtung mit
Slot-Nullung/`SCRATCH`-Nullung) ist **erledigt**; Belege:
`TEST_RESULTS.md` (176/176), `build/test_results.json`, `ERRORS.md` E-31..E-40,
`EXPERIMENTS.md` E14.

## Fortsetzung

1. `PROJECT_STATE.md`, `project_state.json`, `ARCHITECTURE.md`, `NEXT_STEPS.md`,
   `LIMITATIONS.md` lesen.
2. `git log --oneline -5`, `git status`, `python3 -m genesis test --fast` prüfen.
3. Mit Level-5-Härtung (Dateisyscalls/Heap/MMU, Guard-Schutz, IPC) beginnen.
4. Regeln: ehrliche Ergebnisse, Tests ausführen, JSON/Doku/State aktualisieren; nur
   committen, wenn der Nutzer es verlangt, nicht pushen.
