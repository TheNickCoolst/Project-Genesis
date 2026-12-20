# CHANGELOG

## Unveröffentlicht — 20.12.2026 (User-Mode, Syscall-ABI, Prozessverwaltung, Round-Robin-Scheduler)

### CPU/ISA
- Neue CSRs `UBASE (0x106)`, `USIZE (0x107)`, `TIMECMP (0x108)`, `KSP (0x109)`,
  `CTXPTR (0x10A)`; Exception `EXC_TIMER=12`; `spec/isa.json` um 5 CSRs, Timer-Code
  und User-Modus-Semantik erweitert (11 CSRs, 13 Exception-Codes).
- Base-and-Bound-User-Fenster: virtuell `0x00300000`–`0x0033FFFF` (256 KiB) auf
  physische Slots; User-Zugriffe außerhalb/Kernel-RAM/MMIO → `EXC_PRIVILEGE`;
  Framebuffer `0x20000000` bleibt gemeinsam beschreibbar; `USIZE=0` Legacy-Flat-Modus
  für kleine CPU-Tests.
- 16-Wort-Kontext-Hardware: Traps mit `CTXPTR` speichern GPRs/PC/SP/LR/FP/Status,
  nullen GPRs, laden `KSP` und invalidieren LR/SC-Reservierungen; `iret` lädt Kontext.
- User-Modus privilegiert `halt`/`exit`/`iret`/`wfi`; `csrr` nur `STATUS`/`SCRATCH`/
  `CYCLE`, `csrw` nur `SCRATCH`; Boot-Stack auf `0x000FF000`, Trap-Stack `0x000E0000`.
- Timer-IRQ vor jedem Fetch, wenn `STATUS.IE=1`, `TIMECMP != 0` und Timer >= Wert;
  der Kernel setzt `TIMECMP = ticks() + quantum` auf derselben Uhrbasis wie `TIMER_LO`
  (deterministisch Zyklen, sonst Host-Mikrosekunden).

### Compiler/Stdlib
- Neue Builtins `syscall(n,a0,a1,a2,a3)`, `csrr(csr)`, `csrw(csr,val)` (CSR-Adresse
  Konstante 0..0xFFFF), `trap_return()`, `fnptr(fn)` in Sema, Stack-Codegen, IR und
  IR-Codegen; 5-Argument-Syscall-Shuffle (`a7`=Nummer, `a0..a3`=Argumente, `a0`=Ergebnis).
- `lib/std.gen`: Syscall-Konstanten/-Wrapper, `in_user_mode()` und modusabhängige
  Low-Level-Funktionen (`putc`, `getc`, `puts`, `ticks`, `timer_hi`, `random`,
  `gfx_info`, `gfx_flush`); `lib/gfx.gen::flush()` und `apps/monitor.gen` nutzen die
  Wrapper, damit Apps nicht direkt auf MMIO zugreifen.

### Kernel, Prozesse, Scheduler, Shell
- Neues `os/proc.gen`: PCB für 8 PIDs (0 Kernel-Shell, 1..7 User), Zustände, Loader
  mit Staging-Puffer (`0x80000`), GEX1-Validierung/FNV, Fehlercodes −1..−6,
  Payload-Kopie in 256-KiB-Slots, Trampolin `movi a7,1; syscall 0` bei virtuell
  `0x330000`, User-Stack `0x33FFF0` (ca. 64 KiB), `USER_IMAGE_MAX=0x2F000`.
- Syscall-ABI 0–10 (`YIELD`, `EXIT`, `PUTC`, `GETC`, `TICKS`, `RANDOM`, `GETPID`,
  `GFX_FLUSH`, `GFX_INFO`, `WRITE(fd,ptr,words)`, `TIMER_HI`); unbekannt `-1`,
  ungültiger Pointer `-2`, ungültiger fd `-3`; Pointerprüfung auf Ausrichtung,
  Fenstergrenzen, Überlauf, Wortzahl.
