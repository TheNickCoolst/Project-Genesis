# ARCHITEKTURENTSCHEIDUNGEN (ADR-Kurzform)

## D1 — 32-Bit-RISC-Registerarchitektur, feste Befehlsbreite
- **Kontext:** Auswahl zwischen 16/32/64 Bit, Stack/CISC/RISC, fester/variabler Länge.
- **Entscheidung:** 32 Bit, 16 Register, Load/Store, 4-Byte-Befehle, Little Endian.
- **Folgen:** Einfacher Interpreter/Assembler/Disassembler; begrenzter Adressraum (4 MiB
  RAM in der VM); geringere Code-Dichte als x86/Wasm. 64 Bit/FPU/SIMD verworfen.
- **Alternativen:** Stack-CPU (nicht prototypisiert), 64 Bit (kein Bedarf), CISC (zu komplex).

## D2 — B-Format mit 16-Bit-Offset und Registern in Bits 23..16
- **Kontext:** 8-Bit-Opcode + 3 Register (12 Bit) lassen nur 12 Bit Offset (wie RISC-V).
- **Entscheidung:** Branch-Format packt zwei 4-Bit-Register über einen vollen 16-Bit-Offset
  (Bits 23..16 = rs1/rs2, Bits 15..0 = Offset; rd entfällt).
- **Folgen:** ±128 KiB Reichweite; Sonderlogik in Encoder/Decoder/Assembler/Disassembler
  (dokumentiert, getestet). Kein Delay Slot.

## D3 — FNV-1a-32 als Integritätsprüfsumme (nicht CRC32)
- **Kontext:** Bootloader (512 B) und Shell müssen Prüfsummen in wenigen Instruktionen
  berechnen; Entwicklung erzeugte zunächst fälschlich CRC32-Annahmen.
- **Entscheidung:** FNV-1a-32 (`0x811C9DC5`, `0x01000193`), 32-Bit-Wort.
- **Folgen:** Sehr einfache Gastberechnung; keine kryptografische Sicherheit; Kollisionen
  leicht konstruierbar. Kein Authentizitätsschutz. Testvektor `fnv1a32(b"") == 0x811C9DC5`.

## D4 — GENO1/GENO- und GEX1-Formate
- **Entscheidung:** GENO1-Objekt mit Header, `.text`/`.data`, Symbolen, 5 Relokationstypen;
  GEX1-Executable mit 32-Byte-Header, 16-Byte-ausgerichtetem Datensegment, FNV über Payload.
- **Folgen:** Vollständige Host-Validierung und Fuzzing; App-ABI mit Entry `fn_main` und
  Ladeadresse 0x300000; Bootloader prüft Teilmenge.

## D5 — Python als Host-Implementierung, Gastcode komplett in Genesis/ASM
- **Entscheidung:** VM, Assembler, Linker, Compiler, Werkzeuge in Python-Standardbibliothek;
  Kernel, FS, Shell, Libs, Apps als GENESIS-Maschincode.
- **Folgen:** Keine Drittanbieter-Abhängigkeiten, schnelle Entwicklung, aber Host-Python
  bleibt zwingende Abhängigkeit und Interpreter langsam (~0,5 Mio. Instruktionen/s).
- **Alternativen:** C/Rust-Host (schneller, mehr Build-Aufwand), Self-Hosting (nicht erreicht).

## D6 — Compiler ohne IR/Registerallokation (AST → Assembly) — historisch, durch D16 abgelöst
- **Entscheidung (ursprünglich):** Lexer → Parser → Sema → AST-Optimizer → Codegen → eigener Assembler/Linker.
- **Folgen:** Kleine, nachvollziehbare Pipeline; Optimierungen schwach (O1–O3 fast identisch),
  hoher Stack-Traffic (41 % Memory-Opcodes in fib). SSA/CFG-IR und Regalloc waren der
  geplante nächste Schritt und wurden mit D16 umgesetzt.

