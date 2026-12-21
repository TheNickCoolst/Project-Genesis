# CHANGELOG

## Unveröffentlicht — 21.12.2026 (100-Ideen-Sprint: Profiler-Hotspots, Debugger-Patch)

### Debugger, Profiler und Tests
- `profile_executable` liefert jetzt zusätzlich `hotspots`: je Programmzähler die
  Anzahl der ausgeführten Instruktionen, absteigend sortiert (`0x...`-Adressen).
  `genesis profile` zeigt die heißesten Adressen unter `hotspots:` an; die Summe
  der Hotspot-Zähler entspricht der Schrittzahl.
- Debugger-Befehl `p ADDR WORD`: patcht ein 32-Bit-Wort im RAM (nur ausgerichtet
  und innerhalb des RAM), gibt alt -> neu aus und nutzt den normalen
  Schreibpfad (Decode-Cache wird invalidiert). Die Hilfe `h` nennt den Befehl.
- Bestehende Tests erweitert: Hotspot-Summe/Format in
  `tests/test_debug.py::test_profile_opcode_histogram`, Hotspot-Ausgabe und
  Patch-Sitzung in `tests/test_cli.py::test_debugger_and_profile_cli`.
- Idee 221 (Disassembler mit Labels) als Bestand geprüft: `disassemble_object`
  nutzt die Symboltabelle des GENO1-Objekts, Test in `tests/test_toolchain.py`.
- `SPRINT_100.md`: Ideen 238 und 240 umgesetzt, 221 als Bestand erledigt;
  Fortschritt 20/100. Kein Emulator-/Kernel-Code geändert; Standard-Image unverändert.

## Unveröffentlicht — 21.12.2026 (100-Ideen-Sprint: Objdump, Symtab, JSON, Fuzz)

### Toolchain, CLI und Tests
- Neuer Befehl `genesis objdump <file> [--start ADDR] [--count N]`: zeigt Kopf
  und Disassembly einer GEX1-Executable oder eines GENO1-Objekts.
- Neuer Befehl `genesis symtab <file> [--json]`: exportiert die Symboltabelle
  eines GENO1-Objekts als Tabelle oder JSON; andere Formate liefern Exit-Code 1.
- `genesis compile --json`: gibt das Compiler-Ergebnis als JSON aus (Backend, Opt,
  Code-/Datengröße, Entry, Folding, entfernte Branches); mit `--timing` zusätzlich
  `time_seconds`.
- Neuer Fuzz-Test `test_fsck_fuzz_never_crashes` in `tests/test_fs.py` (60 mutierte
  GFS-Bilder plus kurze Zufallsblobs, nur definierte Fehler erlaubt).
- Neuer Fuzz-Test `test_ir_o3_generated_optimizer_fuzz` in `tests/test_lang.py`
  (40 generierte Programme durch den O3-Optimierer).
- Neuer CLI-Test `test_objdump_and_symtab_export`; Hilfe-Beispiele und
  `--json`-Test für `compile` erweitert.
- `SPRINT_100.md`: Ideen 225, 226, 245, 248 und 416 erledigt; Fortschritt 17/100.
- Kein Emulator-/Kernel-Code geändert; Standard-Image unverändert.

## Unveröffentlicht — 21.12.2026 (100-Ideen-Sprint: Timeout, Hilfe, Regressionen)

### Test-Runner, CLI und Doku
- `test --timeout SEKUNDEN`: neuer Schalter in `genesis test` und im Test-Runner;
  jeder Test bekommt ein Zeitlimit. Bei Überschreitung beendet `SIGALRM` den Test
  und der Runner verbucht ihn als Fehler mit `test timed out after ...s`; negative
  Werte werden mit Exit-Code 2 abgelehnt. Der Alarm wird nach jedem Test gelöscht.
- Hilfe-Beispiele (`examples:`) jetzt auch für `run`, `asm`, `link`, `disasm`,
  `info`, `debug`, `profile` und `isa-doc`; die Haupt-Hilfe nennt zusätzlich
  `doctor`, `trace` und `new`.
- Neuer Test `test_per_test_timeout_marks_error_and_clears_alarm` in
  `tests/test_runner.py`; bestehende CLI-Tests prüfen die neuen Hilfe-Beispiele
  und `--timeout`.
- `REGRESSION_TESTS.md` listet wichtige behobene Fehler mit ihrem Regressionstest.
- `SPRINT_100.md`: Ideen 257 (Timeout), 420 (Hilfe), 251 (Regressionsliste),
  440 (Doku-Test im CI, durch volle Cloud-Suite abgedeckt) und 244 (Parser-Fuzz,
  durch vorhandene Fuzz-Tests abgedeckt) erledigt; Fortschritt 12/100.
- Kein Emulator-/Kernel-Code geändert; Standard-Image unverändert.

## Unveröffentlicht — 21.12.2026 (100-Ideen-Sprint: Clean, Trace, New App, Timing)

### CLI und Tests
- Neuer Befehl `genesis clean [--dry-run]`: entfernt `__pycache__`, `.pyc`,
  `.coverage` und die erzeugten Quellarchive unter `build/`; versionierte
  Build-Artefakte bleiben unangetastet.
- Neuer Befehl `genesis trace <file>`: führt ein GEX1-Programm mit
  Instruktions-Trace aus (gleiche Optionen wie `run` für Eingabe, Skript und
  Schrittlimit).
- Neuer Befehl `genesis new app <name> [--output PATH] [--force]`: erzeugt eine
  kompilierbare App-Vorlage mit `fn main` und `use std;`; prüft den Namen und
  überschreibt nur mit `--force`.
- `genesis compile --timing`: gibt zusätzlich die Compiler-Wandzeit als
  `compile time: ... s` aus.
- Vier neue CLI-Tests für Clean, Trace, New App und Timing; Doku-Zahlen per
  `tools/sync_doc_counts.py` nachgezogen.
- `SPRINT_100.md`: Ideen 406, 410, 412 (CLI) und 232 (Toolchain) umgesetzt;
  Fortschritt 7/100. Kein Emulator-/Kernel-Code geändert; Standard-Image unverändert.

## Unveröffentlicht — 21.12.2026 (100-Ideen-Sprint: CLI-Trio)

### CLI, Test-Runner und Tests
- `genesis test --filter TEXT` führt nur Tests aus, deren vollständiger Name `TEXT`
  enthält (Groß-/Kleinschreibung egal); `--list` filtert ebenfalls. Kein Treffer
  liefert Exit-Code 1 mit `no tests match filter ...`.
- Neuer Befehl `genesis doctor [--json]`: prüft Python-Version, Pflichtdateien,
  ISA-Spezifikation, Build-Artefakte (Größe und SHA256 gegen `manifest.json`) und
  Schreibbarkeit des Build-Ordners; Exit-Code 1 bei Problemen.
- Neuer Befehl `genesis stats [--json]`: zählt Dateien/Zeilen für Python-Paket,
  Werkzeuge, Tests (inkl. Testfunktionen), Gastquellen und Dokumente sowie Größe von
  Image/Kernel und Anzahl der Apps.
- Drei neue CLI-Tests (`test_test_filter_selects_matching_tests`,
  `test_doctor_reports_environment_and_artifacts`,
  `test_stats_reports_sources_tests_and_build`); `--filter` steht in der Test-Hilfe.
- Neues Sprint-Backlog `SPRINT_100.md` mit 100 ausgewählten offenen Ideen;
  Ideen 403, 407 und 408 sind umgesetzt.
- Kein Emulator-/Kernel-Code geändert; Standard-Image unverändert.

## Unveröffentlicht — 21.12.2026 (Cloud-CI: vollständige Tests)

### CI und Automatik
- `.github/workflows/ci.yml` führt jetzt bei jedem PR und Push auf `main` die
  vollständige Testsuite aus (`python3 -m genesis test --json build/test_results.json`)
  statt nur den Fast-Lauf. Zusätzlich: Syntaxprüfung mit `compileall`,
  Reproduzierbarkeitsprüfung des Builds, Manifest-Test und Upload der Testergebnisse
  als Artefakt (14 Tage, auch bei Fehlschlag).
- Neuer täglicher Zeitplan (`17 3 * * *`) und `concurrency`-Gruppe: neue Commits auf
  einem PR brechen den alten Lauf ab; Pushes auf `main` werden nicht abgebrochen.
- `AUTOMATION.md` beschreibt den neuen Ablauf und die Grenzen.
- Kein Produktcode geändert; Standard-Image unverändert.

## Unveröffentlicht — 21.12.2026 (Coverage-Messung und Debugger-Tests)

### Tests und Coverage
- Coverage mit `tools/coverage.py` auf den schnellen Host-Modulen gemessen
  (`test_debug`, `test_toolchain`, `test_isa`, `test_lang`): `genesis/debug.py` lag
  mit 64,5 % (129/200 Zeilen) unter den Host-Modulen außerhalb des Emulator-Kerns
  am niedrigsten.
- Vier neue Verhaltenstests in `tests/test_debug.py`:
  `test_debugger_inspection_at_ram_edges_and_breakpoint_markers`,
  `test_backtrace_frame_chain_cycle_and_invalid_fp`,
  `test_run_stop_reasons_limit_fault_halted_and_watchpoint_trap`,
  `test_profile_executable_factory_illegal_opcode_and_misaligned_pc`.
  Sie decken RAM-Grenzen/`unmapped`-Ausgaben, Breakpoint-Marker, Backtrace-Kette
  mit Zyklus- und fp-Prüfung, Stop-Gründe (`limit`, `halted`, `fault`,
  Watchpoint-Trap) und den Profiler mit `machine_factory`, illegalem Opcode und
  fehlausgerichtetem PC ab.
- Danach deckt `test_debug.py` allein `genesis/debug.py` zu 77,5 % (155/200 Zeilen)
  ab, vorher 64,5 % (129/200).
- Nach Integration von PR #38 (`tests/test_isa_properties.py`, 11 ISA-Property-Tests)
  Doku-Zahlen per `tools/sync_doc_counts.py` auf 234 Tests nachgezogen (ISA-Gruppe
  18 + 11 = 29, Debugger-Modul 6 → 10); das Skript bündelt `test_isa_properties.py`
  in der ISA-Zahl. Emulator-/Kernel-Code unverändert; Standard-Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- Volle lokale Suite: **234/234 grün in 121,1 s**; `tools/sync_doc_counts.py` hat
  die Lauf-Metadaten danach automatisch aktualisiert.

## Unveröffentlicht — 21.12.2026 (TD-14: Coverage-Werkzeug)

### Tool und Tests
- Neues Tool `tools/coverage.py`: misst mit der Standardbibliothek (`trace`) die
  Zeilen-Coverage von `genesis/` während eines unittest-Laufs; `--pattern` wählt
  Testdateien, `--json` schreibt die Zusammenfassung (Dateien, Zeilen, Prozent).
- Neuer Test `test_coverage_tool_reports_line_coverage` in `tests/test_cli.py`
  prüft Lauf, Ausgabe, JSON-Felder und Summen an `test_isa.py`.
- Doku-Zahlen per `tools/sync_doc_counts.py` auf 219 Tests nachgezogen (CLI-Modul
  19 → 20); `TECHNICAL_DEBT.md` TD-14 ergänzt (Coverage-Werkzeug vorhanden; offen:
  Property-Tests, mehr generative Differentialprogramme, Power-Loss-Simulation,
  Scheduler-Benchmark).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- Volle lokale Suite: **219/219 grün in 110,6 s**; `tools/sync_doc_counts.py` hat
  die Lauf-Metadaten danach automatisch aktualisiert.

## Unveröffentlicht — 21.12.2026 (TD-24: Deterministisches Quellarchiv)

### Tool und Tests
- Neues Tool `tools/package.py`: erzeugt `build/genesis-src.tar.gz` mit fester
  Zeit, Rechten und sortierten Einträgen (ohne `build/`, `__pycache__`, `.pyc`) und
  schreibt die Prüfsumme nach `<archiv>.sha256`. Zwei Läufe sind byte-identisch.
- Neuer Test `test_package_tool_builds_reproducible_archive` in `tests/test_cli.py`
  prüft zwei identische Läufe, Mitglieder, Zeitstempel/Rechte und SHA256-Datei.
- Doku-Zahlen per `tools/sync_doc_counts.py` auf 218 Tests nachgezogen (CLI-Modul
  18 → 19); `TECHNICAL_DEBT.md` TD-24 als teilweise behoben markiert (offen:
  `make install`/Installationspaket und Container).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- Volle lokale Suite: **218/218 grün in 116,7 s** (Testausführung 113,4 s);
  `tools/sync_doc_counts.py` hat die Lauf-Metadaten danach automatisch aktualisiert.

## Unveröffentlicht — 21.12.2026 (TD-22: Build-Reproduzierbarkeit prüfen)

### Build-Tool und Tests
- `tools/build.py --check-reproducible`: baut zweimal in temporäre Ordner und
  vergleicht den SHA256 des Disk-Images; bei Abweichung Exit-Code 1. Der normale
  Build und das Standard-Image bleiben unverändert.
- `build/manifest.json` enthält jetzt `host` mit Python-Version, Implementation,
  System und Maschine, damit Unterschiede zwischen Umgebungen nachvollziehbar sind.
- Neuer Test `test_build_check_reproducible_option` in `tests/test_cli.py`;
  `test_build_manifest_matches_artifacts` prüft die `host`-Felder.
- Doku-Zahlen per `tools/sync_doc_counts.py` auf 217 Tests nachgezogen (CLI-Modul
  17 → 18); `TECHNICAL_DEBT.md` TD-22 als teilweise behoben markiert (offen:
  Vergleich über verschiedene Hosts/Python-Versionen/Container).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- Volle lokale Suite: **217/217 grün in 111,2 s**; `tools/sync_doc_counts.py` hat
  die Lauf-Metadaten danach automatisch aktualisiert.

## Unveröffentlicht — 21.12.2026 (TD-25: Hilfe-Beispiele je Unterbefehl)

### CLI und Tests
- `genesis build --help`, `boot --help`, `compile --help`, `fsck --help` und
  `test --help` zeigen jetzt je einen `examples:`-Block mit einem konkreten Aufruf
  (kleine Argparse-Hilfsfunktion `_add_subparser` im CLI-Modul, kein Kern-Code
  geändert).
- Fünf neue Tests in `tests/test_cli.py`: `test_build_help_shows_example`,
  `test_boot_help_shows_example`, `test_compile_help_shows_example`,
  `test_fsck_help_shows_example`, `test_test_help_shows_example` – je einer pro
  Unterbefehl.
- Doku-Zahlen per `tools/sync_doc_counts.py` auf 216 Tests nachgezogen (CLI-Modul
  12 → 17); `TECHNICAL_DEBT.md` TD-25 als behoben markiert (keine offenen Punkte).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- Volle lokale Suite: **216/216 grün in 111,6 s** (Testausführung 108,3 s);
  `tools/sync_doc_counts.py` hat die Lauf-Metadaten danach automatisch aktualisiert.

## Unveröffentlicht — 21.12.2026 (TD-25: Einheitliche CLI-Fehlermeldungen)

