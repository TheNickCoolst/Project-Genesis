# HYPOTHESEN

Jede Hypothese ist überprüfbar formuliert und mit Status, Evidenz und Grenzen versehen.
Status: **bestätigt**, **teilweise bestätigt**, **widerlegt**, **offen** (nicht getestet).

| ID | Hypothese | Status | Evidenz / Grenzen |
|---|---|---|---|
| H1 | Eine feste 32-Bit-Load/Store-ISA mit wenigen Formaten lässt sich mit kleinem Compiler/Assembler beherrschen. | teilweise bestätigt | Implementierung umfasst rund 15.400 Quellzeilen (Messung 19.12.2026, Scope in `project_state.json`, inkl. Tests/Tools, ohne Doku); Compiler/Assembler/VM funktionieren. Kein kontrollierter Vergleich mit variabler Kodierung; „klein“ ist nicht formal gemessen. |
| H2 | Ein einfacher Python-Interpreter ohne Dispatch-Optimierung erreicht deutlich weniger als 1 Mio. Gastzyklen/s. | bestätigt | Gemessen: 0,42–0,51 Mio. Zyklen/s im CPU-Benchmark (bester Lauf 0,514, Median 0,882 s für 400.004 Instruktionen), Boot 0,57–0,58 Mio./s (`BENCHMARKS.md`). |
| H3 | AST-Konstantenfaltung und Branch-Elimination ab O1 verkleinern kompilierte Apps messbar. | **weitgehend widerlegt** (AST allein) | O1/Stack (19.12.2026): `fib`, `sort`, `desktop` unverändert; `shapes` −32 Byte (−0,12 %, 26.464 → 26.432 B). Gefaltete Ausdrücke 41/44/63/47, aber Codegen emittiert Konstanten schon vorher. Erst das IR-Backend ab O2 verkleinert die Apps um 58,4–60,7 % gegenüber O0 (nicht Verdienst des AST-Optimizers); O3-Pässe fügen 0,53–1,05 % Größe bzw. 0,24–1,44 % Instruktionen hinzu. |
| H4 | Deterministische VM + vollständiger Snapshot erlauben exakte Fortsetzung. | bestätigt | `tests/test_boot.py::test_boot_snapshot_resume_matches_uninterrupted_run`: Exit-Code, Zyklen, Ausgabe, RAM und Register identisch. |
| H5 | Laufzeit-Bounds-Checks verhindern Out-of-Bounds-Arrayzugriffe mit definiertem Trap. | bestätigt (für geprüfte Fälle) | Index==Länge und Index==−1 → `EXC_BREAKPOINT`, Exit 131 (`tests/test_lang.py`). Sprachliche Rohe Zeiger bleiben ungeprüft; im User-Modus prüft die CPU zusätzlich Fenstergrenzen (256 KiB) und MMIO-Sperre. |
| H6 | Header-/Größen-/FNV-Prüfungen erkennen versehentliche Korruption von Kernel/Apps zuverlässig. | bestätigt (für geprüfte Fälle) | Bootloader lehnt mutierte Payload/Magie/Version ab; 270 GEX-Fuzzfälle werfen nur `FormatError`. FNV ist keine Authentifizierung. |
| H7 | Kontiguierliche Blockallokation + fsck erkennen Inkonsistenzen, ohne Panik/Korruption zu verursachen. | bestätigt (nur Erkennung) | 20 FS-Tests: Checksummen, Bitmap, Root-Typ, Truncation, Voll-Disk-Fehler sowie strukturelle fsck-Prüfungen (überlappende Extents, doppelte Namen, Kind-Widerspruch, ungültige Inode-Referenz); keine Wiederherstellung/Journaling. |
| H8 | Strikte Typen, Immutabilität und Bounds-Checks reduzieren typische Programmierfehler. | offen | Sprachdesign umgesetzt; keine Nutzerstudie, keine Fehlerstatistik. |
| H9 | Unikernel senkt Implementierungskomplexität, verhindert aber Isolation und Scheduling. | **teilweise widerlegt** (20.12.2026) | Der monolithische Kernel (O1 ca. 122 KB) ist weiterhin einfach; seit 20.12.2026 erzwingt die CPU User-Mode über Base-and-Bound-Slots und ein Round-Robin-Timer-Scheduler präemptiert Apps (CPU-/Boot-Tests). Isolation ohne MMU/COW und Scheduler-Vergleichsmessungen fehlen; kein Vergleich zu Mikrokernel-Prototyp. |
| H10 | Verzeichniswachstum mit kontiguierlicher Allokation scheitert, wenn der Folgeblock belegt ist. | bestätigt | Host-Test: 20 Verzeichnisse wachsen, solange Blöcke frei sind; im Boot-Image ist Root-Block 17, Folgeblock 18 durch Dateidaten belegt → 17. Eintrag scheitert. |
| H11 | Compiler können Ressourcenbudgets und Seiteneffekte statisch prüfen und damit Fehler früh erkennen. | offen | Nicht implementiert; Konzept in `RESEARCH.md`/`ROADMAP.md`. |
| H12 | Ein in Genesis geschriebener Compiler reduziert Host-Abhängigkeiten und ermöglicht reproduzierbares Bootstrapping. | offen / nicht erreicht | Stage 0/1; kein Genesis-Compiler. |
| H13 | Software-Rendering im Python-Interpreter ist zu langsam für interaktive GUIs. | bestätigt | O1-Stack-Image: Desktop 1 Frame/24,57 s (0,041 fps), 3D 6 Frames/47,49 s (0,126 fps), hostlastabhängig; reine Interpretergeschwindigkeit. IR-Apps sind schneller (19.12.2026: O2 2,42 s/4,94 s, O3 2,29 s/4,66 s für Desktop/Shapes), aber nicht interaktiv und nicht im Boot-Image. |
| H14 | Der Codegen ohne Registerallokation erzeugt hohen Speicher-Traffic (Loads/Stores) relativ zu Rechenbefehlen. | bestätigt (deskriptiv, mit A/B-Vergleich) | Stack-Profil `fib.gx`: 39.871 Instruktionen; `lw` 9.153 + `sw` 7.361 = 41,4 % memory, `addi` 12.451. A/B: IR-Backend mit linearer Regalloc senkt `fib` auf 15.123 Instruktionen (−62,1 %); ein IR-Opcode-Profil wurde nicht separat erhoben. |
| H15 | Ein Debugger mit Opcode-Profil liefert verwertbare Hinweise auf Engpässe. | bestätigt | Profil zeigte ursprünglich fälschlich 786.432 NOPs (App-Rückkehr ohne Trampolin); Analyse führte zur Trampolin-Korrektur, danach realistisches Profil (39.871 Schritte). Siehe `ERRORS.md`. |
| H16 | Formale Invarianten (z. B. CPU-Zustandsübergänge, FS-Bitmap) lassen sich mit Property-Tests prüfen und später beweisen. | offen | Nur Unit-/Fuzz-Tests; keine Property-Test-Bibliothek, kein SMT, kein Beweis. |
| H17 | Base-and-Bound-Fenster, Kontext-Hardware und Timer-IRQ reichen für nachweisbare Prozessisolation und Round-Robin auf dieser VM. | bestätigt (im getesteten Umfang) | 5 CPU-Tests (Fenster/Grenzen/CSR-/Instruktionsprivilegien/Kontext/Timer inkl. nicht-deterministischer Uhrbasis) und 5 Boot-Tests (MMIO-/Kernel-RAM-/Illegal-Fault-Recovery, getrennte Globals, `ABAB…`-Präemption, Yield/`wait PID`, 7-Slot-Grenze, Slot-Wiederverwendung/`SCRATCH`-Nullung); 176/176 grün. Grenzen: kein Paging/COW/NX, keine Dateirechte; Slot-Wiederverwendung und `SCRATCH` werden genullt. |

