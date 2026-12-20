# ENTWICKLERHANDBUCH (GENESIS 0.1.0)

## 1. Überblick und Konventionen

- Python ≥ 3.10, nur Standardbibliothek. Keine externen Pakete, keine Netzwerkdienste.
- Quellbaum: `genesis/` (Host-Paket), `genesis/lang/` (Compiler), `lib/` (Gast-STD),
  `os/` (Bootloader/Kernel/Prozesse/FS/Shell), `apps/` (native Apps), `spec/isa.json`
  (ISA-Wahrheitsquelle), `tools/` (build, mkfs, test_runner, bench), `tests/`.
- Arbeitsregeln: Änderungen immer testen (`python3 -m genesis test --fast` während der
  Entwicklung, vollständiger Lauf vor Abschluss); ehrliche Doku/JSON-Berichte; keine
  erfundenen Ergebnisse; sinnvolle kleine Commits, kein Push.

## 2. Bauen, Testen, Benchmarken

```bash
python3 tools/build.py --opt 1          # oder: python3 -m genesis build
python3 -m genesis test --fast --json build/test_results_fast.json
python3 -m genesis test --json build/test_results.json      # vollständig inkl. GUI (ca. 5–6 min auf diesem Host)
python3 -m unittest tests.test_lang -v                      # einzelnes Modul
python3 tools/bench.py --json build/benchmarks.json         # schnell
python3 tools/bench.py --json build/benchmarks.json --with-gui  # inkl. GUI (~2 min)
python3 tools/bench.py --ir-only --ir-json build/ir_after.json  # IR-Backend O2 messen (Baseline: build/ir_before.json)
python3 tools/bench.py --ir-only --ir-backend stack --ir-json /tmp/ir_before.json
python3 tools/bench.py --ir-only --ir-opt 2 --ir-json build/ir_o2.json   # O2-Baseline
python3 tools/bench.py --ir-only --ir-opt 3 --ir-json build/ir_o3.json   # O3 gegen O2 (`BENCHMARKS.md` Abschnitt 5)

# Test-Runner-Optionen und Backend-Wahl
python3 -m genesis test --list --pattern test_cli.py    # nur entdecken, ohne Build/Ausführen
python3 -m genesis test --fast --no-build --failfast    # Optionen kombinierbar
python3 -m genesis compile prog.gen -o prog.gex --opt 3 --backend ir
```

Der Test-Runner prüft mtime von `genesis/`, `lib/`, `os/`, `apps/`, `spec/`,
`tools/build.py`, `tools/mkfs.py` gegen `build/genesis.img` und baut automatisch neu
(`--no-build` überspringt das). `--fast` setzt `GENESIS_FAST_TESTS=1` **vor der
Discovery** (wichtig, weil `tests.helpers.FAST` bei Import gelesen wird) und überspringt
die beiden GUI/3D-Tests; `--list` gibt nur die Testnamen aus; `--failfast` stoppt beim
ersten Fehler. `tools/test_runner.py` enthält `iter_tests` und `summarize_records` als
testbare Helfer. Exit-Codes der CLI stehen in `USER_GUIDE.md` (0 Erfolg, 1 Fehler,
2 Argparse/Step-Limit, 130 Strg+C; `run` gibt den Programm-Exit-Code zurück).

## 3. Architektur in Kürze

- **ISA/CPU:** `spec/isa.json` → `genesis/isa.py` (encode/decode/validate/render) →
  `genesis/cpu.py` (Interpreter, MMIO, Traps, CSRs, Snapshots, Base-and-Bound-
  User-Fenster `UBASE`/`USIZE`, Kontext-Hardware `CTXPTR`/`KSP`, Timer-IRQ `TIMECMP`).
  User-Modus sperrt MMIO/Kernel-RAM/Fremdslots und privilegierte Instruktionen/CSRs;
  der Framebuffer `0x20000000` bleibt gemeinsam beschreibbar.
