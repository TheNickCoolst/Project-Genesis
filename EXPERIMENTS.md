# EXPERIMENTE

Alle hier genannten Ergebnisse sind tatsächlich ausgeführt und in `build/test_results.json`
bzw. `build/benchmarks.json` (Reproduktion: `python3 -m genesis test --json build/test_results.json`,
`python3 tools/bench.py --json build/benchmarks.json --with-gui`) belegt. Datum: 18.12.2026.

## E1 — ISA-Kodierung, Roundtrip, ungültige Opcodes

- **Frage:** Sind alle Befehle eindeutig kodierbar, dekodierbar und disassemblierbar;
  werden ungültige Opcodes/Felder abgelehnt?
- **Aufbau:** `tests/test_isa.py` (18 Tests): Spezifikationsvalidierung, Encoder/Decoder
  für alle Kategorien, Feldgrenzen, Branch-/JAL-Alignment, unbekannte Opcodes,
  Roundtrip, `isa-doc`-Render.
- **Ergebnis:** 18/18 bestanden. `validate_spec()` liefert keine Fehler; 62 Einträge.
- **Interpretation:** Kodierung konsistent; Sonderfall B-Format (Register in Bits 23..16,
  16-Bit-Offset) funktioniert und ist getestet.

## E2 — Branch-/Call-Reichweite

- **Frage:** Welche Distanzen können Branches/Calls überbrücken, und werden
  Überschreitungen erkannt?
- **Aufbau:** `test_branch_relocation_out_of_range`: `beq` am Offset 0 auf Symbol in
  140.000 Byte Entfernung; Linker muss `LinkError` werfen. `CALL20`-Bereich analog.
- **Ergebnis:** Test bestanden (Linkerfehler). Theoretisch: `BR16` = 16-Bit-signed-Wortoffset
  = ±32.768 Befehle = ±131.072 Byte (±128 KiB); `CALL20` = 20-Bit-signed-Wortoffset
  = ±524.288 Befehle = ±2.097.152 Byte (±2 MiB).
- **Interpretation:** Große Verzeichnisse/Programme brauchen Veneers oder größere
  Formate; aktuell nicht implementiert (dokumentierte Grenze).

## E3 — Optimierungsstufen O0–O3 (differentiell und Größe)

- **Frage:** Ändern die Optimierungsstufen Größe oder Verhalten der Apps?
- **Aufbau:** `tools/bench.py::bench_compiler` kompiliert `fib`, `sort`, `desktop`,
  `shapes` mit O0/O1/O2/O3 (Load 0x300000, Entry `fn_main`); Differentialtest in
  `tests/test_lang.py` vergleicht O0 vs. O2/O3 auf Ausgabe/Exit-Code; separater Test
  prüft Division-durch-0-Vermeidung durch Branch-Elimination.
- **Ergebnis (Größe Bytes / Compilezeit ms / gefaltete Ausdrücke):**
  | App | O0 | O1 | O2 | O3 |
  |---|---|---|---|---|
  | fib | 10788 / 62,6 / 0 | 10788 / 60,2 / 37 | 10788 / 59,7 / 37 | 10788 / 60,6 / 37 |
  | sort | 11372 / 63,0 / 0 | 11372 / 63,2 / 40 | 11372 / 63,0 / 40 | 11372 / 73,0 / 40 |
  | desktop | 27860 / 197,4 / 0 | 27860 / 179,5 / 59 | 27860 / 210,2 / 59 | 27860 / 242,8 / 59 |
  | shapes | 23344 / 171,4 / 0 | 23328 / 143,0 / 43 | 23328 / 143,9 / 43 | 23328 / 145,2 / 43 |
- **Interpretation:** O1–O3 sind für diese Apps nahezu wirkungslos (nur shapes −16 B);
  Compilezeiten schwanken messrauschend, keine belastbare Beschleunigung. Ursache:
  Sema/Codegen behandeln Konstanten bereits; der AST-Optimizer zählt nur Ersetzungen.
  Hypothese H3 ist damit weitgehend widerlegt. Keine Laufzeitmessung O0 vs. O1 für Apps
  durchgeführt (nur Differential-Korrektheit).

## E4 — Deterministischer Snapshot/Resume

- **Frage:** Setzt eine aus einem vollständigen Snapshot wiederhergestellte VM die
  Ausführung exakt fort?
- **Aufbau:** `test_boot_snapshot_resume_matches_uninterrupted_run`: Boot mit Skript
  `echo one / echo two / exit`; nach 500.000 Schritten Snapshot; Referenz läuft weiter;
  frische `Machine(disk, deterministic=True)` restauriert und läuft weiter; Vergleich
  von Exit-Code, Zyklen, Ausgabe, komplettem RAM und Registern.
- **Ergebnis:** Test bestanden, alle verglichenen Werte identisch.
- **Interpretation:** Determinismus + Snapshot funktionieren für diesen Lauf; Host-
  Callbacks (`on_output`, `on_frame`) sind nicht Teil des Snapshots (im Test nicht genutzt).

## E5 — Fuzzing der Parser/Formatleser

- **Frage:** Bringen zufällige/mutierte Eingaben die Toolchain zum Absturz?
- **Aufbau:** `tests/test_toolchain.py`: 80 mutierte GENO-Objekte, 153 zufällige
  Byte-Blobs für `read_object` (Größen 0–47, 100, 500, 1024, je 3) und 80 mutierte
  Objekte → 233 Fälle; 120 mutierte GEX-Executables + 150 zufällige Blobs (0–64 B)
  → 270 Fälle. `tests/test_lang.py`: 90 zufällig mutierte Quellen + 100 zufällige
  Token-Folgen → 190 Fälle.
