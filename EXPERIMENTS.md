# EXPERIMENTE

Alle hier genannten Ergebnisse sind tatsächlich ausgeführt und in `build/test_results.json`,
`build/benchmarks.json`, `build/ir_before.json` bzw. `build/ir_after.json` belegt
(Reproduktion: `python3 -m genesis test --json build/test_results.json`,
`python3 tools/bench.py --json build/benchmarks.json --with-gui`,
`python3 tools/bench.py --ir-only --ir-json build/ir_after.json`). Datum: 18.12.2026.
Hinweis: E3/E8/E9/E10 enthalten teils ältere Messwerte; die aktuellen Werte stehen in
E3 (Tabelle aktualisiert), E12 und `BENCHMARKS.md`.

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
  `shapes` mit O0/O1 (Stack-Backend) und O2/O3 (IR-Backend) (Load 0x300000, Entry
  `fn_main`); Differentialtests in `tests/test_lang.py` vergleichen Stack- und IR-Pfade
  auf Ausgabe/Exit-Code (inkl. O0-Optimierungstest); separater Test prüft
  Division-durch-0-Vermeidung durch Branch-Elimination.
- **Ergebnis (Größe Bytes / Compilezeit ms / gefaltete Ausdrücke; damaliger Lauf
  `build/benchmarks.json`, Messstand 18.12.2026; aktueller Stand siehe E13):**
  | App | O0 Stack | O1 Stack | O2 IR | O3 IR |
  |---|---|---|---|---|
  | fib | 10788 / 59,5 / 0 | 10788 / 59,0 / 37 | 4388 / 39,9 / 37 | 4388 / 40,4 / 37 |
  | sort | 11372 / 61,3 / 0 | 11372 / 61,8 / 40 | 4892 / 40,8 / 40 | 4892 / 44,4 / 40 |
  | desktop | 27860 / 154,9 / 0 | 27860 / 156,8 / 59 | 11140 / 97,1 / 59 | 11140 / 112,8 / 59 |
  | shapes | 23344 / 143,4 / 0 | 23328 / 138,9 / 43 | 9776 / 88,7 / 43 | 9776 / 89,1 / 43 |
- **Interpretation:** Der AST-Optimizer allein (O1/Stack) ist nahezu wirkungslos
  (nur `shapes` −16 B); Compilezeiten schwanken messrauschend. Ab O2 verkleinert das
  IR-Backend die Apps um 57–60 %. Die Tabelle ist der Messstand 18.12.2026, an dem O2
  und O3 identisch waren; seit 19.12.2026 führt O3 zusätzlich lokale IR-Pässe aus
  (`ir_opt.py`), O2 bleibt Baseline. Der aktuelle O0–O3-Messstand (19.12.2026) und
  O3 gegen O2 stehen in E13 sowie `BENCHMARKS.md` Abschnitten 3 und 5. Dynamische
  Instruktionen: siehe E12. Hypothese H3 ist für den AST-Optimizer allein weitgehend
  widerlegt.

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
- **Ergebnis (aktueller Lauf, `build/benchmarks.json`):** CPU 0,514 Mio. Instruktionen/s
  bester Lauf (Median 0,882 s/400.004 Instruktionen ≈ 0,454 Mio./s); Boot bis
  Shell-Exit 795.903 Zyklen/1,383 s; Boot+fib 1.688.909 Zyklen/2,967 s; Profiler
  39.871 Schritte in 0,195 s = 0,205 Mio. Schritte/s; GFS-Host-Write 131.072 Byte in
  0,258 ms ≈ 484 MiB/s, Read 0,022 ms ≈ 5583 MiB/s (In-Memory-Slice); Desktop 1 Frame
  24,57 s; Shapes 6 Frames 47,49 s (O1-Stack-Image).
- **Interpretation:** Der Python-Interpreter ist der Engpass; Host-GFS-Zahlen sind
  In-Memory-Slicing und nicht mit Gast-Block-I/O vergleichbar.

## E9 — Instruction-Mix von `fib.gx`

- **Frage:** Welche Befehle dominieren ein typisches App-Programm?
- **Aufbau:** `profile_executable(build/apps/fib.gx)`.
- **Ergebnis:** 39.871 Schritte, Exit 25, Ausgabe 157 Byte (einmal). Kategorien:
  memory 16.514 (41,4 %), arithmetic 13.942 (35,0 %), transfer 3.142 (7,9 %),
  jump 2.033 (5,1 %), branch 1.986 (5,0 %), bitwise 1.166 (2,9 %), compare 1.087 (2,7 %),
  control 1 (0,003 %). Top-Opcodes: `addi` 12.451, `lw` 9.153, `sw` 7.361, `movi` 2.344.
- **Interpretation:** Der Stack-Codegen erzeugt viele Loads/Stores. Das Profil betrifft
  das O1-Stack-Image; der A/B-Vergleich mit dem IR-Backend (O2) steht in E12
  (`fib` 39.871 → 15.123 Instruktionen, −62,1 %). Ein IR-Opcode-Profil wurde nicht
  separat erhoben.