### CLI und Tests
- Neues Modul `genesis/cli_args.py` mit `GenesisArgumentParser`: Argparse-Fehler
  drucken jetzt genau eine Zeile `genesis: error: ... (try 'genesis --help')` auf
  stderr und beenden mit Exit-Code 2. `genesis` und `genesis mkfs` nutzen denselben
  Parser; Unterparser erben das Verhalten.
- Zwei neue CLI-Tests: `test_unknown_subcommand_error_is_one_line_with_hint`
  (`genesis bogus`, `genesis mkfs bogus`) und
  `test_missing_argument_error_is_one_line_with_hint` (`genesis run`,
  `genesis mkfs new`).
- Doku-Zahlen per `tools/sync_doc_counts.py` auf 211 Tests nachgezogen (CLI-Modul
  10 → 12); `TECHNICAL_DEBT.md` TD-25 aktualisiert (offen nur noch: Beispiele je
  Unterbefehl).
- Kein Emulator-/Kernel-Code geändert. Standard-Image unverändert: Kernel 243.448 B,
  Image-SHA256 `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- Volle lokale Suite: **211/211 grün in 107,9 s** (Testausführung 104,7 s);
  `tools/sync_doc_counts.py` hat die Lauf-Metadaten danach automatisch aktualisiert.

## Unveröffentlicht — 21.12.2026 (TD-20: Doku-Zahlen per Skript synchronisieren)

### Tools, Tests und Dokumentation
- Neues Skript `tools/sync_doc_counts.py`: zählt Tests per Discovery (gesamt und je
  Modul), liest Lauf-Metadaten (Dauer, Zeitstempel) aus `build/test_results.json` und
  schreibt die Zahlen in `README.md`, `TEST_RESULTS.md`, `PROJECT_STATE.md` und
  `FINAL_REPORT.md`. `--check` prüft nur und liefert bei Abweichung Exit-Code 1.
- Guard-Test `test_documented_test_counts_match_discovered_suite` ruft nur noch
  `tools/sync_doc_counts.py --check` auf; die alten Einzel-Regexe im Test sind
  entfernt. Manuelles Nachziehen in vier Dateien entfällt.
- Kein Emulator-/Kernel-Code geändert. Standard-Image unverändert: Kernel 243.448 B,
  Image-SHA256 `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- `TECHNICAL_DEBT.md` TD-20 aktualisiert (Testzahlen/Metadaten per Skript behoben;
  Image-/Manifest-Metadaten und historische Prosa bleiben offen).
- Volle lokale Suite: **209/209 grün in 104,2 s** (Testausführung 101,0 s);
  `tools/sync_doc_counts.py` hat die Lauf-Metadaten danach automatisch aktualisiert.

## Unveröffentlicht — 21.12.2026 (TD-25: Hilfe-Beispiele in `genesis --help`)

### CLI und Tests
- `genesis --help` zeigt jetzt einen `examples:`-Block mit konkreten Befehlen für
  `build`, `boot`, `compile`, `fsck` und `test` (Argparse-Epilog im CLI-Modul, kein
  Kern-Code geändert).
- Neuer Test `test_help_shows_usage_examples` in `tests/test_cli.py` prüft die
  Beispiele und die Unterbefehlsliste in `genesis --help`.
- Doku-Zahlen auf 209 Tests nachgezogen (`README.md`, `TEST_RESULTS.md`,
  `PROJECT_STATE.md`, `FINAL_REPORT.md`, Modul CLIs 9 → 10, Lauf-Metadaten vom
  21.12.2026); `TECHNICAL_DEBT.md` TD-25 aktualisiert (offen: Beispiele je
  Unterbefehl, einheitliche Fehlermeldungen).
- Volle lokale Suite: **209/209 grün in 104,2 s** (Testausführung 100,9 s).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.

## Unveröffentlicht — 21.12.2026 (TD-20: PROJECT_STATE und FINAL_REPORT im Guard)

### Tests und Dokumentation
- `PROJECT_STATE.md` und `FINAL_REPORT.md` auf aktuelle Zahlen gezogen: 208 Tests,
  Modulaufschlüsselung (ISA 18, CPU 50, Toolchain 20, Sprache 48, FS 21, Debugger 6,
  Boot 33, CLI 9, Runner 3), Lauf-Metadaten (106,614 s, Zeitstempel
  `2026-12-21T08:51:37.681432+00:00`), Image-SHA `c11880e7…af32`, Kernel 243.448 B.
  `PROJECT_STATE.md` nennt jetzt Stand 21.12.2026 und Branch `main`; aktuelle
  Benchmarks aus `BENCHMARKS.md` Abschnitten 13–17; `FINAL_REPORT.md` kennzeichnet
  die Funktionsbeschreibungen als Checkpoint 20.12.2026.
- Guard-Test `test_documented_test_counts_match_discovered_suite` erweitert: prüft
  zusätzlich `PROJECT_STATE.md` (Gesamt, bestandene Zahl, Modulaufschlüsselung) und
  `FINAL_REPORT.md` (Gesamt, „grüne Tests“, „substanzielle“, Schlussfolgerung).
  Lauf-Metadaten (Dauer/Zeitstempel) bleiben außen vor, weil sie sich pro Lauf ändern.
- `TECHNICAL_DEBT.md` TD-20 als weitgehend behoben aktualisiert (offen:
  Historienabschnitte, Docs-Generator, optionale Metadaten-Generierung).
- Volle lokale Suite: **208/208 grün in 106,6 s** (Testausführung 106,6 s).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.

## Unveröffentlicht — 21.12.2026 (TD-20: Doku-Testzahlen automatisch geprüft)

### Tests und Dokumentation
- Neuer Test `test_documented_test_counts_match_discovered_suite` in `tests/test_runner.py`
  entdeckt alle Tests unter `tests/` und vergleicht Gesamtzahl, bestandene Zahl sowie
  die Modultabelle gegen `README.md` und `TEST_RESULTS.md`. Abweichungen schlagen
  fehl, statt still veraltete Zahlen zu zeigen.
- Doku-Zahlen nachgezogen: 179 → 208 Tests in `README.md`, `TEST_RESULTS.md`
  (Gesamt, bestanden, Modultabelle, Prosa) sowie Lauf-Metadaten (Dauer 105,199 s,
  Zeitstempel `2026-12-21T08:41:03.494659+00:00`, Image-SHA `c11880e7…af32`, Kernel
  243.448 B) aus dem Lauf vom 21.12.2026. Veraltete Fast-Lauf-Zahlen durch Verweis
  auf `build/test_results_fast.json` ersetzt.
- `TECHNICAL_DEBT.md` TD-20 als teilweise behoben aktualisiert (offen: übrige
  Prosa-Doku wie `PROJECT_STATE.md`/`FINAL_REPORT.md`, Docs-Generator).
- Volle lokale Suite: **208/208 grün in 105,2 s** (Testausführung 102,0 s).
- Standard-Image unverändert: Kernel 243.448 B, Image-SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.

## Unveröffentlicht — 21.12.2026 (Abschlussmessung Boot-Pfad, TD-09 geschlossen)

### Dokumentation (keine Code-Änderung)
- Letzte cProfile-Messung des Boot-Pfads (`exit\n`, 1.905.910 Schritte): `Machine.run`
  0,664 s (86,2 %), gebundenes `Struct("<I").unpack_from` 0,086 s (11,1 %),
  `Machine.step` 0,004 s (0,5 %), `isa.s20`/`s16` je 0,4 %, `Machine._execute`
  0,3 %. Außerhalb von Kernschleife und Fetch bleiben 0,020 s (2,6 %) — unter 5 %.
- `python3 -m tools.bench` (gleiches O1-Image `c11880e7…af32`): Boot 0,629 s
  (3,032 M Zyklen/s), Boot+fib 0,851 s (2,803 M Zyklen/s), Scheduler 1,127 s,
  CPU 2,747 Mio. Instr./s, Debug-Profil 0,978 Mio. Schritte/s. Zyklen 1.905.910 /
  2.385.768, `retired` identisch, Ausgaben 596 / 833 Byte, Exit 0, Image-SHA256
  unverändert.
- `BENCHMARKS.md` Abschnitt 17 ergänzt; `TECHNICAL_DEBT.md` TD-09 als im
  Python-Interpreter ausgereizt geschlossen mit Verweis auf Abschnitt 16. Weitere
  Gewinne brauchen Block-/JIT-/C-Ausführung.
