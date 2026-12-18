# CHANGELOG

## 0.1.0 — 18.12.2026 (erster funktionierender Projektstand)

### Prozessor, VM, Formate
- GENESIS-ISA 1.0 als maschinenlesbare Spezifikation (`spec/isa.json`, 62 Einträge,
  10 Kategorien) mit Encoder/Decoder, Validierung, Markdown-Generator (`isa-doc`).
- 32-Bit-CPU/VM (`genesis/cpu.py`): 4 MiB RAM, 16 Register, R-/I-/B-/U-/SYS-Formate,
  Traps/CSRs, User/Kernel-Bit, Atomics, deterministischer Betrieb, Snapshots/Restore.
- MMIO: Konsole, Timer, xorshift32-RNG, Halt, Blockgerät (LBA), GFX (320×200×32).
- GENO1-Objekt- und GEX1-Executable-Format mit FNV-1a-32, Validierung, Fuzzing-Härtung;
  GENO/GEX-Roundtrips und Korruptionsfälle getestet.

### Werkzeuge
- Assembler (`genesis/asm.py`): Labels, Direktiven, Makros (numerische/named Parameter),
  `%include`, Pseudos, Relokationen; Disassembler für Objekte/Executables/Rohcode.
- Linker: Mehrdatei-Links, Symbole, `ABS32/HI16/LO16/BR16/CALL20`.
- Genesis-Compiler (`genesis/lang/`): Lexer, Parser, AST, Sema/Typprüfung,
  Mutabilitätsprüfung, Bounds-Checks, AST-Optimizer (Folding/Branch-Elimination/
  Identitäten), Codegen → eigener Assembler/Linker; Diagnosen mit Zeile/Spalte/Hinweis.
- CLI `python3 -m genesis`: build, boot, run, compile, asm, link, disasm, info, debug,
  profile, isa-doc, fsck, mkfs, test, --version.
- Debugger: Breakpoints, Watchpoints, Step, Register/Speicher/Stack/Disassembly,
  Backtrace, Historie; Profiler mit Opcode-/Kategoriezählung.
- Test-Runner (`tools/test_runner.py`) mit JSON-Bericht, Auto-Rebuild, `--fast`;
  Benchmark-Suite (`tools/bench.py`) mit JSON.
- GFS1-Hostwerkzeug (`tools/mkfs.py`): new/add/add-text/mkdir/ls/cat/rm/fsck/info/
  makedisk, `GFSImage`, Disk-Builder/Extraktor, `fsck`.
- Build (`tools/build.py`): Bootloader 435 B, Kernel 91.236 B, 8 Apps, Disk 1.310.720 B,
  Manifest mit SHA256/FNV/Größen.

### Gast-OS und Anwendungen
- Bootloader (`os/boot.asm`): lädt Kernel-GEX von LBA 1/2, prüft Header/Grenzen/FNV,
  klare Fehlermeldungen, `halt 1`.
- Unikernel (`os/kernel.gen`): Banner, GFS-Mount, `fsck`, Shell, Recovery-Shell bei
  Mountfehler.
- GFS1 im Gast (`os/fs.gen`): Superblock, Inodes, Bitmap, Verzeichnisse, Dateien,
  Text-Wörter, `fsck`.
- Shell (`os/shell.gen`): `help, echo, ls, cat, write, edit, rm, mkdir, stat, run, sh,
  fsck, history, clear, sysinfo, exit`; App-Lader mit Header-/FNV-Prüfung.
- Standardbibliothek (`lib/std.gen`, `lib/gfx.gen`): Ein-/Ausgabe, Strings, `print_int`,
  `print_hex`, `parse_int`, Block-I/O, FNV, Sortieren/Suchen, Mathe; Pixel, Rechtecke,
  Linien, Kreise, 5×7-Font, Text, `flush`.
- 8 native Apps: `hello`, `calc` (Parser/Rechner), `fib` (Fibonacci/Prime), `guess`
  (Zahlenspiel), `sort` (Sortier-/Suchdemo), `monitor`, `desktop` (GUI-Demo),
  `shapes` (3D-Wireframe-Demo, 6 Frames).
- Screenshots `build/desktop.png`, `build/shapes.png` aus Gast-Framebuffer erzeugt.

### Tests, Messungen, Dokumentation
- 138 automatisierte Tests (ISA 18, CPU 39, Toolchain 20, Sprache 23, FS 19, Debug 4,
  Boot 10 inkl. GUI, CLI 5); vollständiger Lauf 138/138 bestanden in 114,6 s
  (`build/test_results.json`).
- Benchmarks (`build/benchmarks.json`): CPU 0,462 Mio. Inst./s; Boot 0,79 Mio. Zyklen/
  1,42 s; Desktop 1 Frame/26,2 s; Shapes 6 Frames/48,6 s; GFS-Host-Write 438 MiB/s
  (In-Memory, kein Gast-I/O); Compiler-Größen O0–O3.
- Pflichtdokumente (30 + Projektzustand) und Bedien-/Entwicklerhandbuch erstellt.
- Fehlerbehebungen: App-Host-Trampolin gegen NOP-Slide/Doppelausführung, `test --json`,
  Linker-Fehlerbehandlung in CLI, Makro-Arity, `neg`-Pseudo, Header-Validierung,
  ASCII-Namen, Host-Verzeichnis-Löschen.
- Git-Repository mit `.gitignore` und nachvollziehbaren Commits (kein Push).

### Bewusst nicht enthalten (siehe ROADMAP)
Prozesse/Threads/Scheduler, MMU/Isolation, Heap, Netzwerk, Paketverwaltung, IDE,
Datenbank, Hardware-Verilog, Self-Hosting, 1.000+ Tests, formale Beweise, Multi-User.