## D7 — Unikernel statt Mikrokernel (Nachtrag 20.12.2026: User-Mode-Erzwingung)
- **Entscheidung (ursprünglich):** Kernel/FS/Shell/Apps in einem Adressraum (Ring 0), kooperativer Aufruf.
- **Nachtrag 20.12.2026:** Kernel/FS/Shell bleiben Ring 0 (PID 0), Apps laufen aber
  erzwungen im User-Modus in getrennten 256-KiB-Base-and-Bound-Slots mit eigenem
  Kontextblock/Trap-Stack, Syscall-ABI und Round-Robin-Timer-Scheduler. Monolithisch
  bleibt der Kernel, eine MMU/Paging gibt es weiterhin nicht.
- **Folgen:** Prozessisolation, Fault-Recovery pro App und Mehrprogrammfähigkeit ohne
  Paging-Aufwand; feste 7 Slots, kein Copy-on-Write/Heap/Threads/IPC, Slot-Wiederverwendung
  wird seit dem Review-Nachtrag vollständig genullt, Mikrokernel/Capabilities weiter
  Roadmap-Ziel.

## D8 — GFS1 mit kontiguierlicher Allokation und 128 Inodes
- **Entscheidung:** Superblock, Inode-Tabelle (Block 1–8), Bitmap (Block 9), Daten ab 16;
  Dateien/Verzeichnisse zusammenhängend; Inode-Checksumme = Summe der Felder.
- **Folgen:** Einfacher Code, robuste fsck-Prüfung; externe Fragmentierung, Root-Wachstum
  blockiert bei belegtem Folgeblock, kein Journaling/COW.

## D9 — Text als 32-Bit-Zeichenwörter
- **Entscheidung:** Textdateien und String-Literale als Wörter (ein Zeichen in den unteren
  8 Bit, NUL-terminiert).
- **Folgen:** Einfache wortweise Verarbeitung in Genesis (kein Byte-String-Typ nötig);
  Dateigröße 4× Zeichenanzahl; `edit`/`write`-Größen in Bytes = 4·(Zeichen+1 pro Zeile/Datei).
  Interoperabilität mit C-Strings nur eingeschränkt.

## D10 — Getrennte Entry-Konvention für Kernel/Standalone vs. Apps + Host-Trampolin
- **Kontext:** Shell ruft Apps per `call_ptr` auf und erwartet Rückkehr; Host-`run` soll
  dieselbe App eigenständig starten.
- **Entscheidung:** App-GEX-Entry = `fn_main`; Wrapper `_start` bleibt im Code. Host-Loader
  setzt bei `entry != load_addr` ein `exit a0`-Trampolin bei `RAM-4` und `lr` darauf.
- **Folgen:** Kein NOP-Slide/Doppel-Ausführung mehr; Profiler misst nur echten App-Code.
  Test `test_host_loaded_app_entry_returns_via_trampoline` sichert das ab.

## D11 — Deterministische VM, Snapshots, feste Seeds
- **Entscheidung:** Timer = Zyklen, xorshift32 mit festem Seed, vollständiger Snapshot.
- **Folgen:** Reproduzierbare Tests, exakte Resume-Tests; kein echter Zeit-/Zufallsbezug
  im deterministischen Modus.

## D12 — Gast-Framebuffer, Host nur PNG-Speicherung
- **Entscheidung:** Alle Pixeloperationen/Fonts/Demos im Gast; `save_framebuffer_png`
  im Host konvertiert nur.
- **Folgen:** Echte native Grafik-Demo, aber langsam; keine Fensterverwaltung/Maus.

## D13 — Test-Runner auf `unittest`-Basis mit JSON-Ergebnis
- **Entscheidung:** Eigener `tools/test_runner.py` statt pytest (keine Drittanbieter);
  JSON mit Einzeltest-Status/Dauer; Auto-Rebuild bei veralteten Quellen; `--fast`.
- **Folgen:** 176 Tests (Stand 20.12.2026), ein Befehl, maschinenlesbar; `--list`,
  `--no-build`, `--failfast`; keine Coverage-Messung.

## D14 — Bewusste Nicht-Umsetzung von Netz, PKG, IDE, DB, HDL, Self-Hosting
- **Entscheidung:** Zuerst vertikaler Durchstich (Boot→Shell→FS→Apps→GUI-Demo→Tests),
  dann Dokumentation; die genannten Bereiche bleiben geplant.