## E10 — Gastgeführte GUI-Frames

- **Frage:** Können Desktop- und 3D-Demo vollständig im Gast gerendert werden und wie
  teuer ist das?
- **Aufbau:** `test_desktop_gui_renders_native_framebuffer`, `test_3d_shapes_demo_renders_frames`
  (nur ohne `--fast`), Bench `gui`; Host speichert PNG.
- **Ergebnis (aktueller Lauf):** Desktop: 1 Frame, 13.733.192 Zyklen, 24,57 s, 24+
  Farben, >20.000 Nicht-Hintergrund-Pixel; Shapes: 6 Frames, 25.842.200 Zyklen,
  47,49 s, 4,31 Mio. Zyklen/Frame, 10+ Farben. PNGs visuell geprüft (Desktop mit
  Fenstern/Icons/Taskleiste; Würfel mit Titel-/Fußzeile).
- **Interpretation:** Rendering funktioniert im Gast, ist aber nicht interaktiv schnell.
  Diese Läufe nutzen das O1-Stack-Image; O2-IR-Apps sind in E12 schneller
  (Desktop 2,69 s, Shapes 5,02 s), aber nicht Teil des Boot-Images. Keine Maus-/
  Fensterinteraktion vorhanden.

## E11 — Fehlschläge/Diagnosen während der Entwicklung

Siehe `ERRORS.md` und `FAILED_APPROACHES.md` (u. a. NOP-Slide nach App-Rückkehr,
Makro-Arity, B-Format, FNV statt CRC32, Root-Verzeichnis-Grenze, uninitialisiertes
skalares `let` im Stack-Backend, nicht-monotone Liveness-Intervalle). Diese negativen
Ergebnisse waren für die Korrektheit wichtig und sind dort dokumentiert.

## E12 — IR-Backend mit CFG und linearer Registerallokation (vorher/nachher, O2)

- **Frage:** Wie stark verbessert das IR-Backend (3-Adress-TAC, CFG/Liveness, lineare
  Scan-Allokation auf `a0..a7,t0`, Spills) Größe und dynamische Instruktionen bei
  gleicher Semantik?
- **Aufbau:** `tools/bench.py --ir-only` kompiliert `fib`, `sort`, `desktop`, `shapes`
  mit O2 (`load_addr=0x300000`, Entry `fn_main`), lädt die GEX1-Datei in
  `Machine(deterministic=True)` und misst Größe, dynamische Instruktionen, Zyklen,
  Wandzeit, Exit, Frames und Ausgabe-Hash. Baseline: Stack-Backend O2
  (`build/ir_before.json`); Nachher: IR-Backend O2 (`build/ir_after.json`).
  Differentialtests: `TestIRBackend` (9 feste Quellen, 24 generierte Programme,
  Apps `fib`/`sort`, Traps, Kernel-Boot mit `call_ptr`).
- **Ergebnis:**
  | App | Stack O2 Instruktionen | IR O2 Instruktionen | Änderung | Größe Stack → IR | Spills IR (forced/pressure) |
  |---|---:|---:|---:|---|---|
  | fib | 39.871 | 15.123 | −62,1 % | 10.788 → 4.388 B (−59,3 %) | 16 (16/0) |
  | sort | 178.926 | 43.699 | −75,6 % | 11.372 → 4.892 B (−57,0 %) | 24 (24/0) |
  | desktop | 10.761.348 | 1.336.783 | −87,6 % | 27.860 → 11.140 B (−60,0 %) | 64 (61/3) |
  | shapes | 23.220.657 | 2.682.956 | −88,4 % | 23.328 → 9.776 B (−58,1 %) | 54 (50/4) |
  - Exit-Codes und Verhalten gleich; `fib`-Output-SHA identisch; `sort` unterscheidet
    sich nur in der erwarteten `timer delta`-Zeile (Timer zählt Instruktionen).
  - Laufzeiten (Host): `fib` 0,034 s, `sort` 0,097 s, `desktop` 2,686 s, `shapes`
    5,016 s; Zyklen = Instruktionen.
- **Interpretation:** Die Kombination aus Registerallokation/Peepholes und weniger
  Stack-Traffic senkt dynamische Instruktionen um 62–88 % und Executable-Größe um
  57–60 %. Die Abnahmevorgabe (≥ 20 % bei `fib`) ist mit 62,1 % gemessen erfüllt.
  Grenzen: alle Spills in `fib`/`sort` sind call-bedingt (Spill-Everywhere); `desktop`/
  `shapes` haben nur 3 bzw. 4 Druck-Spills. O2 ist die Baseline ohne IR-Pässe; O3 führt
  seit 19.12.2026 lokale IR-Pässe aus (Falten, Identitäten, Copy-/Konstanten-
  Propagation, DCE, Jump-Threading); Ergebnisse O3 gegen O2 siehe E13. Kein
  CSE/LICM/Inlining, keine Bounds-Check-Elimination für dynamische Indizes.

## E13 — O3-IR-Optimierer gegen O2 (Messstand 19.12.2026)