- **Ergebnis:** Alle Fälle liefen ohne unerwartete Exception; nur `FormatError`
  bzw. `CompileError` (Tests bestanden). Einige Mutationen blieben gültig und wurden
  akzeptiert (erwartet).
- **Interpretation:** Parser/Validator sind gegen einfache Zufallsmutationen robust;
  kein Coverage-Feedback, keine gezielten Angriffe.

## E6 — Bootloader-Größe und Fehlerfälle

- **Frage:** Passt der Stage-1-Bootloader in 512 Byte und lehnt er korrupte Kernel ab?
- **Aufbau:** Build (`tools/build.py`), Tests in `tests/test_boot.py`: LBA-0-Bytes,
  mutierte Payload, kaputte Magie, falsche Version.
- **Ergebnis:** Bootloader 435 Byte (Limit 512). Tests: `BOOT: kernel checksum mismatch`,
  `BOOT: invalid kernel header` mit Exit-Code 1; kein `GENESIS-OS`-Banner.
- **Interpretation:** Stage-1-Prüfungen greifen vor dem Kernelstart; keine multi-stage
  Recovery im Bootloader.

## E7 — Dateisystem-Korruption und Voll-Disk

- **Frage:** Werden beschädigte GFS-Images erkannt, und bleibt das Image bei
  Platzmangel konsistent?
- **Aufbau:** `tests/test_fs.py`: manipulierte Superblock-Checksumme, Inode-Checksumme,
  Bitmap-Bit, Root-Typ, abgeschnittene/überlange Images; Datei mit 1.000.000 Byte,
  danach 100.000 Byte Anhängen (muss `FsError` werfen); fsck danach sauber.
- **Ergebnis:** Alle 19 FS-Tests bestanden; `fsck` liefert jeweils Fehler ≠ 0, `GFSImage(...)`
  mit Validierung wirft `FsError`; nach fehlgeschlagener Allokation ist fsck sauber.
- **Interpretation:** Erkennung funktioniert; keine Reparatur, kein Journaling.

## E8 — CPU-/VM-, Boot-, Dateisystem- und Compiler-Leistung

- **Frage:** Wie schnell sind Interpreter, Boot, Host-Werkzeuge und Apps auf diesem Host?
- **Ergebnis:** siehe Tabelle in `BENCHMARKS.md` (CPU 0,462 Mio. Instruktionen/s;
  Boot bis Shell-Exit 0,79 Mio. Zyklen/1,42 s; Boot+fib 1,68 Mio./3,13 s;
  Profiler 39.871 Schritte in 0,215 s = 0,185 Mio. Schritte/s;
  GFS-Host-Write 131.072 Byte in 0,286 ms ≈ 438 MiB/s; Read 0,024 ms ≈ 5146 MiB/s;
  Desktop 1 Frame 26,2 s; Shapes 6 Frames 48,6 s).
- **Interpretation:** Der Python-Interpreter ist der Engpass; Host-GFS-Zahlen sind
  In-Memory-Slicing und nicht mit Gast-Block-I/O vergleichbar.

## E9 — Instruction-Mix von `fib.gx`

- **Frage:** Welche Befehle dominieren ein typisches App-Programm?
- **Aufbau:** `profile_executable(build/apps/fib.gx)`.
- **Ergebnis:** 39.871 Schritte, Exit 25, Ausgabe 157 Byte (einmal). Kategorien:
  memory 16.514 (41,4 %), arithmetic 13.942 (35,0 %), transfer 3.142 (7,9 %),
  jump 2.033 (5,1 %), branch 1.986 (5,0 %), bitwise 1.166 (2,9 %), compare 1.087 (2,7 %),
  control 1 (0,003 %). Top-Opcodes: `addi` 12.451, `lw` 9.153, `sw` 7.361, `movi` 2.344.
- **Interpretation:** Stack-basierter Codegen erzeugt viele Loads/Stores; eine
  Registerallokation ist der naheliegende nächste Optimierungsschritt (nicht gemessen).

## E10 — Gastgeführte GUI-Frames

- **Frage:** Können Desktop- und 3D-Demo vollständig im Gast gerendert werden und wie
  teuer ist das?
- **Aufbau:** `test_desktop_gui_renders_native_framebuffer`, `test_3d_shapes_demo_renders_frames`
  (nur ohne `--fast`), Bench `gui`; Host speichert PNG.
- **Ergebnis:** Desktop: 1 Frame, 13.727.256 Zyklen, 26,2 s, 24+ Farben, >20.000
  Nicht-Hintergrund-Pixel; Shapes: 6 Frames, 25.836.264 Zyklen, 48,6 s, 4,3 Mio.
  Zyklen/Frame, 10+ Farben. PNGs visuell geprüft (Desktop mit Fenstern/Icons/Taskleiste;
  Würfel mit Titel-/Fußzeile).
- **Interpretation:** Rendering funktioniert im Gast, ist aber nicht interaktiv schnell.
  Keine Maus-/Fensterinteraktion vorhanden.

## E11 — Fehlschläge/Diagnosen während der Entwicklung

Siehe `ERRORS.md` und `FAILED_APPROACHES.md` (u. a. NOP-Slide nach App-Rückkehr,
Makro-Arity, B-Format, FNV statt CRC32, Root-Verzeichnis-Grenze). Diese negativen
Ergebnisse waren für die Korrektheit wichtig und sind dort dokumentiert.
