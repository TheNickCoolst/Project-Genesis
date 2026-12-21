# BENCHMARKS

Es gibt fünf Messstände:

- **21.12.2026 (aktueller Quellstand, Boot-Fast-Path in `Machine.step`):**
  Vorher/Nachher auf demselben Image (SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`), Dateien
  `build/benchmarks_before_boot.json` und `build/benchmarks_after_boot.json`;
  206/206 Tests grün in 131,3 s. Werte und cProfile-Analyse in Abschnitt 13.
- **21.12.2026 (vorheriger Stand, Debugger-/Profiler-Decode-Cache):**
  Vorher/Nachher auf demselben Image (SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`), Dateien
  `build/benchmarks_before_debug.json` und `build/benchmarks_after_debug.json`;
  205/205 Tests grün in 143,9 s. Werte in Abschnitt 12; die Abschnitte 1–11 bleiben
  die datierten Vergleichsmessungen.
- **21.12.2026 (vorheriger Stand, CPU-Interpreter-Hot-Path):** Vorher/Nachher
  auf demselben Image (SHA256 `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`),
  Dateien `build/benchmarks_before.json` und `build/benchmarks_after.json`;
  203/203 Tests grün in 144,2 s. Werte in Abschnitt 11.
- **20.12.2026 (historisch, nicht neu gemessen):** nach Signalen/Kill,
  IPC-Warteschlangen mit blockierendem `RECV_WAIT` und Heap-`free`; Image-SHA256
  `03bdee9f84519770e595dbf3a3388e8f221301f789115bae89cd948d5a73049d`, Kernel
  161.984 B = 105.480 B Code + 56.464 B Daten; 179/179 Tests grün. Keine neuen
  Benchmarks; die Werte unten gelten für den vorherigen Build.
- **20.12.2026** (Build nach Dateisyscalls/`brk`/Bump-Heap, Prioritäten,
  Zeitlimits und IPC-Mailboxen; Image-SHA256
  `5680e12b56a1064d6aa048ce0b8a816292cdc3c9c7e672af3f8bf152a9f87585`, Kernel
  151.304 B = 98.904 B Code + 52.360 B Daten; 178/178 Tests grün): vollständige
  Suite ohne GUI-Überspringen neu gemessen (`build/benchmarks.json`,
  Zeitstempel `2026-12-20T22:58:03Z`), inklusive neuem Scheduler-Abschnitt.
  Werte in Abschnitt 10; die Abschnitte 1–8 bleiben datierte Vergleichsbasis vom
  18./19.12.2026. Gilt für Build `5680e12b…`, nicht für den späteren Quellstand.
- **20.12.2026** (historisch, vor Dateisyscalls/`brk`/Prioritäten/IPC; Image-SHA256
  `422d86aa39c53c87a7dfd4706de0d8c65fb96cfe3bc91b7c6ed1300539b4b08e`, Kernel
  123.232 B = 74.684 B Code + 48.512 B Daten; 176/176 Tests grün): Benchmarks in
  den Abschnitten 1–8 wurden nach diesen Änderungen nicht neu gemessen.
- **19.12.2026** (historisch, Image-SHA256
  `9b39e509741bcb21218c0f9e58d8832b6c2cd572e3c7da2ff18c9373353f722e`): vollständige
  Suite `build/benchmarks.json`, IR-Vorher/Nachher `build/ir_before.json` und
  `build/ir_after.json` (jeweils O2). Die Abschnitte 1, 2, 4, 6, 7 und 8 sowie das
  Debugger-/Profiler-Profil sind dieser Messstand.
- **19.12.2026** (Image-SHA256
  `0a84202368165c6a12d871ac5c535be03d9be004617d66d08a1d7d3337c57324`, Kernel 99.188 B
  = 53.776 B Code + 45.380 B Daten, 12 Root-Dateien): Compiler-Messung O0–O3
  (Abschnitt 3, `build/compiler_bench.json`) und O3-vs-O2-Laufzeitmessung
  (Abschnitt 5, `build/ir_o2.json`, `build/ir_o3.json`).

Es sind **keine** Hochrechnungen auf native Hardware oder andere Hosts; Wandzeiten
schwanken mit der Host-Last, Instruktions- und Zykluszahlen sind deterministisch.
Es gibt keinen Vergleich zu einer nativen Baseline (z. B. C), keine Energiemessung;
DB/Netz sind nicht implementiert. Scheduler-/Kontextwechsel-Messung: Abschnitt 10
(seit 20.12.2026 vorhanden, ein Szenario mit zwei `fib.gx`).

## 1. CPU-Interpretation (Host-Wandzeit, Messstand 18.12.2026)

Programm: Assembler-Schleife mit 200.000 Iterationen, 3 Läufe à 400.004 Instruktionen
(`li`/`movi`/`addi`/`bne`/`exit`), `Machine(deterministic=True)`.

| Metrik | Wert |
|---|---|
| Instruktionen gesamt je Lauf | 400.004 |
| Zyklen je Lauf | 400.004 (1,0 Zyklus/Instruktion im Interpreter) |
| Wandzeit (3 Läufe) | 0,960 s / 0,882 s / 0,778 s |
| Median | 0,882 s |
| Bester Durchsatz | **0,514 Mio. Instruktionen/s** (≈ 0,51 Mcyc/s) |
| Schlechtester | 0,417 Mio. Instruktionen/s |

## 2. Boot und App-Start (gesamter Gast, Host-Wandzeit, Messstand 18.12.2026)

| Lauf | Zyklen | Wandzeit | Mio. Zyklen/s | Exit |
|---|---|---|---|---|
| Boot bis Shell `exit` | 795.903 | 1,383 s | 0,576 | 0 (exit) |
| Boot + `run fib.gx` + `exit` | 1.688.909 | 2,967 s | 0,569 | 0 (exit) |

Der Boot umfasst Bootloader, Kernel-Start, GFS-Mount, `fsck` über 12 Dateien und Shell.
Das Boot-Image wird mit `--opt 1` gebaut und nutzt daher den Stack-Backend-Pfad; die
IR-Backend-Messung der Apps steht in Abschnitt 4 (historisch) und Abschnitt 5 (aktuell).

