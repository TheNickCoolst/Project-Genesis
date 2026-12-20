# NÄCHSTE SCHRITTE (priorisierte Aufgabenliste)

Stand: 20.12.2026, nach 179/179 grünen Tests (inkl. Dateisyscalls/`brk`/Heap-`free`, Prioritäten/Zeitlimits, IPC-Warteschlangen, Signale), abgeschlossener IR-/Regalloc-Aufgabe,
100-Punkte-Paket (O3-IR-Optimierer, Compound-Ops, Stdlib, Shell, CLI, Tests) und
umgesetztem User-Mode/Syscall-ABI/Prozess-PCB/Round-Robin-Scheduler. Diese Liste ist
für die unmittelbare Fortsetzung gedacht. Jede Aufgabe nennt Ziel, betroffene Dateien,
konkrete Schritte und Abnahmekriterien.

### 8. Signale/Kill, IPC-Warteschlangen mit blockierendem Empfang, Heap-`free` — **erledigt 20.12.2026**
- **Umsetzung:** `SYS_KILL(pid, sig)` (1..31; Exit `128+sig`, `proc_signal`, Meldung
  `[program killed by signal N]`, Fehler `-11/-14`) und Shell `kill <pid> [sig]`
  (25 Befehle); FIFO-IPC-Warteschlange mit 4 Nachrichten à 32 Wörtern + `SYS_RECV_WAIT`
  (blockiert in `ST_WAITING` mit `WAIT_IPC=-1`, PC und Argumente bleiben für Retry
  erhalten; `SEND` weckt via `proc_wake_ipc`); `std.gen` mit `sys_kill`,
  `sys_recv_wait`, `SIG_*` sowie `heap_free` (8-Byte-Header, First-Fit-Frei-Liste,
  Nullung bei Zuteilung, Doppel-Free-Schutz).
- **Tests:** `test_signals_blocking_ipc_and_heap_free` (Boot 19 → 20; gesamt **179**):
  Shell-/App-Kill mit Fehlercodes, blockierender Empfang mit Wecken, Heap-Reuse/
  Nullung/Doppel-Free/BRK-Wachstum; IPC-/Heap-Bestandstests angepasst.
- **Beleg:** vollständig **179/179 bestanden in 237,843 s**
  (`build/test_results.json`, 20.12.2026T23:15:05Z); Fast-Lauf **177 bestanden,
  2 übersprungen in 136,919 s** (`build/test_results_fast.json`); Image-SHA256
  `03bdee9f84519770e595dbf3a3388e8f221301f789115bae89cd948d5a73049d`, Kernel
  173.980 B (Code 114.392, Daten 59.548).
- **Offen/Grenzen:** keine Signal-Handler/Rechteprüfung, keine Urheber-PID in IPC,
  feste Warteschlangentiefe 4, Heap ohne Koaleszenz/Teilung/`realloc`; Benchmarks
  nicht neu gemessen.

### 7. Prioritäten, Zeitlimits, IPC-Mailboxen, Scheduler-Benchmark — **erledigt 20.12.2026**
- **Umsetzung:** `os/proc.gen` mit 3 Prioritäten (0 hoch/1 normal/2 niedrig), Quantum
  1000/2000/4000 Timer-Ticks, Prioritäts-Round-Robin; Zeitlimit in Timer-Quanten
  (`proc_limit/proc_quanta/proc_timeout`, Timeout Exit 124, Meldung
  `[program timed out after N quanta]`); nicht blockierende Mailbox-IPC
  (`SYS_SEND`/`SYS_RECV`, 1 Nachricht × 32 Wörter, Fehler `-11/-12/-13`); Syscalls
  15 `SETPRIO`, 16 `GETPRIO`; Shell `prio`/`limit` (24 Befehle), `ps`-Spalten
  `prio`/`limit`, `sysinfo`-Zeilen; `lib/std.gen` mit `sys_setprio/getprio/send/recv`.
