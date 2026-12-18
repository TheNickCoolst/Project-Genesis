# PROJEKTZUSTAND (menschenlesbar)

Maschinenlesbare Fassung: `project_state.json`. Stand: **18.12.2026**, Version 0.1.0.

## Letzte funktionierende Version

- Build: `build/genesis.img`, 1.310.720 Byte, SHA256
  `26581d7780be0d2664c9b815e6ee2a32103e4b7f1d08d08168d621a883f8dcb5`.
- Kernel: 91.236 Byte (Code 47.512, Daten 43.684), Entry `0x00010000`.
- Bootloader: 435 Byte (Limit 512). Apps: 8 (Inodes 6–13), Root: 12 Dateien, GFS1 fsck clean.
- Tests: **138/138 bestanden**, 0 fehlgeschlagen, 0 Fehler, 0 übersprungen,
  114,561 s im vollständigen Lauf (`build/test_results.json`, 18.12.2026).
- Benchmarks: `build/benchmarks.json` (CPU 0,462 Mio. Inst./s, Boot 1,42 s,
  Desktop 26,2 s/Frame, Shapes 48,6 s/6 Frames, GFS-Host-Write 438 MiB/s).
- Screenshots: `build/desktop.png`, `build/shapes.png` (Gast-Framebuffer).
- Letzter Commit: siehe `git log -1` (Doku-Commit; Arbeitsbranch
  `freebuff/01eb983c48590307f5fbc2ee`, kein Push).

## Abgeschlossen (implementiert + getestet)

- ISA-Spezifikation + Encoder/Decoder/Validierung/Doku-Generator (18 Tests).
- CPU/VM mit MMIO, Traps, CSRs, Atomics, Snapshots, Determinismus (39 Tests).
- Assembler, Disassembler, Linker, GENO1/GEX1, FNV-1a-32, Fuzzing (20 Tests).
- Sprache Genesis + Compiler (Lexer→Parser→Sema→AST-Optimizer→Codegen→ASM/Link), 23 Tests.
- Standardbibliothek `std`/`gfx` (Teilmenge), 8 native Apps.
- Bootloader, Unikernel mit Recovery-Shell, GFS1 (Gast+Host), Shell (16 Befehle).
- GUI-Framebuffer, Desktop-Demo, 3D-Wireframe-Demo, PNG-Export.
- Debugger, Profiler, Test-Runner (JSON, --fast, Auto-Rebuild), Benchmark-Suite.
- CLI (build, boot, run, compile, asm, link, disasm, info, debug, profile, isa-doc,
  fsck, mkfs, test), GFS-Werkzeug mkfs/extract/build_disk_image.
- Boot-/Integrations-/Persistenz-/Snapshot-/GUI-/CLI-Tests (10 Boot-, 5 CLI-Tests).
- 30 Pflichtdokumente + Benutzer-/Entwicklerhandbuch + Projektzustand.

## Offen / nicht implementiert (priorisiert)

1. **IR + Registerallokation** im Compiler (nächste konkrete Aufgabe; O1–O3 fast wirkungslos).
2. **User-Mode-Erzwingung, Syscall-ABI, Prozess-PCB, Scheduler, Threads, IPC** (Level 5).
3. **MMU/Paging, Adressräume, Heap, Stackschutz** (Isolation/Sicherheit).
4. **GFS2:** Journal/COW, Extents, Power-Loss-Tests, Reparatur; Gast-`rmdir`-Fix.
5. **Sprache/Stdlib:** Structs, Enums, Byte-Strings, dynamische Arrays, Testframework.
6. **Netzwerk** (isoliert), **Paketverwaltung**, **Datenbank**, **IDE/Werkzeuge**.
7. **Interaktive GUI** (Events, Fenstermanager, Widgets, Desktop-Apps).
8. **Self-Hosting Stage 2–5**, 1.000+ Tests, Property-/Coverage-Fuzzing, formale Methoden.
9. **Verilog/SystemVerilog + Testbench + FPGA-Plan**, zweite ISA als Portierungstest.
10. **Sicherheit:** Rechte/Capabilities, kryptografische Signaturen, Stackschutz.

## Bekannte Fehler / Einschränkungen

- Keine fehlschlagenden Tests; bekannte funktionale Grenzen:
  Gast-`fs_delete` entfernt keine Verzeichnisse mit gelöschten Einträgen (Größe > 0);
  Root im Boot-Image nach 16 Einträgen voll; Apps im Kernel-Modus (Trap beendet VM);
  GUI-Demos langsam (0,038 bzw. 0,124 fps); O2/O3 ohne Mehrwert.
- Vollständige Listen: `LIMITATIONS.md`, `TECHNICAL_DEBT.md`, `ERRORS.md`.

## Aktuelle Experimente

Keine laufenden Hintergrundprozesse/Experimente. Letzte abgeschlossene Experimente:
E1–E11 in `EXPERIMENTS.md` (u. a. NOP-Slide-Analyse und Behebung, Optimierungsstufen-
Messung, Fuzzing, GUI-Framerate, Instruction-Mix `fib`).

## Nächste konkrete Entwicklungsaufgabe

**IR + Lineare Registerallokation** (`genesis/lang/ir.py`, `regalloc.py`, Integration in
`codegen.py`/`compiler.py`): 3-Adress-/SSA-IR mit CFG, Liveness, Linear-Scan auf
`a0..a7,t0..t2`, Peephole, Bounds-Check-Elimination für sichere Indizes; Differential-
tests O0 vs. O2 und Benchmark vorher/nachher. Abnahme: alle Tests grün, mindestens 20 %
weniger dynamische Instruktionen bei `fib.gx` (Ziel nach Messung verifizieren), Doku/JSON
aktualisiert. Details: `NEXT_STEPS.md` Aufgabe 1.

## Fortsetzung

1. `PROJECT_STATE.md`, `project_state.json`, `ARCHITECTURE.md`, `NEXT_STEPS.md`,
   `LIMITATIONS.md` lesen.
2. `git log --oneline -5`, `git status`, `python3 -m genesis test --fast` prüfen.
3. Mit Aufgabe 1 (oder bei knapper Zeit Aufgabe 2/3 aus `NEXT_STEPS.md`) beginnen.
4. Regeln: ehrliche Ergebnisse, Tests ausführen, JSON/Doku/State aktualisieren, klein
   committen, nicht pushen.