## 3. Compiler (Host, `apps/*.gen`, Load 0x300000, Entry `fn_main`, Messstand 19.12.2026)

O0/O1 nutzen das Stack-Backend, O2/O3 das IR-Backend (`backend="auto"`).
Quelle: `build/compiler_bench.json`, Zeitstempel `2026-12-19T15:19:30Z`.

| App | O0 Stack Bytes / ms | O1 Stack Bytes / ms | O2 IR Bytes / ms | O3 IR Bytes / ms | gefaltete Ausdrücke O1 |
|---|---|---|---|---|---|
| fib | 13.908 / 78,1 | 13.908 / 77,5 | **5.572 / 62,0** | **5.540 / 53,2** | 41 |
| sort | 14.492 / 90,3 | 14.492 / 90,9 | **6.028 / 58,5** | **5.996 / 61,9** | 44 |
| desktop | 30.980 / 194,9 | 30.980 / 198,6 | **12.164 / 121,2** | **12.036 / 101,6** | 63 |
| shapes | 26.464 / 161,8 | 26.432 / 243,9 | **10.944 / 187,2** | **10.848 / 174,5** | 47 |

- Der AST-Optimizer allein (O1/Stack) ändert fast nichts: `fib`/`sort`/`desktop`
  bleiben gleich, nur `shapes` wird 32 Byte kleiner (26.464 → 26.432 B).
- Das IR-Backend ab O2 verkleinert die Executables um **58,4–60,7 %** gegenüber O0
  (`fib` −59,94 %, `sort` −58,40 %, `desktop` −60,74 %, `shapes` −58,65 %).
  O2 führt keine IR-Pässe aus und bleibt die Benchmark-Baseline.
- O3 führt zusätzlich den IR-Optimierer aus (`ir_opt.py`) und verkleinert gegenüber
  O2 um weitere 32–128 Byte (0,53–1,05 %); Details und Laufzeitwerte in Abschnitt 5.
- Die Compile-Zeiten (ms) sind Einzelmessungen desselben Prozesses; die Größen sind
  deterministisch, die Zeiten schwanken mit Host-Last und Cache-Effekten (die
  O0→O3-Reihenfolge begünstigt spätere Stufen). Keine Zeitspalte als Beschleunigung
  interpretieren.
- IR-/CFG-/Regalloc-Statistiken für O2 (aus `build/compiler_bench.json`):

| App | IR-Funktionen | Basisblöcke | CFG-Kanten | Spills gesamt | erzwungen (Calls) | Druck-Spills |
|---|---:|---:|---:|---:|---:|---:|
| fib | 47 | 272 | 280 | 21 | 21 | 0 |
| sort | 45 | 266 | 276 | 27 | 27 | 0 |
| desktop | 58 | 415 | 447 | 65 | 62 | 3 |
| shapes | 55 | 402 | 433 | 58 | 54 | 4 |

- O3 verändert die Spill-Zahlen nicht (21/27/65/58 gesamt, davon 21/27/62/54
  erzwungen und 0/0/3/4 Druck-Spills).
- Kernel-Größe (O1, `build/manifest.json`, Stand 19.12.2026): 53.776 B Code,
  45.380 B Daten, 99.188 B Executable.
- App-Größen O1 (Stand 19.12.2026): 13.192 B (`hello.gx`) bis 30.980 B (`desktop.gx`).

## 4. IR-Backend: Vorher/Nachher (O2, `Machine(deterministic=True)`, Messstand 18.12.2026)

Methode: App-Quelle mit `load_addr=0x300000`, `entry_symbol="fn_main"` kompilieren,
Executable laden und bis Exit ausführen. „Vorher“ ist der Stack-Backend-Pfad bei O2
(`build/ir_before.json`, vor der IR-Umstellung gemessen); „Nachher“ ist das IR-Backend
bei O2 (`build/ir_after.json`, Befehl:
`python3 tools/bench.py --ir-only --ir-json build/ir_after.json`). Das Stack-Backend
bleibt zur Reproduktion der Baseline wählbar:
`python3 tools/bench.py --ir-only --ir-backend stack --ir-json <datei>`.

| App | Backend | Größe B | dynamische Instruktionen | Zyklen | Wandzeit s | Exit | Frames | Ausgabe |
|---|---|---:|---:|---:|---:|---:|---:|---|
| fib | Stack O2 | 10.788 | 39.871 | 39.871 | 0,086 | 25 | 0 | 157 B, SHA `30c85d…a6c7` |
| fib | **IR O2** | **4.388** (−59,3 %) | **15.123** (−62,1 %) | **15.123** | 0,034 | 25 | 0 | 157 B, identischer SHA |
| sort | Stack O2 | 11.372 | 178.926 | 178.926 | 0,356 | 0 | 0 | 171 B, SHA `317e9e…e769` |
| sort | **IR O2** | **4.892** (−57,0 %) | **43.699** (−75,6 %) | **43.699** | 0,097 | 0 | 0 | 170 B, siehe Hinweis |
| desktop | Stack O2 | 27.860 | 10.761.348 | 10.761.348 | 21,723 | 0 | 1 | leer |
| desktop | **IR O2** | **11.140** (−60,0 %) | **1.336.783** (−87,6 %) | **1.336.783** | 2,686 | 0 | 1 | leer |
| shapes | Stack O2 | 23.328 | 23.220.657 | 23.220.657 | 45,262 | 0 | 6 | leer |
| shapes | **IR O2** | **9.776** (−58,1 %) | **2.682.956** (−88,4 %) | **2.682.956** | 5,016 | 0 | 6 | leer |

Hinweise:
- Die Ausgabe von `sort.gen` enthält die Zeile `timer delta = <N> ticks`. Da der Timer
  die Zyklen zählt, unterscheiden sich genau diese Zahl, die Ausgabelänge (170 statt 171
  Byte) und damit der SHA256; alle anderen Zeilen (sortierte Werte, Checksumme, `sorted =
  true`, Suchindex) sind identisch. Der Differentialtest vergleicht die Ausgabe mit
  normalisierter Timer-Zeile.
