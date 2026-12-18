# HYPOTHESEN

Jede Hypothese ist überprüfbar formuliert und mit Status, Evidenz und Grenzen versehen.
Status: **bestätigt**, **teilweise bestätigt**, **widerlegt**, **offen** (nicht getestet).

| ID | Hypothese | Status | Evidenz / Grenzen |
|---|---|---|---|
| H1 | Eine feste 32-Bit-Load/Store-ISA mit wenigen Formaten lässt sich mit kleinem Compiler/Assembler beherrschen. | teilweise bestätigt | Implementierung umfasst ~11.500 Zeilen inkl. Tests/Doku; Compiler/Assembler/VM funktionieren. Kein kontrollierter Vergleich mit variabler Kodierung; „klein“ ist nicht formal gemessen. |
| H2 | Ein einfacher Python-Interpreter ohne Dispatch-Optimierung erreicht deutlich weniger als 1 Mio. Gastzyklen/s. | bestätigt | Gemessen: 0,40–0,46 Mio. Zyklen/s im CPU-Benchmark (bester Lauf 0,462), Boot 0,54–0,56 Mio./s (`BENCHMARKS.md`). |
| H3 | AST-Konstantenfaltung und Branch-Elimination ab O1 verkleinern kompilierte Apps messbar. | **weitgehend widerlegt** | Vier Apps: `fib`, `sort`, `desktop` unverändert; `shapes` −16 Byte (−0,07 %). Gefaltete Ausdrücke 37–59, aber Codegen emittiert Konstanten schon vorher. |
| H4 | Deterministische VM + vollständiger Snapshot erlauben exakte Fortsetzung. | bestätigt | `tests/test_boot.py::test_boot_snapshot_resume_matches_uninterrupted_run`: Exit-Code, Zyklen, Ausgabe, RAM und Register identisch. |
| H5 | Laufzeit-Bounds-Checks verhindern Out-of-Bounds-Arrayzugriffe mit definiertem Trap. | bestätigt (für geprüfte Fälle) | Index==Länge und Index==−1 → `EXC_BREAKPOINT`, Exit 131 (`tests/test_lang.py`). Rohe Zeiger bleiben ungeprüft. |
| H6 | Header-/Größen-/FNV-Prüfungen erkennen versehentliche Korruption von Kernel/Apps zuverlässig. | bestätigt (für geprüfte Fälle) | Bootloader lehnt mutierte Payload/Magie/Version ab; 270 GEX-Fuzzfälle werfen nur `FormatError`. FNV ist keine Authentifizierung. |
| H7 | Kontiguierliche Blockallokation + fsck erkennen Inkonsistenzen, ohne Panik/Korruption zu verursachen. | bestätigt (nur Erkennung) | 19 FS-Tests: Checksummen, Bitmap, Root-Typ, Truncation, Voll-Disk-Fehler; keine Wiederherstellung/Journaling. |
| H8 | Strikte Typen, Immutabilität und Bounds-Checks reduzieren typische Programmierfehler. | offen | Sprachdesign umgesetzt; keine Nutzerstudie, keine Fehlerstatistik. |
| H9 | Unikernel senkt Implementierungskomplexität, verhindert aber Isolation und Scheduling. | bestätigt (konstruktiv) | Kernel/Shell/FS/Apps funktionieren in ~91 KB Kernel; Isolation/Scheduler fehlen. Kein Vergleich zu Mikrokernel-Prototyp. |
| H10 | Verzeichniswachstum mit kontiguierlicher Allokation scheitert, wenn der Folgeblock belegt ist. | bestätigt | Host-Test: 20 Verzeichnisse wachsen, solange Blöcke frei sind; im Boot-Image ist Root-Block 16, Folgeblock 17 durch Dateien belegt → 17. Eintrag scheitert. |
| H11 | Compiler können Ressourcenbudgets und Seiteneffekte statisch prüfen und damit Fehler früh erkennen. | offen | Nicht implementiert; Konzept in `RESEARCH.md`/`ROADMAP.md`. |
| H12 | Ein in Genesis geschriebener Compiler reduziert Host-Abhängigkeiten und ermöglicht reproduzierbares Bootstrapping. | offen / nicht erreicht | Stage 0/1; kein Genesis-Compiler. |
| H13 | Software-Rendering im Python-Interpreter ist zu langsam für interaktive GUIs. | bestätigt | Desktop 1 Frame/26,2 s (0,038 fps), 3D 6 Frames/48,6 s (0,124 fps); reine Interpretergeschwindigkeit. |
| H14 | Der Codegen ohne Registerallokation erzeugt hohen Speicher-Traffic (Loads/Stores) relativ zu Rechenbefehlen. | bestätigt (deskriptiv) | Profil `fib.gx`: 39.871 Instruktionen; `lw` 9.153 + `sw` 7.361 = 41,4 % memory, `addi` 12.451; 16.514 memory vs. 13.942 arithmetic. Kein A/B-Vergleich mit Regalloc. |
| H15 | Ein Debugger mit Opcode-Profil liefert verwertbare Hinweise auf Engpässe. | bestätigt | Profil zeigte ursprünglich fälschlich 786.432 NOPs (App-Rückkehr ohne Trampolin); Analyse führte zur Trampolin-Korrektur, danach realistisches Profil (39.871 Schritte). Siehe `ERRORS.md`. |
| H16 | Formale Invarianten (z. B. CPU-Zustandsübergänge, FS-Bitmap) lassen sich mit Property-Tests prüfen und später beweisen. | offen | Nur Unit-/Fuzz-Tests; keine Property-Test-Bibliothek, kein SMT, kein Beweis. |

## Zusätzliche Forschungsfragen (eigene)

- **F1:** Wie stark würde ein Decode-Cache/Threaded-Code den Python-Interpreter beschleunigen?
  Nicht untersucht; Hypothese: 2–5×, aber nicht gemessen (keine Zahl als Ergebnis behaupten).
- **F2:** Welche Mindest-IR (SSA vs. TAC) rechtfertigt den Aufwand für Bounds-Check-Elimination
  und Registerallokation auf GENESIS-ISA? Offen.
- **F3:** Ist ein 16-Bit-Branch-Offset (B-Format) ein guter Kompromiss gegenüber RISC-Vs
  12 Bit? Reichweite ±128 KiB; Test mit 140 KiB Abstand schlägt fehl (Linkerfehler).
  Ob größere Programme häufiger Veneers brauchen, nicht gemessen.
- **F4:** Wie viel Speicher/Zeit spart ein 8×8-Font gegenüber dem 5×7-Font? Nicht untersucht.
