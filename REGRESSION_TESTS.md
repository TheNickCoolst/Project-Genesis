# Regressionstest-Liste

Stand: 21.12.2026. Diese Liste nennt wichtige Fehler, die bereits behoben wurden,
und den Test, der die Rückkehr des Fehlers verhindert. Alle Tests laufen in der
vollständigen Suite (`python3 -m genesis test --json build/test_results.json`).

| Bereich | Regression | Test |
|---|---|---|
| CPU/VM | User-Modus, MMIO-Sperre, Kernel-RAM-Schutz, privilegierte CSRs | `tests/test_cpu.py::TestUserModeContextAndTimer` |
| CPU/VM | Timer-IRQ nur mit `STATUS.IE` und `TIMECMP`; Kontext enthält Modus-Bits | `tests/test_cpu.py::TestUserModeContextAndTimer` |
| Toolchain | Loader-Grenzen, unvollständige Code-Wörter, beschädigte GENO/GEX-Dateien | `tests/test_toolchain.py::TestFormatsAndDisassembler` |
| Toolchain | Linker-/Assembler-Fehler ohne Traceback; Makro-Arity | `tests/test_toolchain.py::TestLinker`, `TestAssembler` |
| Compiler | IR-Backend und O3 liefern gleiche Ergebnisse wie Stack-O1 | `tests/test_lang.py` (Differential- und O3-Tests) |
| Compiler | Call-Clobber über Schleifenkante (Exit 103) | `tests/test_lang.py` (Regalloc-/Call-Clobber-Test) |
| Compiler | Bounds-Traps in Stack- und IR-Backend | `tests/test_lang.py` (Bounds-/Trap-Tests) |
| Compiler | Uninitialisiertes skalares `let`, Parameter-Immutabilität | `tests/test_lang.py` (Diagnose-Tests) |
| Dateisystem | Überlappende Extents, doppelte Namen, ungültige Inode-Referenzen | `tests/test_fs.py::TestGFSImage.test_fsck_detects_structural_corruption` |
| Dateisystem | Übergroße Verzeichnisgröße darf `fsck` nicht aufhängen | `tests/test_fs.py::TestGFSImage.test_fsck_detects_structural_corruption` |
| Boot/Shell | User-Fault beendet nur den Prozess; Shell läuft weiter | `tests/test_boot.py::TestBootIntegration.test_user_isolation_fault_recovery_and_syscall_abi` |
| Boot/Shell | Timer-Präemption, `wait PID`, 7-Slot-Grenze, Slot-Nullung und `SCRATCH=0` | `tests/test_boot.py::TestBootIntegration` (Scheduler-/Slot-Tests) |
| Boot/Shell | Bootloader lehnt falsche Magic, beschädigten Kernel und kurzen Header ab | `tests/test_boot.py::TestBootIntegration` (Bootloader-Fehler-Tests) |
| Debugger | Backtrace-Zyklen, ungültiger FP, Stop-Gründe, RAM-Grenzen | `tests/test_debug.py` |
| CLI | Fehler sind einzeilig mit `genesis --help`-Hinweis, kein Traceback | `tests/test_cli.py::TestCLI.test_unknown_subcommand_error_is_one_line_with_hint`, `test_missing_argument_error_is_one_line_with_hint` |
| CLI | Manifest, Größen und SHA256 passen zu den Build-Artefakten | `tests/test_cli.py::TestCLI.test_build_manifest_matches_artifacts` |
| Doku | Dokumentierte Testzahlen passen zur Discovery | `tests/test_runner.py::TestTestRunner.test_documented_test_counts_match_discovered_suite` |
| Cloud-CI | Vollständige Suite, `compileall`, reproduzierbarer Build, Manifest | `.github/workflows/ci.yml` (Job `full test suite`) |

## Regeln

- Jeder behobene Fehler bekommt einen Regressionstest oder einen klaren Verweis
  auf einen bestehenden Test, der den Fehlerfall abdeckt.
- Tests, die lange GUI-/3D-Frames brauchen, laufen in der vollständigen Suite und
  in der Cloud-CI; `--fast` überspringt sie nur lokal.
- Die vollständige Suite muss vor dem Merge grün sein.