- Trap-Handler mit Fault-Recovery pro User-Prozess (Exit `128+cause`, Fault-PC/-Ursache
  im PCB, Shell wird geweckt); Kernel-Fault panikt mit `exit(1)`.
- Round-Robin-Scheduler (Quantum 2000 Timer-Ticks, ringförmige Suche ab `current+1`),
  präemptive User-Prozesse, Shell (PID 0) mit IE aus und explizitem `SYS_YIELD` beim
  Warten; Zähler für Timer-IRQs/Context-Switches/Yields/Faults; `proc_wait_pid`,
  `proc_reap`. Review-Härtung: Vor jeder Slot-Wiederverwendung wird der ganze 256-KiB-Slot
  genullt (`proc_zero_slot`, `proc_slot_used`), `SCRATCH` wird bei jedem Prozesswechsel
  genullt, Kernel-/User-Faults werden am gesicherten vorherigen Privilegienmodus
  unterschieden (Panic mit `EPC`), tote Helfer entfernt.
- `os/kernel.gen`: inkludiert `proc.gen`, ruft `proc_init()` vor der Shell, setzt
  `MTVEC=fnptr(trap_handler)`, `KSP`, `CTXPTR` PID 0.
- Shell: `run` startet Apps im User-Modus, neu `spawn <file.gx>`, `wait [pid]`,
  `ps`; `sysinfo` zeigt Scheduler-Quantum, Context-Switches, Timer-IRQs, Yields,
  Faults und User-Prozesse/Slots; Hilfe nun 22 Befehle; `[program faulted: cause C at pc P]`
  mit `cause+1`-Kodierung (auch Ursache 0 unterscheidbar). `apps/monitor.gen` zeigt
  die Stack-Zeile modusabhängig (User-Stack `0x0033fff0`).

### Tests
- `tests/test_cpu.py` **46** (neu `TestUserModeContextAndTimer`: Kontext-Save/-Restore
  mit `KSP` und gesicherten Modus-Bits, Fensterübersetzung/-grenzen inkl.
  Kernel-RAM/MMIO/User-FB, CSR-/Instruktionsprivilegien, Timer-IRQ mit/ohne
  `IE`/`TIMECMP`, Timer-Uhrbasis im nicht-deterministischen Modus).
- `tests/test_lang.py` **40** (neu `test_system_builtins_across_backends`:
  `csrw`/`csrr`, `fnptr`/`call_ptr`, 5-Arg-Syscall-Shuffle, CSR-Konstantenfehler,
  Stack/O2/O3).
- `tests/test_boot.py` **17** (neu: Isolations-/Fault-Recovery-/Syscall-ABI-Test,
  Round-Robin-Timer-Präemption mit getrennten Globals/PCB/`sysinfo` inkl. Faults,
  Yield/`wait PID`/Reap, 7-Slot-Grenze mit `process table full`, Slot-Wiederverwendung
  mit vollständiger Nullung und `SCRATCH=0`).
- Gesamt **176 Tests**. Vollständiger Lauf: **176/176 bestanden in 323,439 s**
  (`build/test_results.json`, 20.12.2026, 13:50 UTC); Fast-Lauf: **174 bestanden,
  2 übersprungen in 163,132 s** (`build/test_results_fast.json`, 13:55 UTC).
  Image-SHA256 `422d86aa39c53c87a7dfd4706de0d8c65fb96cfe3bc91b7c6ed1300539b4b08e`;
  Kernel 123.232 B (Code 74.684, Daten 48.512). Benchmarks nach den Änderungen nicht
  neu gemessen; Testwandzeiten stiegen (User-Mode-/Timerprüfung, Slot-Scan,
  zusätzliche Tests, Host-Last).
- Doku/State synchronisiert (inkl. Review-Nachtrag E-37..E-40); bekannte Grenzen:
  keine MMU/Paging/Heap/Threads/IPC/Dateisyscalls, keine Prioritäten/MLFQ/Zeitlimits;
  Slot-Wiederverwendung und `SCRATCH` werden genullt.

