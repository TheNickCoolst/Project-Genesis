# BEKANNTE EINSCHRÄNKUNGEN

Dieses Dokument listet klar, was **nicht** oder nur teilweise funktioniert. Es ist die
ehrliche Grenze des aktuellen Stands (18.12.2026).

## Funktionsumfang

- **Kein Self-Hosting:** Compiler nur in Python (Stage 0/1). Kein Genesis-Compiler,
  keine Bootstrap-Kette, kein Nachweis binärer/semantischer Äquivalenz.
- **Keine Prozesse/Threads:** Keine Prozesserstellung/-beendigung, PIDs, Zustände,
  Kontextwechsel, Prioritäten, Threads, IPC, Signale, Zeitlimits, Ressourcenlimits.
- **Kein Scheduler:** Keine der geforderten Strategien (FCFS, RR, Priority, SJF, MLFQ,
  Fair, Deadline, adaptiv), keine Vergleichsmessungen.
- **Keine Isolation:** Keine MMU, kein Paging, kein User-Mode-Zwang, kein getrennter
  Kernel-/User-Stack, kein W^X, keine Capabilities. Apps laufen im selben Adressraum
  und Kernel-Modus wie der Kernel; ein Bounds-Trap beendet die ganze VM.
- **Kein Heap:** Kein `malloc/free`, kein Buddy/Slab/Arena, kein GC, kein Ownership.
  Dynamische Arrays, Listen, Hashmaps, Sets, Queues (dynamisch), Strings als Typ fehlen.
- **Kein Netzwerk:** Keine virtuelle NIC, Pakete, Sockets, Protokolle, Echo/Chat/HTTP;
  nur Entwurf (`NETWORK_DESIGN.md`).
- **Keine Paketverwaltung, keine IDE, kein LSP, kein Formatter/Linter, kein
  Dependency-Resolver, keine Projektvorlagen, keine DB, kein JSON-Parser in Genesis,
  keine Kompression/Archivierung, kein Musik-Synthesizer, kein Schach, kein Kalender,
  keine Tabellenkalkulation, keine Bildbearbeitung.**
- **Native Apps:** Nur 8: `hello`, `calc`, `fib`, `guess`, `sort`, `monitor`,
  `desktop`, `shapes`. Kein interaktiver Texteditor als App (nur Shell-`edit`),
  kein Dateimanager, kein Kalender, kein Aufgabenmanager, kein Bildbetrachter,
  kein Malprogramm, kein Spiel, keine Datenbank-App, kein GUI-Terminal.
- **GUI:** Nur Framebuffer, Primitiven, Font, Desktop-Demo (1 statisches Frame),
  3D-Wireframe-Demo (6 Frames). Keine Fensterverwaltung, Maus, Events, Widgets,
  Menüs, Dialoge, Transparenz, Bilder, Compositing, gefüllte Polygone, Z-Buffer,
  Beleuchtung, Texturen, Partikel, Kollisionen, GPU.
- **Shell:** 16 Befehle; keine Pipes, Umleitung, Env-Variablen, Autovervollständigung,
  Hintergrundjobs, Wildcards, eigenständige Systemprogramme (alles eingebaut).
  Verzeichnisoperationen im Gast nur auf Root-Ebene; Text ohne automatisches Newline.
- **Dateisystem:** Kein Journaling, COW, Transaktionen, Snapshots, Deduplizierung,
  Kompression, Zeitstempel, Rechte, Benutzer, Symlinks, Reparatur. Nur Erkennung von
  Korruption. Kontiguierliche Allokation; Root im Boot-Image auf 16 Einträge begrenzt.
  Keine Power-Loss-Simulation; Gast-`rmdir` nach gelöschten Kindern fehlerhaft.
- **Bootloader:** Ein starrer Stage-1 (435 B); feste LBA-Positionen; keine
  Hardwareerkennung (außer implizitem Disk-Zugriff), keine Bootparameter, keine
  Bootkonfiguration, kein Recovery im Bootloader selbst (nur Kernel-Recovery-Shell).
- **CPU/VM:** Kein JIT, keine Block-/Decode-Optimierung, kein Multicore, keine
  Interruptleitungen, keine FPU/SIMD/Vektorinstruktionen, kein Netzwerkgerät, keine
  Audit-/Trace-Infrastruktur außer `--trace`/Debugger. `wfi`/`fence` sind No-ops.
- **Sprache:** Keine Structs, Enums, Generics, Module/Namespaces (nur `use`-Expansion),
  sicheren Referenzen, Closures, Exceptions, Destruktoren, Nebenläufigkeit,
  Ressourcenbudgets, Seiteneffektanalyse, Contracts, Compile-Time-Tests.
- **Compiler:** Keine IR, keine Registerallokation (Stack-Maschine), keine
  Bounds-Check-Elimination, kein Inlining/TCO/Loops/CSE/DCE/Peephole/PGO/LTO/Scheduling.
  O2/O3 bringen praktisch keinen Mehrwert. Kein vollständiges Sprach-Compiler-Testkorpus,
  keine generierten Differentialprogramme, keine Coverage-Messung.
- **Tests:** 138 statt Ziel 1.000; kein Coverage-Feedback-Fuzzing, keine echten
  Property-Tests, keine Power-Loss-/Prozessisolationstests, keine Netzwerk-/DB-Tests.
- **Formale Verifikation:** Keine Beweise, kein SMT/Modellchecking; nur Unit-/Fuzz-Tests.
- **Hardware:** Keine Verilog-/SystemVerilog-Beschreibung, keine FPGA-Synthese, kein
  physischer Prozessor. (Auch nichts dergleichen behauptet.)
- **Dokumentation:** Vollständigkeit der Pflichtdokumente ja; sources sind nicht
  automatisch gegengeprüft; keine automatische Doku-Generierung außer `isa-doc`.
- **Build/Installation:** Kein Installer, kein Paket, kein Docker/Container; Voraussetzung
  Python ≥ 3.10 + POSIX-Terminal; Build-Zeitstempel nicht bitreproduzierbar garantiert.
  Keine frische Umgebung/CI getestet (nur die Cloud-Sandbox).
- **Leistung:** Keine Vergleichsimplementierung, keine Energiemessung, keine Messung
  von Gast-Block-I/O, Scheduler/DB/Netz (nicht vorhanden). GUI nicht interaktiv schnell.
- **Sicherheit:** Keine kryptografische Integrität/Authentifizierung, keine
  Berechtigungen, kein Schutz vor bösartigem Gastcode innerhalb des Gasts. FNV und
  Inode-Summen sind nur versehentliche-Korruption-Erkennung.

## Nicht erreichte Qualitätsstufen

- Level 5: **teilweise** (FS/Shell/Apps ja; Prozesse/Scheduler/Isolation nein).
- Level 6: **Demo** (Rendering ja; interaktive Desktopumgebung nein).
- Level 7: **nicht erreicht** (keine Toolchain innerhalb von GENESIS).
- Level 8: **nicht erreicht** (kein Genesis-Compiler).
- Level 9: **nicht erreicht** (keine Hardwarebeschreibung).
- Level 10: **teilweise** (reproduzierbare Befehle/Doku/JSON; Abdeckung/Build-Determinismus lückenhaft).