- Keine Code-Änderung, daher keine neue Testsuite nötig; letzter Stand 207/207 in
  107,3 s (PR #27). Quelle: `build/benchmarks_final_boot.json`.

## Unveröffentlicht — 21.12.2026 (Scheduler-Profil: Decode-Lookup in `Machine.run`)

### Interpreter (`genesis/cpu.py`, nur Decode-Lookup in `run()`)
- cProfile im Scheduler-Pfad (2.962.732 Schritte): `Machine.run` 1,306 s (71,9 %),
  `_struct.unpack_from` 0,167 s (9,2 %, 3.292.239 Aufrufe), `dict.get` 0,151 s
  (8,3 %, 3.002.156 Aufrufe). Beide Rest-Anteile liegen über 5 %, daher Änderung.
- `run()` nutzt ein gebundenes `struct.Struct("<I").unpack_from` und direkten
  Cache-Zugriff `icache[pc]` mit `KeyError`-Fallback statt `icache.get(pc)`.
  `step()`, `_execute()`, `Debugger` und `isa` sind unverändert.

### Messung (`python3 -m tools.bench`, gleiches O1-Image `c11880e7…af32`)
| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| Boot bis Shell-`exit` | 0,659 s | **0,617 s** | −6,5 % (1,07×) |
| Boot + `run fib.gx` | 0,898 s | **0,837 s** | −6,7 % (1,07×) |
| Scheduler 2× `fib.gx`, Median | 1,174 s | **1,116 s** | −4,9 % |
| CPU-Interpretation (best) | 2,664 Mio. Instr./s | **2,779 Mio. Instr./s** | +4,3 % |
| Debugger-Profil `fib.gx` | 0,995 Mio. Schritte/s | **1,004 Mio. Schritte/s** | +0,9 % |
| cProfile Scheduler gesamt | 1,816 s | **1,501 s** | −17,3 % |

Boot-Zyklen (1.905.910 / 2.385.768), Scheduler-Zyklen und `retired` (2.962.732),
Exit-Code 0, Ausgabelängen (596 / 833 / 1.597 Byte), SHA256 (`2e556495…8a34` /
`609d2b8b…8bcb` / `a7ae0f06…831b`), Scheduler-Zähler (103 Switches, 100 Timer-IRQs,
1 Yield, 2 Programme, 28.764 Zyklen/Switch) und CPU-Schritte (400.004) sind identisch.
Quellen: `build/benchmarks_before_schedlookup.json`, `build/benchmarks_after_schedlookup.json`.

### Tests
- Volle lokale Suite: **207/207 grün in 107,3 s** (Testausführung 104,0 s).
- `BENCHMARKS.md` Abschnitt 16 und `TECHNICAL_DEBT.md` TD-09 aktualisiert.
- Standard-Image unverändert: Kernel 243.448 B, SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.

## Unveröffentlicht — 21.12.2026 (Test: Timer-Pfade deterministisch vs. Wanduhr)

### Tests
- Neuer Test `test_timer_paths_deterministic_and_wall_clock_match` in
  `tests/test_cpu.py` führt dasselbe Timer-Programm auf beiden Zweigen aus:
  `deterministic=True` nutzt den Direktvergleich `cycles >= compare`,
  `deterministic=False` läuft über `_timer_pending()` → `_timer_value()` →
  `time.monotonic` (gestellte Uhr, ein Tick pro Zyklus).
- Geprüft: Im deterministischen Lauf wird die Uhr nie gelesen (0 Aufrufe), im
  Wanduhr-Lauf schon. Beide Läufe liefern denselben Exit-Code `EXC_TIMER`, dieselbe
  Ausgabe (`T`), dieselben Zyklen, `retired` und Register `a0`–`a4`.
- Volle lokale Suite: **207/207 grün in 110,2 s** (Testausführung 106,9 s).
- Keine Änderung an `genesis/cpu.py`; Standard-Image-SHA256 unverändert
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.

## Unveröffentlicht — 21.12.2026 (Timer-Check im Slow-Path)

### Interpreter (`genesis/cpu.py`, nur Timer-Vergleich in `step()`/`run()`)
- cProfile nach PR #24: Im Slow-Path (User-Mode, Timer aktiv) rief jeder Schritt
  `_timer_pending()` → `_timer_value()` auf (boot+fib 44.685 / 44.788 Aufrufe,
  Scheduler 89.370 / 89.576 Aufrufe).
- Bei `deterministic=True` vergleichen `step()` und die Kernel-Schleife in `run()`
  jetzt direkt `cycles >= compare`. Nicht-deterministischer Betrieb nutzt weiterhin
  `_timer_pending()`. Timer-IRQ, Traps, Zyklen und Ausgaben bleiben gleich.

### Messung (`python3 -m tools.bench`, gleiches O1-Image `c11880e7…af32`)
| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| Boot bis Shell-`exit` | 0,652 s | **0,650 s** | −0,3 % |
| Boot + `run fib.gx` | 0,885 s | **0,884 s** | −0,2 % |
| Scheduler 2× `fib.gx`, Median | 1,176 s | **1,159 s** | −1,5 % |
| CPU-Interpretation (best) | 2,640 Mio. Instr./s | **2,654 Mio. Instr./s** | +0,5 % |
| Debugger-Profil `fib.gx` | 0,981 Mio. Schritte/s | **0,991 Mio. Schritte/s** | +1,1 % |
| cProfile Scheduler gesamt | 1,843 s | **1,822 s** | −1,1 % |

Boot-Zyklen (1.905.910 / 2.385.768), Scheduler-Zyklen und `retired` (2.962.732),
Exit-Code 0, Ausgabelängen (596 / 833 / 1.597 Byte), SHA256 (`2e556495…8a34` /
`609d2b8b…8bcb` / `a7ae0f06…831b`), Scheduler-Zähler (103 Switches, 100 Timer-IRQs,
1 Yield, 2 Programme, 28.764 Zyklen/Switch) und CPU-Schritte (400.004) sind identisch.
Quellen: `build/benchmarks_before_slowpath.json`, `build/benchmarks_after_timercheck.json`.

### Tests
- Volle lokale Suite: **206/206 grün in 109,1 s** (Testausführung 105,8 s).
- `BENCHMARKS.md` Abschnitt 15 und `TECHNICAL_DEBT.md` TD-09 aktualisiert.
- Standard-Image unverändert: Kernel 243.448 B, SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.

## Unveröffentlicht — 21.12.2026 (Enge Kernel-Schleife in `Machine.run`)

### Interpreter (`genesis/cpu.py`, nur `run()` geändert)
- cProfile nach PR #23 auf dem Boot (`exit\n`, 1.905.910 Schritte): `Machine.step`
  0,999 s tottime (67,0 %), `Machine.run` 0,256 s (17,2 %),
  `_struct.unpack_from` 0,104 s (7,0 %), `dict.get` 0,101 s (6,8 %). 92,8 % der
  Boot-Schritte entfallen auf `addi` (28,3 %), `jal` (13,1 %), `beq` (12,9 %),
  `xor` (12,9 %), `mul` (12,8 %) und `lbu` (12,8 %).
- `Machine.run()` führt den Kernel-Fast-Path jetzt in einer engen Schleife mit
  lokalen Bindungen aus (RAM, `_icode`, Register, PC, Zyklen, `retired`). `step()`
  wird nur für Slow-Paths aufgerufen (User-Mode, unausgerichteter PC, Timer/IRQ,
  MMIO/Framebuffer, Traps, unbekannte Opcodes, Trace, `stop_on_input_empty`); vor
  jedem Aufruf wird der Zustand zurückgeschrieben und danach neu geladen.
  `Machine.step()`, `_execute()` und `isa` sind unverändert.

### Messung (`python3 -m tools.bench`, gleiches O1-Image `c11880e7…af32`)
| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| Boot bis Shell-`exit` | 0,942 s | **0,671 s** | −28,8 % (1,40×) |
| Boot + `run fib.gx` | 1,263 s | **0,905 s** | −28,3 % (1,40×) |
| Scheduler 2× `fib.gx`, Median | 1,588 s | **1,199 s** | −24,5 % (1,33×) |
| CPU-Interpretation (best) | 1,885 Mio. Instr./s | **2,606 Mio. Instr./s** | +38,3 % |
| Debugger-Profil `fib.gx` | 0,905 Mio. Schritte/s | **0,939 Mio. Schritte/s** | +3,8 % |
| cProfile gesamt (Boot) | 1,490 s | **1,010 s** | −32,2 % |

Boot-Zyklen (1.905.910 / 2.385.768), `retired`, Exit-Code 0, Ausgabelängen (596 /
833 Byte), Ausgabe-SHA256 (`2e556495…8a34` / `609d2b8b…8bcb`), Scheduler-Zähler
(103 Switches, 100 Timer-IRQs, 1 Yield, 2 Programme, 28.764 Zyklen/Switch) und
CPU-Benchmark-Schritte sind identisch. Quellen: `build/benchmarks_before_profile2.json`,
`build/benchmarks_after_runloop.json`.

### Tests
- Volle lokale Suite: **206/206 grün in 123,1 s** (Testausführung 119,6 s).
- `BENCHMARKS.md` Abschnitt 14 und `TECHNICAL_DEBT.md` TD-09 aktualisiert.
- Standard-Image unverändert: Kernel 243.448 B, SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.

## Unveröffentlicht — 21.12.2026 (Boot-Fast-Path in `Machine.step`)

### Interpreter (`genesis/cpu.py`, nur `step()` geändert)
- cProfile auf den Boot-Skripten zeigt `Machine.step` als Hotspot (1,035 s tottime,
  50,2 % bei `exit\n`; `_execute` 27,7 %, `run` 10,6 %). Der Boot läuft zu 100 %
  (Boot+fib zu 98,1 %) im Kernel-Mode; häufigste Opcodes sind `addi`, `jal`, `beq`,
  `xor`, `mul`, `lbu`, `lw`, `sw`.
- Neuer Kernel-Fast-Path in `Machine.step()` für ausgerichtete PCs in RAM: nutzt den
  bestehenden `_icode`-Cache und führt die 19 boot-dominanten Opcodes direkt aus
  (`addi`, `jal`, `beq`, `xor`, `mul`, `lbu`, `lw`, `sw`, `movi`, `add`, `movhi`,
  `ori`, `shli`, `bltu`, `mov`, `bge`, `sltu`, `jalr`, `bne`). User-Mode, andere
  Opcodes, MMIO/Framebuffer, Timer, Traps, Trace und Fehlerfälle bleiben auf dem
  bisherigen `step()`/`_execute()`-Pfad. `_execute` selbst ist unverändert.

### Messung (`python3 -m tools.bench`, gleiches O1-Image `c11880e7…af32`)
| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| Boot bis Shell-`exit` | 1,200 s | **0,888 s** | −26,0 % (1,35×) |
| Boot + `run fib.gx` | 1,524 s | **1,171 s** | −23,1 % (1,30×) |
| Scheduler 2× `fib.gx`, Median | 1,904 s | **1,508 s** | −20,8 % (1,26×) |
| CPU-Interpretation (best) | 1,780 Mio. Instr./s | **1,914 Mio. Instr./s** | +7,5 % |
| Debugger-Profil `fib.gx` | 0,896 Mio. Schritte/s | **0,978 Mio. Schritte/s** | +9,2 % |
| Volle Testsuite | 205/205 in 143,9 s | **206/206 in 131,3 s** | 1 mehr Test, −12,6 s |

Boot-Zyklen (1.905.910 / 2.385.768), `retired`, Exit-Code 0, Ausgabelängen (596 /
833 Byte), Ausgabe-SHA256 (`2e556495…8a34` / `609d2b8b…8bcb`), Scheduler-Zähler
(103 Switches, 100 Timer-IRQs, 1 Yield, 2 Programme, 28.764 Zyklen/Switch) und
CPU-Benchmark-Schritte sind identisch. Quellen: `build/benchmarks_before_boot.json`,
`build/benchmarks_after_boot.json`.

### Tests
- Neuer Regressionstest `test_boot_output_and_cycles_stay_deterministic` prüft
  Zyklen, `retired`, Exit, Länge und SHA256 der Boot-Ausgaben für `exit\n` und
  `run fib.gx\nexit\n`.
- Volle lokale Suite: **206/206 grün in 131,3 s** (Testausführung 126,1 s).
  Standard-Image unverändert: Kernel 243.448 B, SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- `BENCHMARKS.md` Abschnitt 13 und `TECHNICAL_DEBT.md` TD-09 aktualisiert.

## Unveröffentlicht — 21.12.2026 (Debugger-/Profiler-Decode-Cache)

### Debugger und Profiler (`genesis/isa.py`, `genesis/debug.py`)
- `isa.decode()` ist mit `lru_cache(maxsize=16384)` gecacht; neuer gecachter
  Helfer `isa.decode_profile_info(word)` liefert `(mnemonic, category)` für den
  Profiler-Hot-Path.
- `profile_executable()` nutzt `decode_profile_info()` statt Decode und
  `instructions()` pro Schritt; Zählung, Kategorien, Exit und Ausgabe bleiben
  identisch (gegen ungecachte manuelle Zählung getestet).
- `Debugger.step()` nutzt einen Disassemble-Cache je `(word, pc)` (maximal 4096
  Einträge). Da der Schlüssel das Rohwort enthält, werden selbstmodifizierter Code
  und Code an anderer Adresse automatisch neu dekodiert. Tracing, Breakpoints,
  Watchpoints und History-Texte bleiben unverändert.

### Messung (`python3 -m tools.bench`, gleiches O1-Image `c11880e7…af32`)
| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| Debugger-Profil `fib.gx` (46.078 Schritte) | 0,574 Mio. Schritte/s / 0,0803 s | **0,917 Mio. Schritte/s / 0,0502 s** | +59,8 % (1,60×) / −37,5 % |
| CPU-Interpretation (best) | 1,850 Mio. Instr./s | 1,872 Mio. Instr./s | Host-Rauschen, Kern unverändert |
| Volle Testsuite | 203/203 in 144,2 s | **205/205 in 143,9 s** | 2 mehr Tests |

Schritte, Exit-Code 25, Top-Opcodes, deterministische Zyklen, Scheduler-Zähler und
Boot-Ausgaben sind identisch. Quellen: `build/benchmarks_before_debug.json` und
`build/benchmarks_after_debug.json`.

### Tests
- `test_debugger_step_matches_machine_step_with_tracing`: Einzelschritt-Zustände
  (PC, Regs, RAM, Output, Zyklen, CSRs, `trace_log` und History-Text) identisch zu
  direktem `Machine.step()`.
- `test_debugger_breakpoint_and_resume_match_machine_state`: Breakpoint, Einzelschritt
  am Breakpoint, Resume zum nächsten Hit und Ende nach Entfernen des Breakpoints
  liefern identische Zustände wie direktes Steppen.
- `test_profile_opcode_histogram` erweitert: Profil stimmt mit ungecachter manueller
  `isa.decode()`-Zählung überein.
- Volle lokale Suite: **205/205 grün in 143,9 s** (Testausführung 140,6 s).
  Standard-Image unverändert: Kernel 243.448 B, SHA256
  `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- `BENCHMARKS.md` Abschnitt 12 und `TECHNICAL_DEBT.md` TD-09 aktualisiert.

## Unveröffentlicht — 21.12.2026 (CPU-Interpreter Hot-Path, TD-09)

### Interpreter (`genesis/cpu.py`)
- **Pre-Decode-Cache (`_icode`)** pro physischer Adresse (Opcode/Felder/Immediate
  + Rohwort, Größenlimit 131.072 Einträge). Er wird bei `load_bytes`/`load_executable`,
  `boot_disk`, `restore`, Blockgeräte-Reads, allen `write_u8/u16/u32` und Gast-Stores
  (`sb/sh/sw`) invalidiert; beim Fetch wird zusätzlich das Rohwort verglichen, damit
  auch direkte Änderungen an `m.ram[...]` sicher neu dekodiert werden. User-Window-
  Übersetzung, MMIO-/Framebuffer-Zugriffe, Privilegienprüfungen, Fetch-Faults, Timer-
  Interrupts und Tracing bleiben semantisch unverändert; Trace loggt auch gecachte
  Befehle bei jeder Ausführung.
- **Schnelle Ausführungspfade** für häufige Opcodes: `addi`, `lw`, `sw`, `add`, `movi`,
  `beq`, `bne`, `jal`, `lbu`, `sb`, `mov`, `sub`, `mul`, `movhi`, `jalr`, `subi`, `lb`,
  `lh`, `lhu`, `sh`, Immediates/Logik/Shifts/Vergleiche und weitere Branches. RAM-Zugriffe
  laufen direkt (Kernel sowie User-Window/FB mit sicheren Bedingungen), sonst greift der
  bestehende langsame Pfad für exakte Traps/MMIO. Div/Mod, Atomics, CSR/Syscall/Traps
  bleiben generisch.
- **Lokale Bindungen** in `step()`/`run()`, Timer-Check nur bei aktivem IE/Compare,
  `run()` ohne totes Trace-`getattr` pro Schritt; schnellere Kernel-Pfade in
  `read_u8/u16/u32`/`write_u8/u16/u32`.

### Messung (gleiches O1-Image `c11880e7…af32`, `python3 -m tools.bench`)
| Metrik | Vorher | Nachher | Änderung |
|---|---:|---:|---:|
| CPU-Interpretation (best, 400.004 Schritte) | 0,805 Mio. Instr./s | **1,870 Mio. Instr./s** | +132,2 % (2,32×) |
| CPU-Interpretation (Median) | 505,2 ms | **214,7 ms** | −57,5 % |
| Boot bis Shell-`exit` | 2,073 s | **1,167 s** | −43,7 % |
| Boot + `run fib.gx` | 2,644 s | **1,486 s** | −43,8 % |
| Scheduler (2× `fib.gx`, Median) | 3,305 s | **1,823 s** | −44,9 % |
| Debugger-Profil `fib.gx` | 0,450 Mio. Schritte/s | **0,581 Mio. Schritte/s** | +29,2 % |

Deterministische Zyklen, `retired`, Scheduler-Zähler (103 Switches, 100 Timer-IRQs,
1 Yield, 2 Programme) und Boot-Ausgabelängen sind identisch. Quellen:
`build/benchmarks_before.json` und `build/benchmarks_after.json`.

### Tests
- `test_guest_self_modifying_sw_and_sb_invalidate_cache` (Self-Modification per `sw`
  und `sb` nach Cache-Erwärmung), `test_host_writes_direct_ram_and_restore_invalidate_cache`
  (`write_u32/u16/u8`, direkter RAM-Edit, `load_bytes`, `restore`),
  `test_tracing_logs_cached_instructions_on_every_step`.
- Volle lokale Suite: **203/203 grün in 144,2 s** (vorher 200/200 in 234,8 s;
  Testausführung 140,9 s statt 231,5 s). Standard-Image unverändert: Kernel 243.448 B,
  SHA256 `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
- `BENCHMARKS.md` Abschnitt 11 und `TECHNICAL_DEBT.md` TD-09 aktualisiert.

## Unveröffentlicht — 21.12.2026 (O3-LICM und globale Propagation)

### IR-Optimierer (`genesis/lang/ir_opt.py`, nur `opt_level >= 3`)
- **LICM (`licm_hoisted`):** Findet natürliche Schleifen über Dominatoren und
  Back-Edges, legt für jede Schleife einen Preheader an (alle Kanten von außerhalb
  werden umgeleitet) und hebt nur reine, nicht-fallende Berechnungen aus Blöcken
  hoch, die alle Latches dominieren. Kandidaten sind `Const`, `Copy`, `Unary`,
  `Binary` ohne `/` und `%` sowie `FrameAddr`/`GlobalAddr`/`LabelAddr`; Loads,
  Stores, Calls, Bounds-Checks, Exits und Traps werden nie hochgehoben (keine
  Alias-/Div0-Gefahr). Zusätzlich müssen Operanden schleifeninvariant, das Ziel
  nur einmal in der Schleife definiert und nicht live-in am Header sein (Non-SSA-
  Schutz gegen Reset-/Schlepp-Effekte).
- **Globale Must-Propagation (`global_propagated`):** Vorwärts-Datenfluss mit
  Schnitt der Vorgängerzustände über Grundblöcke für Konstanten und Kopien;
  Definitionen invalidieren eigene und referenzierende Einträge. Damit werden
  Werte über Blockgrenzen sichtbar, ohne bei unterschiedlichen Pfadwerten zu
  raten.
- **Sichere Bounds-Checks/Vergleiche (`bounds_removed`):** Konstante
  `BoundsCheck(Imm(i), len)` mit `i < len` werden entfernt; out-of-range-Checks
  bleiben als Trap erhalten. Vergleiche mit propagierten Konstanten faltet die
  bestehende Fold-Stufe.
- O2 bleibt Baseline (`ir_opt_stats is None`).

### Messung O3 gegen O2 (IR-Backend, `opt_level` 2 vs. 3)
| Ziel | Code O2 → O3 | Data O2 → O3 | dynamische Instruktionen O2 → O3 |
|---|---:|---:|---:|
| `fib` | 1.436 → 1.292 B (−144) | 232 → 232 B | 18.871 → 18.277 (−594) |
| `sort` | 2.168 → 2.072 B (−96) | 572 → 572 B | 48.276 → 47.819 (−457) |
| `calc` | 2.684 → 2.540 B (−144) | 772 → 772 B | 6.881 → 6.752 (−129) |
| Kernel | 62.348 → 60.700 B (−1.648) | 89.848 → 89.848 B | 1.211.175 → 1.188.995 (−22.180) |

Kernel-O3-Statistik: `cse_hits=203`, `global_propagated=195`,
`licm_hoisted=199`, `bounds_removed=75`, 25 inlined Calls. Das Standard-Image
(`tools/build.py --opt 1`, Stack-Backend) bleibt unverändert: Kernel 243.448 B,
Image-SHA256 `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.

### Tests
- `test_ir_optimizer_licm_hoists_only_safe_invariants`: hoistet reine
  Invarianten und abhängige Folgeberechnung in den Preheader; Div0, LoadGlobal,
  BoundsCheck, StoreGlobal, Call, Invariante im bedingten Zweig und
  Mehrfach-Definition einer Schleifenvariable bleiben in der Schleife.
- `test_ir_optimizer_global_propagation_and_bounds`: kein Propagieren bei
  unterschiedlichen Pfadkonstanten; Cross-Block-Konstanten/Kopien werden in
  BoundsCheck/Vergleich propagiert, sicherer Check entfernt, Out-of-Range-Check
  bleibt.
- Alle 24 generierten Differentialprogramme laufen weiter über O1/O2/O3; `fib`,
  `sort`, `calc` und Der Kernel-Boot-Vergleich O2/O3 sind grün.
- Volle lokale Suite: **200/200 grün in 234,8 s**.
- `TECHNICAL_DEBT.md` TD-03/TD-06 aktualisiert.

## Unveröffentlicht — 21.12.2026 (O3-CSE/Inlining und mkfs-Hilfe)

### IR-Optimierer (`genesis/lang/ir_opt.py`, nur `opt_level >= 3`)
- **Lokale Block-CSE:** Pro Basisblock werden reine Wertoperationen
  (`Binary`, `Unary`, `FrameAddr`, `GlobalAddr`, `LabelAddr`) über einen
  Schlüssel zusammengeführt; kommutative Operanden werden normalisiert.
  Non-SSA-Invalidierung entfernt Treffer, sobald ein Operand oder Ziel-Register
  neu definiert wird. Loads, Stores, Calls und Traps werden nicht als CSE-Wert
  behandelt. Neue Statistik `cse_hits`.
- **Inlining kleiner reiner Blattfunktionen:** Kandidaten haben höchstens 24
  IR-Instruktionen und 6 Blöcke, keine Calls, keine Stores, keine Frame- oder
  Exit/Trap-Operationen (nur lesende Speicherzugriffe sind erlaubt, weil der
  eingebettete Body exakt am Call-Ort läuft). Call-Sites werden mit frischen
  Blöcken/Vregs geklont, Parameter direkt gebunden und Returns in eine
  Fortsetzungsblock-Kopie übersetzt. Caller über 120 Blöcke oder 256
  Instruktionen werden nicht inlined (verhindert Code-Bloat im Kernel).
  Unbenutzte, vollständig inlined Funktionen werden entfernt. Neue Statistik
  `inlined_calls`, `inlined_instructions`, `functions_removed`. O2 bleibt
  Baseline (`ir_opt_stats is None`).

### Messung O3 gegen O2 (IR-Backend, `opt_level` 2 vs. 3)
| Ziel | Code O2 → O3 | Data O2 → O3 | dynamische Instruktionen O2 → O3 |
|---|---:|---:|---:|
| `fib` | 1.436 → 1.316 B (−120) | 232 → 232 B | 18.871 → 18.537 (−334) |
| `sort` | 2.168 → 2.088 B (−80) | 572 → 572 B | 48.276 → 47.995 (−281) |
| `calc` | 2.684 → 2.540 B (−144) | 772 → 772 B | 5.290 → 5.210 (−80) |
| Kernel | 62.348 → 60.284 B (−2.064) | 89.848 → 89.848 B | 1.191.386 → 1.172.131 (−19.255) |

Kernel-O3-Statistik: 186 CSE-Treffer, 25 inlined Calls mit 214 Instruktionen,
6 Funktionen entfernt. Das Standard-Image (`tools/build.py --opt 1`, Stack-
Backend) bleibt unverändert: Kernel 243.448 B, Image-SHA256
`c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.

### CLI (TD-25)
- `genesis mkfs --help` zeigt jetzt die mkfs-Unterbefehle (`usage: genesis mkfs`)
  statt der äußeren Argparse-Hilfe. `main` reicht `mkfs ...` direkt an
  `tools.mkfs.main` weiter; `tools.mkfs.main` akzeptiert dafür `prog`.
- CLI-Test prüft `usage: genesis mkfs` sowie `new`, `add`, `add-text`,
  `makedisk` und das Fehlen von `mkfs_args`.

### Tests
- `test_ir_optimizer_cse_local_and_invalidated`: CSE-Treffer, kommutative
  Normalisierung, Nicht-Merge bei vertauschten Operanden, Invalidierung nach
  Neudefinition und frische Tabelle pro Block.
- `test_ir_optimizer_inlines_pure_leaf_only`: reine Blattfunktionen inkl.
  Verzweigung werden inlined und entfernt; impure Funktion mit Store bleibt.
- `test_ir_o3_differential_app_calc`: calc über O1-Stack, O2-IR und O3-IR mit
  identischer Ausgabe, kleinerem O3-Code und weniger dynamischen Instruktionen.
- Kernel-Boot-Test vergleicht O2 und O3 (gleiche Ausgabe, kleinerer Kernel/fib,
  weniger retired Instruktionen).
- Volle lokale Suite: **198/198 grün in 250,6 s**.
- `TECHNICAL_DEBT.md` TD-03, TD-06 und TD-25 aktualisiert.

## Unveröffentlicht — 21.12.2026 (Dead-Function-Elimination im Compiler)

### Compiler (`genesis/lang/dce.py`, `compiler.py`, `sema.py`, Codegen)
- **Erreichbarkeitsanalyse nach der Sema:** `eliminate_dead_functions` entfernt
  nicht erreichbare `FnDecl`s vor der Optimierung und aus `Analysis.functions`.
  Wurzeln sind `main`, das Entry-Symbol, alle globalen/konstanten Initialisierer
  und direkte Aufrufe bzw. `fnptr(name)`-Referenzen in erreichbaren Funktionen.
  So bleiben auch Trap-/Interrupt-Handler und indirekt aufgerufene Funktionen
  erhalten; tote Rekursionszyklen werden entfernt.
- **String-Prune:** Nicht mehr referenzierte String-Literale aus entfernten
  Funktionen verschwinden aus `Analysis.strings` und der Datensektion.
- **Globale `fnptr`-Initialisierer:** `var handler: ptr = fnptr(target);` ist
  jetzt als globaler Initialisierer erlaubt (Stack- und IR-Backend) und hält
  `target` über die globale Wurzel erreichbar.
- **Tests (`tests/test_lang.py`):** Neue Klasse
  `TestDeadFunctionElimination` prüft Entfernen unbenutzter `std`-Funktionen,
  toter Rekursionszyklen und toter String-Literale, Erhalt von `fnptr`-Zielen,
  Trap-/Interrupt-Handlern und globalen `fnptr`-Initialisierern über alle
  Backends (opt 1/2/3) sowie Fehlerfälle. IR-Block-/Edge-Schwelle im
  Differenztest auf >50 gesenkt (nach DCE 68 statt >100).

### Messergebnis mit `tools/build.py --opt 1`
| Artefakt | Code vorher → nachher | Data vorher → nachher | Bytes vorher → nachher |
|---|---:|---:|---:|
| `kernel.gex` | 170.104 → 153.564 | 89.892 → 89.848 | 260.036 → 243.448 |
| `hello.gx` | 23.316 → 2.316 | 356 → 300 | 23.716 → 2.652 |
| `calc.gx` | 27.400 → 7.636 | 828 → 772 | 28.268 → 8.452 |
| `fib.gx` | 24.108 → 3.184 | 288 → 232 | 24.432 → 3.448 |
| `guess.gx` | 23.864 → 4.756 | 700 → 644 | 24.604 → 5.444 |
| `sort.gx` | 24.396 → 4.948 | 584 → 572 | 25.016 → 5.564 |
| `monitor.gx` | 23.972 → 4.068 | 2.272 → 2.228 | 26.288 → 6.340 |
| `desktop.gx` | 38.868 → 16.160 | 2.560 → 2.460 | 41.472 → 18.652 |
| `shapes.gx` | 34.624 → 9.464 | 2.268 → 2.168 | 36.924 → 11.672 |

Kernel: **-16.588 B** (Code -16.540, Daten -44); Payload 243.416 B,
**17.704 B frei** vor LBA 512 (vorher 1.116 B). Image-SHA256
`c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32`.
Volle lokale Suite: **195/195 grün in 229,3 s**.

## Unveröffentlicht — 21.12.2026 (Heap: Koaleszenz, Split, calloc und stats)

### User-Space-Heap (`lib/std.gen`)
- **Koaleszenz `#81`:** `heap_free` führt benachbarte freie Blöcke vorwärts und
  rückwärts zu einem größeren Block zusammen. `heap_prev_block` findet den
  physischen Vorgänger, `heap_unlink` entfernt einen verschmolzenen Block aus
  der Freiliste. Doppel-Free bleibt über das Frei-Bit wirkungslos.
- **Blockteilung `#82`:** `heap_alloc` teilt einen freien Block, wenn der Rest
  mindestens Header + 8 Bytes hat. Der Rest bleibt als eigener freier Block in
  der Freiliste. Der gesamte Rückgabepuffer wird mit `mem_zero` genullt.
- **`heap_calloc` `#84`:** liefert genullten Speicher (nutzt das Nullverhalten
  von `heap_alloc`).
- **`heap_stats` `#89`:** schreibt 4 Wörter `[free_bytes, used_bytes,
  free_blocks, used_blocks]` in einen Puffer. Bytes zählen nur Payload ohne
  8-Byte-Header.
- Kernel-Image wächst trotzdem, weil `lib/std.gen` in den Kernel einkompiliert
  wird: 260.036 B (Code 170.104, Daten 89.892), 1.116 B frei vor LBA 512.

### Tests
- Neuer Boot-Test `test_heap_coalesce_split_calloc_stats`: Stats bei Init,
  Alloc, teilweisem Free, Merge, komplett frei, Doppel-Free, Split mit
  Restblock, Re-Merge, Calloc-Nullung auch bei Wiederverwendung, Vorwärts-
  und Rückwärts-Koaleszenz inkl. Dreifach-Merge, OOM (`heap_alloc(300000)`)
  und weitere Alloc/Free nach OOM.
- Bestehende Heap-Tests (`heapfree`, Syscall-Heap) bleiben grün.
- Volle lokale Suite nach dieser Änderung: 192/192 grün in 369,6 s.
- Image-SHA256
  `01590ee3ceeff509ac2d768f7d966fbe9193b3ae2901e09af855626af65d929c`.

## Unveröffentlicht — 21.12.2026 (Prozesse: getppid, time/clock und Scheduler-Sleep)

### Prozesse und Syscalls (`os/proc.gen`, `lib/std.gen`, `os/shell.gen`)
- **Parent-PID im PCB und `SYS_GETPPID` `#55` `#61`:** Neues Feld
  `proc_parent` speichert die PID des Erzeugers (Shell = 0), wird bei Initiali-
  sierung und Reap geleert und in `ps` als Spalte `ppid` angezeigt.
  `SYS_GETPPID` (21) liefert den Wert; Binding `sys_getppid()`.
- **`SYS_TIME` und `SYS_CLOCK` `#62`:** Nummern 23 und 24 liefern die
  Timer-Ticks (`ticks()`); Bindings `sys_time()` und `sys_clock()`.
- **`SYS_SLEEP` `#63`:** `sys_sleep(n)` blockiert den Prozess für `n` Ticks
  mit `ST_WAITING` und neuem Wartegrund `WAIT_SLEEP`. Der Scheduler weckt ihn
  in `proc_wake_sleepers()` (vor jeder Auswahl), sobald `ticks()` die Wake-
  Marke erreicht. `n = 0` kehrt sofort mit 0 zurück; negative Ticks liefern
  `-1`. Andere Prozesse laufen währenddessen weiter.
- Keine großen neuen Arrays: nur zwei 8-Wort-Tabellen (`proc_parent`,
  `proc_wake_tick`).

### Tests
- Neuer Boot-Test `test_sys_getppid_time_clock_and_sleep`: `sys_getppid()`,
  monotone `sys_time()`/`sys_clock()`, `sys_sleep(0)`, negatives
  `sys_sleep(-5)` -> `-1`, echte `sys_sleep(3000)`-Wartezeit, `ps` mit
  `ppid`-Spalte, `waiting`-Zustand während des Sleeps, anderer Prozess läuft
  in der Wartezeit, Wecken danach, kein Hängen.
- `test_shell_df_blocks_and_recovery_error` nutzt jetzt den Startwert aus
  `fsck` statt fester 398 Blöcke (durch die größeren Apps sind es 409).
- Volle lokale Suite nach dieser Änderung: 191/191 grün in 342,5 s.
- Kernel 256.448 B (Code 166.528, Daten 89.888), 4.704 B frei vor LBA 512;
  Image-SHA256
  `4ee09d0f31a222e0cda1e9d3808a83944cfe7dc7c33498727d4f341b5007aaf1`.

## Unveröffentlicht — 21.12.2026 (FS: df für belegte und freie Blöcke)

### Dateisystem und Shell (`os/fs.gen`, `os/shell.gen`)
- **`df` `#36`:** Neues `fs_df` liest Superblock und Bitmap. Die Ausgabe zeigt
  Datenblöcke gesamt, belegt, frei und Blockgröße:
  `filesystem  data_blocks  used  free  block_bytes` /
  `GFS1        2032  398  1634  512`.
  Fehler: `usage: df` bei Argumenten, `df: filesystem not mounted (code N)`
  ohne gültiges Dateisystem, `df: I/O error` und `df: invalid superblock`.
  Keine neuen statischen Arrays; es werden `secbuf` und `bm` genutzt.
  `which` und Help kennen `df` als Builtin.
- **`sort` `#19` und `uniq` `#20`:** Bereits vorhanden (Datei und Pipeline-
  Eingabe) und durch `test_shell_sort_and_uniq` abgedeckt. Keine Änderung.

### Tests
- Neuer Boot-Test `test_shell_df_blocks_and_recovery_error`: `df` im Normal-
  fall (398 belegte Blöcke), Pipes `df | grep GFS1` und `df | head 1`,
  `usage: df`, Zähler nach `seq > Datei`, `write`, `touch`, `mkdir`, `rmdir`
  und `rm`, Abgleich mit `fsck blocks=398`.
- Recovery-Test erweitert: bei kaputtem Dateisystem liefert `df`
  `df: filesystem not mounted (code 2)`.
- Neuer FS-Test `test_bitmap_block_accounting`: Bitmap-Zähler folgt
  Datei-Anlage und -Löschung (inkl. root-Verzeichnisblock) korrekt.
- Volle lokale Suite nach dieser Änderung: 190/190 grün in 288,4 s.
- Kernel 253.768 B (Code 163.948, Daten 89.784), 7.384 B frei vor LBA 512;
  Image-SHA256
  `3e9c2318874f7550581f9243b9361b6d090d827e0f0af8c59523d66c2504611f`.

## Unveröffentlicht — 21.12.2026 (Kernel-Speicher: source nutzt fbuf, Grenzfall-Tests)

### Kernel-Speicherplatz (`os/shell.gen`)
- **Limit gefunden:** Das Kernel-Image liegt zwischen LBA 2 und dem Dateisystem
  bei LBA 512 (`tools/mkfs.py`, `FS_LBA = 512`). Damit passen maximal 510
  Sektoren = 261.120 B Payload in den Boot-Bereich (261.152 B inkl. 32-B-Header).
  Vorher: 260.888 B, also nur 264 B frei.
- **9.216 B frei ohne Funktionsverlust:** Der doppelte Puffer `script_buf` ist
  entfernt. `source` lädt sein Skript pro Zeile ohnehin neu und nutzt jetzt
  `fbuf`. Kernel jetzt 251.672 B (Code 162.696, Daten 88.936), 9.480 B frei.

### Tests
- Neuer Boot-Test `test_shell_seq_printf_source_edges`: negative `seq`-Folgen,
  `seq 0`, ungültige Zahl, Schritt 0, negative `%d`/`%x`, fehlende `%c`/`%s`,
  Escapes `\t`, `\\` und unbekanntes Escape sowie `>>`-Append mit `seq` und
  `printf` an eine bestehende Datei.
- Neuer Boot-Test `test_shell_source_rejects_oversized_script`: injiziert ein
  Skript über 9.216 B in das Disk-Image; `source` und `sh` melden
  `source: script too large`.
- `test_build_manifest_matches_artifacts` prüft jetzt, dass der Kernel-Payload
  in den Boot-Bereich vor LBA 512 passt.
- Volle lokale Suite nach dieser Änderung: 188/188 grün in 279,1 s.
- Image-SHA256
  `0e610da17a38938ed71391c3445af8ef61a752aab7ffa5f03b3b76067b995feb`.

## Unveröffentlicht — 21.12.2026 (Shell: seq, printf und source)

### Shell (`os/shell.gen`)
- **`seq` `#10`:** `seq <last>`, `seq <first> <last>` und
  `seq <first> <step> <last>` geben Zahlenfolgen aus (eine Zahl pro Zeile).
  Negative Schritte sind erlaubt. Fehler: `seq: step must not be zero`,
  `seq: invalid number: <arg>`, `seq: range too large (max 256)` und Usage.
- **`printf` `#11`:** `printf <format> [args...]` unterstützt `%s`, `%d`,
  `%x`, `%c` und `%%` sowie die Escapes `\n`, `\t` und `\\`. Fehlende
  Argumente ergeben leer (`%s`) oder `0` (`%d`, `%x`); ungültige Zahlen ergeben
  `0`; unbekannte Formatcodes werden wörtlich ausgegeben.
- **`source` `#15`:** `source <script>` führt ein Skript in der aktuellen Shell
  aus, Variablen bleiben erhalten. Guard: max. Tiefe 8 und Zyklusprüfung über
  den Namen (`source: cycle detected: <name>`, `source: too deep (cycle?)`).
  Weitere Fehler: Usage, `source: not found: <name>`, `source: not a file:
  <name>`, `source: script too large`. Jede Tiefe speichert Pfad und Zeilen-
  offset; die Datei wird pro Zeile neu geladen, damit verschachtelte Aufrufe
  die äußere Position nicht zerstören. `sh` nutzt denselben Loader.
- `which` kennt `seq`, `printf` und `source` als `shell builtin`; Help ergänzt.

### Tests
- Neuer Boot-Test `test_shell_seq_printf_and_source`: alle `seq`-Formen und
  Fehler, Pipes/Umleitung, `printf`-Formatcodes/Escapes/Fehlerfälle, `source`
  mit Variablen-Persistenz, verschachteltem Aufruf, `sh`, fehlender Datei,
  Verzeichnis, direkter Zyklus (`a.sh` ↔ `b.sh`) und Tiefenlimit über 9
  Dateien, `which`, `fsck`.
- Volle lokale Suite nach dieser Änderung: 186/186 grün in 278,3 s.
- Kernel 260.888 B (Code 162.696, Daten 98.152); Image-SHA256
  `45fdd26767fdc252f58743c1491911ad5a3a6c55eb2062cb43ac60b608ebf134`.

## Unveröffentlicht — 21.12.2026 (Shell: which-Arten, rmdir und echtes rename)

### Shell und Dateisystem (`os/shell.gen`, `os/fs.gen`)
- **`which` zeigt die Befehlsart `#14`:** `which <cmd>` meldet `alias`,
  `shell builtin` oder `program` (vorhandene Datei, z. B. `hello.gx`).
  Die neuen Befehle `set`, `unset`, `alias`, `unalias`, `rmdir` und `rename`
  sind als Builtin bekannt.
- **`rmdir` nur für leere Verzeichnisse `#24`:** neues `fs_rmdir` lehnt Dateien
  (`rmdir: not a directory`) und volle Verzeichnisse (`rmdir: directory is not
  empty`) ab. Ein leeres Verzeichnis wird entfernt (`removed directory <path>`).
  Pfadfehler wie bei `rm`.
- **`rename` als echter Umzug `#25`:** neues `fs_rename` verschiebt den
  Verzeichniseintrag mit derselben Inode, auch über Verzeichnisse und für
  Verzeichnisse. `mv` nutzt ebenfalls `fs_rename`. Fehler: `source not found`,
  `destination exists`, `invalid destination name`, `destination directory not
  found`, `cannot move a directory into itself`.
- Help-Texte ergänzt.

### Tests
- Neuer Boot-Test `test_shell_which_kinds_rmdir_and_rename`: `which` für
  Builtin, Alias, Programm und Unbekanntes, Cross-Dir-`rename` mit gleicher
  Inode, Verzeichnis-Umzug,   Selbst-Umzug-Fehler, alle `rmdir`-Fälle inkl.
  nicht-leerem Verzeichnis und Datei, `fsck`.
- Volle lokale Suite nach dieser Änderung: 185/185 grün in 265,1 s.
- Kernel 247.596 B (Code 153.864, Daten 93.692); Image-SHA256
  `334db75e9459861de5dba7a2f22b0d0c6fd0debe1f07aab5b04995dd8d60a899`.


## Unveröffentlicht — 21.12.2026 (Shell: Variablen und Aliase)

### Shell (`os/shell.gen`)
- **Shell-Variablen `#12`:** `set <name> <value...>` legt eine Variable an oder
  überschreibt sie, `unset <name>` löscht sie. `$NAME` wird vor dem Ausführen in
  der Zeile ersetzt (auch mehrfach); unbekannte Variablen ergeben leer. Bis zu
  8 Variablen, Name max. 15 Zeichen (Buchstaben, Ziffern, `_`), Wert max. 63 Zeichen.
- **Aliase `#13`:** `alias <name>=<command>` definiert oder ersetzt ein Alias,
  `alias` ohne Argument listet `name=command`, `unalias <name>` löscht es.
  Argumente nach dem Alias werden angehängt; Aliase funktionieren auch in Pipes
  und mit Umleitung. Bis zu 8 Aliase, Name max. 15, Wert max. 63 Zeichen.
- **Schutz gegen Endlosschleifen:** maximale Expansionstiefe 8
  (`alias: expansion too deep (cycle?)`) und maximale Zeilenlänge 127
  (`alias: expanded line too long`, `expand: line too long`).
- **Fehlermeldungen:** `set: invalid variable name`, `set: too many variables
  (max 8)`, `set: value too long (max 63)`, `unset: not found: <name>`,
  `alias: invalid name`, `alias: too many aliases (max 8)`,
  `alias: value too long (max 63)`, `unalias: not found: <name>`, Usage-Texte.
- `which` kennt `set`, `unset`, `alias`, `unalias`; Help-Texte ergänzt.

### Tests
- Neuer Boot-Test `test_shell_variables_and_aliases`: Setzen, Überschreiben,
  Löschen, `$VAR`-Ersetzung, unbekannte Variablen, Wörter in Werten, alle
  Fehlerfälle und Limits, Alias anlegen/auflisten/ausführen/löschen, Alias in
  Pipe, Argumente, Selbst- und Gegenseitig-Zyklus, `fsck`.
- Volle lokale Suite nach dieser Änderung: 184/184 grün in 276,8 s.
- Kernel 240.568 B (Code 149.024, Daten 91.512); Image-SHA256
  `4d4e4dd929d6f2aa15146a080f878ac689ff529c0d05f1ac66f09da506f32d42`.

## Unveröffentlicht — 21.12.2026 (Pfade: `.`/`..` und Schreiben in Unterverzeichnisse)

### Dateisystem (`os/fs.gen`)
- **Pfadauflösung `#22`:** `fs_resolve` versteht `.` und `..` (am Wurzelverzeichnis
  bleibt `..` stehen), mehrere Schrägstriche und verschachtelte Pfade. Ein Dateiname
  als Zwischenverzeichnis (`file/x`) schlägt fehl.
- **Schreiben in Unterverzeichnisse `#21`:** `fs_create_file`, `fs_create_text`,
  `fs_mkdir`, `fs_write_text` und `fs_delete` lösen das Elternverzeichnis mit
  `fs_split_parent` auf und arbeiten dann in diesem Verzeichnis. Namenslänge bis
  23 Zeichen; `.`/`..` und leere Namen sind als neuer Name ungültig.
- Fehlercodes über `fs_path_err`: 1 = Verzeichnis fehlt/ist keine Directory,
  2 = ungültiger Name.

### Shell (`os/shell.gen`)
- `write`, `touch`, `mkdir`, `rm`, `cp`, `mv`, `cat`, `ls`, `stat`, `wc`, `head`,
  `tail`, `grep`, `sort`, `uniq`, `edit` und `sh` nutzen die neue Pfadauflösung.
- Klarere Meldungen: `<cmd>: directory not found`, `rm: invalid path`,
  `mkdir: invalid directory name`, `write/touch: invalid file name`,
  `cp/mv: destination directory not found` / `destination name invalid`.
- Help-Texte für Pfade ergänzt.

### Tests
- Neuer Boot-Test `test_shell_nested_paths_and_dotdot`: verschachtelte Pfade,
  `.`, `..`, `../` an der Wurzel, absolute Pfade, Schreiben/Löschen in
  Unterverzeichnissen, `cp`/`mv` mit Pfaden, fehlendes Verzeichnis, Datei als
  Verzeichnis, ungültige Namen (`..`, `.`), nicht leeres Verzeichnis, `fsck`.
- Volle lokale Suite nach dieser Änderung: 183/183 grün in 260,3 s.
- Kernel 216.592 B (Code 134.032, Daten 82.528); Image-SHA256
  `d769d88734c07121bfd8b646fcaffd9a2bf2cb47fa91af0b4b864613a7f29d0e`.

## Unveröffentlicht — 21.12.2026 (Shell: `sort` und `uniq`)

### Shell (`os/shell.gen`)
- **`sort [file]`:** sortiert Zeilen lexikografisch (Byte-Vergleich) und gibt jede
  Zeile mit `\n` aus. Liest eine Datei, `-` oder Pipeline-Eingabe ohne Dateiname.
- **`uniq [file]`:** entfernt direkt aufeinanderfolgende doppelte Zeilen. Liest
  ebenfalls Datei oder Pipe.
- **Grenzen und Fehler:** leere Eingabe liefert keine Ausgabe; über 64 Zeilen kommt
  `sort: too many lines (max 64)` bzw. `uniq: too many lines (max 64)`; fehlende
  Datei `sort: cannot read file` / `uniq: cannot read file`; ohne Datei und ohne
  Pipe `usage: sort [file]` / `usage: uniq [file]`.
- `which` kennt `sort` und `uniq`; Help-Texte und Pipe-Hinweis ergänzt.

### Tests
- Neuer Boot-Test `test_shell_sort_and_uniq`: `sort` und `uniq` auf Datei und Pipe,
  Kette `cat | sort | uniq | wc`, `sort | uniq | wc`, Umleitung, leere Eingabe,
  fehlende Datei, fehlende Argumente, 66-Zeilen-Limit und `fsck`.
- Volle lokale Suite nach dieser Änderung: 182/182 grün in 247,2 s.
- Kernel 210.640 B (Code 129.660, Daten 80.944); Image-SHA256
  `7cdea5de1282ee69368ffe08a35fe2210b236031d180dc02c8c94cd5a3d03e9c`.

## Unveröffentlicht — 21.12.2026 (Shell: Pipes `|`)

### Shell (`os/shell.gen`)
- **Pipes `cmd1 | cmd2`:** die Ausgabe von `cmd1` wird in einem Puffer (maximal
  2047 Zeichen) gesammelt und an `cmd2` geleitet. Mehrere Stufen (`a | b | c`)
  funktionieren. Rechts lesen `grep`, `wc`, `head`, `tail` und `cat` aus der Pipe,
  wenn kein Dateiname folgt; `-` als Dateiname liest ebenfalls die Pipe. Eine
  Umleitung rechts (`cmd1 | grep x > file`) funktioniert.
- **Fehlerfälle:** `pipe: missing command` bei leerem Kommando vor oder nach `|`;
  `pipe: output too large` über 2047 Zeichen;
  `pipe: redirect not supported before |` für `cmd > file | cmd2`.
- `wc` zeigt bei Pipe-Eingabe die Zeile `stdin N chars N words N lines N bytes`.
  Help-Texte um Pipes ergänzt.

### Tests
- Neuer Boot-Test `test_shell_pipes`: Pipes zu `grep` (mit `-n`, `-c`, `-v`),
  `wc`, `tail` und `cat`, Kette `echo | grep | wc`, Pipe mit Umleitung, alle
  Fehlerfälle inklusive Puffer-Limit (2600+ Zeichen), Dateiinhalte und `fsck`.
- Volle lokale Suite nach dieser Änderung: 181/181 grün in 227,5 s
  (inklusive Manifest-Test).
- Kernel 203.748 B (Code 124.444, Daten 79.268); Image-SHA256
  `df595c63e70247c16ae14fa916431c1cb97cf561fcb04433fc96fe078c9f1063`.

## Unveröffentlicht — 21.12.2026 (Shell: `which`, Umleitung `>` und `>>`)

### Shell (`os/shell.gen`, `lib/std.gen`, `os/proc.gen`)
- **`which <cmd>`:** zeigt, ob ein Befehl ein Shell-Builtin ist
  (`<cmd>: shell builtin`), sonst `which: not found: <cmd>`; ohne Argument Usage.
- **Umleitung `>` und `>>`:** `cmd > <file>` schreibt die Ausgabe des Befehls in
  eine Datei und ersetzt sie; `cmd >> <file>` hängt an (legt die Datei bei Bedarf
  an). Beide stehen als eigene Tokens hinter dem Befehl. Fehlt der Dateiname:
  `redirect: missing file name`. Fehler beim Schreiben: `redirect: cannot write file`,
  zu große Ausgabe (über 2047 Zeichen): `redirect: output too large`.
- `lib/std.gen`: kernel-seitige Ausgabe-Umleitung (`out_capture_start`,
  `out_capture_stop`); `putc` schreibt in den Puffer, wenn aktiv. Dadurch nutzen
  alle Shell-Befehle und `run`-Ausgaben (`os/proc.gen` nutzt jetzt `putc`) die
  Umleitung ohne eigene Kopien.
- Help-Texte um `which`, `>` und `>>` erweitert.

### Tests
- Neuer Boot-Test `test_shell_which_and_redirection`: `which` (vorhanden, unbekannt,
  Usage), `>`/`>>` (Anlegen, Anhängen, Ersetzen), Umleitung von `cat`, `grep`, `head`,
  `ls`, Fehlerfall fehlender Dateiname, Fehlerausgabe in Datei, `fsck` sauber;
  Dateiinhalte auf dem virtuellen Datenträger geprüft.
- Volle lokale Suite vor dieser Änderung: 179/179 grün in 245,9 s.
- Neuer Test einzeln: grün in 5,065 s. Die volle Suite lief nach dieser Änderung
  nicht erneut lokal; CI prüft die Fast-Suite.
- Kernel 190.464 B (Code 120.332, Daten 70.096); Image-SHA256
  `f2cc8f75a408b1cd9382848f116642fa546d96d505f5a23899eda231ca662d2e`.

## Unveröffentlicht — 21.12.2026 (`grep -v`, autonome PR-Automatik)

### Shell (`os/shell.gen`)
- **`grep -v <text> <file>`:** zeigt Zeilen ohne Treffer; abschließende neue Zeile
  erzeugt keine leere Extra-Zeile. Help/Usage auf `grep [-n|-c|-v] <text> <file>`
  erweitert.

### Automatik
- `.github/workflows/ci.yml`: Fast-Testsuite + Manifest-Test bei PR und Push auf `main`.
- `.github/workflows/auto-merge.yml`: merged PRs mit Label `autopr` nach grünem CI
  (`workflow_run`) per Squash und löscht den Branch.
- `tools/autopr.sh`: legt Branch/Commit/PR mit Label `autopr` an; `AUTOMATION.md`.
- Erste PRs: #2 (Automatik, CI grün in 3m10s), #3 (Signale/IPC/Heap/Shell, CI grün
  in 4m9s, automatisch gemerged 23:49:46Z), #4 (`grep -v`).

