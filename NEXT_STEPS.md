# NÄCHSTE SCHRITTE (priorisierte Aufgabenliste)

Stand: 18.12.2026, nach 138/138 grünen Tests und vollständigem Doku-Satz.
Diese Liste ist für die unmittelbare Fortsetzung gedacht. Jede Aufgabe nennt
Ziel, betroffene Dateien, konkrete Schritte und Abnahmekriterien.

## P1 — Zuerst erledigen

### 1. Konkrete nächste Entwicklungsaufgabe: IR + Lineare Registerallokation
- **Warum:** Profil zeigt 41 % Memory-Opcodes in `fib.gx`; O1–O3 bringen fast nichts;
  Self-Hosting braucht einen effizienten, sauberen Backend-Kern.
- **Dateien:** neu `genesis/lang/ir.py`, `genesis/lang/regalloc.py`; ändern
  `compiler.py`, `codegen.py`, `optimizer.py`; Tests `tests/test_lang.py` erweitern,
  `tools/bench.py` erweitern; Doku `COMPILER_DESIGN.md`, `BENCHMARKS.md`.
- **Schritte:**
  1. 3-Adress-IR (TAC) mit Basisblöcken/CFG aus dem typgeprüften AST erzeugen
     (nur Integer-/Bool-/Ptr-Skalare, Arrays als Adressrechnung).
  2. Liveness-Analyse und Linear-Scan-Allokation auf `a0..a7, t0..t2` mit Stack-Spills;
     Calling-Convention-Tests (8 Argumente, Rekursion, verschachtelte Aufrufe) sichern.
  3. Peephole (Redundanz `mov`, direkte Immediates), Bounds-Check-Elimination für
     Konstante/Schleifenindizes mit nachweisbarer Bereichsgrenze.
  4. Differentialtests: generierte Programme O0 (alter Pfad) vs. O2 (IR-Pfad), Ausgabe/
     Exit-Code identisch; Benchmarks dynamische Instruktionen + Executable-Größe für
     `fib`, `sort`, `desktop`, `shapes` vorher/nachher in `BENCHMARKS.md`.
- **Abnahme:** Alle bisherigen 138 Tests grün + neue IR-/Regalloc-Tests; mindestens
  20 % weniger dynamische Instruktionen bei `fib` (Ziel messen, nicht vorwegnehmen);
  kein Test verliert Bounds-/Typdiagnosen.

### 2. Gast-`fs_delete` für Verzeichnisse korrigieren (TD-08)
- **Dateien:** `os/fs.gen` (`fs_delete`), `tests/test_boot.py` (Skript um `mkdir`,
  Datei anlegen, `rm`, `rmdir`/Löschen des Verzeichnisses erweitern), ggf. `os/shell.gen`.
- **Schritte:** Lebende Verzeichniseinträge zählen (nicht `size > 0`); bei leerem
  Verzeichnis alle Blöcke freigeben; Größe/Slots konsistent halten; Host-`delete`
  angleichen; fsck prüfen.
- **Abnahme:** Boot-Test kann Verzeichnis nach Löschen des Kindes entfernen; `fsck: clean`.

### 3. Test Runner: `--fast`-Ergebnisse separat dokumentieren (TD-14/TD-20)
- **Dateien:** `tools/test_runner.py`, `TEST_RESULTS.md`, evtl. `tests/test_cli.py`.
- **Schritte:** Lauf `python3 -m genesis test --fast --json build/test_results_fast.json`
  ausführen, Zahlen in `TEST_RESULTS.md` nachtragen; Test für `genesis test --fast`
  (Exit-Code, JSON-Felder, skipped=2) ergänzen.
- **Abnahme:** Fast-Lauf ~136 passed/2 skipped, JSON korrekt.

### 4. CLI-Fehlerpfade und Tests (TD-25)
- **Dateien:** `genesis/__main__.py`, `tests/test_cli.py`.
- **Schritte:** `link`-Fehlerfall (undefiniertes Symbol → Meldung statt Traceback, bereits
  gepatcht) in `test_cli` abdecken; `genesis info` für Disk-Images mit verständlicher
  Meldung („use fsck“) statt „unrecognized file format“; Exit-Codes dokumentieren.
- **Abnahme:** CLI-Tests erweitert und grün.

## P2 — Danach (Reihenfolge aus ROADMAP 30 Tage)

5. **User-Mode + Syscalls + Prozess-PCB** (`os/kernel.gen`, `os/shell.gen`,
   `lib/std.gen`, neue Tests): getrennter Kernel-/User-Stack, MMIO-Sperre, `ecall`-ABI,
   App-Start im User-Mode, Rückkehr über Trap; Isolationstests.
6. **Timer-IRQ + kooperativer/präemptiver Round-Robin-Scheduler:** Kontextwechsel
   (Bereitschaftsliste, PCB speichern/laden), zwei Apps abwechselnd, Zähler/Benchmark;
   danach Prioritäten/MLFQ.
7. **Physischer Allokator + Paging + Heap:** Buddy/Bitmap, Seitentabellen, Copy-on-Write,
   Free-List/Slab, OOM-/Fragmentierungstests; Prozessadressräume.
8. **GFS2:** Journal oder COW, Extent-Listen, Power-Loss-Simulation, fsck-Reparatur,
   Zeitstempel/Rechte.
9. **Sprache/Stdlib:** Structs, Enums, Byte-Strings, dynamische Arrays, Testframework in
   Genesis; Beispiele + Tests je API.
10. **Shell/Systemprogramme:** FDs, Pipes, Redirection, Hintergrundjobs, `/bin`-Tools,
    Skript-Variablen.
11. **GUI interaktiv:** Event-Queue, Maus/Tastatur-Events, Fenstermanager, Toolkit,
    Desktop-Apps.
12. **Netzwerk:** isolierter Switch + NIC + Sockets + Echo/Chat/Transfer/HTTP-Tests
    (siehe `NETWORK_DESIGN.md`).
13. **Paketverwaltung, Datenbank, IDE, Formatter/Linter:** siehe `ROADMAP.md` 90 Tage.
14. **Tests ausbauen:** Property-Tests, Coverage-Fuzzing, generative Compiler-
    Differentialtests, Power-Loss, Scheduler-/Netz-/DB-Benchmarks; Ziel 300+ (30 Tage),
    600+ (90 Tage), 1.000+ (365 Tage).

## P3 — Später

15. Self-Hosting Stage 2–5 mit reproduzierbarem Bootstrap-Nachweis.
16. Interpreter-Optimierung/JIT, Multicore, FPU/SIMD, GPU-Schnittstelle.
17. Verilog/SystemVerilog + Testbench + FPGA-Plan, zweite ISA als Portierungstest.
18. Formale Spezifikationen/Property-Tests/SMT/Modellchecking.
19. Paketierung/Archiv, frische Build-Umgebung/CI, bitreproduzierbare Builds.

## Fortsetzungsanweisung für einen neuen Agenten

1. Lies `PROJECT_STATE.md`, `project_state.json`, `ARCHITECTURE.md`, `LIMITATIONS.md`
   und `NEXT_STEPS.md`.
2. Prüfe den Arbeitsstand: `git log --oneline -5`, `git status`, `python3 -m genesis test --fast`.
3. Beginne mit Aufgabe 1 (IR + Regalloc) oder – falls nur wenig Zeit – Aufgabe 2/3.
4. Halte die Regeln ein: keine erfundenen Ergebnisse, jede Änderung testen, JSON-Berichte
   aktualisieren, Doku/`project_state.json` nachziehen, sinnvoll committen (nicht pushen).