- **Frage:** Wie stark ändern die lokalen O3-IR-Pässe Größe und dynamische
  Instruktionen gegenüber O2, ohne das Verhalten zu ändern?
- **Aufbau:** `tools/bench.py --ir-only --ir-opt 2 --ir-json build/ir_o2.json` und
  `--ir-opt 3 --ir-json build/ir_o3.json` auf denselben aktuellen Quellen
  (`fib`, `sort`, `desktop`, `shapes`, `Machine(deterministic=True)`); Details und
  Reproduktion in `BENCHMARKS.md` Abschnitt 5.
- **Ergebnis:** Größe O2 → O3: `fib` 5.572 → 5.540 B (−0,57 %), `sort` 6.028 →
  5.996 B (−0,53 %), `desktop` 12.164 → 12.036 B (−1,05 %), `shapes` 10.944 →
  10.848 B (−0,88 %). Dynamische Instruktionen: `fib` 15.006 → 14.790 (−1,44 %),
  `sort` 42.550 → 42.447 (−0,24 %), `desktop` 1.336.016 → 1.332.604 (−0,26 %),
  `shapes` 2.682.424 → 2.654.972 (−1,02 %). Exit-Codes, Frames und Ausgabe-Hashes
  sind identisch (auch `sort` mit Timer-Zeile); Spill-Zahlen unverändert.
  `ir_opt.folded` ist 0 (Sema/AST falten Literale vorher); die Gewinne stammen aus
  Identitäten, lokaler Copy-/Konstanten-Propagation, DCE, Block-Entfernung und
  Jump-Threading.
- **Interpretation:** Die O3-Pässe sind korrekt im getesteten Umfang und bringen
  deterministisch messbare, aber moderate Gewinne. Die Wandzeiten (z. B. `shapes`
  4,94 s → 4,66 s) sind Einzelwerte auf hostlastabhängiger Umgebung und kein
  belastbarer Laufzeitnachweis; die Compile-Zeiten sind ebenfalls Einzelwerte.

## E14 — User-Mode, Syscall-ABI und Round-Robin-Scheduler (20.12.2026)

- **Frage:** Laufen native Apps isoliert im User-Modus, beenden Fehler nur den
  Prozess und wechseln sich zwei rechenintensive Apps per Timer ab?
- **Aufbau:** Erster manueller Bootlauf mit zwei dynamisch gebauten Gast-Apps
  (`sa.gx`/`sb.gx`, je 8 × 500 innere Schleifendurchläufe, `putc(A/B)` ohne Yield),
  `spawn` beider Apps, `wait`, `ps`, `sysinfo`; danach automatisierte Boot-Tests mit
  zwei Apps, die getrennte Globals inkrementieren und 111 bzw. 222 zurückgeben.
- **Beobachtung (manueller Lauf):** Ausgabe beider Apps exakt `ABABABABABABABAB`
  (je 8 Marker); `sysinfo` meldete 205 Context-Switches, 202 Timer-IRQs und 1 Yield
  bei 4.045.314 ausgeführten Schritten. Der finale Boot-Test prüft dieselbe
  Wechselreihenfolge, getrennte Rückgaben (`111`/`222`), `ps`-Zustände und positive
  Zähler; die genauen Zählerwerte sind nicht als Benchmark zu verstehen.
- **Isolation/Faults:** Rogue-App mit MMIO-Schreibversuch (`0x10000010`), App mit
  Kernel-RAM-Schreibversuch (`0x00050000`) und Illegal-Opcode-App wurden mit
  `[program faulted: cause 10/10/2 at pc …]` beendet; die Shell lief weiter,
  `run hello.gx` funktionierte danach, Kernel-RAM blieb unverändert. Syscall-ABI-App
  erhielt für unbekannten Aufruf `-1`, schlechte Pointer `-2`, schlechten fd `-3`,
  für gültiges `WRITE` `3` und `GETPID` `1`; `SYS_EXIT(7)` lieferte
  `[program returned 7]`.
- **Review-Nachtrag (20.12.2026):** Die Slot-Wiederverwendung nullt vor der
  Payload-Kopie den ganzen 256-KiB-Slot (`test_slot_reuse_zeroes_previous_process_memory`
  schlug vor dem Fix mit Restbyte `0x13572468` fehl und prüft jetzt Restbytes 0 und
  `SCRATCH=0`); `SCRATCH` wird bei jedem Prozesswechsel genullt; `TIMECMP` nutzt
  `ticks()` als gemeinsame Uhrbasis (`test_timer_compare_uses_timer_clock_in_non_deterministic_mode`);
  Kernel-Faults werden am vorherigen Privilegienmodus erkannt.
- **Grenzen:** Keine MMU/Paging, kein Heap, keine Threads/IPC, keine Dateisyscalls,
  keine Prioritäten/MLFQ; keine neue Geschwindigkeitsmessung (Testwandzeiten stiegen
  durch User-Mode-/Timerprüfung, zusätzliche Prüfungen und Host-Last, siehe
  `TEST_RESULTS.md`).
