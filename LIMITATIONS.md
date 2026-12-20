# BEKANNTE EINSCHRÄNKUNGEN

Dieses Dokument listet klar, was **nicht** oder nur teilweise funktioniert. Es ist die
ehrliche Grenze des aktuellen Stands (20.12.2026).

## Funktionsumfang

- **Kein Self-Hosting:** Compiler nur in Python (Stage 0/1). Kein Genesis-Compiler,
  keine Bootstrap-Kette, kein Nachweis binärer/semantischer Äquivalenz.
- **Prozesse/Threads (teilweise):** 8 PIDs (0 Kernel-Shell, 1..7 User), Zustände, PCB,
  Kontextwechsel, `spawn`/`wait`/`ps`, Prioritäts-Round-Robin mit 3 Stufen (0 hoch,
  1 normal, 2 niedrig; Quantum 1000/2000/4000 Timer-Ticks: deterministisch Zyklen,
  sonst Host-Mikrosekunden), kooperatives `SYS_YIELD`, Zeitlimits in Timer-Quanten
  (Shell `limit`, Timeout Exit 124), FIFO-IPC-Warteschlangen (4 Nachrichten à 32
  Wörter pro Prozess; `SEND`/`RECV` nicht blockierend, `RECV_WAIT` blockierend) und
  Signale (`KILL(pid, sig)`/Shell `kill`, Signale 1..31, Standardaktion beendet mit
  Exit `128+sig`; keine Handler, keine Rechteprüfung, nicht aufschiebbar). **Nicht:**
  Threads, MLFQ/Fair/Deadline, Prioritäts-Vererbung, Urheber-PID in Nachrichten,
  Signale an Prozessgruppen/Handler, Suspension/Fortsetzung, Ressourcenlimits außer
  Quanten, Prioritäts-/Zeitlimit-Benchmarks (nur ein Scheduler-Szenario in
  `BENCHMARKS.md` Abschnitt 10).
- **Isolation (teilweise):** User-Mode erzwungen, 256-KiB-Slots per Base-and-Bound,
  MMIO-Sperre, getrennte Kernel-/Trap-Stacks, privilegierte Instruktionen/CSRs,
  Fault-Recovery pro Prozess; bei Slot-Wiederverwendung wird der Slot vor der
  Payload-Kopie vollständig genullt, `SCRATCH` wird bei jedem Prozesswechsel genullt.
  **Nicht:** MMU/Paging, Copy-on-Write, NX/W^X, Guard-Pages, keine
  Dateirechte/Capabilities, keine Thread-Isolation. Kernel-Faults paniken
  weiterhin (mit `exit(1)`).
- **Dateisyscalls (teilweise, 20.12.2026):** `OPEN`/`READ`/`CLOSE`/`WRITE` für
  32-Bit-Wortdateien in GFS1 sowie `BRK`; 4 Datei-fds (`3..6`) pro
  Prozess, nur ein Write-fd global (192.000-B-Puffer, wiederverwendeter Staging-
  Bereich `0x80000`), Write-`OPEN` nur für Root-Dateien (1..23 Zeichen, kein `/`),
  Truncate beim Öffnen, Commit bei `CLOSE`/Exit/Fault, keine echten Dateirechte,
  kein Seek/Append-Modus, kein Rename/Unlink-Syscall, keine Verzeichnis-Syscalls.
- **Heap (teilweise):** `heap_init`, `heap_alloc`, `heap_free` auf `SYS_BRK`
  zwischen Image-Ende und User-Trampolin (`0x00330000`); 8-Byte-Header pro Block,
  First-Fit-Wiederbenutzung freigegebener Blöcke, 8-Byte-Ausrichtung, Nutzdaten bei
  jeder Zuteilung genullt, doppelter Free wird ignoriert. **Nicht:** Koaleszenz,
  Blockteilung, Größen-/Überlaufprüfung in `heap_free`, `realloc`, Buddy/Slab/Arena,
  GC, Ownership, Heap-Schutz, Auslagerung. Dynamische Arrays, Listen, Hashmaps, Sets,
  Queues (dynamisch), Strings als Typ fehlen weiterhin.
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
- **Shell:** 22 Befehle (inkl. `run`, `spawn`, `wait`, `ps`, `touch`, `cp`, `mv`,
  mehrfaches `cat`); keine Pipes, Umleitung, Env-Variablen, Autovervollständigung,
  Wildcards, eigenständige Systemprogramme (alles eingebaut); Hintergrundprozesse nur
  über `spawn` (max. 7), ohne Jobkontrolle/Kill; weil die Kernel-Shell mit Interrupts
  aus läuft, werden gespawnte Prozesse erst ausgeführt, wenn die Shell per `wait`/`run`
  abgibt. Kein Quoting über Leerzeichen-Trennung; Verzeichnisoperationen im Gast nur
  auf Root-Ebene; Text ohne automatisches Newline.
- **Dateisystem:** Kein Journaling, COW, Transaktionen, Snapshots, Deduplizierung,
  Kompression, Zeitstempel, Rechte, Benutzer, Symlinks, Reparatur. Nur Erkennung von
  Korruption (inkl. überlappender Extents, doppelter Namen, Kind-Widersprüchen und
  ungültiger Inode-Referenzen im Host-`fsck`). Kontiguierliche Allokation; Root im
  Boot-Image auf 16 Einträge begrenzt. Keine Power-Loss-Simulation;
  Gast-Verzeichnisoperationen nur auf Root-Ebene.