### Tests
- `test_shell_copy_move_touch_and_multicat` um `grep -v` erweitert (2 Fälle).
- Lokal nur dieser Boot-Test gelaufen (grün, 3,678 s); die vollständige Suite wurde
  nach `grep -v` nicht erneut lokal gestartet (CI-Fast-Lauf prüft sie).
- Image-SHA256 `106b2fa8a9dabda1f22b0557ff402aa645bd296b8d4b21176048b218d082105f`,
  Kernel 174.340 B (Code 114.648, Daten 59.652).

## Unveröffentlicht — 21.12.2026 (Shell: `tail`, `calc`, `sleep`, `wc`-Wörter, `grep -n/-c`)

### Shell (`os/shell.gen`, 31 Befehle)
- **`tail <file> [lines]`:** druckt die letzten `lines` Zeilen (Standard 5, 0 = keine);
  fehlende Datei → `tail: cannot read file`.
- **`wc <file>...`:** zählt jetzt auch Wörter (`name N chars N words N lines N bytes`).
- **`grep [-n|-c] <text> <file>`:** `-n` zeigt Zeilennummern (`2:text`), `-c` zeigt
  nur die Trefferzahl (auch `0`); Usage-Text aktualisiert.
- **`calc <a> <op> <b>`:** Ganzzahl-Rechnung mit `+`, `-`, `*`, `/`, `%`;
  Division durch 0 → `calc: division by zero`; andere Operatoren → Usage.