- `fib` liefert denselben Output-SHA256 `30c85d…a6c7` und Exit 25; die Vorgabe von
  mindestens 20 % weniger dynamischen Instruktionen ist mit **62,1 %** gemessen erfüllt
  (keine Schätzung).
- `desktop` und `shapes` rendern dieselbe Anzahl Frames (1 bzw. 6) und enden mit Exit 0.
- Die Zyklen sind im Interpreter gleich den Instruktionen (1,0 Zyklus/Instruktion).
- Die Stack-Spalten stammen aus der vor der Umstellung gemessenen Baseline; die
  IR-Spalten wurden nach der Umstellung gemessen. Wandzeiten sind hostlastabhängig.
- Diese Vorher/Nachher-Werte sind Messstand 18.12.2026 vor der Stdlib-Erweiterung. Die
  O2-Werte bleiben die reproduzierbare Baseline (Stack-Backend per `--ir-backend
  stack`); aktuelle O2- und O3-Werte stehen in Abschnitt 3 und 5.

## 5. O3 vs. O2 (IR-Optimierer, Messstand 19.12.2026)

Methode: aktuelle Quellen mit `Machine(deterministic=True)` und
`python3 tools/bench.py --ir-only --ir-opt 2 --ir-json build/ir_o2.json` bzw.
`--ir-opt 3 --ir-json build/ir_o3.json`. Beide Läufe nutzen dasselbe Image bzw.
dieselbe Stdlib (SHA `0a842023…`); Dateien: `build/ir_o2.json`
(`2026-12-19T15:19:21Z`), `build/ir_o3.json` (`2026-12-19T15:19:29Z`).

| App | Größe O2 B | Größe O3 B | Δ Größe | Instruktionen O2 | Instruktionen O3 | Δ Instruktionen | Wandzeit O2 s | Wandzeit O3 s | Exit | Frames | Ausgabe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| fib | 5.572 | **5.540** | −32 (−0,57 %) | 15.006 | **14.790** | −216 (−1,44 %) | 0,022 | 0,025 | 25 | 0 | 157 B, SHA `30c85d…a6c7`, identisch |
| sort | 6.028 | **5.996** | −32 (−0,53 %) | 42.550 | **42.447** | −103 (−0,24 %) | 0,067 | 0,065 | 0 | 0 | 170 B, SHA `cddf0d…f7df`, identisch |
| desktop | 12.164 | **12.036** | −128 (−1,05 %) | 1.336.016 | **1.332.604** | −3.412 (−0,26 %) | 2,417 | 2,291 | 0 | 1 | leer |
| shapes | 10.944 | **10.848** | −96 (−0,88 %) | 2.682.424 | **2.654.972** | −27.452 (−1,02 %) | 4,943 | 4,662 | 0 | 6 | leer |

Zyklen sind im Interpreter gleich den Instruktionen (1,0 Zyklus/Instruktion).
Exit-Codes, Frames und Ausgabe-Hashes sind in allen vier Apps identisch; `sort` ist
auch in der Timer-Zeile zeichengleich (gleicher SHA256, 170 Byte).

Pässe-Statistik des O3-Laufs (`ir_opt` in `build/ir_o3.json`):

| App | identities | propagated | dead_removed | blocks_removed | jumps_threaded | rounds | folded |
|---|---:|---:|---:|---:|---:|---:|---:|
| fib | 2 | 14 | 1 | 49 | 52 | 70 | 0 |
| sort | 2 | 14 | 1 | 48 | 52 | 67 | 0 |
| desktop | 6 | 17 | 1 | 87 | 97 | 86 | 0 |
| shapes | 6 | 17 | 1 | 79 | 89 | 83 | 0 |

Einordnung:
- `folded` ist in allen vier Apps 0, weil Sema/AST-Pipeline Literale bereits vor der
  IR-Stufe falten. Die messbaren Gewinne kommen aus Identitäten, lokaler Copy-/
  Konstanten-Propagation, DCE, Entfernen unerreichbarer Blöcke und Jump-Threading.
- Die deterministischen Gewinne sind moderat: Größe −0,53 bis −1,05 %, dynamische
  Instruktionen −0,24 bis −1,44 %. Wandzeiten einzelner Läufe sind hostlastabhängig
  und belegen keine belastbare Laufzeitbeschleunigung; die deterministischen
  Instruktionszahlen sind das belastbare Maß.
- Die Spill-Zahlen sind gegenüber O2 unverändert (fib 21, sort 27, desktop 65, shapes
  58; davon erzwungen 21/27/62/54, Druck 0/0/3/4).
- Compile-Zeiten aus den Einzelmessungen (`compile_ms`): O2 67,7 / 62,5 / 132,7 /
  166,7 ms, O3 55,3 / 68,3 / 124,4 / 108,0 ms (fib/sort/desktop/shapes). Sie sind
  Einzelwerte mit Cache-/Host-Effekten und keine belastbare O2-vs-O3-Zeitmessung.
- Reproduktion:
  `python3 tools/bench.py --ir-only --ir-opt 3 --ir-json build/ir_o3.json`
  (und mit `--ir-opt 2` für die Baseline).

## 6. Debugger/Profiler (`build/apps/fib.gx`, O1-Stack-Image, Host, Messstand 18.12.2026)

| Metrik | Wert |
|---|---|
| Schritte | 39.871 |
| Wandzeit | 0,195 s |
| Schritte/s | 0,205 Mio./s (Instrumentierung pro Schritt) |
| Exit-Code / Ausgabe | 25 / 157 Byte (einmal) |
| Top-Opcodes | `addi` 12.451, `lw` 9.153, `sw` 7.361, `movi` 2.344, `jal` 1.714 |
| Kategorien | memory 16.514, arithmetic 13.942, transfer 3.142, jump 2.033, branch 1.986, bitwise 1.166, compare 1.087, control 1 |

