# 100 ARBEITSPUNKTE (19.12.2026)

Aus dem Projektbacklog (`NEXT_STEPS.md`, `TECHNICAL_DEBT.md`, `LIMITATIONS.md`,
`ROADMAP.md`) und dem aktuellen Code abgeleitet. Status: `[ ]` offen, `[x]` erledigt,
`[~]` teilweise/nicht anwendbar mit Begründung.

## Compiler: IR-Optimierer (O3)

- [x] 1. IR-Optimierer-Modul `genesis/lang/ir_opt.py` mit `IROptStats` und `optimize_ir` anlegen.
- [x] 2. Binäres Konstantenfalten im IR (zwei Immediates; Div/Mod durch 0 ausgenommen).
- [x] 3. Unäres Konstantenfalten im IR.
- [x] 4. Algebraische Identitäten mit 0/1 im IR falten.
- [x] 5. Gleiche-Operanden-Identitäten im IR falten.
- [x] 6. `Branch(Imm)` zu `Jump` falten.
- [x] 7. `BranchCmp(Imm, Imm)` zu `Jump` falten.
- [x] 8. `BranchCmp` mit identischen Operanden falten.
- [x] 9. `Branch` mit gleichem Ziel zu `Jump` falten.
- [x] 10. Lokale Copy-Propagation pro Basisblock.
- [x] 11. Lokale Konstanten-Propagation pro Basisblock.
- [x] 12. Selbst-Copies im IR entfernen.
- [x] 13. Tote reine IR-Instruktionen per Liveness eliminieren.
- [x] 14. Unerreichbare Basisblöcke entfernen.
- [x] 15. Sprungketten über leere Sprung-Blöcke fädeln.
- [x] 16. `IROptStats`-Zähler für alle Passes füllen.
- [x] 17. `ir_opt_stats` in `CompileResult` aufnehmen.
- [x] 18. IR-Optimierung nur bei O3 aktivieren (O2 bleibt unverändert).
- [x] 19. CLI-Compile-Zusammenfassung um `backend`/`opt`/IR-Opt-Zähler erweitern.
- [x] 20. Unit-Tests für IR-Falten/Identitäten/Branches.
- [x] 21. Unit-Test: DCE behält Seiteneffekte/Traps, entfernt toten Code.
- [x] 22. O3-Differentialtest für feste Quellen und alle 24 generierten Seeds (wie O2).
- [x] 23. O3-Differentialtest für Apps `fib`/`sort`.
- [x] 24. O3-Snapshot/Resume-Test mit identischem Ergebnis.
- [x] 25. `COMPILER_DESIGN.md` um O3-Pipeline und Compound-Ops ergänzen.

## Sprache und Stdlib

- [x] 26. Lexer um `&=`, `|=`, `^=`, `<<=`, `>>=` erweitern.
- [x] 27. Parser um neue Compound-Assignments erweitern.
- [x] 28. Sema um Prüfung/Allowlist der Compound-Ops ergänzen.
- [x] 29. Stack-Codegen um neue Compound-Ops erweitern.
- [x] 30. IR-Builder um neue Compound-Ops erweitern.
- [x] 31. Tests für neue Compound-Ops (Stack und IR).
- [x] 32. Stdlib `str_find`.
- [x] 33. Stdlib `str_contains`.
- [x] 34. Stdlib `str_ends`.
- [x] 35. Stdlib `str_index_of_char`.
- [x] 36. Stdlib `str_count_char`.
- [x] 37. Stdlib `pow_int`.
- [x] 38. Stdlib `lcm`.
- [x] 39. Stdlib `sign_int`.
- [x] 40. Stdlib `is_digit`.
- [x] 41. Stdlib `is_space`.
- [x] 42. Stdlib `print_ln_hex`.
- [x] 43. Stdlib `print_ln_bool`.
- [x] 44. Tests für alle neuen Stdlib-Funktionen (Stack und IR).

## Dateisystem: fsck-Strukturprüfungen

- [x] 45. fsck: überlappende Block-Extents zwischen Inodes erkennen.
- [x] 46. fsck: doppelte Verzeichnisnamen erkennen.
- [x] 47. fsck: Kind-Widerspruch zwischen Eintrag und Inode erkennen.
- [x] 48. fsck: ungültige Inode-Referenzen in Verzeichnissen erkennen.
- [x] 49. Tests für die neuen fsck-Strukturprüfungen.

## CLI und Werkzeuge