- **Tests:** `test_scheduler_priorities_time_limits_and_mailbox_ipc` (Boot 18 → 19;
  gesamt **178**): `BBBBAAAA`-Prioritätsreihenfolge, `SETPRIO/GETPRIO`, `prio`/`limit`-
  Fehlerfälle, Timeout `spin.gx` nach 1 Quantum, `quick.gx` im Limit, IPC-Fehlercodes
  und Nachricht `ping`.
- **Benchmark:** `tools/bench.py` Abschnitt `scheduler` (2× `fib.gx`): 103
  Context-Switches, 100 Timer-IRQs, 1 Yield, Median 5,43 s, 43.575 Zyklen/Switch
  (`build/benchmarks.json`, 20.12.2026T22:58:03Z; `BENCHMARKS.md` Abschnitt 10).
- **Beleg:** vollständig **178/178 bestanden in 193,579 s** (`build/test_results.json`,
  20.12.2026T22:57:28Z); Fast-Lauf **176 bestanden, 2 übersprungen in 111,187 s**
  (`build/test_results_fast.json`); Image-SHA256
  `5680e12b56a1064d6aa048ce0b8a816292cdc3c9c7e672af3f8bf152a9f87585`, Kernel
  151.304 B (Code 98.904, Daten 52.360).
- **Offen/Grenzen:** kein blockierendes IPC/keine Warteschlangen, kein Urheber,
  keine Signale/Kill, keine Threads, kein MLFQ/Fairness/Vererbung, Prioritäten nur
  3 Stufen, Limit nur ganze Quanten, Kernel-Shell kooperativ.

### 6. Dateisyscalls + `brk`/Heap — **erledigt 20.12.2026**
- **Umsetzung:** Syscalls 11–14 `OPEN(path, flags)`, `READ(fd, ptr, words)`,
  `CLOSE(fd)`, `BRK(addr)`; `WRITE` zusätzlich für Datei-fds `3..6`; 4 fds pro Prozess,
  Fehlercodes `-1..-10`; Write-Puffer `0x80000` (192.000 B, ein Writer global),
  Commit bei `CLOSE`/Exit/Fault, Truncate beim Schreib-Open (Root-Namen 1..23 Zeichen);
  Heap zwischen Image-Ende und `0x00330000`, Anwachsen genullt; `std.gen` mit
  `sys_open/sys_read/sys_close/sys_brk`, `heap_init`, `heap_alloc` (Bump, 8-Byte-
  Ausrichtung, kein `free`).
- **Tests:** `test_user_file_syscalls_heap_and_error_codes` in `tests/test_boot.py`
  (Boot 17 → 18; gesamt **177**): Fehlerpfade, 148-Wort-Datei über 2 Blöcke,
  Lesen in 17-Wort-Stücken, `-10`, Auto-Commit beim Exit, Owner-Reset, Heap-Bereiche,
  Regrow-Nullung, Shell-`cat`, Host-`fsck` und Dateibytes.
- **Beleg:** vollständig **177/177 bestanden in 177,725 s** (`build/test_results.json`,
  20.12.2026T22:43:19Z); Fast-Lauf **175 bestanden, 2 übersprungen in 97,667 s**
  (`build/test_results_fast.json`); Image-SHA256
  `67edd5209d694d078dca3487dfc1dd0f981a3c5f1921a0396f7c3fa08551788a`, Kernel
  138.992 B (Code 89.856, Daten 49.104).
- **Offen/Grenzen:** kein `free`/Reallokation, kein Paging/Guard/W^X, nur ein Writer
  global, Write-Open nur Root-Dateien, Wortdateien, keine Dateirechte/Seek/Unlink-/
  Verzeichnis-Syscalls, Root im Boot-Image nach 16 Einträgen voll (bekannt),
  Benchmarks nicht neu gemessen.