- **`sleep <ticks>`:** wartet `n` Timer-Ticks (busy-wait auf `ticks()`, negative
  Werte = 0).
- Helfer unverändert (`text_line_has`); Help-Texte ergänzt.

### Ideenliste
- `IDEAS_500.md`: jetzt 11 umgesetzte Ideen markiert (davon 6 in dieser Runde).

### Tests
- `test_shell_copy_move_touch_and_multicat` erweitert um `tail` (2/0 Zeilen, fehlende
  Datei), `wc`-Wörter (6), `grep -n`/`-c` (inkl. 0 Treffer), `calc` (+, -, *, /, %, /0,
  unbekannter Operator), `sleep 5`; Testzahl **179**.
- Vollständig **179/179 bestanden in 217,322 s** (`build/test_results.json`,
  20.12.2026T23:39:15Z); Fast-Lauf **177 bestanden, 2 übersprungen in 143,809 s**
  (`build/test_results_fast.json`, 20.12.2026T23:35:38Z).
- Image-SHA256 `03bdee9f84519770e595dbf3a3388e8f221301f789115bae89cd948d5a73049d`,
  Kernel 173.980 B (Code 114.392, Daten 59.548). Benchmarks nicht neu gemessen.

## Unveröffentlicht — 21.12.2026 (Shell-Werkzeuge `wc`/`head`/`grep`, Mehrfach-Argumente, 500 Ideen)