## Zusätzliche Forschungsfragen (eigene)

- **F1:** Wie stark würde ein Decode-Cache/Threaded-Code den Python-Interpreter beschleunigen?
  Nicht untersucht; Hypothese: 2–5×, aber nicht gemessen (keine Zahl als Ergebnis behaupten).
- **F2:** Welche Mindest-IR (SSA vs. TAC) rechtfertigt den Aufwand für Bounds-Check-Elimination
  und Registerallokation auf GENESIS-ISA? Teilweise beantwortet: einfache TAC-IR +
  lineare Scan-Allokation liefert 58,4–60,7 % kleinere Executables (gegen O0,
  19.12.2026) und −62 bis −88 % dynamische Instruktionen (gegen Stack O2,
  18.12.2026); ob SSA/Coalescing/Zusatzpasses den Mehraufwand lohnen, ist offen und
  nicht gemessen.
- **F3:** Ist ein 16-Bit-Branch-Offset (B-Format) ein guter Kompromiss gegenüber RISC-Vs
  12 Bit? Reichweite ±128 KiB; Test mit 140 KiB Abstand schlägt fehl (Linkerfehler).
  Ob größere Programme häufiger Veneers brauchen, nicht gemessen.
- **F4:** Wie viel Speicher/Zeit spart ein 8×8-Font gegenüber dem 5×7-Font? Nicht untersucht.