Das Profil misst das mit O1 gebaute Image (Stack-Backend); das IR-Backend (O2) führt
`fib` in 15.123 Instruktionen aus (Abschnitt 4), O3 in 14.790 (Abschnitt 5).

## 7. Dateisystem GFS1 (Host-Werkzeug `GFSImage`, im RAM, Messstand 18.12.2026)

**Wichtig:** Diese Zahlen messen die Python-`GFSImage`-Klasse auf einem Bytearray im
Host-RAM, nicht das Gast-Blockgerät über MMIO/LBA. Reads sind ein Bytes-Slice und
daher besonders schnell; die Zahlen sind **nicht** mit realer Disk-I/O vergleichbar.

| Operation | Messwert |
|---|---|
| Datei schreiben (131.072 Byte) | 0,258 ms ≈ **484 MiB/s** |
| Datei lesen (131.072 Byte) | 0,022 ms ≈ **5583 MiB/s** (Slice) |
| Datei löschen | 0,066 ms |
| `fsck` (Image mit 1 Datei) | 0,114 ms |
| 40 kleine Dateien anlegen | 17.940 Dateien/s |
| 40 kleine Dateien lesen | 54.590 Dateien/s |
| Im Boot-Image: `fsck` über 12 Dateien | im Gastboot enthalten; Host-`fsck` < 1 ms |

## 8. GUI/3D (Gast-Software-Rendering, Host-Wandzeit, O1-Stack-Image, Messstand 18.12.2026)

| Lauf | Frames | Zyklen | Wandzeit | Effektive Rate | Zyklen/Frame |
|---|---|---|---|---|---|
| `desktop.gx` | 1 | 13.733.192 | 24,57 s | 0,041 fps | 13,7 Mio. |
| `shapes.gx` | 6 | 25.842.200 | 47,49 s | 0,126 fps | 4,31 Mio. |

Vollständig Gastcode (Framebuffer 320×200×32); Host speichert nur PNG. Keine
GPU-Beschleunigung, keine Interaktivität. Diese Läufe nutzen das mit O1 gebaute
Boot-Image. Dieselben Apps mit dem O2-IR-Backend (Abschnitt 4) bzw. O3 (Abschnitt 5)
laufen deutlich schneller, sind aber nicht Teil des Boot-Images.

## 9. Nicht gemessene Bereiche

| Bereich | Grund |
|---|---|
| Kontextwechsel, Scheduler, Prozess-Start | einfaches Szenario in Abschnitt 10 gemessen (2× `fib.gx`); keine Prioritäts-/MLFQ-/Fairness-/Zeitlimit-Benchmarks |
| Gast-Dateisystemdurchsatz über MMIO | nicht separat gemessen (nur Host-GFS und Boot) |
| Datenbank, virtuelle Netzwerkübertragung | nicht implementiert |
| Host-CPU-/Speicherverbrauch des Python-Prozesses | nicht instrumentiert |
| Energieverbrauch | nicht messbar/erhoben |
| Native Vergleichsimplementierung | nicht erstellt |
| Version-zu-Version-Vergleich außerhalb IR O2/O3 | neben O0–O3-Größen/Compilezeiten, IR O2 vorher/nachher und O3 gegen O2 (Abschnitt 5) keine Laufzeit-Reihe über mehrere Commits; vollständige Suite nicht nach der Stdlib-Erweiterung wiederholt |

## 10. Messstand 20.12.2026 (vollständige Suite, aktueller Build)

Quelle: `build/benchmarks.json`, Zeitstempel `2026-12-20T22:58:03Z`, Image-SHA256
`5680e12b56a1064d6aa048ce0b8a816292cdc3c9c7e672af3f8bf152a9f87585`, Kernel 151.304 B
(Code 98.904, Daten 52.360), 178/178 Tests. Host-Wandzeiten schwanken mit der Host-Last;
Instruktions-/Zykluszahlen sind deterministisch.

| Messung | Wert |
|---|---|
| CPU-Interpretation | 0,746 M Instruktionen/s (best), Median 541,1 ms für 400.004 Instruktionen, 1 Zyklus/Instruktion |
| Boot bis Shell-Exit | 1,49 s, 1,26 M Zyklen, 0,84 M Zyklen/s |
| Boot + `run fib.gx` | 3,34 s, 2,83 M Zyklen |
| GFS1 Host-Write / Read | 967,7 MiB/s / 5.555,6 MiB/s (In-Memory, kein Gast-I/O) |
| Debugger-Profil `fib.gx` | 44.351 Schritte in 0,109 s = 0,41 M Schritte/s |
| Scheduler: 2× `spawn fib.gx`, `wait`, `sysinfo` | 2 Programme fertig, 103 Context-Switches, 100 Timer-IRQs, 1 Yield, Median 5,43 s, 43.575 Zyklen/Switch (3 Läufe, deterministisch) |
| GUI `desktop.gx` | 1 Frame, 26,6 s, 0,038 fps, 20,8 M Zyklen |
| GUI `shapes.gx` | 6 Frames, 58,0 s, 0,103 fps, 39,9 M Zyklen |
| Compiler-Größen O0/O1-Stack, O2/O3-IR | fib 17.996/17.996/7.292/7.260 B; sort 18.580/18.580/7.764/7.716 B; desktop 35.036/35.036/13.884/13.740 B; shapes 30.520/30.504/12.664/12.568 B |

O3 gegen O2 (Größe, gleicher Lauf): fib −32 B (−0,44 %), sort −48 B (−0,62 %),
desktop −144 B (−1,04 %), shapes −96 B (−0,76 %). Der Scheduler-Abschnitt nutzt die
Shell-Befehle `spawn`/`wait`/`sysinfo`; die Zähler kommen aus dem Gast. Keine
Prioritäts-/Zeitlimit-/MLFQ-Benchmarks; `build/ir_o2.json`/`build/ir_o3.json` wurden
nicht neu erzeugt.

## 11. CPU-Interpreter Vorher/Nachher (Messstand 21.12.2026)