### Shell (`os/shell.gen`, 28 Befehle)
- **`wc <file>...`:** gibt pro Datei `name <Zeichen> chars <Zeilen> lines <Bytes> bytes`
  aus; Zeichen bis zur NUL-Grenze, Zeilen = Anzahl `\n`; fehlende Datei →
  `wc: cannot read file` (pro Datei).
- **`head <file> [lines]`:** druckt die ersten `lines` Zeilen (Standard 5, 0 = keine);
  fehlende Datei → `head: cannot read file`.
- **`grep <text> <file>`:** druckt alle Zeilen, die `text` enthalten; ohne Treffer
  `grep: no match`; leeres Muster oder fehlende Argumente → Usage.
- **`rm <file>...` und `touch <file>...`:** mehrere Argumente; Meldungen pro Datei.
- Neuer Helfer `text_line_has(base, start, end, pat, pat_len)` (Teilstring-Suche in
  Wort-Puffern); Help-Texte ergänzt.

### Doku
- **`IDEAS_500.md`:** 500 nummerierte Ideen in 25 Gruppen à 20 Ideen (Shell, FS,
  Prozesse, Syscalls, Speicher, IPC, Textwerkzeuge, Compiler, Sprache, IR, CPU,
  Toolchain, Tests, Boot, Sicherheit, GUI, Apps, Netzwerk, Treiber, Snapshots, CLI,
  Doku, Performance, DX, Vision). Davon in dieser Runde umgesetzt: 5 Kategorien „Shell-
  Befehle“/„Textwerkzeuge“ (`wc`, `head`, `grep`, `rm`/`touch` mehrfach); alle anderen
  sind offen und nicht implementiert.

### Tests
- `test_shell_copy_move_touch_and_multicat` erweitert um `wc`, `head` (2/0 Zeilen,
  fehlende Datei), `grep` (Treffer, kein Treffer, Usage), Mehrfach-`touch` und
  Mehrfach-`rm`; Testzahl unverändert **179**.
- Vollständig **179/179 bestanden in 269,662 s** (`build/test_results.json`,
  20.12.2026T23:26:04Z); Fast-Lauf **177 bestanden, 2 übersprungen in 137,277 s**
  (`build/test_results_fast.json`, 2026-12-20T23:21:34Z).
- Image-SHA256 `b00aad4dead0bccda65a542768d729ea7fa551129bcddb356923307b412c13b3`,
  Kernel 167.996 B (Code 110.040, Daten 57.916).
- Hinweis: Root-Verzeichnis fasst weiterhin nur 16 Einträge; im Test mussten
  temporäre Dateien vorher gelöscht werden. Benchmarks nicht neu gemessen.

## Unveröffentlicht — 20.12.2026 (Signale/Kill, IPC-Warteschlangen + blockierendes RECV_WAIT, Heap-`free`)

### Kernel/Syscalls (`os/proc.gen`)
- **Signale:** Syscall 19 `KILL(pid, sig)` und Shell-Befehl `kill <pid> [sig]`
  (Standard 15 = SIGTERM); Signale 1..31. Standardaktion beendet das Ziel sofort:
  `proc_mark_killed` schließt/committet Dateien, setzt Exit `(128 + sig) & 255`,
  Flag `proc_signal[pid] = sig`, weckt Waiter; Shell meldet
  `[program killed by signal N]`. Fehlercodes `-11` (ungültige/inaktive PID),
  `-14` (Signal außerhalb 1..31). Kein Handler, keine Rechteprüfung, kein Aufschieben;
  Self-Kill löst Reschedule aus.
- **IPC-Warteschlangen:** statt einer Mailbox nun FIFO mit 4 Nachrichten à 0..32
  Wörtern pro Prozess (`mb_head/mb_count/mb_len[32]/mb_data[1024]`); `SEND` hängt an
  (`-12` erst bei voller Warteschlange) und weckt ein in `RECV_WAIT` blockiertes Ziel
  (`proc_wake_ipc`). Neuer Syscall 20 `RECV_WAIT(ptr, words)`: blockiert bei leerer
  Warteschlange (`ST_WAITING`, `proc_wait_for = WAIT_IPC = -1`), PC bleibt auf der
  Syscall-Instruktion und Argumente `a0..a3` bleiben unverändert, sodass der Aufruf
  nach dem Wecken erneut ausgeführt wird. `RECV` liefert weiterhin 0 bei leerer
  Warteschlange und `-13` bei zu kleinem Puffer (Nachricht bleibt vorn in der
  Warteschlange). Initialisierung/Reap/Spawn setzen Warteschlange und Flags zurück.
- `sysinfo`-IPC-Zeile auf 4 Nachrichten + `RECV_WAIT` aktualisiert; Shell-Hilfe 25
  Befehle.

### Stdlib (`lib/std.gen`)
- `SYS_KILL/SYS_RECV_WAIT`, `SIG_INT/SIG_KILL/SIG_TERM`, `sys_kill`, `sys_recv_wait`.
- **Heap mit `free`:** 8-Byte-Blockheader `[next_free, size|1]` (Bit 0 = frei);
  `heap_alloc` sucht zuerst first-fit in der Frei-Liste (`heap_free_head`), sonst
  Wachstum per `SYS_BRK`; Nutzdaten 8-Byte-aligned und bei jeder Zuteilung genullt
  (auch bei Wiederbenutzung); `heap_free` schiebt den Block an den Listenkopf,
  doppelter Free wird über das Frei-Bit ignoriert, `heap_free(0)` ist no-op.
  Keine Koaleszenz, keine Blockteilung, kein `realloc`.
- Bestehende Apps/Kernel eingebunden (Größen in `build/manifest.json`).

### Tests
- Neuer Boot-Test `test_signals_blocking_ipc_and_heap_free` (`tests/test_boot.py`,
  Boot 19 → **20**; gesamt **179**), drei Boots:
  - Signale: Shell `kill 1` ([program killed by signal 15]), Fehlerfälle
    (`kill 99`, `kill 1 0`, `kill 1 32`, `kill`), `killer.gx` mit
    `sys_kill`-Codes `-11 -14 -14 0 -11`, Kill mit Signal 9, `ps` leer.
  - Blockierendes IPC: `waiter.gx` blockiert in `sys_recv_wait` (niedriger Priorität
    wird der Sender nach dem Wecken zuvor fertig), `sender.gx` weckt mit `wake`,
    Empfänger meldet `waited 4 wake`, danach `after 0`.
  - Heap: Layout mit Header (24/40 Byte Abstände), Free/Reuse von 16/32/16-Byte-
    Blöcken, Nullung bei Wiederbenutzung, doppelter Free ignoriert, 64-Byte-Block
    per `SYS_BRK`-Wachstum, `heap_free(0)`.
- Bestehende Tests angepasst: Heap-Abstände im Datei-/Heap-Test (`0 8 24`),
  IPC-Test auf Warteschlange mit 4 Nachrichten (`send -2 -11 -13 4 4 4 4 -12`,
  `drain 3 true`) und neue `sysinfo`-IPC-Zeile.
- Gesamt **179 Tests**: vollständig **179/179 bestanden in 237,843 s**
  (`build/test_results.json`, 20.12.2026T23:15:05Z); Fast-Lauf **177 bestanden,
  2 übersprungen in 136,919 s** (`build/test_results_fast.json`,
  20.12.2026T23:11:07Z). Image-SHA256
  `faf0d3b78991bf33c0b30fc2e5adc0a41a7b0fdf707e516ff76de281d3d78616`; Kernel
  161.984 B (Code 105.480, Daten 56.464). Benchmarks nach diesen Änderungen nicht
  neu gemessen (letzte Messung 22:58:03Z auf Build `5680e12b…`).
- Doku aktualisiert: `ABI_SPECIFICATION.md`, `PROJECT_STATE.md`, `project_state.json`,
  `NEXT_STEPS.md`, `LIMITATIONS.md`, `USER_GUIDE.md`, `README.md`, `TEST_RESULTS.md`,
  `BENCHMARKS.md`, `FINAL_REPORT.md`.
- Grenzen: Signale ohne Handler/Aufschieben/Rechteprüfung; IPC ohne Urheber-PID,
  feste Tiefe 4; Heap ohne Koaleszenz/Teilung/`realloc`/Größenprüfung; weiterhin keine
  Threads, kein MLFQ/Fairness, keine MMU/Paging.

## Unveröffentlicht — 20.12.2026 (Prioritäten, Zeitlimits, IPC-Mailboxen, Scheduler-Benchmark)

### Scheduler/Prozesse (`os/proc.gen`)
- Drei Prioritäten (`SPRIO_HIGH=0`, `SPRIO_NORMAL=1`, `SPRIO_LOW=2`); `proc_schedule`
  wählt den READY-Prozess mit der kleinsten Stufennummer, Round-Robin innerhalb der
  Stufe; Quantum 1000/2000/4000 Timer-Ticks (`proc_quantum_for`, Basis `sched_quantum`
  bleibt 2000). `proc_prio` pro PCB (Standard 1, Reset bei Init/Spawn/Reap).
- Zeitlimits: `proc_limit`/`proc_quanta`/`proc_timeout`; Timer-IRQ zählt Quanten,
  bei Erreichen des Limits beendet `proc_mark_timeout` den Prozess mit Exit 124
  (offene Write-fds werden vorher committet). `proc_mark_exited` setzt das Timeout-Flag
  zurück. Kernel-Helfer `proc_set_priority`, `proc_set_limit`.
- IPC: `mb_data` (256 Wörter) und `mb_len` (0 = leer, sonst Länge+1); Syscalls 17
  `SEND(pid, ptr, words)` und 18 `RECV(ptr, words)`, nicht blockierend, max. 32 Wörter
  pro Nachricht; Fehler `-11` ungültige/inaktive Ziel-PID, `-12` Mailbox voll, `-13`
  zu groß bzw. Puffer zu klein (Nachricht bleibt), `-2` Pointer. Reset bei
  Init/Spawn/Reap.
- Neue Syscalls 15 `SETPRIO(prio)` (0/1/2, sonst `-1`) und 16 `GETPRIO()`; insgesamt
  19 Aufrufe (0–18).

### Shell/Stdlib
- `os/shell.gen`: neue Befehle `prio <pid> <0..2>` und `limit <pid> <n>` (24 Befehle);
  `ps` mit Spalten `prio` und `limit`; Meldung `[program timed out after N quanta]`;
  `sysinfo` mit Prioritäts-Quanten und IPC-Zeile; Hilfe erweitert.
- `lib/std.gen`: `SYS_SETPRIO/GETPRIO/SEND/RECV`, `PRIO_HIGH/NORMAL/LOW`, `sys_setprio`,
  `sys_getprio`, `sys_send`, `sys_recv`.