## Unveröffentlicht — 19.12.2026 (100-Punkte-Paket: O3-IR-Optimierer, Sprache, Shell, Tools)

### Compiler (O3)
- Neuer IR-Optimierer `genesis/lang/ir_opt.py` (`IROptStats`, `optimize_ir`, max. 8
  Runden): Konstantenfalten (unär/binär, Div/Mod durch 0 ausgenommen), 0/1- und
  Gleiche-Operanden-Identitäten, Branch-/BranchCmp-Falten, lokale Copy-/Konstanten-
  Propagation, Selbst-Copy-Entfernung, liveness-basierte DCE (Calls/Stores/BoundsChecks/
  Traps/Exits bleiben), Entfernen unerreichbarer Blöcke, Jump-Threading.
- IR-Pässe laufen nur bei `opt_level >= 3`; O2 bleibt unverändert (`ir_opt_stats` ist
  `None`) und damit Benchmark-Baseline. `CompileResult.ir_opt_stats`; CLI-
  Compile-Zusammenfassung zeigt `backend=`, `opt=` und bei O3 `ir_opt_*`-Zähler.
- Neue Compound-Zuweisungen `&= |= ^= <<= >>=` über Lexer, Parser, Sema, Stack-Codegen
  und IR-Builder; nur für `int`-Ziele, Array-Elemente erlaubt.

### Sprache und Standardbibliothek
- `lib/std.gen`: `lcm`, `sign_int`, `pow_int`, `is_digit`, `is_space`, `str_find`,
  `str_contains`, `str_ends`, `str_index_of_char`, `str_count_char`, `print_ln_hex`,
  `print_ln_bool`.

### GFS1, CLI, Shell
- `tools/mkfs.py::fsck`: erkennt überlappende Block-Extents, doppelte Verzeichnisnamen,
  Kind-Widersprüche (Eintrag vs. Inode) und ungültige Inode-Referenzen.
- CLI: `info` erkennt GFS1- und Disk-Images (mit `fsck`-Hinweis) und meldet unbekannte
  Formate/IO-Fehler mit stderr + Exit 1; `compile --backend {auto,stack,ir}`;
  `test` reicht `--list`, `--no-build`, `--failfast` durch; Linkerfehler ohne Traceback.
- Test-Runner: `iter_tests`, `summarize_records`, `--list`, `--failfast`; `--fast` setzt
  `GENESIS_FAST_TESTS` nun vor der Discovery (GUI/3D-Tests werden wieder übersprungen).
- Shell (`os/shell.gen`): neue Befehle `touch`, `cp`, `mv`; `cat` akzeptiert mehrere
  Dateien; Hilfe erweitert; 19 Befehle. Kernel wächst auf 99.188 B (Code 53.776, Daten
  45.380); Image-SHA256 neu
  `0a84202368165c6a12d871ac5c535be03d9be004617d66d08a1d7d3337c57324`.

### Tests und Dokumentation
- Neue Tests: IR-Optimierer-Unit- und O3-Differential-/Snapshot-/App-Tests,
  Compound-/Stdlib-Tests (`test_lang` 39), fsck-Strukturprüfungen (`test_fs` 20),
  `wfi`/`fence`- und User-Mode-`ecall`-Tests (`test_cpu` 41), Shell-`touch`/`cp`/`mv`/
  Mehrfach-`cat` (`test_boot` 12), CLI-/Manifest-Tests (`test_cli` 9), neues Modul
  `tests/test_runner.py` (2). Gesamt **165 Tests**.
- Vollständiger Lauf: **165/165 bestanden in 129,677 s** (inkl. Auto-Rebuild,
  `build/test_results.json`); Fast-Lauf: **163 bestanden, 2 übersprungen in 52,227 s**
  (`build/test_results_fast.json`, 19.12.2026).
- `WORK_ITEMS_100.md` mit 100 abgearbeiteten Punkten; Doku/State aktualisiert.