- **Bootloader:** Ein starrer Stage-1 (435 B); feste LBA-Positionen; keine
  Hardwareerkennung (außer implizitem Disk-Zugriff), keine Bootparameter, keine
  Bootkonfiguration, kein Recovery im Bootloader selbst (nur Kernel-Recovery-Shell).
- **CPU/VM:** Kein JIT, keine Block-/Decode-Optimierung, kein Multicore, keine
  externen Interruptleitungen (nur Timer-IRQ), keine MMU/Paging, keine
  FPU/SIMD/Vektorinstruktionen, kein Netzwerkgerät, keine Audit-/Trace-Infrastruktur
  außer `--trace`/Debugger. `fence` ist No-op; `wfi` ist im Kernel No-op und im
  User-Modus privilegiert. Timerprüfung vor jedem Fetch kostet Host-Zeit.
- **Sprache:** Keine Structs, Enums, Generics, Module/Namespaces (nur `use`-Expansion),
  sicheren Referenzen, Closures, Exceptions, Destruktoren, Nebenläufigkeit,
  Ressourcenbudgets, Seiteneffektanalyse, Contracts, Compile-Time-Tests.
- **Compiler:** 3-Adress-IR (nicht SSA) mit CFG/Liveness und lineare Scan-Allokation
  ab O2 (O0/O1 Stack-Backend). O2 bleibt ohne IR-Pässe (Benchmark-Baseline); O3 führt
  zusätzlich den IR-Optimierer aus (Falten, Identitäten, lokale Copy-/Konstanten-
  Propagation, DCE, CFG-Cleanup/Jump-Threading). Kein CSE/LICM/Inlining/TCO, kein
  Scheduling, kein Coalescing/Intervall-Splitting, kein PGO/LTO; O3-Pässe sind lokal
  und erzielen im Benchmark vom 19.12.2026 gegen O2 bei vier Apps moderate Gewinne
  (Größe −0,53 bis −1,05 %, dynamische Instruktionen −0,24 bis −1,44 %).
  Bounds-Check-Elimination nur für konstante Indizes (keine Bereichsanalyse für
  dynamische Schleifenindizes). Alle allokierbaren Register sind caller-saved →
  Spill-Everywhere für über Calls lebende Werte; die Call-Liveness ist instr-genau
  (Review-Fix für Schleifenwerte). Wegen des 16-Bit-Offsets sind höchstens 8192
  Spill-Slots pro Funktion adressierbar (darüber CompileError). 9 feste + dieselben 24
  generierten Differentialprogramme für O2 und O3 (ein Generator, keine formale
  Semantikreferenz), kein vollständiges Sprach-Compiler-Testkorpus, keine
  Coverage-Messung; GUI-Frames werden mit IR nicht pixelweise gegen Stack verglichen.
- **Tests:** 179 statt Ziel 1.000; kein Coverage-Feedback-Fuzzing, keine echten
  Property-Tests, keine Power-Loss-Tests, keine Scheduler-/Netzwerk-/DB-Benchmarks;
  Prozessisolation, Syscall-ABI, Slot-Wiederverwendung und Round-Robin-Scheduling sind
  durch CPU-/Boot-Tests abgedeckt, aber nicht formal verifiziert.
- **Formale Verifikation:** Keine Beweise, kein SMT/Modellchecking; nur Unit-/Fuzz-Tests.
- **Hardware:** Keine Verilog-/SystemVerilog-Beschreibung, keine FPGA-Synthese, kein
  physischer Prozessor. (Auch nichts dergleichen behauptet.)
- **Dokumentation:** Vollständigkeit der Pflichtdokumente ja; sources sind nicht
  automatisch gegengeprüft; keine automatische Doku-Generierung außer `isa-doc`.
- **Build/Installation:** Kein Installer, kein Paket, kein Docker/Container; Voraussetzung
  Python ≥ 3.10 + POSIX-Terminal; Build-Zeitstempel nicht bitreproduzierbar garantiert.
  Keine frische Umgebung/CI getestet (nur die Cloud-Sandbox).
- **Leistung:** Keine Vergleichsimplementierung, keine Energiemessung, keine Messung
  von Gast-Block-I/O, Scheduler-Kontextwechseln (nur Zähler, kein Benchmark), DB/Netz
  (nicht vorhanden). GUI nicht interaktiv schnell.
- **Sicherheit:** Keine kryptografische Integrität/Authentifizierung, keine
  Berechtigungen, kein Schutz vor bösartigem Code in Kernel/Shell (nur Apps laufen
  isoliert im User-Modus); FNV und Inode-Summen sind nur versehentliche-Korruptions-
  Erkennung; `SCRATCH` ist nicht Teil des Kontextblocks und wird bei jedem
  Prozesswechsel genullt.

## Nicht erreichte Qualitätsstufen

- Level 5: **teilweise** (FS/Shell/Apps, Prozess-PCB, Syscalls, Round-Robin und
  Basis-Isolation ja; MMU/Paging, Threads, IPC, Rechte, Vergleichsmessungen nein).
- Level 6: **Demo** (Rendering ja; interaktive Desktopumgebung nein).
- Level 7: **nicht erreicht** (keine Toolchain innerhalb von GENESIS).
- Level 8: **nicht erreicht** (kein Genesis-Compiler).
- Level 9: **nicht erreicht** (keine Hardwarebeschreibung).
- Level 10: **teilweise** (reproduzierbare Befehle/Doku/JSON; Abdeckung/Build-Determinismus lückenhaft).