### Tests, Benchmarks, Dokumentation
- Neuer Boot-Test `test_scheduler_priorities_time_limits_and_mailbox_ipc` (Boot 18 → **19**;
  gesamt **178**): Prioritäten (niedrige Priorität zuerst gespawnt, hohe läuft zuerst:
  `BBBBAAAA`; `SETPRIO/GETPRIO`-Fehler; `ps`-Spalten; `prio`-Fehlermeldungen),
  Zeitlimits (`spin.gx` Timeout nach 1 Quantum, `quick.gx` im Limit, `limit`-Fehler),
  IPC (`send -2 -11 -13 4 -12`, `small -13`, `recv 4 ping`, `empty 0`, `badp -2`).
- `tools/bench.py`: neuer Abschnitt `scheduler` (2× `spawn fib.gx`, `wait`, `sysinfo`;
  3 Läufe; liest Context-Switches/Timer-IRQs/Yields aus der Gastschnittstelle).
- Messung 20.12.2026T22:58:03Z (`build/benchmarks.json`, inkl. GUI): CPU 0,746 M
  Instruktionen/s; Boot 1,49 s; Scheduler 103 Switches / 100 Timer-IRQs / 1 Yield,
  Median 5,43 s, 43.575 Zyklen/Switch; `desktop` 26,6 s/Frame, `shapes` 58,0 s/6 Frames;
  GFS-Host-Write 967,7 MiB/s. Details `BENCHMARKS.md` Abschnitt 10.
- Tests: vollständig **178/178 bestanden in 193,579 s** (`build/test_results.json`,
  20.12.2026T22:57:28Z); Fast-Lauf **176 bestanden, 2 übersprungen in 111,187 s**
  (`build/test_results_fast.json`, 20.12.2026T22:54:14Z). Image-SHA256
  `5680e12b56a1064d6aa048ce0b8a816292cdc3c9c7e672af3f8bf152a9f87585`; Kernel
  151.304 B (Code 98.904, Daten 52.360).
- Doku aktualisiert: `ABI_SPECIFICATION.md`, `PROJECT_STATE.md`, `project_state.json`,
  `NEXT_STEPS.md`, `LIMITATIONS.md`, `USER_GUIDE.md`, `README.md`, `TEST_RESULTS.md`,
  `BENCHMARKS.md`, `FINAL_REPORT.md`.
- Grenzen: kein blockierendes IPC/mehrere Nachrichten, kein Urheber in der Nachricht,
  keine Signale/Kill, keine Threads, kein MLFQ/Fairness, keine Prioritäts-Vererbung;
  Prioritäten nur 3 Stufen; Zeitlimit nur in ganzen Quanten; Kernel-Shell kooperativ.

## Unveröffentlicht — 20.12.2026 (Dateisyscalls `OPEN`/`READ`/`CLOSE`/`WRITE`, `BRK`, Heap)

### Syscalls/ABI
- Neue Syscalls `11 OPEN(path, flags)`, `12 READ(fd, ptr, words)`, `13 CLOSE(fd)`,
  `14 BRK(addr)`; `WRITE(fd, ptr, words)` unterstützt zusätzlich Datei-fds (`3..6`,
  Konsole bleibt `fd=1`). Insgesamt 15 Aufrufe (0–14).
- Pro Prozess 4 Datei-fds (`3..6`), Tabelle `fd_ino/fd_off/fd_mode` (32 Einträge),
  Pfadkopie aus dem User-Fenster (`io_path`, NUL-terminiert, ≤ 30 Zeichen, jede
  Adresse geprüft). `OPEN 0` liest Root-/Unterpfade, `OPEN 1` erstellt/trunkiert
  Root-Dateien (1..23 Zeichen, kein `/`). Max. ein Write-fd global (Write-Puffer
  `0x80000`, 192.000 B, wiederverwendeter Loader-Staging-Bereich); `WRITE` hängt
  32-Bit-Wörter an, `CLOSE`/Exit/Fault committen zusammenhängend in GFS1
  (`proc_file_commit`, `proc_close_all` in `proc_mark_exited`). `READ` liest
  sektorweise über `secbuf` in geprüfte User-Puffer; EOF liefert 0.
- Fehlercodes: `-1` unbekannt/ungültiger `BRK`-Bereich, `-2` Pointer/Pfad, `-3` fd,
  `-4` nicht gefunden, `-5` alle fds belegt, `-6` Flags, `-7` Platz/I/O/Erstellen/
  Puffer voll, `-8` Verzeichnis, `-9` falscher fd-Modus, `-10` Write-Puffer belegt.
- Heap: PCB-Felder `proc_heap_start/proc_heap_brk`; Start = erste 16-Byte-Grenze nach
  dem Image (`USER_VBASE + align16(payload)`), Grenze = User-Trampolin `0x00330000`;
  `BRK` prüft Bereich/4-Byte-Ausrichtung, Anwachsen nullt neue Bytes. Bei Reap/Init
  werden fd-Tabelle und Heap-Felder zurückgesetzt.

### Compiler/Stdlib
- `lib/std.gen`: `SYS_OPEN/SYS_READ/SYS_CLOSE/SYS_BRK`, `OPEN_READ/WRITE`,
  `sys_open`, `sys_read`, `sys_close`, `sys_brk`, `heap_init`, `heap_alloc`
  (Bump-Allokator, 8-Byte-Ausrichtung, genullt, kein `free`), `heap_cur/heap_end`.

### Tests und Dokumentation
- Neuer Boot-Test `test_user_file_syscalls_heap_and_error_codes` in `tests/test_boot.py`
  (Boot 17 → **18**): Fehlerpfade `-4 -6 -2 -3 -3 -9 0`; 148-Wort-Datei über 2 Blöcke
  in 128+20 Wörtern geschrieben und in 17-Wort-Stücken gelesen; `-10` bei zweitem
  Writer; Auto-Commit eines offenen Write-fds beim Exit; zweiter Prozess nach
  Write-Owner-Reset; Heap-Ausrichtung/Nullung/Wachstum/Grenzen/Regrow-Nullung;
  Shell-`cat` und Host-`fsck`+Dateibyte-Prüfung.
- Gesamt **177 Tests**: vollständig **177/177 bestanden in 177,725 s**
  (`build/test_results.json`, 20.12.2026T22:43:19Z); Fast-Lauf **175 bestanden,
  2 übersprungen in 97,667 s** (`build/test_results_fast.json`,
  20.12.2026T22:40:13Z). Image-SHA256
  `67edd5209d694d078dca3487dfc1dd0f981a3c5f1921a0396f7c3fa08551788a`; Kernel
  138.992 B (Code 89.856, Daten 49.104). Benchmarks nicht neu gemessen.
- Doku aktualisiert: `ABI_SPECIFICATION.md`, `PROJECT_STATE.md`, `project_state.json`,
  `NEXT_STEPS.md`, `LIMITATIONS.md`, `USER_GUIDE.md`, `README.md`, `TEST_RESULTS.md`.
- Grenzen: kein `free`, kein Paging/Guard, nur ein Writer global, Write-Open nur
  Root-Dateien, Wortdateien (32 Bit pro Zeichen), keine Dateirechte/Seek/Unlink-
  Syscalls, Root-Verzeichnis im Boot-Image nach 16 Einträgen voll (bekannt).

## Unveröffentlicht — 20.12.2026 (User-Mode, Syscall-ABI, Prozessverwaltung, Round-Robin-Scheduler)

### CPU/ISA
- Neue CSRs `UBASE (0x106)`, `USIZE (0x107)`, `TIMECMP (0x108)`, `KSP (0x109)`,
  `CTXPTR (0x10A)`; Exception `EXC_TIMER=12`; `spec/isa.json` um 5 CSRs, Timer-Code
  und User-Modus-Semantik erweitert (11 CSRs, 13 Exception-Codes).
- Base-and-Bound-User-Fenster: virtuell `0x00300000`–`0x0033FFFF` (256 KiB) auf
  physische Slots; User-Zugriffe außerhalb/Kernel-RAM/MMIO → `EXC_PRIVILEGE`;
  Framebuffer `0x20000000` bleibt gemeinsam beschreibbar; `USIZE=0` Legacy-Flat-Modus
  für kleine CPU-Tests.
- 16-Wort-Kontext-Hardware: Traps mit `CTXPTR` speichern GPRs/PC/SP/LR/FP/Status,
  nullen GPRs, laden `KSP` und invalidieren LR/SC-Reservierungen; `iret` lädt Kontext.
- User-Modus privilegiert `halt`/`exit`/`iret`/`wfi`; `csrr` nur `STATUS`/`SCRATCH`/
  `CYCLE`, `csrw` nur `SCRATCH`; Boot-Stack auf `0x000FF000`, Trap-Stack `0x000E0000`.
- Timer-IRQ vor jedem Fetch, wenn `STATUS.IE=1`, `TIMECMP != 0` und Timer >= Wert;
  der Kernel setzt `TIMECMP = ticks() + quantum` auf derselben Uhrbasis wie `TIMER_LO`
  (deterministisch Zyklen, sonst Host-Mikrosekunden).

### Compiler/Stdlib
- Neue Builtins `syscall(n,a0,a1,a2,a3)`, `csrr(csr)`, `csrw(csr,val)` (CSR-Adresse
  Konstante 0..0xFFFF), `trap_return()`, `fnptr(fn)` in Sema, Stack-Codegen, IR und
  IR-Codegen; 5-Argument-Syscall-Shuffle (`a7`=Nummer, `a0..a3`=Argumente, `a0`=Ergebnis).
- `lib/std.gen`: Syscall-Konstanten/-Wrapper, `in_user_mode()` und modusabhängige
  Low-Level-Funktionen (`putc`, `getc`, `puts`, `ticks`, `timer_hi`, `random`,
  `gfx_info`, `gfx_flush`); `lib/gfx.gen::flush()` und `apps/monitor.gen` nutzen die
  Wrapper, damit Apps nicht direkt auf MMIO zugreifen.

### Kernel, Prozesse, Scheduler, Shell
- Neues `os/proc.gen`: PCB für 8 PIDs (0 Kernel-Shell, 1..7 User), Zustände, Loader
  mit Staging-Puffer (`0x80000`), GEX1-Validierung/FNV, Fehlercodes −1..−6,
  Payload-Kopie in 256-KiB-Slots, Trampolin `movi a7,1; syscall 0` bei virtuell
  `0x330000`, User-Stack `0x33FFF0` (ca. 64 KiB), `USER_IMAGE_MAX=0x2F000`.
- Syscall-ABI 0–10 (`YIELD`, `EXIT`, `PUTC`, `GETC`, `TICKS`, `RANDOM`, `GETPID`,
  `GFX_FLUSH`, `GFX_INFO`, `WRITE(fd,ptr,words)`, `TIMER_HI`); unbekannt `-1`,
  ungültiger Pointer `-2`, ungültiger fd `-3`; Pointerprüfung auf Ausrichtung,
  Fenstergrenzen, Überlauf, Wortzahl.
- Trap-Handler mit Fault-Recovery pro User-Prozess (Exit `128+cause`, Fault-PC/-Ursache
  im PCB, Shell wird geweckt); Kernel-Fault panikt mit `exit(1)`.
- Round-Robin-Scheduler (Quantum 2000 Timer-Ticks, ringförmige Suche ab `current+1`),
  präemptive User-Prozesse, Shell (PID 0) mit IE aus und explizitem `SYS_YIELD` beim
  Warten; Zähler für Timer-IRQs/Context-Switches/Yields/Faults; `proc_wait_pid`,
  `proc_reap`. Review-Härtung: Vor jeder Slot-Wiederverwendung wird der ganze 256-KiB-Slot
  genullt (`proc_zero_slot`, `proc_slot_used`), `SCRATCH` wird bei jedem Prozesswechsel
  genullt, Kernel-/User-Faults werden am gesicherten vorherigen Privilegienmodus
  unterschieden (Panic mit `EPC`), tote Helfer entfernt.
- `os/kernel.gen`: inkludiert `proc.gen`, ruft `proc_init()` vor der Shell, setzt
  `MTVEC=fnptr(trap_handler)`, `KSP`, `CTXPTR` PID 0.
- Shell: `run` startet Apps im User-Modus, neu `spawn <file.gx>`, `wait [pid]`,
  `ps`; `sysinfo` zeigt Scheduler-Quantum, Context-Switches, Timer-IRQs, Yields,
  Faults und User-Prozesse/Slots; Hilfe nun 22 Befehle; `[program faulted: cause C at pc P]`
  mit `cause+1`-Kodierung (auch Ursache 0 unterscheidbar). `apps/monitor.gen` zeigt
  die Stack-Zeile modusabhängig (User-Stack `0x0033fff0`).

### Tests
- `tests/test_cpu.py` **46** (neu `TestUserModeContextAndTimer`: Kontext-Save/-Restore
  mit `KSP` und gesicherten Modus-Bits, Fensterübersetzung/-grenzen inkl.
  Kernel-RAM/MMIO/User-FB, CSR-/Instruktionsprivilegien, Timer-IRQ mit/ohne
  `IE`/`TIMECMP`, Timer-Uhrbasis im nicht-deterministischen Modus).
- `tests/test_lang.py` **40** (neu `test_system_builtins_across_backends`:
  `csrw`/`csrr`, `fnptr`/`call_ptr`, 5-Arg-Syscall-Shuffle, CSR-Konstantenfehler,
  Stack/O2/O3).
- `tests/test_boot.py` **17** (neu: Isolations-/Fault-Recovery-/Syscall-ABI-Test,
  Round-Robin-Timer-Präemption mit getrennten Globals/PCB/`sysinfo` inkl. Faults,
  Yield/`wait PID`/Reap, 7-Slot-Grenze mit `process table full`, Slot-Wiederverwendung
  mit vollständiger Nullung und `SCRATCH=0`).
- Gesamt **176 Tests**. Vollständiger Lauf: **176/176 bestanden in 323,439 s**
  (`build/test_results.json`, 20.12.2026, 13:50 UTC); Fast-Lauf: **174 bestanden,
  2 übersprungen in 163,132 s** (`build/test_results_fast.json`, 13:55 UTC).
  Image-SHA256 `422d86aa39c53c87a7dfd4706de0d8c65fb96cfe3bc91b7c6ed1300539b4b08e`;
  Kernel 123.232 B (Code 74.684, Daten 48.512). Benchmarks nach den Änderungen nicht
  neu gemessen; Testwandzeiten stiegen (User-Mode-/Timerprüfung, Slot-Scan,
  zusätzliche Tests, Host-Last).
- Doku/State synchronisiert (inkl. Review-Nachtrag E-37..E-40); bekannte Grenzen:
  keine MMU/Paging/Heap/Threads/IPC/Dateisyscalls, keine Prioritäten/MLFQ/Zeitlimits;
  Slot-Wiederverwendung und `SCRATCH` werden genullt.

## Unveröffentlicht — 19.12.2026 (100-Punkte-Paket: O3-IR-Optimierer, Sprache, Shell, Tools)