### Review-Fixes, O3-Benchmark und Doku-Abgleich (19.12.2026)
- Review-Bugs behoben: Regalloc spilled schleifengetragene, über Calls lebende Werte
  nun instr-genau (`_live_across_calls`); Test-Runner zählt fehlgeschlagene Subtests
  und unexpected successes korrekt; `fsck` hängt nicht mehr bei korruptem Extent und
  übergroßer Verzeichnisgröße; CLI meldet Datei-/Format-/Compile-/Link-/Fsck-Fehler
  in allen Unterbefehlen ohne Traceback (inkl. abgeschnittener GFS-Superblöcke bei
  `info`); O3-Identitäten `x-x`, `x/1`, `x%1` ergänzt und `x|x`-Doku korrigiert.
- Wartbarkeit/Doku: 32-Bit-Faltregeln in `genesis/lang/constfold.py` zentralisiert
  (Sema, IR-Optimierer, IR-Codegen), ungenutzte `_store_location` entfernt;
  O3-Differentialtest nutzt alle 24 generierten Seeds wie O2; Stdlib-Liste in
  `LANGUAGE_SPECIFICATION.md` und Mkfs-Beispiele in `USER_GUIDE.md` korrigiert.
- Benchmarks: `tools/bench.py --ir-opt {2,3}` ergänzt Compile-Zeiten, IR-Opt-Statistiken
  und O2/O3-JSONs. O3 gegen O2 (`build/ir_o2.json`, `build/ir_o3.json`, 19.12.2026):
  Größe −0,53 bis −1,05 % (`fib` 5.572 → 5.540 B, `sort` 6.028 → 5.996 B,
  `desktop` 12.164 → 12.036 B, `shapes` 10.944 → 10.848 B), dynamische Instruktionen
  −0,24 bis −1,44 % (`fib` 15.006 → 14.790, `sort` 42.550 → 42.447, `desktop`
  1.336.016 → 1.332.604, `shapes` 2.682.424 → 2.654.972); Exit/Frames/Ausgabe
  identisch, Spills unverändert. Compiler O0–O3 (`build/compiler_bench.json`) neu
  gemessen; Details `BENCHMARKS.md` Abschnitte 3 und 5.
- Tests nach Review-Fixes: vollständig **165/165 bestanden in 129,677 s**, Fast-Lauf
  **163 bestanden, 2 übersprungen in 52,227 s** (Testanzahl unverändert 165; neue
  Regressionen in bestehenden Testmethoden).

## Unveröffentlicht — 18.12.2026 (IR, CFG, lineare Registerallokation)

### Compiler
- Neue 3-Adress-IR mit Basisblöcken/CFG und Liveness (`genesis/lang/ir.py`); skalare
  lokale Variablen, nicht-adressgenommene Parameter und For-Variablen werden zu
  virtuellen Registern, Arrays/adressgenommene Variablen bleiben im Stack-Frame.
- Lineare Scan-Registerallokation (`genesis/lang/regalloc.py`) auf `a0..a7,t0`
  (`t1,t2` Scratch): erzwungene Spills für über Calls lebende Werte, Druck-Spills,
  sp-relative Spill-Slots, Statistik (`RegAllocStats`).
- IR-Codegen (`genesis/lang/ir_codegen.py`): Prolog/Epilog, Parameter- und
  Call-Parallel-Moves mit Zyklusbruch, Immediate-Peepholes, Fallthrough,
  Bounds-Check-Elimination für konstante Indizes, `IRStats`.
- `Compiler(..., backend="auto" | "stack" | "ir")`; `"auto"` nutzt das IR-Backend ab
  `opt_level >= 2`, O0/O1 bleiben Stack-Referenz. `CompileResult` um `backend`,
  `ir_stats`, `regalloc_stats` erweitert.
- Stack-Backend-Fix: uninitialisiertes skalares `let` (`let mut x: int;`) emittiert
  `movi a0, 0` statt eines `NoneType`-Fehlers.