### 5. User-Mode + Syscalls + Prozess-PCB + Round-Robin-Scheduler — **erledigt 20.12.2026**
- **Umsetzung:** `genesis/cpu.py` mit User-Fenster (`UBASE`/`USIZE`, 256 KiB),
  Privilegienprüfung (MMIO/Kernel-RAM/Fenster/CSR/privilegierte Instruktionen),
  Kontext-Hardware (`CTXPTR`, `KSP`, 16-Wort-Kontextblock) und Timer-IRQ (`TIMECMP`);
  Builtins `syscall`, `csrr`, `csrw`, `trap_return`, `fnptr` in Sema/Stack-/IR-Codegen;
  `lib/std.gen`/`lib/gfx.gen`/`apps/monitor.gen` modusabhängig; neues `os/proc.gen`
  (PCB, Loader, Syscall-Handler, Trap-Handler, Round-Robin-Scheduler, Trampolin);
  Shell um `spawn`, `wait [pid]`, `ps`, `sysinfo`-Schedulerwerte erweitert.
  **Review-Nachtrag (20.12.2026):** `proc_zero_slot` nullt jeden wiederverwendeten
  256-KiB-Slot vor der Payload-Kopie, `SCRATCH` wird bei jedem Prozesswechsel genullt,
  `TIMECMP = ticks() + quantum` nutzt die CPU-Uhrbasis, Trap-Handler unterscheidet
  Kernel-/User-Faults am gesicherten vorherigen Modus (Panic mit `EPC`), `sysinfo`
  zeigt `faults`, Monitor-Stackzeile modusabhängig, RANDOM-Doku korrigiert.
- **ABI:** `a7`=Nummer, `a0..a3`=Argumente, `a0`=Ergebnis; 0 `YIELD`, 1 `EXIT`,
  2 `PUTC`, 3 `GETC`, 4 `TICKS`, 5 `RANDOM`, 6 `GETPID`, 7 `GFX_FLUSH`, 8 `GFX_INFO`,
  9 `WRITE(fd,ptr,words)`, 10 `TIMER_HI`; unbekannt `-1`, schlechter Pointer `-2`,
  schlechter fd `-3`. Fehlercodes des Loaders −1..−6; max. 7 User-Prozesse.
- **Scheduler:** Round-Robin, Quantum 2000 Timer-Ticks, Timer-Präemption von User-Prozessen,
  Shell (PID 0) gibt explizit per `SYS_YIELD` ab; Zähler für Timer-IRQs, Wechsel,
  Yields, Faults; `ps`/`sysinfo`.
- **Tests:** 5 CPU-Tests (`TestUserModeContextAndTimer` inkl. Timer-Uhrbasis), 1 Sprachtest
  (`test_system_builtins_across_backends`), 5 Boot-Tests (Isolation/Fault-Recovery/
  Syscall-ABI, Timer-Präemption + getrennte Slots, Yield + `wait PID`, 7-Slot-Grenze,
  Slot-Wiederverwendung/`SCRATCH`-Nullung).
- **Beleg:** vollständig **176/176 bestanden in 323,439 s** (`build/test_results.json`,
  20.12.2026); Fast-Lauf **174 bestanden, 2 übersprungen in 163,132 s**
  (`build/test_results_fast.json`); Image-SHA256
  `422d86aa39c53c87a7dfd4706de0d8c65fb96cfe3bc91b7c6ed1300539b4b08e`, Kernel
  123.232 B (Code 74.684, Daten 48.512).
- **Offen/Grenzen:** keine Dateisyscalls/`brk`, keine Threads/IPC/Signale, nur
  Round-Robin (keine Prioritäten/MLFQ/Fair/Deadline, keine Zeitlimits/Benchmarks),
  keine MMU/Paging/Copy-on-Write, kein NX/W^X/Guard-Page; Slot-Wiederverwendung und
  `SCRATCH` werden genullt; Kernel-Fault (auch im Trap-Handler) panikt mit `exit(1)`.