- **Folgen:** Ehrlicher, funktionierender Kern; Level 5 teilweise, Level 7–9 nicht erreicht.

## D15 — Versionsverwaltung mit wenigen, nachvollziehbaren Commits
- **Entscheidung:** Git-Repository im Arbeitsordner; Build-Artefakte in `build/` werden
  versioniert, damit Ergebnisse/Screenshots/JSON direkt nachvollziehbar sind; `.gitignore`
  schließt `__pycache__`, `.pyc`, temporäre Dateien aus. Kein Push.

## D16 — IR-Backend mit CFG und linearer Registerallokation ab O2 (18.12.2026)
- **Kontext:** Der Stack-Codegen erzeugte hohen Stack-Traffic (41 % Memory-Opcodes in
  `fib.gx`); O1–O3 änderten die App-Größe kaum.
- **Entscheidung:** Ab `opt_level >= 2` übersetzt ein 3-Adress-TAC mit Basisblöcken/CFG
  und Liveness den AST; lineare Scan-Allokation auf `a0..a7,t0` mit `t1,t2` als Scratch,
  Spill-Slots unter dem Frame. O0/O1 bleiben Stack-Referenz. Backend über
  `backend="auto"|"stack"|"ir"` wählbar für Differentialtests/Reproduktion.
- **Folgen:** O2/O3 sind wirksam: App-Größen −57 bis −60 %, dynamische Instruktionen
  −62 bis −88 % (`fib` 39.871 → 15.123). Alle allokierbaren Register sind caller-saved →
  Spill-Everywhere über Calls; keine Bounds-Check-Elimination für dynamische Indizes.
  (Nachtrag 19.12.2026: O3 führt zusätzlich den IR-Optimierer aus, siehe D17.)
  Details: `COMPILER_DESIGN.md`, `BENCHMARKS.md`.

## D17 — IR-Optimierer nur bei O3, O2 bleibt Benchmark-Baseline (19.12.2026)
- **Kontext:** `ir_opt.py` (Falten, Identitäten, lokale Copy-/Konstanten-Propagation,
  liveness-basierte DCE, unreachable-Block-Entfernung, Jump-Threading) sollte O2 nicht
  verändern, damit die gemessene IR-Baseline (`build/ir_before.json`,
  `build/ir_after.json`, `BENCHMARKS.md` Abschnitt 4) reproduzierbar bleibt.
- **Entscheidung:** Die IR-Pässe laufen ausschließlich bei `opt_level >= 3` und sind
  konservativ: Calls, Stores, Bounds-Checks, Traps und Exits werden nie entfernt,
  Division/Modulo durch 0 oder unbekannten Divisor nie gefaltet. O2 setzt
  `ir_opt_stats is None`; O3 liefert `IROptStats`. Pipeline/Backend-Wahl bleiben sonst
  unverändert.
- **Folgen:** O3 ist nicht mehr identisch mit O2 und durch Unit-, Differential-,
  App- und Snapshot-Tests abgesichert. Der O3-vs-O2-Benchmark vom 19.12.2026
  (`build/ir_o2.json`, `build/ir_o3.json`) misst bei vier Apps 0,53–1,05 % kleinere
  Executables und 0,24–1,44 % weniger dynamische Instruktionen bei identischen
  Exit-Codes/Frames/Ausgaben. CSE/LICM/Inlining/globale Propagation fehlen weiterhin.

## D18 — User-Mode über Base-and-Bound-Fenster statt MMU (20.12.2026)
- **Kontext:** Für Prozessisolation und Fault-Recovery sollte Apps nicht mehr im
  Kernel-Modus laufen; eine MMU mit Seitentabellen wäre für den Python-Interpreter und
  den Unikernel deutlich aufwendiger als feste Slots.
- **Entscheidung:** 7 physische 256-KiB-Slots ab `0x00100000`; virtuelles User-Fenster
  `0x00300000`–`0x0033FFFF` mit `UBASE`/`USIZE`; MMIO gesperrt, Framebuffer gemeinsam
  beschreibbar; privilegierte Instruktionen/CSRs; Kontextblock (`CTXPTR`) und `KSP`
  trennen User-/Kernel-Stack; `USER_IMAGE_MAX=0x2F000`, Trampolin bei `0x330000`.
