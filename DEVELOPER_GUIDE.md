# ENTWICKLERHANDBUCH (GENESIS 0.1.0)

## 1. Überblick und Konventionen

- Python ≥ 3.10, nur Standardbibliothek. Keine externen Pakete, keine Netzwerkdienste.
- Quellbaum: `genesis/` (Host-Paket), `genesis/lang/` (Compiler), `lib/` (Gast-STD),
  `os/` (Bootloader/Kernel/FS/Shell), `apps/` (native Apps), `spec/isa.json`
  (ISA-Wahrheitsquelle), `tools/` (build, mkfs, test_runner, bench), `tests/`.
- Arbeitsregeln: Änderungen immer testen (`python3 -m genesis test --fast` während der
  Entwicklung, vollständiger Lauf vor Abschluss); ehrliche Doku/JSON-Berichte; keine
  erfundenen Ergebnisse; sinnvolle kleine Commits, kein Push.

## 2. Bauen, Testen, Benchmarken

```bash
python3 tools/build.py --opt 1          # oder: python3 -m genesis build
python3 -m genesis test --fast --json build/test_results_fast.json
python3 -m genesis test --json build/test_results.json      # vollständig inkl. GUI (~2 min)
python3 -m unittest tests.test_lang -v                      # einzelnes Modul
python3 tools/bench.py --json build/benchmarks.json         # schnell
python3 tools/bench.py --json build/benchmarks.json --with-gui  # inkl. GUI (~2 min)
```

Der Test-Runner prüft mtime von `genesis/`, `lib/`, `os/`, `apps/`, `spec/`,
`tools/build.py`, `tools/mkfs.py` gegen `build/genesis.img` und baut automatisch neu.
`--fast` setzt `GENESIS_FAST_TESTS=1`; GUI-/3D-Tests werden übersprungen.

## 3. Architektur in Kürze

- **ISA/CPU:** `spec/isa.json` → `genesis/isa.py` (encode/decode/validate/render) →
  `genesis/cpu.py` (Interpreter, MMIO, Traps, CSRs, Snapshots).
- **Toolchain:** `asm.py` → GENO1 via `formats.py` → `linker.py` → GEX1;
  `disasm.py`; `genesis/lang/` (Compiler) nutzt diese Werkzeuge.
- **Gast:** `os/boot.asm` lädt `os/kernel.gen` (GEX1 bei 0x10000); Kernel nutzt
  `os/fs.gen`, `os/shell.gen`, `lib/std.gen`, `lib/gfx.gen`.
- **Apps:** `apps/*.gen` werden mit `--app` (Entry `fn_main`, Load 0x300000) gebaut;
  `tools/build.py` legt sie ins GFS1. Details: `ARCHITECTURE.md`, `ABI_SPECIFICATION.md`.

## 4. Arbeitsabläufe

### Neue ISA-Instruktion
1. Eintrag in `spec/isa.json` (Mnemonic, Opcode, Format, Kategorie, `imm_kind`,
   Semantik); `python3 -m genesis isa-doc` prüft/erzeugt Doku.
2. `genesis/isa.py`: nur bei neuem Format/Operandenregel anpassen.
3. `genesis/cpu.py::_execute` implementieren (Trap-Fälle beachten, `retired`/`cycles`
   nicht manuell erhöhen).
4. `genesis/asm.py` (Arity/Operanden/Encoding, ggf. Pseudo), `genesis/disasm.py`.
5. Tests in `tests/test_isa.py` (Roundtrip, Randfälle, Disasm) und `tests/test_cpu.py`
   (Semantik, Fehlerfälle) ergänzen; `validate_spec()` muss leer bleiben.
6. `ISA_SPECIFICATION.md`/`CHANGELOG.md` nachziehen; vollständiger Testlauf.

### Neue Sprachfunktion (z. B. Struct)
1. Lexer-Token/Schlüsselwort (`lexer.py`), AST-Knoten (`ast.py`), Parser (`parser.py`)
   inkl. Fehlermeldungen mit `expect`.
2. Sema: Typen/Symbole/Prüfungen (`sema.py`), Diagnosetests in `tests/test_lang.py`.
3. Optimizer berücksichtigen (nicht fälschlich falten/entfernen).
4. Codegen (`codegen.py`): Stack-Layout, Adressberechnung, ABI; Bounds-Checks wo nötig.
5. Positiv-/Negativtests, Differentialtest O0 vs. O2, Fuzz-Test erneut ausführen.
6. `LANGUAGE_SPECIFICATION.md`, `COMPILER_DESIGN.md`, `CHANGELOG.md` aktualisieren.