### Tests und Benchmarks
- `TestIRBackend` in `tests/test_lang.py` (9 neue Tests, gesamt 32): Backend-Wahl,
  CFG/Liveness, 9 feste Feature-Quellen differentiell gegen O1 Stack/O2 Stack/O2 IR,
  Traps, Registerdruck- und Call-Clobber-Spills, 24 generierte Programme differentiell,
  Apps `fib`/`sort` differentiell inkl. ≥ 20 %-Instruktionscheck, alle 8 Apps mit IR,
  Kernel-Boot + App-Aufruf per `call_ptr`.
- Vollständiger Lauf: **148/148 bestanden in 110,123 s**; Fast-Lauf: 146 bestanden,
  2 übersprungen in 37,906 s; Image-SHA unverändert
  `9b39e509741bcb21218c0f9e58d8832b6c2cd572e3c7da2ff18c9373353f722e`.
- `tools/bench.py`: IR-Metriken in `bench_compiler`, Modus `--ir-only`,
  `--ir-backend {auto,stack,ir}`, `--ir-json`; neue Dateien `build/ir_before.json`
  (O2-Stack-Baseline) und `build/ir_after.json`; `build/benchmarks.json` neu gemessen.
- Vorher/Nachher O2 Stack → O2 IR: `fib` 10.788 → 4.388 B, 39.871 → 15.123
  Instruktionen (−62,1 %); `sort` 178.926 → 43.699 (−75,6 %); `desktop` −87,6 %;
  `shapes` −88,4 %; Codegrößen −57,0 bis −60,0 % (Details `BENCHMARKS.md`).

### Dokumentation
- `COMPILER_DESIGN.md`, `BENCHMARKS.md`, `TEST_RESULTS.md`, `PROJECT_STATE.md`,
  `project_state.json`, `NEXT_STEPS.md`, `LIMITATIONS.md`, `TECHNICAL_DEBT.md`,
  `RESEARCH.md`, `EXPERIMENTS.md`, `HYPOTHESES.md`, `DECISIONS.md`, `ERRORS.md`,
  `FAILED_APPROACHES.md`, `FINAL_REPORT.md`, `README.md` auf IR-Stand gebracht.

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
- Build (`tools/build.py`): Bootloader 435 B, Kernel 92.084 B, 8 Apps, Disk 1.310.720 B,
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
- 139 automatisierte Tests (ISA 18, CPU 39, Toolchain 20, Sprache 23, FS 19, Debug 4,
  Boot 11 inkl. GUI, CLI 5); vollständiger Lauf 139/139 bestanden in 141,8 s
  (`build/test_results.json`).
- Benchmarks (`build/benchmarks.json`): CPU 0,462 Mio. Inst./s; Boot 0,79 Mio. Zyklen/
  1,42 s; Desktop 1 Frame/26,2 s; Shapes 6 Frames/48,6 s; GFS-Host-Write 438 MiB/s
  (In-Memory, kein Gast-I/O); Compiler-Größen O0–O3.
- Pflichtdokumente (30 + Projektzustand) und Bedien-/Entwicklerhandbuch erstellt.
- Fehlerbehebungen: App-Host-Trampolin gegen NOP-Slide/Doppelausführung, `test --json`,
  Linker-Fehlerbehandlung in CLI, Makro-Arity, `neg`-Pseudo, Header-Validierung,
  ASCII-Namen, Host-Verzeichnis-Löschen, Gast-`fs_delete` für Verzeichnisse mit
  gelöschten Einträgen (zählt lebende Einträge, gibt alle Verzeichnisblöcke frei).
- Git-Repository mit `.gitignore` und nachvollziehbaren Commits (kein Push).

### Bewusst nicht enthalten (siehe ROADMAP)
Prozesse/Threads/Scheduler, MMU/Isolation, Heap, Netzwerk, Paketverwaltung, IDE,
Datenbank, Hardware-Verilog, Self-Hosting, 1.000+ Tests, formale Beweise, Multi-User.
