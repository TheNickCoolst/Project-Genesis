# FINAL REPORT — PROJECT GENESIS 0.1.0

Datum: 18.12.2026; aktualisiert 19.12.2026 (100-Punkte-Paket, Review-Fixes,
O3-vs-O2-Benchmark), 20.12.2026 (User-Mode-Erzwingung, Syscall-ABI,
Prozessverwaltung, Round-Robin-Scheduler) und 21.12.2026 (Test-/Build-Zahlen und
Lauf-Metadaten aktualisiert; Funktionsbeschreibungen unten beschreiben den
Checkpoint 20.12.2026, aktueller Stand in `CHANGELOG.md`, `PROJECT_STATE.md`,
`BENCHMARKS.md`). Dies ist ein ehrlicher Checkpoint des ersten
funktionierenden Projektstands, **nicht** die Fertigstellung des auf 336 Stunden und
langfristige Forschung angelegten Gesamtauftrags. Alle Zahlen sind gemessen und in
`build/test_results.json` (21.12.2026)/`build/test_results_fast.json` (historisch),
`build/benchmarks_final_boot.json` (21.12.2026), `build/benchmarks.json` (Vollsuite 18.12.2026), `build/compiler_bench.json` sowie
`build/ir_o2.json`/`build/ir_o3.json` (19.12.2026) gespeichert; Benchmarks wurden nach
den User-Mode-Änderungen nicht neu gemessen; siehe `BENCHMARKS.md`.

## 1. Was tatsächlich gebaut und geprüft wurde

- **GENESIS-CPU/ISA:** eigene 32-Bit-ISA (62 Einträge, 10 Kategorien), maschinenlesbare
  Spezifikation, Interpreter/VM mit 4 MiB RAM, MMIO (Konsole, Timer, RNG, Block, GFX),
  16 Registern, Traps/CSRs, User/Kernel-Bit, Atomics, deterministischem Modus,
  Snapshots/Restore; seit 20.12.2026 Base-and-Bound-User-Fenster (`UBASE`/`USIZE`,
  256 KiB), Kontext-Hardware (`CTXPTR`/`KSP`), Timer-IRQ (`EXC_TIMER=12`, `TIMECMP`),
  MMIO-Sperre und privilegierte Instruktionen/CSRs.
- **Toolchain:** Assembler (Labels, Direktiven, Makros, `%include`, Pseudos,
  Relokationen), Linker (mehrere Objekte, 5 Relokationstypen), Disassembler,
  GENO1-Objektformat, GEX1-Executable mit FNV-1a-32, Compiler für die Sprache Genesis
  (Lexer, Parser, AST, Typprüfung, Mutabilität, Bounds-Checks, AST-Optimizer, Stack-Codegen,
  3-Adress-IR mit CFG/Liveness, lineare Scan-Registerallokation und IR-Codegen ab O2,
  lokaler IR-Optimierer ab O3: Falten, Identitäten, Copy-/Konstanten-Propagation, DCE,
  Jump-Threading), CLI mit 14 Unterbefehlen, Debugger (Break-/Watchpoints, Step,
  Historie, Backtrace), Profiler, Test-Runner (`--list/--no-build/--failfast`),
  Benchmark-Suite.
- **Gast-OS:** Stage-1-Bootloader (435 B) mit Header-/FNV-Prüfung, Unikernel mit Banner,
  GFS-Mount, `fsck` und Recovery-Shell, GFS1-Dateisystem (Superblock, 128 Inodes,
  Bitmap, Verzeichnisse, Dateien, fsck, Host-Werkzeuge mkfs/extract/build_disk_image),
  Shell mit 22 Befehlen inkl. `spawn`, `wait [pid]`, `ps`, `touch`/`cp`/`mv`,
  mehrfachem `cat`, Skriptausführung, History, Editor, User-Mode-App-Loader;
  Prozessverwaltung mit 8 PCBs (PID 0 Kernel-Shell, 1..7 User), Syscall-ABI 0–10,
  Fault-Recovery pro User-Prozess (Kernel-Fault panikt), präemptiver Round-Robin-
  Scheduler (Quantum 2000 Timer-Ticks) mit kooperativem Shell-`SYS_YIELD`;
  Slot-Wiederverwendung nullt den ganzen Slot, `SCRATCH` wird beim Wechsel genullt.
- **Anwendungen:** 8 native Apps in Genesis (`hello`, `calc`, `fib`, `guess`, `sort`,
  `monitor`, `desktop`, `shapes`); Desktop-GUI-Demo und 3D-Wireframe-Demo, vollständig
  im Gast gerendert, Screenshots `build/desktop.png`, `build/shapes.png`.