## Historische erledigte Aufgaben

## P1 — Zuerst erledigen (historie, erledigt)

### 0. 100-Punkte-Paket (O3, Sprache, Shell, Tools) — **erledigt 19.12.2026**
- **Umsetzung:** `genesis/lang/ir_opt.py` (Falten, Identitäten, lokale Copy-/
  Konstanten-Propagation, DCE, CFG-Cleanup/Jump-Threading; nur O3, `IROptStats`);
  Compound-Zuweisungen `&= |= ^= <<= >>=`; 12 neue `std.gen`-Helfer; strukturelle
  fsck-Prüfungen; CLI-`info` für GFS/Disk-Images, `compile --backend`,
  `test --list/--no-build/--failfast`; Shell `touch`/`cp`/`mv` und mehrfaches `cat`;
  neues Testmodul `tests/test_runner.py`; 17 neue Tests insgesamt.
- **Beleg:** vollständiger Lauf **165/165 bestanden in 129,677 s**
  (`build/test_results.json`, 19.12.2026); Fast-Lauf **163 bestanden, 2 übersprungen in
  52,227 s** (`build/test_results_fast.json`); Image-SHA256
  `0a84202368165c6a12d871ac5c535be03d9be004617d66d08a1d7d3337c57324`, Kernel 99.188 B
  (Code 53.776, Daten 45.380). Details: `WORK_ITEMS_100.md` (100/100 erledigt).
- **Grenzen:** O3-Pässe lokal/konservativ, keine CSE/LICM/Inlining/globale Propagation;
  O3-Benchmark 19.12.2026 gegen O2 nur vier Apps und moderate Gewinne (Größe −0,53 bis
  −1,05 %, dynamische Instruktionen −0,24 bis −1,44 %); vollständige Suite nicht neu
  gemessen; `genesis mkfs --help` zeigt die äußere Argparse-Hilfe.

### 1. IR + Lineare Registerallokation — **erledigt 18.12.2026**
- **Umsetzung:**
  - `genesis/lang/ir.py`: 3-Adress-TAC mit Basisblöcken/CFG, Liveness, Builder;
    skalare Locals/Parameter/For-Variablen werden zu virtuellen Registern.
  - `genesis/lang/regalloc.py`: lineare Scan-Allokation auf `a0..a7,t0` (`t1,t2`
    Scratch), erzwungene Spills für über Calls lebende Werte, Druck-Spills, sp-relative
    Spill-Slots, Statistik.
  - `genesis/lang/ir_codegen.py`: Senkung aller IR-Instruktionen/Terminatoren,
    Parallel-Moves mit Zyklusbruch über `t1`, Immediate-Peepholes, Fallthrough,
    Bounds-Check-Elimination für konstante Indizes, Spill-/Frame-Zugriffe.
  - `genesis/lang/compiler.py`: IR automatisch ab `opt_level >= 2`; Backend-Option
    `"auto" | "stack" | "ir"` für Differentialtests/Reproduktion; `ir_stats` und
    `regalloc_stats` im `CompileResult`.
- **Tests:** `tests/test_lang.py::TestIRBackend` (9 neue Tests, insgesamt 32):
  Backend-Wahl/Stats, CFG/Liveness, 9 feste Feature-Quellen differentiell (O1 Stack,
  O2 Stack, O2 IR), Traps, Registerdruck-Spills, Call-Clobber-Spills, 24 generierte
  Programme differentiell, Apps `fib`/`sort` inkl. ≥ 20 %-Instruktionscheck, alle 8
  Apps mit IR, Kernel-Boot + App-Aufruf per `call_ptr`. Zusätzlich behoben:
  uninitialisiertes skalares `let` im Stack-Backend.
