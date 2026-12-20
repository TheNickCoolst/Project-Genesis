# ROADMAP UND ENTWICKLUNGSPLAN

Stand 20.12.2026: 176 Tests grün; Woche 1 (IR + lineare Registerallokation), das
100-Punkte-Paket (lokaler O3-IR-Optimierer, Compound-Ops, Stdlib, Shell `touch`/`cp`/`mv`,
mehrfaches `cat`, CLI-/fsck-/Runner-Erweiterungen) und der Kern von Woche 2
(User-Mode-Erzwingung, Base-and-Bound-Slots, Syscall-ABI, Prozess-PCB, Round-Robin-
Timer-Scheduler) sind umgesetzt. Offen aus Woche 2: Dateisyscall-ABI (open/read/write/
close/brk), Prioritäten-Scheduler und Zeitlimits. Der Plan ist realistisch in Phasen
egegliedert; Aufwände sind Schätzungen, keine Zeitzusagen. Leitlinie: zuerst
Korrektheit/Isolation schaffen, dann Breite (Netz, PKG, IDE, DB), dann Self-Hosting
und Hardware.

## Nächste 30 Tage — Vom Demosystem zur belastbaren Plattform

**Ziel:** Compiler mit IR/Regalloc, erste Prozess-/Isolation-Grundlagen, Testabdeckung
auf ~300 substanzielle Tests, alle bekannten P1-Schulden begonnen oder gelöst.

1. **Woche 1 — Compiler-IR und Registerallokation (TD-03, TD-06) — erledigt 18.12.2026**
   - Umgesetzt: 3-Adress-TAC-IR (nicht SSA) mit CFG/Liveness, lineare Scan-Allokation
     auf `a0..a7,t0` (`t1,t2` Scratch), Spills, Peepholes; Bounds-Check-Elimination nur
     für konstante Indizes; Differentialtests (9 feste Quellen, 24 generiert, Apps) und
     Vorher/Nachher-Benchmarks (`BENCHMARKS.md` Abschnitt 4).
   - Messung: `fib` −62,1 % dynamische Instruktionen (Abnahme ≥ 20 % erfüllt), Apps
     −57 bis −60 % Größe, −62 bis −88 % Instruktionen; seit 19.12.2026 führt O3
     zusätzlich lokale IR-Pässe aus (Falten, Identitäten, Copy-/Konstanten-Propagation,
     DCE, Jump-Threading; O2 bleibt Baseline). O3-vs-O2-Benchmark 19.12.2026:
     Größe −0,53 bis −1,05 %, dynamische Instruktionen −0,24 bis −1,44 % (vier Apps;
     `BENCHMARKS.md` Abschnitt 5).
   - Offen: CSE/LICM/Inlining, SSA/Coalescing/Splitting, Bounds-Check-Elimination
     für dynamische Schleifenindizes, größere O3-Gewinne.
2. **Woche 2 — Prozessmodell, User-Mode, Syscalls (TD-01, TD-02) — teilweise erledigt 20.12.2026**
   - **Umgesetzt:** Prozess-PCB (8 PIDs, 7 User-Slots), Zustände, Kontextwechsel,
     getrennte Kernel-/Trap-Stacks, User-Mode-Erzwingung über `UBASE`/`USIZE`,
     privilegierte Instruktionen/CSRs, MMIO-Sperre, App-Loader in Slots, Fault-Recovery
     pro Prozess, Syscall-ABI (`YIELD`, `EXIT`, `PUTC`, `GETC`, `TICKS`, `RANDOM`,
     `GETPID`, `GFX_FLUSH`, `GFX_INFO`, `WRITE(fd,ptr,words)`, `TIMER_HI`), Tabellen-
     voll-Fehler, Round-Robin mit Timer-IRQ (Quantum 2000 Timer-Ticks), `spawn`/`wait [pid]`/`ps`;
     Review-Härtung: Slot-Wiederverwendung vollständig genullt, `SCRATCH` beim Wechsel
     genullt, Timer-Uhrbasis vereinheitlicht, Kernel-Fault-Klassifikation über
     vorherigen Privilegienmodus.
   - **Tests:** 5 neue CPU-Tests (Fenster/Grenzen/Privilegien/Kontext/Timer inkl.
     nicht-deterministischer Uhrbasis), 1 neuer Sprachtest (Builtins/Backends), 5 neue
     Boot-Tests (Isolation/Fault/Syscall-ABI, Timer-Präemption, Yield/`wait PID`,
     7-Slot-Grenze, Slot-Wiederverwendung/`SCRATCH`); voll 176/176, fast 174+2 skip.
   - **Offen:** Dateisyscalls (`open/close/read/write` auf GFS, `brk`), Prioritäten-/
     MLFQ-Scheduler, Zeitlimits/Ressourcenlimits, Threads, IPC/Signale, MMU/Paging,
     Heap, Guard-Pages/W^X.