### Neue App
1. Datei `apps/name.gen` (Stil siehe bestehende Apps; `use std;`/`use gfx;`).
2. Eintrag in `tools/build.py::APPS` (max. 4 neue Root-Einträge, da Root bei 12/16 startet).
3. Test in `tests/test_boot.py` (Skript + erwartete Ausgabe/Exit-Code) oder CLI/Unit-Test.
4. `python3 -m genesis build` (FS-`fsck` muss clean sein; GEX-Validierung im Build).
5. `README.md`-App-Liste/`CHANGELOG.md` aktualisieren.

### Neue Shell-Funktion
- `os/shell.gen` (Guest-Code, Sprache Genesis): Tokenizer hat feste Puffergrößen,
  Befehle vergleichen mit `cmd_is`; Ausgabe über `puts`/`print_int`; bei Dateioperationen
  `os/fs.gen` nutzen. Danach Build + Boot-Test + Persistenzprüfung mit `extract_fs`.
- Zu beachten: GFS-Text ist 32-Bit-Wörter; Root-Verzeichnisgrenze; Stack ist knapp
  (große lokale Arrays vermeiden); keine dynamische Allokation.

### Neue Debug-/Profilfunktion
- `genesis/debug.py` (`Debugger`, `profile_executable`), CLI in `genesis/__main__.py`;
  Tests in `tests/test_debug.py` und `tests/test_cli.py`.

## 5. Format- und Speicherdetails

- GENO1/GEX1 exakt: siehe `OBJECT_FORMAT.md`; FNV-1a-32-Testvektor `fnv1a32(b"") =
  0x811C9DC5`. Header-Offsets: GEX `magic,version,entry,load,code_size,data_addr,
  data_size,checksum` (je u32 nach magic); Datenadresse = 16-Byte-align nach Code.
- Memory Map: RAM 4 MiB; Boot 0x1000; Kernel 0x10000; App 0x300000; Stack 0x3FFFF0;
  Trampolin 0x3FFFFC; MMIO 0x10000000; FB 0x20000000. Details `MEMORY_MODEL.md`.
- B-Format: Register in Bits 23..16 (rs1 23..20, rs2 19..16), Offset 16 Bit signed.
- Loads/Stores: R-Format, Basis in rs1, Daten in rs2, Offset 12 Bit signed.
- Textdateien/ Strings: 32-Bit-Wörter, NUL-terminiert; Länge in Byte = 4·Wörter.

## 6. Tests und Fehlersuche

- Testmodule: `test_isa`, `test_cpu`, `test_toolchain`, `test_lang`, `test_fs`,
  `test_debug`, `test_boot`, `test_cli`; Helfer in `tests/helpers.py`
  (`run_assembly`, `run_program`, `compile_error`, `load_disk`, `boot`, `FAST`).
- Debugger: `python3 -m genesis debug prog.gex`; Trace: `--trace` bei `run`/`boot`
  (sehr viel Output, für kurze Programme).
- Profil: `python3 -m genesis profile prog.gex --json …`.
- Häufige Fehler: falsche `movi`-Reichweite (16-Bit signed → `li` nutzen);
  `call`-Reichweite max. ±2 MiB; Branch ±128 KiB; GEX-Datenadresse muss 16-Byte-align
  sein; App-Entry `fn_main`; Host-Trampolin nicht überschreiben (Stack wächst darunter);
  im Gast keine Heap-Allokation; Root-Einträge begrenzt; `--max-steps` beachten.
- Wenn ein Test scheitert: Ursache im Code suchen, nicht Erwartung aufweichen
  (Ausnahme: Test stellte tatsächlich spezifiziertes Verhalten falsch dar → Test mit
  Begründung korrigieren und in `ERRORS.md` dokumentieren).

## 7. Dokumentation und Projektzustand pflegen

Nach jeder substanziellen Änderung:
1. Tests + ggf. Benchmarks ausführen, JSON-Berichte in `build/` aktualisieren.
2. `TEST_RESULTS.md`, `BENCHMARKS.md`, `CHANGELOG.md` und betroffene Spezifikationen
   aktualisieren (Zahlen nur aus tatsächlichen Läufen).
3. `project_state.json` und `PROJECT_STATE.md` fortschreiben (erledigte/offene Aufgaben,
   bekannte Fehler, nächstes Ziel); `NEXT_STEPS.md` anpassen.
4. `.gitignore` beachten (`__pycache__`, `*.pyc` werden nicht versioniert; `build/`-
   Artefakte sind versioniert, damit Ergebnisse nachvollziehbar bleiben).
5. Commit mit kurzer Begründung (deutsch/englisch konsistent), kein Push.

## 8. Bau eines Release-/Prüfstands

```bash
python3 -m py_compile genesis/*.py genesis/lang/*.py tools/*.py tests/*.py
python3 -m genesis build
python3 -m genesis test --json build/test_results.json
python3 -m genesis fsck build/genesis.img
git status
```

Erwartung: alle Tests grün, `fsck: clean`, Image-Hash im Manifest dokumentiert.
