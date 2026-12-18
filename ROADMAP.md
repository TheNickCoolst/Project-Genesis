# ROADMAP UND ENTWICKLUNGSPLAN

Ausgangspunkt: funktionierender Stand 0.1.0 (18.12.2026), 138 Tests grün. Der Plan ist
realistisch in Phasen gegliedert; Aufwände sind Schätzungen, keine Zeitzusagen. Leitlinie:
zuerst Korrektheit/Isolation schaffen, dann Breite (Netz, PKG, IDE, DB), dann Self-Hosting
und Hardware.

## Nächste 30 Tage — Vom Demosystem zur belastbaren Plattform

**Ziel:** Compiler mit IR/Regalloc, erste Prozess-/Isolation-Grundlagen, Testabdeckung
auf ~300 substanzielle Tests, alle bekannten P1-Schulden begonnen oder gelöst.

1. **Woche 1 — Compiler-IR und Registerallokation (TD-03, TD-06)**
   - 3-Adress-/SSA-IR mit CFG, Liveness, Linear-Scan-Registerallokation für `a0..a7,
     t0..t2`, Peephole; Bounds-Check-Elimination für nachweisbar sichere Indizes.
   - Differentialtests O0 vs. O2 auf generierten Programmen; Benchmarks dynamische
     Instruktionen/Größe vorher/nachher (ersetzt bisherige wirkungslose O2/O3).
   - Akzeptanzkriterium: mind. 20 % weniger dynamische Instruktionen bei `fib`/`sort`
     ohne Verhaltensabweichung (Zahl erst nach Messung festlegen).
2. **Woche 2 — Prozessmodell, User-Mode, Syscalls (TD-01, TD-02)**
   - Kernel: Prozess-PCB, Zustände, getrennter Kernel-/User-Stack, `ecall`-ABI
     (`write`, `read`, `open/close/read/write`, `exit`, `brk`), User-Mode-Erzwingung,
     App-Loader im User-Mode, MMIO nur über Kernel.
   - Round-Robin + Priority-Scheduler mit Timer-IRQ; Kontextwechsel zählen.
   - Tests: Isolation (App kann MMIO/Kernel-Speicher nicht lesen/schreiben), Syscall-
     Validierung, Scheduling-Reihenfolge, Zeitlimit.
3. **Woche 3 — Speicherverwaltung (TD-04, TD-16)**
   - Physischer Allokator (Bitmap/Buddy), Seitentabellen/Adressräume, Copy-on-Write,
     Heap (Free-List + Slab), Stack-Guard, Nullseiten-Schutz.
   - Extreme-Speicher-/Fragmentierungstests, OOM-Verhalten, Prozess-Isolationstests.
4. **Woche 4 — Dateisystem-Härtung + Sprache (TD-07, TD-08)**
   - GFS2: Extent-Listen oder Journal/COW, geordnete Metadaten, Power-Loss-Simulation
     im Host, fsck-Reparatur für einfache Fälle, Verzeichnis-Löschen korrigieren.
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