- **Dokumentation:** alle 30 geforderten Dokumente, Benutzer- und Entwicklerhandbuch,
  maschinenlesbarer Zustand `project_state.json`.
- **Tests:** **216/216 bestanden** (0 fehlgeschlagen, 0 Fehler, 0 übersprungen) im
  Lauf vom 2026-12-21T09:29:30Z (111,597 s; `build/test_results.json`; Signale/Kill,
  IPC-Warteschlangen mit blockierendem Empfang und Heap-`free` ergänzt; davor 178/178
  mit Prioritäten/Zeitlimits/IPC) — ursprünglich
  vollständigen Lauf in 323,439 s inkl. Auto-Rebuild (Fast-Lauf 174 bestanden/2
  übersprungen in 163,132 s, 20.12.2026); Fuzzing von GENO/GEX/Quellen; 9 feste + 24
  generierte IR-Differentialprogramme (dieselben Seeds auch für O3) und Apps
  `fib`/`sort` differentiell; O3-Unit-, Differential-, App- und Snapshot-Tests;
  Compound-Ops-/Stdlib-/fsck-/Shell-/CLI-Tests; Review-Regressionen
  (Call-Clobber über Schleifenkante, Runner-Subtests, fsck mit übergroßer
  Verzeichnisgröße, CLI-Fehlerpfade ohne Traceback); End-to-End-Boot, Persistenz,
  Gast-Verzeichnis-Löschen, App-Suite, Bootloader-Fehler, Recovery, Snapshot-Resume,
  GUI-Frames, CLI, Kernel-Boot mit IR-Backend und App-Aufruf per `call_ptr`. Neu am
  20.12.2026: 5 CPU-Tests für Kontext/KSP, Fenster/Grenzen/User-FB,
  CSR-/Instruktionsprivilegien, Timer-IRQ und Timer-Uhrbasis im
  nicht-deterministischen Modus; System-Builtin-Test über alle Backends;
  5 Boot-Tests für Isolation/MMIO-/Kernel-RAM-/Illegal-Opcode-Fault-Recovery und
  Syscall-ABI (`-1/-2/-3`, `WRITE`, `GETPID`, `EXIT 7`), Round-Robin-Timer-Präemption
  mit getrennten Globals/PCB/`sysinfo` (`ABAB…`), Yield/`wait PID`, 7-Slot-Grenze
  sowie Slot-Wiederverwendung mit vollständiger Nullung und `SCRATCH=0`.
- **Benchmarks:** Vollsuite `build/benchmarks.json` (Messstand 18.12.2026): CPU 0,514
  Mio. Instruktionen/s bester Lauf; Boot bis Shell-Exit 795.903 Zyklen/1,383 s;
  Boot+fib 1.688.909 Zyklen/2,967 s; Profiler `fib` 39.871 Schritte/0,195 s;
  Desktop 1 Frame/13,73 Mio. Zyklen/24,57 s; Shapes 6 Frames/25,84 Mio. Zyklen/47,49 s;
  GFS-Host-Write 484 MiB/s (In-Memory, kein Gast-I/O). Compiler aktuell 19.12.2026
  (`build/compiler_bench.json`): O0/O1 Stack nahezu identisch; O2 IR verkleinert Apps
  um 58,4–60,7 % gegenüber O0 (z. B. `fib` 13.908 → 5.572 B). IR O2 vs. Stack O2
  (18.12.2026): dynamische Instruktionen `fib` 39.871 → 15.123 (−62,1 %), `sort`
  −75,6 %, `desktop` −87,6 %, `shapes` −88,4 % (`build/ir_before.json`,
  `build/ir_after.json`). O3 vs. O2 (19.12.2026, `build/ir_o2.json`/`build/ir_o3.json`):
  Größe −0,53 bis −1,05 % (`fib` 5.572 → 5.540 B, `sort` 6.028 → 5.996 B, `desktop`
  12.164 → 12.036 B, `shapes` 10.944 → 10.848 B), dynamische Instruktionen −0,24 bis
  −1,44 % (`fib` 15.006 → 14.790, `sort` 42.550 → 42.447, `desktop` 1.336.016 →
  1.332.604, `shapes` 2.682.424 → 2.654.972); Exit, Frames und Ausgaben identisch,
  Spill-Zahlen unverändert.