- [x] 50. CLI `info`: GFS1-Disk-Image erkennen und `fsck`-Hinweis ausgeben.
- [x] 51. CLI `info`: reines GFS1-Dateisystem-Image erkennen.
- [x] 52. CLI `info`: unbekanntes Format/IO-Fehler mit stderr-Meldung und Exit 1.
- [x] 53. CLI `compile --backend {auto,stack,ir}` anbieten.
- [x] 54. CLI `test --list` anbieten.
- [x] 55. CLI `test --no-build` an den Runner durchreichen.
- [x] 56. CLI `test --failfast` an den Runner durchreichen.
- [x] 57. `tools/test_runner.py`: `summarize_records`-Helfer, `--list`, `--failfast`.
- [x] 58. Neues Testmodul `tests/test_runner.py` (Liste und JSON-Zusammenfassung).
- [x] 59. CLI-Tests für `info`-Fälle und `compile --backend`.
- [x] 60. CLI-Test für Linker-Fehler ohne Traceback.
- [x] 61. CLI-Tests für `profile --json`, `disasm`-Rohcode, `isa-doc -o`, `mkfs --help`.
- [x] 62. CLI-Tests für `test --help` und `test --list`.
- [x] 63. Test: `build/manifest.json` passt zu Image-SHA und Größen.

## CPU, Shell und Integrationstests

- [x] 64. CPU-Test: `wfi`/`fence` sind No-ops.
- [x] 65. CPU-Test: `ecall` im User-Mode setzt die Trap-Ursache.
- [x] 66. Shell-Befehl `touch <file>`.
- [x] 67. Shell-Befehl `cp <src> <dst>` für Root-Dateien.
- [x] 68. Shell-Befehl `mv <src> <dst>` als Kopie plus Löschen.
- [x] 69. Shell `cat` unterstützt mehrere Dateien.
- [x] 70. Shell-Hilfe um neue Befehle und `cat <file>...` erweitern.
- [x] 71. Boot-Test für `touch`/`cp`/`mv`/`cat` mehrfach inkl. Persistenz/fsck.
- [x] 72. `KERNEL_DESIGN.md` Shell-Umfang und Befehlsliste aktualisieren.

## Dokumentation und Projektstatus

- [x] 73. `USER_GUIDE.md` Shell-Befehle, Testoptionen und Exit-Codes aktualisieren.
- [x] 74. `DEVELOPER_GUIDE.md` IR-Optimierer, Runner-Optionen und Exit-Codes aktualisieren.
- [x] 75. `LANGUAGE_SPECIFICATION.md` Compound-Ops und Stdlib-Hinweis aktualisieren.
- [x] 76. `README.md` Funktionsumfang und Testzahl aktualisieren.
- [x] 77. `CHANGELOG.md` Abschnitt 19.12.2026 ergänzen.
- [x] 78. `LIMITATIONS.md` O3, Shell, fsck und Teststand aktualisieren.
- [x] 79. `TECHNICAL_DEBT.md` TD-03/06/14/20/25 aktualisieren.
- [x] 80. `DECISIONS.md` Entscheidung O3-only/O2-Baseline festhalten.
- [x] 81. `BENCHMARKS.md` O2-Baseline-Hinweis, O3-Einordnung und O3-vs-O2-Benchmark ergänzen.
- [x] 82. `ERRORS.md` neue Befunde/Behebungen und Stand aktualisieren.
- [x] 83. `PROJECT_STATE.md` Stand, Image-Werte und Testzahlen aktualisieren.
- [x] 84. `project_state.json` Stand, Image-Werte, Testzahlen und Tasks aktualisieren.
- [x] 85. `NEXT_STEPS.md` erledigte Punkte (O3, CLI, Tests, Shell) aktualisieren.
- [x] 86. `WORK_ITEMS_100.md` mit dieser Liste und Status anlegen.

## Prüfung und Abschluss

- [x] 87. Fokussierte Compiler-/Sprachtests ausführen (`test_lang`, `test_isa`).
- [x] 88. Fokussierte Tool-/FS-Tests ausführen (`test_cli`, `test_fs`, `test_runner`).
- [x] 89. Fokussierte CPU-/Debug-Tests ausführen (`test_cpu`, `test_debug`).
- [x] 90. Disk-Image neu bauen und Boot-Test ausführen.
- [x] 91. `TEST_RESULTS.md` nach vollem Lauf aktualisieren.
- [x] 92. Volle Testsuite mit JSON-Bericht ausführen.
- [x] 93. Fast-Testsuite mit JSON-Bericht ausführen.
- [x] 94. `project_state.json` Test-Summaries (voll/fast) aktualisieren.
- [x] 95. Image-SHA und Kernel-Größen in den aktuellen Doku-Dateien nachziehen.
- [x] 96. Prüfen, dass keine alten SHA-/Testzahl-Angaben in aktuellen Doku-Dateien stehen.
- [x] 97. `git diff --check` und JSON-Validierung ausführen.
- [x] 98. Geänderte Dateien und Diff-Überblick prüfen.
- [x] 99. Offene Punkte/Abweichungen ehrlich dokumentieren.
- [x] 100. Abschlussantwort mit Ergebnis und Grenzen schreiben.