- **Beleg (Messstand 18.12.2026, historisch; aktueller Stand siehe Aufgabe 0):**
  vollständiger Lauf 148/148 bestanden in 108,377 s (`build/test_results.json`);
  Fast-Lauf 146 bestanden/2 skipped in 37,906 s (`build/test_results_fast.json`);
  damalige Image-SHA `9b39e509741bcb21218c0f9e58d8832b6c2cd572e3c7da2ff18c9373353f722e`.
- **Benchmark (O2 Stack → O2 IR):** `fib` 39.871 → 15.123 dynamische Instruktionen
  (−62,1 %; Abnahme ≥ 20 % erfüllt), 10.788 → 4.388 B; `sort` −75,6 % Instruktionen;
  `desktop` −87,6 %; `shapes` −88,4 %. Details: `BENCHMARKS.md` Abschnitt 4,
  `build/ir_before.json`, `build/ir_after.json`.
- **Grenzen (Stand 18.12.; teilweise mit Aufgabe 0 erledigt):** O3 hat seit 19.12.2026
  lokale IR-Pässe (Falten, Identitäten, Copy-/Konstanten-Propagation, DCE,
  Jump-Threading); offen bleiben CSE/LICM/Inlining, Intervall-Splitting/Coalescing,
  Bounds-Check-Elimination für dynamische Indizes; Differentialtests stichprobenartig.

### 2. Gast-`fs_delete` für Verzeichnisse korrigieren (TD-08) — **erledigt 18.12.2026**
- **Umsetzung:** `dir_is_empty` in `os/fs.gen` zählt lebende Einträge; `fs_delete` gibt
  alle Verzeichnisblöcke frei. `tests/test_boot.py::test_guest_delete_directory_with_deleted_entries`
  prüft gelöschte Einträge, ein 2-Block-Verzeichnis, gemischte und nicht leere Verzeichnisse, ein leeres Verzeichnis und `fsck: clean`.
- **Beleg (historisch 18.12.2026):** vollständiger Lauf grün; damalige Image-SHA256
  `9b39e509741bcb21218c0f9e58d8832b6c2cd572e3c7da2ff18c9373353f722e`; aktueller Stand
  siehe Aufgabe 0 (Image-SHA `0a842023…`, Stand 19.12.2026).

### 3. Test Runner: `--fast`-Ergebnisse separat dokumentieren (TD-14/TD-20)
- **Status (20.12.2026):** Fast-Lauf wird dokumentiert (`build/test_results_fast.json`,
  174 bestanden/2 skipped in 163,132 s, in `TEST_RESULTS.md`). `--fast` setzt
  `GENESIS_FAST_TESTS` nun vor der Discovery (Fehler E-23 behoben);
  `summarize_records` und `--list` sind in `tests/test_runner.py` getestet;
  fehlgeschlagene Subtests und unexpected successes werden korrekt gezählt
  (Review-Fix E-26).
- **Offen:** Ein CLI-Test, der `genesis test --fast --json` end-to-end aus einem Test
  heraus startet, existiert weiterhin nicht (würde die Suite rekursiv starten); bei
  Gelegenheit als separater Smoke-Check ergänzen.
- **Abnahme:** Fast-Lauf mit `skipped=2` dokumentiert; Runner-Helfer getestet.

### 4. CLI-Fehlerpfade und Tests (TD-25) — **erledigt 19.12.2026**
- **Dateien:** `genesis/__main__.py`, `tests/test_cli.py`, `USER_GUIDE.md`.
- **Umsetzung:** Linkerfehler ohne Traceback getestet; `info` erkennt GEX1/GENO1,
  GFS1- und Disk-Images mit `fsck`-Hinweis und meldet unbekannte Formate/IO-Fehler mit
  stderr + Exit 1; Review-Fix: Datei-/Format-/Compile-/Link-/Fsck-Fehler in allen
  Unterbefehlen ohne Traceback, abgeschnittene GFS-Superblöcke bei `info` sauber;
  `compile --backend` und `test --list/--no-build/--failfast`; Exit-Codes in
  `USER_GUIDE.md`; Manifest-Konsistenztest. Offen (kosmetisch): `genesis mkfs --help`
  zeigt die äußere Argparse-Hilfe.