3. **Woche 3 — Speicherverwaltung (TD-04, TD-16)**
   - Physischer Allokator (Bitmap/Buddy), Seitentabellen/Adressräume, Copy-on-Write,
     Heap (Free-List + Slab), Stack-Guard, Nullseiten-Schutz.
   - Extreme-Speicher-/Fragmentierungstests, OOM-Verhalten, Prozess-Isolationstests.
4. **Woche 4 — Dateisystem-Härtung + Sprache (TD-07, TD-08)**
   - GFS2: Extent-Listen oder Journal/COW, geordnete Metadaten, Power-Loss-Simulation
     im Host, fsck-Reparatur für einfache Fälle (Gast-Verzeichnis-Löschen, IR/Regalloc
     und lokale O3-Pässe sind erledigt; strukturelle fsck-Erkennung im Host existiert).
   - Sprache: Byte-String-Typ, Structs, `enum`, dynamischer Array-Typ/Heap-API,
     Testframework in Genesis; Stdlib-Erweiterung.
   - Regression + Benchmark-Berichte aktualisieren; Doku nachziehen.

## Nächste 90 Tage — Vollständiges OS und Ökosystem-Breite

**Ziel:** Level 5 erreicht, Level 6 interaktiv, Netzwerk/PKG/DB-Grundlagen, ~400–600 Tests.

1. **Shell/Systemprogramme (Tag 31–45):** Dateideskriptoren, Pipes, Umleitung,
   Hintergrundjobs, Env-Variablen, eigenständige Programme (`/bin/ls`, `cat`, `grep`,
   `cp`, `mv`, `rm`, `mkdir`, `stat`, `sysinfo`, `ps`), Skript-Interpreter mit Variablen.
2. **Interaktive GUI (Tag 40–60):** Event-Queue (Tastatur/Maus), Fenstermanager mit
   Fokus/Z-Ordnung/Dirty Rects, Toolkit (Buttons, Textfelder, Menüs, Dialoge,
   Scrollbereiche), Apps: Dateimanager, Terminal, Editor, Rechner, Einstellungen,
   Systemmonitor, Benachrichtigungen. Gast-Framebuffer bleibt primär; Host nur PNG.
3. **Netzwerk (Tag 50–70, TD-10):** isolierter virtueller Switch, NIC-MMIO, Paket-
   format/Prüfsumme, virtuelle Adressen/ARP, UDP/TCP-artige Sockets; Echo, Chat,
   Dateitransfer, HTTP-Testserver; Sicherheitstests (keine Host-Sockets, MTU-Fuzzing).
4. **Paketverwaltung (Tag 60–75):** Paketformat (Name/Version/Abhängigkeiten/Architektur/
   Dateiliste/Prüfsummen/Lizenz), lokale Repositories, transaktionale Installation/
   Entfernung/Update mit Rollback, Konfliktauflösung, Integritätsprüfung mit etabliertem
   Hash; Signatur-Konzept.
5. **Datenbank (Tag 65–80):** persistenter Schlüssel-Wert-Store auf GFS, B-Tree/Hash-
   Index, kleine Abfragesprache, Write-Ahead-Log, Transaktionen, Benchmarks (Lesen,
   Schreiben, Größen).
