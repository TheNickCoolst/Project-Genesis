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

## D6 — Compiler ohne IR/Registerallokation (AST → Assembly)
- **Entscheidung:** Lexer → Parser → Sema → AST-Optimizer → Codegen → eigener Assembler/Linker.
- **Folgen:** Kleine, nachvollziehbare Pipeline; Optimierungen schwach (O1–O3 fast identisch),
  hoher Stack-Traffic (41 % Memory-Opcodes in fib). SSA/CFG-IR und Regalloc sind der
  geplante nächste Schritt.

## D7 — Unikernel statt Mikrokernel
- **Entscheidung:** Kernel/FS/Shell/Apps in einem Adressraum (Ring 0), kooperativer Aufruf.
- **Folgen:** Schnell bootfähig, kein Kontextwechsel/IPC nötig; keine Isolation, kein
  Scheduler, kein User-Mode-Zwang. Mikrokernel/Capabilities als Roadmap-Ziel.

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
- **Folgen:** 138 Tests, ein Befehl, maschinenlesbar; keine Coverage-Messung.

## D14 — Bewusste Nicht-Umsetzung von Netz, PKG, IDE, DB, HDL, Self-Hosting
- **Entscheidung:** Zuerst vertikaler Durchstich (Boot→Shell→FS→Apps→GUI-Demo→Tests),
  dann Dokumentation; die genannten Bereiche bleiben geplant.
- **Folgen:** Ehrlicher, funktionierender Kern; Level 5 teilweise, Level 7–9 nicht erreicht.

## D15 — Versionsverwaltung mit wenigen, nachvollziehbaren Commits
- **Entscheidung:** Git-Repository im Arbeitsordner; Build-Artefakte in `build/` werden
  versioniert, damit Ergebnisse/Screenshots/JSON direkt nachvollziehbar sind; `.gitignore`
  schließt `__pycache__`, `.pyc`, temporäre Dateien aus. Kein Push.