- **Build (Stand 21.12.2026):** `build/genesis.img` 1.310.720 Byte, SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`; Kernel 243.448 Byte
  (Code 153.564, Daten 89.848); Bootloader 435 Byte; 8 Apps, 12 Root-Dateien, fsck clean.
  Aktuelle Benchmarks siehe `BENCHMARKS.md` Abschnitte 13–17 (21.12.2026: Boot 0,629 s,
  CPU 2,747 Mio. Inst./s, Scheduler 1,127 s).

## 2. Objektive Bewertung nach Kriterien (Abschnitt 43)

| Kriterium | Einschätzung | Begründung |
|---|---|---|
| Technische Eigenständigkeit | **hoch für den Kern** | ISA, VM, Assembler, Linker, Sprache, Compiler, Bootloader, OS, FS, Shell, GUI-Demo und Apps sind eigenständig; Host bleibt Python. Kein bestehendes OS/Compiler umbenannt. |
| Korrektheit | **gut im getesteten Umfang** | 216 grüne Tests inkl. IR-/O3-Differentialtests, Fuzzing, fsck-Strukturprüfungen sowie User-Mode-/Isolations-/Syscall-/Scheduler-/Slot-Wiederverwendungs-Tests; Grenzen: kleine Testmenge, keine Coverage, Gast-Verzeichnisoperationen nur auf Root-Ebene, GUI mit IR nicht pixelweise verglichen. |
| Stabilität | **mittel** | Boot/Shell/Apps/FS stabil in Tests; User-Faults beenden nur den Prozess (Shell läuft weiter), Kernel-Faults paniken; Stack-Überläufe bleiben ungeschützt, kein Heap, keine MMU. |
| Sicherheit | **mittel** | Host-Isolation über VM, Base-and-Bound-User-Mode mit MMIO-Sperre und privilegierten Instruktionen/CSRs (CPU- und Boot-Tests), Slot-Nullung bei Wiederverwendung und `SCRATCH`-Nullung beim Wechsel (Boot-Test), Format-/Bounds-Validierung, FNV-Erkennung; Grenzen: kein Paging/NX/W^X, FNV statt Signatur, keine Dateirechte/Capabilities/Krypto. |
| Performance | **niedrig (Interpreter)** | ~0,5 Mio. Instruktionen/s; GUI im O1-Image nicht interaktiv; kein JIT; lineare Regalloc im IR-Backend ab O2 senkt App-Instruktionen um 62–88 %. Gemessen, nicht geschätzt. |
| Erweiterbarkeit | **mittel** | Klare Module, ISA aus JSON, eigene Tools, gute Doku; IR + lineare Regalloc und lokale O3-IR-Pässe vorhanden, aber kein CSE/LICM/Inlining, kein Heap, keine Modul-/Struct-Sprachmittel, monolithische Shell. |
| Benutzerfreundlichkeit | **mittel für CLI/Shell** | Ein-Befehl-Build/Boot/Test; Shell einfach (keine Pipes/Umleitung/Autocomplete); GUI nur Demo. |
| Compilerqualität | **funktional, mit erstem Optimierungsbacken** | Saubere Diagnosen, Typprüfung, Bounds, AST-Optimierung, 3-Adress-IR mit CFG/Liveness, lineare Scan-Regalloc und Peepholes ab O2, lokale IR-Pässe ab O3 (Falten, Identitäten, Copy-/Konstanten-Propagation, DCE, Jump-Threading); Grenzen: kein SSA, kein CSE/LICM/Inlining, Spill-Everywhere über Calls, Bounds-Check-Elim. nur für Konstanten, kein Self-Hosting. |
| Qualität des Betriebssystems | **Prototyp mit Prozesskern** | Monolithischer Kernel mit FS/Shell/Recovery, 7 User-Slots, Syscall-ABI, PCB-Tabelle und präemptivem Round-Robin-Scheduler; keine MMU/Heap/Threads/IPC/Signale/Dateisyscalls/Rechte; GFS ohne Journaling; Shell kooperativ. |
| Vollständigkeit des Ökosystems | **niedrig–mittel** | Kernkette komplett; Netz, PKG, IDE, DB, HDL, Self-Hosting, viele Apps fehlen. |
| Reproduzierbarkeit | **mittel** | Feste Befehle, deterministische VM, JSON-Ergebnisse, Manifest/SHA256, versionierte Artefakte; kein CI/frische Umgebung getestet, Build nicht bitreproduzierbar garantiert. |
| Wissenschaftlicher Erkenntnisgewinn | **begrenzt, aber echt** | Negative Befunde (AST-Optimizer allein wirkungslos, GUI zu langsam, NOP-Slide/Ursachenanalyse, Memory-lastiger Stack-Codegen, B-Format-Kompromiss), positiver A/B-Befund (IR+Regalloc: −57 bis −60 % Größe, −62 bis −88 % Instruktionen) und Hypothesenstatus dokumentiert; keine Nutzerstudien/formalen Beweise. |
| Bootstrapping-Status | **nicht erreicht** | Stage 0/1 (Compiler in Python); kein Genesis-Compiler; ehrlich als nicht erreicht bewertet. |

## 3. Vergleich mit den ursprünglichen Zielen (Meilensteine)

| Level | Ziel | Status | Erläuterung |
|---|---|---|---|
| 1 | Virtueller Prozessor | **erreicht** | Eigene ISA/CPU, Tests. |
| 2 | Assembler-System | **erreicht** | Assembler, Disassembler, Linker, Objekt/Executable, Roundtrips. |
| 3 | Eigene Programmiersprache | **erreicht (Kern)** | Sprachkern übersetzt und ausgeführt; Sprachumfang begrenzt. |
| 4 | Bootfähiger Kernel | **erreicht** | Bootloader prüft/startet Kernel aus Disk-Image; Recovery-Shell. |
| 5 | Eigenständiges OS | **teilweise (erweitert 20.12.2026)** | FS, Shell, Apps, Persistenz, User-Mode-Slots, Syscall-ABI (0–18), Prozessverwaltung, Prioritäten/Zeitlimits, nicht blockierende IPC-Mailboxen, Dateisyscalls/`brk`-Bump-Heap und Scheduler-Benchmark funktionieren; MMU/Paging, Heap-`free`, Threads, Signale, MLFQ/Fairness und Rechte fehlen. |
| 6 | Grafisches OS | **Demo** | Native Framebuffer-Demos; keine interaktive Desktopumgebung. |
| 7 | Entwicklungsplattform | **nicht erreicht** | Toolchain nur auf dem Host, nicht innerhalb von GENESIS. |
| 8 | Selbstkompilierung | **nicht erreicht** | Kein in Genesis geschriebener Compiler. |
| 9 | Hardwarekompatibilität | **nicht erreicht** | Keine HDL-Beschreibung/Testbench. |
| 10 | Reproduzierbares Ökosystem | **teilweise** | Dokumente/JSON/deterministische Tests; Abdeckung, CI, Bitreproduzierbarkeit, viele Ökosystemteile offen. |

Weitere Auftragspunkte: mindestens 1.000 Tests **nicht erreicht** (216 substanzielle);
150+ Entwicklungsiterationen **nicht dokumentiert/erreicht** (keine erfundene Zählung;
die tatsächliche Arbeit umfasste viele Implementierungs-/Fixschritte in einer Sitzung);
30/90/365-Tage-Plan vollständig; Pflichtdokumente vollständig; Netz/PKG/IDE/DB/HDL/
Self-Hosting nicht implementiert.

## 4. Wichtigste verbleibende Probleme (priorisiert)

1. **Keine MMU/Paging, kein Heap, kein W^X/Stackschutz** →
   Isolation bleibt base-and-bound-begrenzt (feste 7 × 256 KiB; Slot-Wiederverwendung
   wird vollständig genullt, aktive Slots bleiben ohne Guard).
2. **Prozess-/Syscall-Ausbau fehlt:** Dateisyscalls (`open/read/write` auf GFS, `brk`),
   Threads, IPC, Signale, Prioritäten/MLFQ/Fairness, Zeitlimits; die Kernel-Shell läuft
   mit IE aus (kooperatives Yield), nur User-Prozesse werden präemptiert; keine
   Scheduler-/Kontextwechsel-Benchmarks.
3. **Compiler-Optimierung noch begrenzt** → IR ist TAC (nicht SSA), lokale O3-Pässe
   (Falten/DCE/Copy-Prop/Jump-Threading) vorhanden, aber kein CSE/LICM/Inlining,
   Spill-Everywhere über Calls, Bounds-Check-Elimination nur für Konstanten;
   limitiert weitere Performance und Self-Hosting.
4. **Kein Heap und zu kleine Sprache** (Structs, Byte-Strings, dynamische Arrays) →
   Self-Hosting und größere Apps blockiert.
5. **GFS1 ohne Journaling/COW/Rechte**, kontiguierlich; Gast-Verzeichnisoperationen
   nur auf Root-Ebene.
6. **Python-Interpreter langsam** → GUI im O1-Image nicht interaktiv, Tests langsam.
7. **Große Ökosystemlücken:** Netzwerk, Paketverwaltung, IDE, Datenbank, 1.000+ Tests,
   Hardware-Verilog, Self-Hosting.
8. **Sicherheit:** FNV statt Authentifizierung, kein Stackschutz, keine Rechte.

## 5. Plan für 30 / 90 / 365 Tage (Kurzfassung; Details in ROADMAP.md)

- **30 Tage:** IR + Lineare Registerallokation (erledigt 18.12.2026, `fib` −62,1 %
  Instruktionen); User-Mode, Syscalls, Prozess-PCB, Round-Robin-Scheduler (erledigt
  20.12.2026); als Nächstes Dateisyscalls/Prioritäten/Zeitlimits, physischer
  Allokator/Paging/Heap, GFS2-Härtung; Sprache um Structs/Byte-Strings/
  dynamische Arrays erweitern; ~300 Tests; Doku/JSON aktualisieren.
- **90 Tage:** Level 5 erreichen; FD-/Pipe-/Redirection-Shell mit eigenständigen
  Systemprogrammen; interaktive GUI (Events, Fenstermanager, Toolkit, Desktop-Apps);
  isoliertes Netzwerk (Switch/NIC/Sockets/Echo/Chat/HTTP); Paketverwaltung; DB (KV-Store,
  Index, kleine Abfragesprache, WAL); Formatter/Linter/Build/Test im Gast; 400–600 Tests,
  Property-/Coverage-Fuzzing, Power-Loss-Simulation, Scheduler-/Netz-/DB-Benchmarks.
- **365 Tage:** Self-Hosting Stage 2–5 mit reproduzierbarem Bootstrap; Interpreter/JIT/
  Multicore/FPU/SIMD-Experimente; Verilog/SystemVerilog-Modell mit Testbench und
  Co-Simulation + FPGA-Plan; zweite ISA als Portierungstest; formale Invarianten/
  Property-Tests/SMT; 1.000+ Tests; reproduzierbare Builds, Paket/Archiv, Abschlussbericht.

## 6. Artefakte und Reproduktion

- Quellcode: `genesis/`, `genesis/lang/`, `lib/`, `os/`, `apps/`, `spec/`, `tools/`,
  `tests/`; Dokumente im Projektwurzelverzeichnis.
- Erzeugte Artefakte: `build/genesis.img`, `build/kernel.gex`, `build/boot.bin`,
  `build/apps/*.gx`, `build/manifest.json`, `build/test_results.json`,
  `build/test_results_fast.json`, `build/benchmarks.json`, `build/compiler_bench.json`,
  `build/ir_before.json`, `build/ir_after.json`, `build/ir_o2.json`,
  `build/ir_o3.json`, `build/desktop.png`, `build/shapes.png`.
- Reproduktion:
  ```bash
  python3 tools/build.py --opt 1
  python3 -m genesis boot build/genesis.img            # interaktiv
  python3 -m genesis test --json build/test_results.json
  python3 tools/bench.py --json build/benchmarks.json --with-gui
  python3 tools/bench.py --ir-only --ir-json build/ir_after.json
  python3 tools/bench.py --ir-only --ir-backend stack --ir-json /tmp/ir_before.json
  python3 tools/bench.py --ir-only --ir-opt 2 --ir-json build/ir_o2.json
  python3 tools/bench.py --ir-only --ir-opt 3 --ir-json build/ir_o3.json
  ```
- Keine Behauptung von Hintergrundarbeit nach Sitzungsende; kein Push; keine
  externen Dienste/Kosten; nur Python-Standardbibliothek.

## 7. Schlussfolgerung

Der Stand ist ein **zusammenhängender, tatsächlich lauffähiger virtueller Computer**:
Ein selbstgebauter Bootloader startet einen selbstgebauten Kernel, dieser mountet ein
selbstgebautes Dateisystem, führt eine native Shell und acht in der eigenen Sprache
geschriebene Apps aus – inklusive echtem Gast-Framebuffer-Rendering. Die Kette ist durch
216 Tests, Screenshots und Benchmarks belegt; Apps laufen seit 20.12.2026 erzwungen im
User-Mode in getrennten Slots mit Syscall-ABI, Round-Robin-Timer-Scheduler, Slot-Nullung
bei Wiederverwendung und `SCRATCH`-Nullung beim Wechsel; der
Compiler nutzt ab O2 eine eigene IR mit CFG und linearer Registerallokation und ab O3
lokale IR-Optimierungen. Ebenso klar ist: Der große Forschungsauftrag (MMU/Paging,
Heap, Threads, IPC, Dateisyscalls, Netz, IDE, DB, Hardware, Self-Hosting, 1.000 Tests)
ist zu großen Teilen **offen** und in `LIMITATIONS.md`, `TECHNICAL_DEBT.md`, `ROADMAP.md` und
`NEXT_STEPS.md` konkret priorisiert.