6. **Werkzeuge (Tag 75–90):** Formatter, Linter, Doku-Generator, Projektvorlagen,
   Build-System im Gast, Test-Runner im Gast, Sprachserver-Prototyp (Host), einfache
   IDE/Editor-Integration mit Compile/Run/Debug.
7. **Tests/Verifikation:** 400–600 Tests, Property-Tests (CPU-Invarianten, FS-Bitmap,
   Parser-Roundtrip), Coverage-Fuzzing, Differential-Optimierungstests, Power-Loss-
   Simulation; Benchmarks für Scheduler, FS, Netz, DB.

## Nächste 365 Tage — Forschung, Self-Hosting, Hardware

**Ziel:** Level 7/8/9 erreichen, Level 10 belastbar; forschungsfähige Plattform.

1. **Quartal 1 (Monate 1–3):** Die 90-Tage-Punkte abschließen; Stabilität, Doku,
   Sicherheitsmodell mit Capabilities/Rechten/Benutzern; Multi-User-Login.
2. **Quartal 2 (Monate 4–6) — Self-Hosting:**
   - Sprache für Systemprogrammierung ausbauen (Structs, Strings, Module, Generics
     oder Monomorphisierung, Fehlerbehandlung, Compile-Time-Funktionen).
   - Genesis-Compiler Stage 2 in Genesis (Lexer/Parser), Stage 3–5 vollständig;
     deterministische Kompilierung, Reproduzierbarkeitsnachweis (Bitvergleich mehrerer
     Bootstrap-Runden), Host-Abhängigkeiten dokumentieren.
3. **Quartal 3 (Monate 7–9) — Performance/Forschung:**
   - Interpreter-Optimierung (Dispatch/Decode-Cache), optional JIT/Block-Übersetzung;
     Vergleichsmessungen; Multicore-Simulation; SIMD-/Vektor- und FPU-Experimente;
     Scheduler-Strategien (MLFQ/Fair/Deadline) messen; Speicherstrategien (Buddy/Slab/
     Arena/GC) vergleichen; Compiler-Optimierungen systematisch benchmarken;
     Profil-geführte Optimierung.
4. **Quartal 4 (Monate 10–12) — Hardware & formale Methoden:**
   - Verilog/SystemVerilog-Modell der GENESIS-CPU (Registerdatei, ALU, Decoder,
     Steuereinheit, Pipeline/Hazards optional), Testbench, Co-Simulation gegen Software-
     VM mit denselben Programmen, FPGA-Implementierungsplan (keine physische Hardware
     ohne Freigabe); unabhängige zweite ISA als Portierungs-/Modularitätstest.
   - Formale Spezifikationen/Invarianten (CPU, FS, Compilerpasses) mit Property-Tests,
     Model Checking/SMT wo praktikabel; strikte Trennung bewiesen/getestet/angenommen.
   - 1.000+ substanzielle Tests, reproduzierbare Builds, vollständiges Projektarchiv,
     Installationspaket, Abschlussbericht.

## Meilenstein-Abbildung

| Meilenstein | Jetzt | 30 Tage | 90 Tage | 365 Tage |
|---|---|---|---|---|
| Level 4 Bootfähiger Kernel | erreicht | erreicht | erreicht | erreicht |
| Level 5 Eigenständiges OS | teilweise | teilweise/weit | erreicht | erreicht |
| Level 6 Grafisches OS | Demo | Demo | interaktiv | vollständig |
| Level 7 Entwicklungsplattform | nicht erreicht | Grundlagen | teilweise | erreicht |
| Level 8 Selbstkompilierung | nicht erreicht | nicht | vorbereitet | erreicht |
| Level 9 Hardwarekompatibilität | nicht erreicht | nicht | nicht | Simulation + Testbench |
| Level 10 Reproduzierbares Ökosystem | teilweise | teilweise | weit | erreicht |