- **Toolchain:** `asm.py` → GENO1 via `formats.py` → `linker.py` → GEX1;
  `disasm.py`; `genesis/lang/` (Compiler) nutzt diese Werkzeuge. Ab O2 übersetzt
  `ir.py` (TAC/CFG/Liveness) → `regalloc.py` (lineare Scan-Allokation) → `ir_codegen.py`;
  bei O3 läuft dazwischen `ir_opt.py` (Falten, Identitäten, lokale Copy-/Konstanten-
  Propagation, DCE, CFG-Cleanup; `ir_opt_stats` nur dort). Die gemeinsamen
  32-Bit-Faltregeln für Sema, IR-Optimierer und IR-Codegen stehen in
  `genesis/lang/constfold.py`. O0/O1 und `backend="stack"` nutzen `codegen.py` als
  Referenzpfad.
- **Gast:** `os/boot.asm` lädt `os/kernel.gen` (GEX1 bei 0x10000); Kernel nutzt
  `os/fs.gen`, `os/proc.gen` (PCB, Loader, Syscall-/Trap-Handler, Round-Robin-Scheduler),
  `os/shell.gen` (PID 0), `lib/std.gen`, `lib/gfx.gen`. Apps laufen user-mode in
  256-KiB-Slots; Syscall-ABI: `a7`=Nummer, `a0..a3`=Argumente, `a0`=Ergebnis.
- **Apps:** `apps/*.gen` werden mit `--app` (Entry `fn_main`, Load 0x300000) gebaut;
  `tools/build.py` legt sie ins GFS1. Der Kernel validiert GEX1 im Staging-Puffer
  (`0x80000`) und kopiert die Payload in den Slot (bei Wiederverwendung nach vollständiger
  Nullung des 256-KiB-Slots); Trampolin bei virtuell `0x330000`.
  Details: `ARCHITECTURE.md`, `ABI_SPECIFICATION.md`, `KERNEL_DESIGN.md`.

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
3. Optimizer berücksichtigen (nicht fälschlich falten/entfernen), ebenso `ir.py`
   (IR-Builder) und bei bedarf `ir_opt.py` (O3-Pässe konservativ halten).
4. Codegen (`codegen.py`): Stack-Layout, Adressberechnung, ABI; Bounds-Checks wo nötig;
   IR-Codegen (`ir_codegen.py`) für das IR-Backend.
5. Positiv-/Negativtests, Differentialtests Stack vs. IR (O1 Stack/O2 Stack/O2 IR/O3 IR,
   `TestIRBackend`), Fuzz-Test erneut ausführen.
6. `LANGUAGE_SPECIFICATION.md`, `COMPILER_DESIGN.md`, `CHANGELOG.md` aktualisieren.

### Neue IR-Optimierung (O3)
1. Pass in `genesis/lang/ir_opt.py` ergänzen und in `optimize_ir` einhängen;
   konservativ bleiben: Calls, Stores, Bounds-Checks, Traps und Exits nie entfernen,
   Division/Modulo durch 0 oder unbekannten Divisor nie falten; gemeinsame Faltregeln
   liegen in `genesis/lang/constfold.py`.
2. `IROptStats`-Zähler erweitern; `ir_opt_stats` ist bei O2 `None` (O2 bleibt Baseline).
3. Unit-Test des Passes (inkl. Seiteneffekt-Erhalt) und O3-Differentialtest
   (`TestIRBackend.test_ir_o3_*`: feste + dieselben 24 generierten Programme wie O2,
   Apps, Snapshot).