- **Folgen:** Einfache, getestete Isolation und schneller Kontextwechsel; feste
  Slotgrenzen, kein Paging/COW/NX/W^X. Vor jeder Slot-Wiederverwendung wird der ganze
  Slot genullt (`proc_zero_slot`), `SCRATCH` wird beim Prozesswechsel genullt
  (Review-Nachtrag D21).

## D19 — Syscall-ABI: `a7`=Nummer, `a0..a3`=Argumente, `a0`=Ergebnis (20.12.2026)
- **Entscheidung:** `syscall 0` mit 11 Nummern (0–10: `YIELD`, `EXIT`, `PUTC`, `GETC`,
  `TICKS`, `RANDOM`, `GETPID`, `GFX_FLUSH`, `GFX_INFO`, `WRITE(fd,ptr,words)`,
  `TIMER_HI`); unbekannt `-1`, ungültiger Pointer `-2`, ungültiger fd `-3`. Der Kernel
  prüft User-Pointer auf Ausrichtung, Fenstergrenzen, Überlauf und Wortzahl.
- **Folgen:** Konsole/Timer/RNG/GFX nur über Kernel; Dateisyscalls (`open/read/write`
  auf GFS/`brk`), Signale/IPC/Threads fehlen noch. Stdlib-Wrapper schalten automatisch
  zwischen Kernel- und User-Modus um.

## D20 — Round-Robin mit präemptivem Timer und kooperativem Shell-Yield (20.12.2026)
- **Entscheidung:** Quantum 2000 Timer-Ticks; CPU prüft vor jedem Fetch `STATUS.IE` und
  `TIMECMP` (`EXC_TIMER=12`). User-Prozesse werden präemptiert; die Kernel-Shell
  (PID 0) läuft mit Interrupts aus und gibt beim Warten per `SYS_YIELD` ab.
  `proc_schedule` sucht ringförmig ab `current+1` den nächsten `READY`-Prozess.
- **Folgen:** Zwei rechenintensive Apps wechseln sich deterministisch ab (Test
  `ABAB…`), Zähler inkl. Faults in `sysinfo`/`ps`; keine Prioritäten/MLFQ/Fair/
  Deadline, keine Zeitlimits, kein Scheduler-Benchmark.

## D21 — Review-Härtung der Prozessisolation (20.12.2026)
- **Kontext:** Der Review-Blick auf User-Mode/Scheduler fand drei Lücken: Altbytes
  eines früheren Prozesses im wiederverwendeten Slot, ein über `SCRATCH`
  weitergegebenes Wort und eine Deadline auf falscher Uhrbasis im
  nicht-deterministischen Modus; Kernel-Faults wurden anhand der PID statt des
  vorherigen Privilegienmodus eingeordnet.
- **Entscheidung:** Vor jeder Wiederverwendung wird der ganze 256-KiB-Slot genullt
  (`proc_zero_slot`, Erstnutzung auf initial genulltem RAM); `SCRATCH` wird bei jedem
  Prozesswechsel und in `proc_init` genullt; `TIMECMP = ticks() + sched_quantum` nutzt
  dieselbe Uhr wie `TIMER_LO`/die CPU-Timerprüfung (deterministisch Zyklen, sonst
  Host-Mikrosekunden); der Trap-Handler klassifiziert Kernel- vs. User-Faults am
  gesicherten vorherigen Modus (`STATUS` Bit 2) und panikt mit `EPC`. Dazu wurden
  `sysinfo` um den Fault-Zähler ergänzt, die Monitor-Stackzeile und die
  RANDOM-Doku korrigiert sowie tote Helfer (`proc_mark_ready`,
  `proc_any_user_active`) entfernt.
- **Folgen:** Keine Altbytes oder `SCRATCH`-Werte zwischen Prozessen lesbar;
  Timer-Präemption funktioniert in beiden VM-Modi; Kernel-Faults aus dem Trap-Handler
  werden nicht als User-Fault fehlklassifiziert. Kein Paging/Guard/W^X, weiterhin
  kein Scheduler-Benchmark.