## P2 — Danach (Reihenfolge aus ROADMAP 30 Tage)

5. **User-Mode + Syscalls + Prozess-PCB + Round-Robin-Scheduler — erledigt 20.12.2026** (siehe oben). **Dateisyscalls/`brk`/Bump-Heap — erledigt 20.12.2026** (Aufgabe 6). **Prioritäten/Zeitlimits/IPC-Mailboxen/Scheduler-Benchmark — erledigt 20.12.2026** (Aufgabe 7). **Signale/Kill, IPC-Warteschlangen + blockierendes RECV_WAIT, Heap-`free` — erledigt 20.12.2026** (Aufgabe 8). **(Nächste Aufgabe: Threads, MLFQ/Fairness, Signal-Handler, Heap-Koaleszenz, danach Paging/Guard/W^X.)**
6. **Timer-IRQ + Round-Robin-Scheduler** — erledigt 20.12.2026 (präemptiv, Quantum 2000,
   zwei Apps abwechselnd, Zähler in `sysinfo`); offen: Prioritäten/MLFQ, Scheduler-
   Benchmark.
7. **Physischer Allokator + Paging + Heap:** Buddy/Bitmap, Seitentabellen, Copy-on-Write,
   Free-List/Slab, OOM-/Fragmentierungstests; Prozessadressräume, Slots bei Reuse nullen,
   Guard-Pages/W^X.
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
15. **Compiler weiter ausbauen:** CSE, LICM, Inlining, globale Propagation,
    Intervall-Splitting/Coalescing, Bounds-Check-Elimination für Schleifenindizes und
    größere O3-Gewinne (lokale O3-Pässe, O3-Differential-/Snapshot-Tests und der
    O3-vs-O2-Benchmark vom 19.12.2026 liegen vor; Details `BENCHMARKS.md` Abschnitt 5).

## P3 — Später

16. Self-Hosting Stage 2–5 mit reproduzierbarem Bootstrap-Nachweis.
17. Interpreter-Optimierung/JIT, Multicore, FPU/SIMD, GPU-Schnittstelle.
18. Verilog/SystemVerilog + Testbench + FPGA-Plan, zweite ISA als Portierungstest.
19. Formale Spezifikationen/Property-Tests/SMT/Modellchecking.
20. Paketierung/Archiv, frische Build-Umgebung/CI, bitreproduzierbare Builds.

## Fortsetzungsanweisung für einen neuen Agenten

1. Lies `PROJECT_STATE.md`, `project_state.json`, `ARCHITECTURE.md`, `LIMITATIONS.md`
   und `NEXT_STEPS.md`.
2. Prüfe den Arbeitsstand: `git log --oneline -5`, `git status`, `python3 -m genesis test --fast`.
3. Aufgaben 0/1/2/4/5/6/7/8 (User-Mode/Syscalls/PCB/Scheduler, Dateisyscalls/`brk`/
   Heap-`free`, Prioritäten/Zeitlimits/IPC-Warteschlangen/Signale/Scheduler-Benchmark)
   sind erledigt; Aufgabe 3 ist teilweise erledigt (Runner-Helfer getestet,
   End-to-End-`--fast`-CLI-Test offen). Nächste Schritte: Threads, MLFQ/Fairness,
   Signal-Handler, Heap-Koaleszenz/`realloc`, danach Paging/Guard-Seiten/W^X.
4. Halte die Regeln ein: keine erfundenen Ergebnisse, jede Änderung testen, JSON-Berichte
   aktualisieren, Doku/`project_state.json` nachziehen; nur committen, wenn der Nutzer
   es verlangt, nicht pushen.