### Compiler (O3)
- Neuer IR-Optimierer `genesis/lang/ir_opt.py` (`IROptStats`, `optimize_ir`, max. 8
  Runden): Konstantenfalten (unär/binär, Div/Mod durch 0 ausgenommen), 0/1- und
  Gleiche-Operanden-Identitäten, Branch-/BranchCmp-Falten, lokale Copy-/Konstanten-
  Propagation, Selbst-Copy-Entfernung, liveness-basierte DCE (Calls/Stores/BoundsChecks/
  Traps/Exits bleiben), Entfernen unerreichbarer Blöcke, Jump-Threading.
- IR-Pässe laufen nur bei `opt_level >= 3`; O2 bleibt unverändert (`ir_opt_stats` ist
  `None`) und damit Benchmark-Baseline. `CompileResult.ir_opt_stats`; CLI-
  Compile-Zusammenfassung zeigt `backend=`, `opt=` und bei O3 `ir_opt_*`-Zähler.
- Neue Compound-Zuweisungen `&= |= ^= <<= >>=` über Lexer, Parser, Sema, Stack-Codegen
  und IR-Builder; nur für `int`-Ziele, Array-Elemente erlaubt.

### Sprache und Standardbibliothek
- `lib/std.gen`: `lcm`, `sign_int`, `pow_int`, `is_digit`, `is_space`, `str_find`,
  `str_contains`, `str_ends`, `str_index_of_char`, `str_count_char`, `print_ln_hex`,
  `print_ln_bool`.

### GFS1, CLI, Shell
- `tools/mkfs.py::fsck`: erkennt überlappende Block-Extents, doppelte Verzeichnisnamen,
  Kind-Widersprüche (Eintrag vs. Inode) und ungültige Inode-Referenzen.
- CLI: `info` erkennt GFS1- und Disk-Images (mit `fsck`-Hinweis) und meldet unbekannte
  Formate/IO-Fehler mit stderr + Exit 1; `compile --backend {auto,stack,ir}`;
  `test` reicht `--list`, `--no-build`, `--failfast` durch; Linkerfehler ohne Traceback.
- Test-Runner: `iter_tests`, `summarize_records`, `--list`, `--failfast`; `--fast` setzt
  `GENESIS_FAST_TESTS` nun vor der Discovery (GUI/3D-Tests werden wieder übersprungen).
- Shell (`os/shell.gen`): neue Befehle `touch`, `cp`, `mv`; `cat` akzeptiert mehrere
  Dateien; Hilfe erweitert; 19 Befehle. Kernel wächst auf 99.188 B (Code 53.776, Daten
  45.380); Image-SHA256 neu
  `0a84202368165c6a12d871ac5c535be03d9be004617d66d08a1d7d3337c57324`.

### Tests und Dokumentation
- Neue Tests: IR-Optimierer-Unit- und O3-Differential-/Snapshot-/App-Tests,
  Compound-/Stdlib-Tests (`test_lang` 39), fsck-Strukturprüfungen (`test_fs` 20),
  `wfi`/`fence`- und User-Mode-`ecall`-Tests (`test_cpu` 41), Shell-`touch`/`cp`/`mv`/
  Mehrfach-`cat` (`test_boot` 12), CLI-/Manifest-Tests (`test_cli` 9), neues Modul
  `tests/test_runner.py` (2). Gesamt **165 Tests**.
- Vollständiger Lauf: **165/165 bestanden in 129,677 s** (inkl. Auto-Rebuild,
  `build/test_results.json`); Fast-Lauf: **163 bestanden, 2 übersprungen in 52,227 s**
  (`build/test_results_fast.json`, 19.12.2026).
- `WORK_ITEMS_100.md` mit 100 abgearbeiteten Punkten; Doku/State aktualisiert.

### Review-Fixes, O3-Benchmark und Doku-Abgleich (19.12.2026)
- Review-Bugs behoben: Regalloc spilled schleifengetragene, über Calls lebende Werte
  nun instr-genau (`_live_across_calls`); Test-Runner zählt fehlgeschlagene Subtests
  und unexpected successes korrekt; `fsck` hängt nicht mehr bei korruptem Extent und
  übergroßer Verzeichnisgröße; CLI meldet Datei-/Format-/Compile-/Link-/Fsck-Fehler
  in allen Unterbefehlen ohne Traceback (inkl. abgeschnittener GFS-Superblöcke bei
  `info`); O3-Identitäten `x-x`, `x/1`, `x%1` ergänzt und `x|x`-Doku korrigiert.
- Wartbarkeit/Doku: 32-Bit-Faltregeln in `genesis/lang/constfold.py` zentralisiert
  (Sema, IR-Optimierer, IR-Codegen), ungenutzte `_store_location` entfernt;
  O3-Differentialtest nutzt alle 24 generierten Seeds wie O2; Stdlib-Liste in
  `LANGUAGE_SPECIFICATION.md` und Mkfs-Beispiele in `USER_GUIDE.md` korrigiert.
- Benchmarks: `tools/bench.py --ir-opt {2,3}` ergänzt Compile-Zeiten, IR-Opt-Statistiken
  und O2/O3-JSONs. O3 gegen O2 (`build/ir_o2.json`, `build/ir_o3.json`, 19.12.2026):
  Größe −0,53 bis −1,05 % (`fib` 5.572 → 5.540 B, `sort` 6.028 → 5.996 B,
  `desktop` 12.164 → 12.036 B, `shapes` 10.944 → 10.848 B), dynamische Instruktionen
  −0,24 bis −1,44 % (`fib` 15.006 → 14.790, `sort` 42.550 → 42.447, `desktop`
  1.336.016 → 1.332.604, `shapes` 2.682.424 → 2.654.972); Exit/Frames/Ausgabe
  identisch, Spills unverändert. Compiler O0–O3 (`build/compiler_bench.json`) neu
  gemessen; Details `BENCHMARKS.md` Abschnitte 3 und 5.
- Tests nach Review-Fixes: vollständig **165/165 bestanden in 129,677 s**, Fast-Lauf
  **163 bestanden, 2 übersprungen in 52,227 s** (Testanzahl unverändert 165; neue
  Regressionen in bestehenden Testmethoden).

## Unveröffentlicht — 18.12.2026 (IR, CFG, lineare Registerallokation)

### Compiler
- Neue 3-Adress-IR mit Basisblöcken/CFG und Liveness (`genesis/lang/ir.py`); skalare
  lokale Variablen, nicht-adressgenommene Parameter und For-Variablen werden zu
  virtuellen Registern, Arrays/adressgenommene Variablen bleiben im Stack-Frame.
- Lineare Scan-Registerallokation (`genesis/lang/regalloc.py`) auf `a0..a7,t0`
  (`t1,t2` Scratch): erzwungene Spills für über Calls lebende Werte, Druck-Spills,
  sp-relative Spill-Slots, Statistik (`RegAllocStats`).
- IR-Codegen (`genesis/lang/ir_codegen.py`): Prolog/Epilog, Parameter- und
  Call-Parallel-Moves mit Zyklusbruch, Immediate-Peepholes, Fallthrough,
  Bounds-Check-Elimination für konstante Indizes, `IRStats`.
- `Compiler(..., backend="auto" | "stack" | "ir")`; `"auto"` nutzt das IR-Backend ab
  `opt_level >= 2`, O0/O1 bleiben Stack-Referenz. `CompileResult` um `backend`,
  `ir_stats`, `regalloc_stats` erweitert.
- Stack-Backend-Fix: uninitialisiertes skalares `let` (`let mut x: int;`) emittiert
  `movi a0, 0` statt eines `NoneType`-Fehlers.

### Tests und Benchmarks
- `TestIRBackend` in `tests/test_lang.py` (9 neue Tests, gesamt 32): Backend-Wahl,
  CFG/Liveness, 9 feste Feature-Quellen differentiell gegen O1 Stack/O2 Stack/O2 IR,
  Traps, Registerdruck- und Call-Clobber-Spills, 24 generierte Programme differentiell,
  Apps `fib`/`sort` differentiell inkl. ≥ 20 %-Instruktionscheck, alle 8 Apps mit IR,
  Kernel-Boot + App-Aufruf per `call_ptr`.
- Vollständiger Lauf: **148/148 bestanden in 110,123 s**; Fast-Lauf: 146 bestanden,
  2 übersprungen in 37,906 s; Image-SHA unverändert
  `9b39e509741bcb21218c0f9e58d8832b6c2cd572e3c7da2ff18c9373353f722e`.
- `tools/bench.py`: IR-Metriken in `bench_compiler`, Modus `--ir-only`,
  `--ir-backend {auto,stack,ir}`, `--ir-json`; neue Dateien `build/ir_before.json`
  (O2-Stack-Baseline) und `build/ir_after.json`; `build/benchmarks.json` neu gemessen.
- Vorher/Nachher O2 Stack → O2 IR: `fib` 10.788 → 4.388 B, 39.871 → 15.123
  Instruktionen (−62,1 %); `sort` 178.926 → 43.699 (−75,6 %); `desktop` −87,6 %;
  `shapes` −88,4 %; Codegrößen −57,0 bis −60,0 % (Details `BENCHMARKS.md`).

### Dokumentation
- `COMPILER_DESIGN.md`, `BENCHMARKS.md`, `TEST_RESULTS.md`, `PROJECT_STATE.md`,
  `project_state.json`, `NEXT_STEPS.md`, `LIMITATIONS.md`, `TECHNICAL_DEBT.md`,
  `RESEARCH.md`, `EXPERIMENTS.md`, `HYPOTHESES.md`, `DECISIONS.md`, `ERRORS.md`,
  `FAILED_APPROACHES.md`, `FINAL_REPORT.md`, `README.md` auf IR-Stand gebracht.

## 0.1.0 — 18.12.2026 (erster funktionierender Projektstand)

### Prozessor, VM, Formate
- GENESIS-ISA 1.0 als maschinenlesbare Spezifikation (`spec/isa.json`, 62 Einträge,
  10 Kategorien) mit Encoder/Decoder, Validierung, Markdown-Generator (`isa-doc`).
- 32-Bit-CPU/VM (`genesis/cpu.py`): 4 MiB RAM, 16 Register, R-/I-/B-/U-/SYS-Formate,
  Traps/CSRs, User/Kernel-Bit, Atomics, deterministischer Betrieb, Snapshots/Restore.
- MMIO: Konsole, Timer, xorshift32-RNG, Halt, Blockgerät (LBA), GFX (320×200×32).
- GENO1-Objekt- und GEX1-Executable-Format mit FNV-1a-32, Validierung, Fuzzing-Härtung;
  GENO/GEX-Roundtrips und Korruptionsfälle getestet.

### Werkzeuge
- Assembler (`genesis/asm.py`): Labels, Direktiven, Makros (numerische/named Parameter),
  `%include`, Pseudos, Relokationen; Disassembler für Objekte/Executables/Rohcode.
- Linker: Mehrdatei-Links, Symbole, `ABS32/HI16/LO16/BR16/CALL20`.
- Genesis-Compiler (`genesis/lang/`): Lexer, Parser, AST, Sema/Typprüfung,
  Mutabilitätsprüfung, Bounds-Checks, AST-Optimizer (Folding/Branch-Elimination/
  Identitäten), Codegen → eigener Assembler/Linker; Diagnosen mit Zeile/Spalte/Hinweis.
- CLI `python3 -m genesis`: build, boot, run, compile, asm, link, disasm, info, debug,
  profile, isa-doc, fsck, mkfs, test, --version.
- Debugger: Breakpoints, Watchpoints, Step, Register/Speicher/Stack/Disassembly,
  Backtrace, Historie; Profiler mit Opcode-/Kategoriezählung.
- Test-Runner (`tools/test_runner.py`) mit JSON-Bericht, Auto-Rebuild, `--fast`;
  Benchmark-Suite (`tools/bench.py`) mit JSON.
- GFS1-Hostwerkzeug (`tools/mkfs.py`): new/add/add-text/mkdir/ls/cat/rm/fsck/info/
  makedisk, `GFSImage`, Disk-Builder/Extraktor, `fsck`.
- Build (`tools/build.py`): Bootloader 435 B, Kernel 92.084 B, 8 Apps, Disk 1.310.720 B,
  Manifest mit SHA256/FNV/Größen.

### Gast-OS und Anwendungen
- Bootloader (`os/boot.asm`): lädt Kernel-GEX von LBA 1/2, prüft Header/Grenzen/FNV,
  klare Fehlermeldungen, `halt 1`.
- Unikernel (`os/kernel.gen`): Banner, GFS-Mount, `fsck`, Shell, Recovery-Shell bei
  Mountfehler.
- GFS1 im Gast (`os/fs.gen`): Superblock, Inodes, Bitmap, Verzeichnisse, Dateien,
  Text-Wörter, `fsck`.
- Shell (`os/shell.gen`): `help, echo, ls, cat, write, edit, rm, mkdir, stat, run, sh,
  fsck, history, clear, sysinfo, exit`; App-Lader mit Header-/FNV-Prüfung.
- Standardbibliothek (`lib/std.gen`, `lib/gfx.gen`): Ein-/Ausgabe, Strings, `print_int`,
  `print_hex`, `parse_int`, Block-I/O, FNV, Sortieren/Suchen, Mathe; Pixel, Rechtecke,
  Linien, Kreise, 5×7-Font, Text, `flush`.
- 8 native Apps: `hello`, `calc` (Parser/Rechner), `fib` (Fibonacci/Prime), `guess`
  (Zahlenspiel), `sort` (Sortier-/Suchdemo), `monitor`, `desktop` (GUI-Demo),
  `shapes` (3D-Wireframe-Demo, 6 Frames).
- Screenshots `build/desktop.png`, `build/shapes.png` aus Gast-Framebuffer erzeugt.

### Tests, Messungen, Dokumentation
- 139 automatisierte Tests (ISA 18, CPU 39, Toolchain 20, Sprache 23, FS 19, Debug 4,
  Boot 11 inkl. GUI, CLI 5); vollständiger Lauf 139/139 bestanden in 141,8 s
  (`build/test_results.json`).
- Benchmarks (`build/benchmarks.json`): CPU 0,462 Mio. Inst./s; Boot 0,79 Mio. Zyklen/
  1,42 s; Desktop 1 Frame/26,2 s; Shapes 6 Frames/48,6 s; GFS-Host-Write 438 MiB/s
  (In-Memory, kein Gast-I/O); Compiler-Größen O0–O3.
- Pflichtdokumente (30 + Projektzustand) und Bedien-/Entwicklerhandbuch erstellt.
- Fehlerbehebungen: App-Host-Trampolin gegen NOP-Slide/Doppelausführung, `test --json`,
  Linker-Fehlerbehandlung in CLI, Makro-Arity, `neg`-Pseudo, Header-Validierung,
  ASCII-Namen, Host-Verzeichnis-Löschen, Gast-`fs_delete` für Verzeichnisse mit
  gelöschten Einträgen (zählt lebende Einträge, gibt alle Verzeichnisblöcke frei).
- Git-Repository mit `.gitignore` und nachvollziehbaren Commits (kein Push).

### Bewusst nicht enthalten (siehe ROADMAP)
Prozesse/Threads/Scheduler, MMU/Isolation, Heap, Netzwerk, Paketverwaltung, IDE,
Datenbank, Hardware-Verilog, Self-Hosting, 1.000+ Tests, formale Beweise, Multi-User.