Methode: `python3 -m tools.bench --json build/benchmarks_before.json` vor und
`python3 -m tools.bench --json build/benchmarks_after.json` nach der Änderung, gleicher
Host, gleiches Python 3.13, gleiches O1-Boot-Image (SHA256 `c11880e7…af32`),
deterministisches `Machine(deterministic=True)`. Die Wandzeiten schwanken mit der
Host-Last; Zyklen, Instruktionen und Gast-Ausgaben sind deterministisch und identisch.

| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| CPU-Interpretation, bester Lauf | 0,805 Mio. Instr./s | **1,870 Mio. Instr./s** | +132,2 % (2,32×) |
| CPU-Interpretation, Median (400.004 Schritte) | 505,2 ms | **214,7 ms** | −57,5 % |
| Boot bis Shell-`exit` | 2,073 s | **1,167 s** | −43,7 % (1,78×) |
| Boot + `run fib.gx` | 2,644 s | **1,486 s** | −43,8 % (1,78×) |
| Scheduler: 2× `fib.gx`, Median | 3,305 s | **1,823 s** | −44,9 % (1,81×) |
| Debugger-Profil `fib.gx` | 0,450 Mio. Schritte/s | **0,581 Mio. Schritte/s** | +29,2 % |
| Volle Testsuite | 200/200 in 234,8 s (vorheriger PR) | **203/203 in 144,2 s** | −88,4 % Wandzeit bei 3 mehr Tests |

- CPU-Benchmark: 400.004 Instruktionen, 1 Zyklus/Instruktion, unverändert; Zyklen und
  `retired` der Boot-/Scheduler-Läufe sind identisch (Boot 1.905.910 bzw. 2.385.768,
  Scheduler 103 Context-Switches, 100 Timer-IRQs, 1 Yield, 28.764 Zyklen/Switch, 2
  Programme fertig). Ausgabelängen der Boot-Läufe (596 / 833 Byte) unverändert.
- Hot-Path: PC-basierter Pre-Decode-Cache (`_icode`, physische Adresse, Feldtupel plus
  Rohwort), lokale Bindungen in `step()`/`run()`, direkte Schnellpfade für `addi`, `lw`,
  `sw`, `add`, `movi`, `beq`, `bne`, `jal`, weitere ALU-/Branch-/Byte-/Half-Opcodes,
  RAM-Zugriffe mit User-Window-/MMIO-/Framebuffer-Fallback und schnellere Kernel-Pfade
  in `read_u8/u16/u32`/`write_u8/u16/u32`. Div/Mod, Atomics, CSR/Syscall, Traps und
  Privilegienprüfungen bleiben auf dem generischen Pfad.
- Cache-Invalidierung: `load_bytes`, `load_executable`, `boot_disk`, `restore`,
  Blockgeräte-Read, alle `write_u8/u16/u32` sowie Gast-Stores (`sb`/`sh`/`sw`) leeren
  bzw. entfernen die betroffenen Einträge; zusätzlich wird das Rohwort beim Fetch
  verglichen, sodass auch direkte Änderungen an `m.ram[...]` erkannt und neu dekodiert
  werden. Timer-/Interrupt-Pfad bleibt vor dem Fetch unverändert; Tracing protokolliert
  jeden ausgeführten Befehl auch aus dem Cache.
- Neue Tests: Self-Modification per Gast-`sw` und `sb`, Host-Writes `write_u32/u16/u8`,
  direkte RAM-Änderung, `load_bytes`, `restore` sowie Trace-Log über mehrere
  Cache-Wiederverwendungen (3 neue Tests, gesamt 203).
