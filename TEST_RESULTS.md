# TESTERGEBNISSE

Letzter vollständiger Lauf: **18.12.2026**, Befehl
`python3 -m genesis test --json build/test_results.json` (ohne `--fast`),
maschinenlesbar gespeichert in `build/test_results.json`.

## Zusammenfassung

| Kennzahl | Wert |
|---|---|
| Tests gesamt | **138** |
| bestanden | **138** |
| fehlgeschlagen | 0 |
| Fehler (Exceptions) | 0 |
| übersprungen | 0 |
| Dauer | 114,561 s (Testlauf selbst; inkl. automatischem Rebuild, der wegen geänderter Quellen nötig war) |
| Modus | vollständig (GUI/3D-Tests eingeschlossen) |
| Build-Image beim Lauf | 1.310.720 Byte, SHA256 `26581d7780be0d2664c9b815e6ee2a32103e4b7f1d08d08168d621a883f8dcb5` |

Ziel aus Abschnitt 33 waren mindestens 1.000 substanzielle Tests „sofern das Budget dies
erlaubt“. Die 138 Tests sind echt und nicht redundant aufgebläht; die 1.000er-Marke ist
**nicht erreicht** und wird nicht als erreicht dargestellt.

## Aufschlüsselung nach Modul

| Modul | Tests | Laufzeit (Summe) | Inhalt |
|---|---|---|---|
| `tests/test_isa.py` | 18 | <0,01 s | Spezifikationsvalidierung, Encode/Decode/Roundtrip, Feldgrenzen, ungültige Opcodes, Branches/JAL, CSRs |
| `tests/test_cpu.py` | 39 | 0,87 s | ALU, Division/Modulo inkl. Extremfälle, Shifts, Vergleiche, Branches/Jumps/Calls, Loads/Stores/Alignment, Atomics, MMIO (Konsole, Timer, RNG, Block, GFX), Traps/CSRs/User-Mode, Step-Limit, Snapshots |
| `tests/test_toolchain.py` | 20 | 0,12 s | Direktiven, Makros/Include, Pseudos, Relokationen, Mehrdatei-Link, Linkerfehler, GENO/GEX-Roundtrips, Korruptionsfälle, Loader-Grenzen, Disassembler, Fuzzing (GENO/GEX) |
| `tests/test_lang.py` | 23 | 1,83 s | Arithmetik/Präzedenz, Kurzschluss, Schleifen, Rekursion, 8-Arg-ABI, Arrays/Globals, Bounds-Traps, Zeiger-Builtins, Stdlib, Optimierung O0–O3 differentiell, 18+ Diagnosefälle, Parameter-Immutabilität, Fuzzing (Quellen/Token) |
| `tests/test_fs.py` | 19 | 0,01 s | Superblock, Datei-/Text-Roundtrip, Verzeichnisse, Löschen/Inode-Reuse, Namen, Wachstum, Voll-Disk, Korruption (Superblock/Inode/Bitmap/Root), Disk-Image-Layout/Extraktion, Truncation |
| `tests/test_debug.py` | 4 | 0,09 s | Breakpoints/Step/History, Watchpoints, Speicher/Disasm/Stack/State/Backtrace, Opcode-Profil |
| `tests/test_boot.py` | 10 | 105,98 s | Boot+Shell+Persistenz+fsck, App-Suite, Bootloader-Fehler (3), Recovery-Shell, Snapshot-Resume, Host-App-Trampolin, Desktop-GUI, 3D-Demo |
| `tests/test_cli.py` | 5 | 3,96 s | Version/isa-doc, compile/run/info/Fehler, asm/link/disasm/run, debug/profile, fsck-CLI |
| **Gesamt** | **138** | **~113 s** | |

## Langsame Tests (Host-Wandzeit)

| Test | Dauer |
|---|---|
| `test_boot.TestBootIntegration.test_3d_shapes_demo_renders_frames` | 53,29 s (6 Frames) |
| `test_boot.TestBootIntegration.test_desktop_gui_renders_native_framebuffer` | 27,31 s (1 Frame) |
| `test_boot.TestBootIntegration.test_native_app_suite` | 11,93 s |
| `test_boot.TestBootIntegration.test_boot_shell_commands_persistence_and_fsck` | 8,64 s |
| `test_boot.TestBootIntegration.test_boot_snapshot_resume_matches_uninterrupted_run` | 2,16 s |
| `test_cli.TestCLI.test_compile_run_and_errors` | 1,35 s |

`--fast` überspringt die beiden GUI/3D-Tests (dann 136 Tests, 2 skipped in ~35–40 s
inkl. Rebuild); der hier dokumentierte Lauf ist der vollständige Lauf ohne `--fast`.

## Testarten und Abdeckung

- **Unit:** ISA, CPU, Assembler, Linker, Formate, FS, Compiler, Debugger.
- **Integration:** Boot→Kernel→Shell→Apps; Shell-Skript; Persistenz mit Host-`extract_fs`;
  App-Suite (`guess`, `calc`, `fib`, `sort`, `monitor`); CLI-Ende-zu-Ende; Debugger-Session.
- **Regression:** u. a. App-Entry-Trampolin (NOP-Slide), Bounds-Traps, ABI 8 Argumente,
  Makro-Arity, B-Format, FNV, Boot-Fehlerfälle.
- **Fuzzing (ohne Coverage):** 233 GENO-Fälle, 270 GEX-Fälle, 190 Quell-/Token-Fälle;
  nur definierte Fehler.
- **Property-artig:** keine echte Property-Test-Bibliothek; einige Invarianten werden
  beispielbasiert geprüft (Snapshot-Gleichheit, fsck nach Fehlern, Format-Roundtrips).
- **Differential:** O0 vs. O2/O3 (Ausgabe/Exit-Code) für zwei Programme; keine breite
  generierte Testsuite.
- **Nicht vorhanden:** Lasttests, Fehlertoleranz mit echtem Absturz/Power-Loss,
  Prozessisolation, Speicherverwaltung (kein Heap), Netzwerk, Datenbank, Bootstrapping,
  formale Verifikation, Sicherheitspenetrationstests, native Hardwaretests.

## Bekannte Lücken und rote Fälle

Im letzten Lauf gab es keine fehlgeschlagenen Tests. Das bedeutet nicht, dass das
System vollständig korrekt ist: Die Tests decken nur die oben genannten Bereiche ab.
Bekannte, nicht durch Tests abgedeckte Einschränkungen stehen in `LIMITATIONS.md` und
`TECHNICAL_DEBT.md`; aufgetretene und behobene Fehler in `ERRORS.md`.

## Reproduktion

```bash
python3 -m genesis build
python3 -m genesis test --json build/test_results.json
# schneller Lauf ohne GUI/3D-Frames:
python3 -m genesis test --fast --json build/test_results_fast.json
```

Der Test-Runner baut `build/genesis.img` automatisch neu, wenn Quellen in `genesis/`,
`lib/`, `os/`, `apps/`, `spec/`, `tools/build.py` oder `tools/mkfs.py` neuer sind als das Image.