4. `python3 -m genesis compile prog.gen --opt 3 --backend ir` prüfen; die Ausgabe
   zeigt `ir_opt_folded/identities/dead_removed`. Doku/`DECISIONS.md` nachziehen.
   Bei neuen Identitäten oder Gewinnen `tools/bench.py --ir-only --ir-opt 2/3` und
   `BENCHMARKS.md` Abschnitt 5 aktualisieren.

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
- Memory Map: RAM 4 MiB; Bootloader 0x1000; Kernel 0x10000; Staging 0x80000;
  Trap-Stack 0xE0000; Boot-Stack 0xFF000; User-Slots 0x100000..0x2BFFFF (7 × 256 KiB);
  User-Fenster virtuell 0x300000–0x33FFFF, Trampolin 0x330000, User-Stack 0x33FFF0;
  MMIO 0x10000000; FB 0x20000000. Host-App-Trampolin weiterhin RAM-4/Stack RAM-16.
  Details `MEMORY_MODEL.md`, `ABI_SPECIFICATION.md`.
- B-Format: Register in Bits 23..16 (rs1 23..20, rs2 19..16), Offset 16 Bit signed.
- Loads/Stores: I-Format, Ziel/Quelle in rd, Basis in rs1, Offset 16 Bit signed.
- Textdateien/ Strings: 32-Bit-Wörter, NUL-terminiert; Länge in Byte = 4·Wörter.

## 6. Tests und Fehlersuche

- Testmodule: `test_isa` (18), `test_cpu` (46), `test_toolchain` (20), `test_lang`
  (40), `test_fs` (20), `test_debug` (4), `test_boot` (17), `test_cli` (9),
  `test_runner` (2) = **176**; Helfer in `tests/helpers.py` (`run_assembly`,
  `run_program`, `compile_error`, `load_disk`, `boot`, `FAST`). Neue Tests für
  User-Fenster/Kontext/Timer (inkl. Timer-Uhrbasis nicht-deterministisch),
  System-Builtins, Isolations-/Fault-/Syscall-ABI, Round-Robin-Timer-Präemption,
  Yield/`wait PID`, 7-Slot-Grenze sowie Slot-Wiederverwendung/`SCRATCH`-Nullung.
- `tests/test_runner.py` prüft `summarize_records` (Zähler/Schema, unexpected
  success als Fehlschlag, expected failures), fehlgeschlagene Subtests am
  Elternrecord und `--list` ohne Build/Ausführung. `tests/test_cli.py` prüft u. a.
  Manifest-SHA/Größen gegen `build/genesis.img` und `build/kernel.gex` sowie die
  CLI-Fehlerpfade ohne Traceback.
- Debugger: `python3 -m genesis debug prog.gex`; Trace: `--trace` bei `run`/`boot`
  (sehr viel Output, für kurze Programme).
- Profil: `python3 -m genesis profile prog.gex --json …`.
- Häufige Fehler: falsche `movi`-Reichweite (16-Bit signed → `li` nutzen);
  `call`-Reichweite max. ±2 MiB; Branch ±128 KiB; GEX-Datenadresse muss 16-Byte-align
  sein; App-Entry `fn_main`; Host-Trampolin nicht überschreiben (Stack wächst darunter);
  im Gast keine Heap-Allokation; Root-Einträge begrenzt; `--max-steps` beachten.
- User-Mode: `halt`/`exit`/`iret`/`wfi` und CSR-Schreibzugriffe außer `SCRATCH` sind
  privilegiert; Apps nutzen `lib/std.gen`-Wrapper (Syscalls), nicht MMIO direkt.
  Loader-Grenzen: Payload max. `0x2F000`, Laufadresse `0x300000`, Entry im Code;
  max. 7 User-Prozesse; Faults beenden nur den Prozess, Kernel-Faults (auch im
  Trap-Handler) paniken. Vor jeder Slot-Wiederverwendung wird der ganze Slot genullt,
  `SCRATCH` bei jedem Prozesswechsel; `TIMECMP = ticks()+quantum` nutzt dieselbe Uhr
  wie die CPU-Prüfung. Bei App-Start über Host (`genesis run`) bleibt der Kernel-Modus
  aktiv (kein `proc_init`).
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

Erwartung: alle 176 Tests grün, `fsck: clean`, Image-Hash im Manifest dokumentiert
(Stand 20.12.2026: `422d86aa39c53c87a7dfd4706de0d8c65fb96cfe3bc91b7c6ed1300539b4b08e`).