- Das Standard-Image (`tools/build.py --opt 1`) ist unverändert: Kernel 243.448 B,
  Image-SHA256 `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
  Der Debugger/Profiler ruft zusätzlich pro Schritt `isa.decode()` auf und profitiert
  deshalb weniger (+29,2 %).

## 12. Debugger-/Profiler-Decode-Cache (Messstand 21.12.2026)

Methode: `python3 -m tools.bench --json build/benchmarks_before_debug.json` vor und
`python3 -m tools.bench --json build/benchmarks_after_debug.json` nach der Änderung,
gleicher Host, gleiches Python 3.13, gleiches O1-Image (SHA256 `c11880e7…af32`).
Gemessen wird `fib.gx` (46.078 Schritte) über `tools/bench.py::bench_debug`.

| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| Debugger-Profil `fib.gx`, Wandzeit | 0,0803 s | **0,0502 s** | −37,5 % |
| Debugger-Profil `fib.gx`, Durchsatz | 0,574 Mio. Schritte/s | **0,917 Mio. Schritte/s** | +59,8 % (1,60×) |
| Schritte / Exit / Top-Opcodes | 46.078 / 25 / `addi,lw,sw,movi` | identisch | unverändert |
| CPU-Interpretation (best) | 1,850 Mio. Instr./s | 1,872 Mio. Instr./s | Host-Rauschen, Kern unverändert |
| Volle Testsuite | 203/203 in 144,2 s | **205/205 in 143,9 s** | 2 mehr Tests, gleiche Laufzeit |

- Ursache des Gewinns: `isa.decode()` ist jetzt mit `lru_cache(maxsize=16384)` gecacht;
  `isa.decode_profile_info()` liefert `(mnemonic, category)` ebenfalls gecacht, und
  `profile_executable()` nutzt diesen Pfad statt Decode + `instructions()` pro Schritt.
  `Debugger.step()` verwendet einen Disassembler-Cache je `(word, pc)` (maximal 4096
  Einträge, danach geleert).
- Semantik: Der Cache ist an das Rohwort (und beim Disassembler an den PC) gebunden;
  selbstmodifizierter Code und Code an anderer Adresse werden neu dekodiert. Tracing
  (`trace_log`/`_trace_echo`), Breakpoints, Watchpoints, History-Texte, CPU-Zyklen,
  Scheduler-Zähler und Boot-Ausgaben bleiben unverändert.
- Neue/erweiterte Tests in `tests/test_debug.py`: Single-Step-State-Vergleich
  Debugger gegen direktes `Machine.step()` inklusive identischem `trace_log`,
  Breakpoint/Resume/Remove-Vergleich, Profil-Histogramm gegen ungecachte manuelle
  Zählung. Gesamt 205/205 grün in 143,9 s (Testausführung 140,6 s).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
  Quellen: `build/benchmarks_before_debug.json`, `build/benchmarks_after_debug.json`.

## 13. Boot-Hot-Path in `Machine.step` (Messstand 21.12.2026)

### cProfile-Befund (vor der Änderung, `exit\n`, 1.905.910 Schritte)

Aufruf: cProfile um `m.boot_disk(disk); m.run(40_000_000)` mit `build/genesis.img`,
`Machine(disk=disk, deterministic=True)`, Skript `exit\n`. Profilierte Gesamtzeit
2,063 s (Wandzeit ohne Profiler ~1,20 s); cProfile-Zeiten sind nur zur
Anteilsbestimmung, nicht als Wandzeit zu lesen.

| Funktion | tottime | Anteil |
|---|---:|---:|
| `Machine.step` | 1,035 s | 50,2 % |
| `Machine._execute` | 0,572 s | 27,7 % |
| `Machine.run` | 0,219 s | 10,6 % |
| `_struct.unpack_from` | 0,112 s | 5,4 % |
| `dict.get` | 0,109 s | 5,3 % |

`boot + run fib.gx` zeigt dasselbe Bild: `step` 1,284 s (48,9 %), `_execute`
0,733 s (27,9 %), `run` 0,280 s (10,7 %). Der Boot ist zu 100 % (bzw. 98,1 %)
Kernel-Mode; häufigste Opcodes: `addi`, `jal`, `beq`, `xor`, `mul`, `lbu`, `lw`, `sw`.

### Änderung: nur `Machine.step()`

Ein Kernel-Fast-Path in `step()` für ausgerichtete PCs innerhalb RAM (nicht User-Mode)
nutzt den bestehenden `_icode`-Cache und führt die boot-dominanten 19 Opcodes direkt
aus (`addi`, `jal`, `beq`, `xor`, `mul`, `lbu`, `lw`, `sw`, `movi`, `add`, `movhi`,
`ori`, `shli`, `bltu`, `mov`, `bge`, `sltu`, `jalr`, `bne`). User-Mode, andere Opcodes,
MMIO/Framebuffer, Traps, Timer, Trace und alle Fehlerfälle laufen unverändert über den
bisherigen `step()`/`_execute()`-Pfad. `_execute`, `run`, `Debugger` und `isa` wurden
nicht geändert.

### Messung (`python3 -m tools.bench`, gleiches O1-Image `c11880e7…af32`)

| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| Boot bis Shell-`exit` | 1,200 s / 1,588 M Zyklen/s | **0,888 s / 2,146 M Zyklen/s** | −26,0 % (1,35×) |
| Boot + `run fib.gx` | 1,524 s / 1,566 M Zyklen/s | **1,171 s / 2,037 M Zyklen/s** | −23,1 % (1,30×) |
| Scheduler 2× `fib.gx`, Median | 1,904 s | **1,508 s** | −20,8 % (1,26×) |
| CPU-Interpretation (best) | 1,780 Mio. Instr./s | **1,914 Mio. Instr./s** | +7,5 % |
| Debugger-Profil `fib.gx` | 0,896 Mio. Schritte/s | **0,978 Mio. Schritte/s** | +9,2 % |
| Volle Testsuite | 205/205 in 143,9 s | **206/206 in 131,3 s** | 1 mehr Test, −12,6 s |

- Determinismus unverändert: Boot-Zyklen 1.905.910 / `retired` identisch; Boot+fib
  Zyklen 2.385.768; Ausgabelängen 596 / 833 Byte und SHA256
  `2e556495…8a34` bzw. `609d2b8b…8bcb` identisch. Scheduler: 2 Programme, 103
  Context-Switches, 100 Timer-IRQs, 1 Yield, 28.764 Zyklen/Switch. CPU-Benchmark:
  400.004 Schritte, 1 Zyklus/Instruktion.
- Regressionstest `test_boot_output_and_cycles_stay_deterministic` prüft Zyklen,
  `retired`, Exit, Ausgabelänge und SHA256 für beide Boot-Skripte.
- Volle Suite: 206/206 grün in 131,3 s (Testausführung 126,1 s).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
  Quellen: `build/benchmarks_before_boot.json`, `build/benchmarks_after_boot.json`.

## 14. Enge Kernel-Schleife in `Machine.run` (Messstand 21.12.2026)

### cProfile-Befund nach PR #23 (vor der Änderung, `exit\n`, 1.905.910 Schritte)

Aufruf wie in Abschnitt 13. Profilierte Gesamtzeit 1,490 s (Wandzeit `tools.bench`
0,94 s).

| Funktion | tottime | Anteil |
|---|---:|---:|
| `Machine.step` | 0,999 s | 67,0 % |
| `Machine.run` | 0,256 s | 17,2 % |
| `_struct.unpack_from` | 0,104 s | 7,0 % |
| `dict.get` | 0,101 s | 6,8 % |
| `Machine._execute` | 0,003 s | 0,2 % |

Der Boot läuft zu 92,8 % in sechs Opcodes: `addi` 28,3 %, `jal` 13,1 %,
`beq` 12,9 %, `xor` 12,9 %, `mul` 12,8 %, `lbu` 12,8 %. Pro Instruktion blieben
vor allem der Python-Aufruf `step()`, die Loop-Prüfungen in `run()` und
Attributzugriffe.

### Änderung: nur `Machine.run()`

`run()` führt den Kernel-Fast-Path jetzt in einer engen Schleife mit lokalen
Bindungen für RAM, Cache, Register, PC, Zyklen und `retired` aus. `step()` wird nur
noch für Slow-Paths aufgerufen (User-Mode, nicht ausgerichteter PC, Timer/IRQ,
MMIO/Framebuffer, Traps, unbekannte Opcodes, Trace sowie `stop_on_input_empty`).
Vor jedem `step()`-Aufruf wird der lokale Zustand zurückgeschrieben, danach neu
geladen. `Machine.step()`, `_execute()`, `Debugger` und `isa` wurden nicht geändert.

### Messung (`python3 -m tools.bench`, gleiches O1-Image `c11880e7…af32`)

| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| Boot bis Shell-`exit` | 0,942 s / 2,02 M Zyklen/s | **0,671 s / 2,84 M Zyklen/s** | −28,8 % (1,40×) |
| Boot + `run fib.gx` | 1,263 s / 1,89 M Zyklen/s | **0,905 s / 2,64 M Zyklen/s** | −28,3 % (1,40×) |
| Scheduler 2× `fib.gx`, Median | 1,588 s | **1,199 s** | −24,5 % (1,33×) |
| CPU-Interpretation (best) | 1,885 Mio. Instr./s | **2,606 Mio. Instr./s** | +38,3 % |
| Debugger-Profil `fib.gx` | 0,905 Mio. Schritte/s | **0,939 Mio. Schritte/s** | +3,8 % |
| cProfile gesamt (Boot) | 1,490 s | **1,010 s** | −32,2 % |

- Determinismus unverändert: Boot-Zyklen 1.905.910 / `retired` identisch; Boot+fib
  Zyklen 2.385.768; Ausgabelängen 596 / 833 Byte und SHA256
  `2e556495…8a34` bzw. `609d2b8b…8bcb` identisch; Exit-Code 0. Scheduler: 2 Programme,
  103 Context-Switches, 100 Timer-IRQs, 1 Yield, 28.764 Zyklen/Switch. CPU-Benchmark:
  400.004 Schritte, 1 Zyklus/Instruktion.
- cProfile nach der Änderung: `run` 0,796 s, `unpack_from` 0,099 s, `dict.get`
  0,094 s, `step` nur noch 4.428 Aufrufe statt 1.905.910; `_execute` 3.162 Aufrufe.
- Regressionstest `test_boot_output_and_cycles_stay_deterministic` prüft Zyklen,
  `retired`, Exit, Ausgabelänge und SHA256 für beide Boot-Skripte.
- Volle Suite: 206/206 grün in 123,1 s (Testausführung 119,6 s).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
  Quellen: `build/benchmarks_before_profile2.json`, `build/benchmarks_after_runloop.json`.

## 15. Timer-Check im Slow-Path (Messstand 21.12.2026)

### cProfile-Befund nach PR #24 (vor der Änderung)

Profile für `run fib.gx\nexit\n` (2,39 Mio. Schritte, 1,385 s profiliert) und den
Scheduler (`spawn fib.gx` ×2, 2,96 Mio. Schritte, 1,843 s profiliert): Im Slow-Path
(User-Mode, Timer aktiv) rief jeder Schritt `_timer_pending()` auf, das wiederum
`_timer_value()` aufrief. Das sind 44.685 / 44.788 Aufrufe bei boot+fib und
89.370 / 89.576 Aufrufe beim Scheduler. Zusammen mit dem Decode-Cache und
`step()` war das der verbleibende Check-Anteil pro Schritt.

### Änderung: nur der Timer-Vergleich in `step()` und `run()`

Wenn `deterministic` aktiv ist, vergleichen `step()` und die Kernel-Schleife in
`run()` jetzt direkt `cycles >= compare` statt `_timer_pending()` → `_timer_value()`
aufzurufen. Bei nicht-deterministischem Betrieb bleibt der bisherige Aufruf über
`_timer_pending()` erhalten. Timer-IRQ, Traps, Zyklen und Ausgaben sind unverändert.

### Messung (`python3 -m tools.bench`, gleiches O1-Image `c11880e7…af32`)

| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| Boot bis Shell-`exit` | 0,652 s / 2,923 M Zyklen/s | **0,650 s / 2,931 M Zyklen/s** | −0,3 % |
| Boot + `run fib.gx` | 0,885 s / 2,695 M Zyklen/s | **0,884 s / 2,700 M Zyklen/s** | −0,2 % |
| Scheduler 2× `fib.gx`, Median | 1,176 s | **1,159 s** | −1,5 % |
| CPU-Interpretation (best) | 2,640 Mio. Instr./s | **2,654 Mio. Instr./s** | +0,5 % |
| Debugger-Profil `fib.gx` | 0,981 Mio. Schritte/s | **0,991 Mio. Schritte/s** | +1,1 % |
| cProfile boot+fib gesamt | 1,385 s | **1,361 s** | −1,7 % |
| cProfile Scheduler gesamt | 1,843 s | **1,822 s** | −1,1 % |

- cProfile: `_timer_pending` und `_timer_value` verschwinden aus den Profilen
  (44.685 / 44.788 bzw. 89.370 / 89.576 Aufrufe → 0); Gesamtaufrufe boot+fib
  5.634.701 → 5.545.331, Scheduler 7.425.000 → 7.246.260.
- Determinismus unverändert: Boot-Zyklen 1.905.910 / `retired` identisch; Boot+fib
  Zyklen 2.385.768; Scheduler 2.962.732 Zyklen/`retired`; Ausgabelängen 596 / 833 /
  1.597 Byte und SHA256 `2e556495…8a34` / `609d2b8b…8bcb` / `a7ae0f06…831b`
  identisch; Exit-Code 0. Scheduler: 2 Programme, 103 Switches, 100 Timer-IRQs,
  1 Yield, 28.764 Zyklen/Switch. CPU-Benchmark: 400.004 Schritte.
- Volle Suite: 206/206 grün in 109,1 s (Testausführung 105,8 s).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
  Quellen: `build/benchmarks_before_slowpath.json`, `build/benchmarks_after_timercheck.json`.

## 16. Scheduler-Profil: Rest-Anteile über 5 % (Messstand 21.12.2026)

### cProfile-Befund (vor der Änderung, Scheduler-Skript, 2.962.732 Schritte)

| Funktion | tottime | Anteil | Aufrufe |
|---|---:|---:|---:|
| `Machine.run` | 1,306 s | 71,9 % | 1 |
| `_struct.unpack_from` | 0,167 s | 9,2 % | 3.292.239 |
| `dict.get` | 0,151 s | 8,3 % | 3.002.156 |
| `Machine.step` | 0,089 s | 4,9 % | 125.951 |
| `Machine._execute` | 0,055 s | 3,0 % | 123.288 |

`unpack_from` (9,2 %) und `dict.get` (8,3 %) liegen beide über der 5-%-Schwelle,
deshalb wird der Instruction-Fetch/Lookup im `run()`-Loop angepasst.

### Änderung: nur der Decode-Lookup in `Machine.run()`

`run()` nutzt jetzt ein gebundenes `struct.Struct("<I").unpack_from` statt des
Format-parsenden `struct.unpack_from`, und den Cache-Zugriff per direktem
`icache[pc]` mit `KeyError`-Fallback statt `icache.get(pc)`. Bei unverändertem
Rohwort oder Neudekodierung greift derselbe Decode-Pfad wie bisher. `step()`,
`_execute()`, `Debugger` und `isa` wurden nicht geändert.

### Messung (`python3 -m tools.bench`, gleiches O1-Image `c11880e7…af32`)

| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| Boot bis Shell-`exit` | 0,659 s / 2,892 M Zyklen/s | **0,617 s / 3,092 M Zyklen/s** | −6,5 % (1,07×) |
| Boot + `run fib.gx` | 0,898 s / 2,658 M Zyklen/s | **0,837 s / 2,850 M Zyklen/s** | −6,7 % (1,07×) |
| Scheduler 2× `fib.gx`, Median | 1,174 s | **1,116 s** | −4,9 % |
| CPU-Interpretation (best) | 2,664 Mio. Instr./s | **2,779 Mio. Instr./s** | +4,3 % |
| Debugger-Profil `fib.gx` | 0,995 Mio. Schritte/s | **1,004 Mio. Schritte/s** | +0,9 % |
| cProfile Scheduler gesamt | 1,816 s | **1,501 s** | −17,3 % |

- cProfile nach der Änderung (Scheduler): `run` 1,154 s (76,8 %), gebundenes
  `Struct.unpack_from` 0,141 s (9,4 %), `step` 0,088 s (5,9 %), `_execute` 0,054 s
  (3,6 %); `dict.get` nur noch 0,008 s (0,5 %) bei 128.694 Aufrufen.
- Determinismus unverändert: Boot-Zyklen 1.905.910 / `retired` identisch; Boot+fib
  Zyklen 2.385.768; Scheduler 2.962.732 Zyklen/`retired`; Ausgabelängen 596 / 833 /
  1.597 Byte und SHA256 `2e556495…8a34` / `609d2b8b…8bcb` / `a7ae0f06…831b`
  identisch; Exit-Code 0. Scheduler: 2 Programme, 103 Switches, 100 Timer-IRQs,
  1 Yield, 28.764 Zyklen/Switch. CPU-Benchmark: 400.004 Schritte.
- Volle Suite: 207/207 grün in 107,3 s (Testausführung 104,0 s).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
  Quellen: `build/benchmarks_before_schedlookup.json`, `build/benchmarks_after_schedlookup.json`.

## 17. Abschlussmessung Boot-Pfad und TD-09-Abschluss (Messstand 21.12.2026)

### cProfile Boot (`exit\n`, 1.905.910 Schritte, nach PR #27)

| Funktion | tottime | Anteil | Aufrufe |
|---|---:|---:|---:|
| `Machine.run` | 0,664 s | 86,2 % | 1 |
| `Struct("<I").unpack_from` | 0,086 s | 11,1 % | 1.951.492 |
| `Machine.step` | 0,004 s | 0,5 % | 4.428 |
| `isa.s20` / `isa.s16` | 0,003 s | 0,4 % | 49.845 |
| `Machine._execute` | 0,002 s | 0,3 % | 3.162 |

Profilierte Gesamtzeit 0,770 s. Außerhalb der Kernschleife (`run`) und des einen
Fetch-Aufrufs (`Struct("<I").unpack_from`, Teil des Instruktions-Fetch und seit
PR #27 gebunden) bleiben 0,020 s bzw. 2,6 % — alle übrigen Funktionen liegen
unter 5 %. Bei `boot + run fib.gx` (1,092 s profiliert): `run` 0,871 s (79,8 %),
`unpack_from` 0,111 s (10,2 %), `step` 0,045 s (4,1 %), `_execute` 0,027 s (2,5 %),
alle weiteren unter 1 %.

### Messung (`python3 -m tools.bench`, gleiches O1-Image `c11880e7…af32`)

| Metrik | Wert |
|---|---:|
| Boot bis Shell-`exit` | 0,629 s / 3,032 M Zyklen/s / 1.905.910 Zyklen |
| Boot + `run fib.gx` | 0,851 s / 2,803 M Zyklen/s / 2.385.768 Zyklen |
| Scheduler 2× `fib.gx`, Median | 1,127 s (103 Switches, 100 Timer-IRQs, 1 Yield, 2 Programme) |
| CPU-Interpretation (best) | 2,747 Mio. Instr./s |
| Debugger-Profil `fib.gx` | 0,978 Mio. Schritte/s |

- Determinismus unverändert: `retired` = Zyklen, Exit 0, Ausgabelängen 596 / 833
  Byte, Exit-Code 0. Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- Entscheidung: Der Rest unterhalb von Kernschleife und Fetch liegt mit 2,6 %
  unter 5 %. Keine weitere Code-Änderung im Python-Interpreter; TD-09 ist damit
  ausgereizt und in `TECHNICAL_DEBT.md` mit Verweis auf Abschnitt 16 geschlossen.
  Weitere Gewinne brauchen echte Block-/JIT-/C-Ausführung. Quelle:
  `build/benchmarks_final_boot.json`.
