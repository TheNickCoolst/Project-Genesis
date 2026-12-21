# TESTERGEBNISSE

Letzter vollständiger Lauf: **21.12.2026**, Befehl
`python3 -m genesis test --json build/test_results.json` (ohne `--fast`),
maschinenlesbar gespeichert in `build/test_results.json`.

## Zusammenfassung

| Kennzahl | Wert |
|---|---|
| Tests gesamt | **235** |
| bestanden | **235** |
| fehlgeschlagen | 0 |
| Fehler (Exceptions) | 0 |
| übersprungen | 0 |
| Dauer | 121,148 s (Host-Wandzeit) |
| Modus | vollständig (GUI/3D-Tests eingeschlossen) |
| Build-Image beim Lauf | 1.310.720 Byte, SHA256 `c11880e779b9ad9a6709eda1683e4f52024c90402ac8f95d9742e776403eaf32` |
| Kernel | 243.448 Byte (Code 153.564, Daten 89.848), Entry `0x00010000` |
| Zeitstempel | `2026-12-21T10:17:30.405778+00:00` |

Fast-Lauf: `python3 -m genesis test --fast --json build/test_results_fast.json`
überspringt die beiden GUI/3D-Tests (`--fast` setzt `GENESIS_FAST_TESTS=1` vor der
Test-Discovery); Ergebnisse stehen in `build/test_results_fast.json`.

Neu in diesem Lauf (21.12.2026): `test_shell_copy_move_touch_and_multicat` erweitert:
`wc` (31 Zeichen, 6 Wörter, 3 Zeilen, 128 Byte; fehlende Datei), `tail` (2/0 Zeilen,
fehlende Datei), `grep -n`/`-c`, `calc` (+, -, *, /, %, Division durch 0, Usage),
`sleep 5`, `head` (2 Zeilen, 0 Zeilen,
fehlende Datei), `grep` (Treffer, kein Treffer, Usage), `touch`/`rm` mit mehreren
Dateien; `IDEAS_500.md` mit 500 Ideen erstellt. Davor (20.12.2026):
`test_boot.py::TestBootIntegration::
test_signals_blocking_ipc_and_heap_free` — drei Boots: Signale (Shell-`kill` mit
Signal 15, Fehlerfälle, App-`sys_kill`-Codes `-11 -14 -14 0 -11`, Kill mit Signal 9,
`ps` leer), blockierendes IPC (`waiter` blockiert in `sys_recv_wait`, `sender` weckt
mit `wake`, `waited 4 wake`, `after 0`), Heap-`free` (Header-Abstände 24/40, Reuse
und Nullung, Doppel-Free ignoriert, 64-Byte-Block per BRK, `heap_free(0)`). Angepasst:
Heap-Abstände im Datei-/Heap-Test, IPC-Warteschlange mit 4 Nachrichten im
Scheduler-/IPC-Test. Der vorige neue Test `test_scheduler_priorities_time_limits_
and_mailbox_ipc` (Prioritäten
(`prio 1 2`, `BBBBAAAA`-Reihenfolge, `SETPRIO/GETPRIO`-Fehlercodes, `ps`-Spalten
`prio`/`limit`, `prio`-Fehlerfälle), Zeitlimits (`spin.gx` Timeout nach 1 Quantum mit
Exit 124, `quick.gx` im Limit, `limit`-Fehlerfälle, `sysinfo`-Zeilen) und IPC-Mailboxen
(`SEND`/`RECV`-Fehlercodes `-2/-11/-12/-13`, Nachricht `ping`, leere Mailbox). Der
vorige neue Test `test_user_file_syscalls_heap_and_error_codes` (Dateisyscalls/`brk`/
Heap) bleibt enthalten.

Ziel aus Abschnitt 33 waren mindestens 1.000 substanzielle Tests „sofern das Budget dies
erlaubt“. Die 235 Tests sind echt und nicht redundant aufgebläht; die 1.000er-Marke ist
**nicht erreicht** und wird nicht als erreicht dargestellt.

## Aufschlüsselung nach Modul

Laufzeiten sind Summen der Einzeltests aus `build/test_results.json` (volle Suite).

| Modul | Tests | Laufzeit (Summe) | Inhalt |
|---|---:|---:|---|
| `tests/test_isa.py` | 18 | 0,003 s | Spezifikationsvalidierung, Encode/Decode/Roundtrip, Feldgrenzen, ungültige Opcodes, Branches/JAL, CSRs |
| `tests/test_isa_properties.py` | 11 | 0,004 s | Deterministische Eigenschaftstests: Encode/Decode-Roundtrip, ALU-/Branch-/Load-Store-/System-Fälle, Disassembler |
| `tests/test_cpu.py` | **50** | 1,587 s | ALU, Division/Modulo inkl. Extremfälle, Shifts, Vergleiche, Branches/Jumps/Calls, Loads/Stores/Alignment, Atomics, MMIO (Konsole, Timer, RNG, Block, GFX), Traps/CSRs, Step-Limit, Snapshots; **neu (20.12.2026):** User-Fensterübersetzung und -grenzen (unterer/oberer Rand, Kernel-RAM, MMIO, User-FB), CSR-/Instruktionsprivilegien, Kontext-Save/-Restore mit `KSP`, Timer-IRQ nur mit `STATUS.IE` und `TIMECMP`, Timer-Uhrbasis im nicht-deterministischen Modus (gesicherte Modus-Bits) |
| `tests/test_toolchain.py` | 21 | 0,102 s | Direktiven, Makros/Include, Pseudos, Relokationen, Mehrdatei-Link, Linkerfehler, GENO/GEX-Roundtrips, Korruptionsfälle, Loader-Grenzen, Disassembler, Fuzzing (GENO/GEX) |
| `tests/test_lang.py` | **48** | 15,548 s | Arithmetik/Präzedenz, Kurzschluss, Schleifen, Rekursion, 8-Arg-ABI, Arrays/Globals, Bounds-Traps, Zeiger-Builtins, Stdlib, Optimierung O0–O3 differentiell, 18+ Diagnosefälle, Parameter-Immutabilität, Fuzzing, IR-Backend/CFG/Liveness/Regalloc, 9 feste Feature-Quellen + 24 generierte Programme differentiell O1-Stack vs. O2-IR, Registerdruck-/Call-Clobber-Spills (inkl. Schleifen-Regression Exit 103), Traps, Apps `fib`/`sort`, alle 8 Apps mit IR, Kernel-Boot mit IR; IR-Optimierer (O3), Compound-Ops, 12 Stdlib-Helfer; **neu:** `test_system_builtins_across_backends` (Stack/O2/O3: `csrw`/`csrr`, `fnptr`, `call_ptr`, 5-Argument-`syscall`-Shuffle `a7`/`a0..a3`, CSR-Konstantenvalidierung, Fehlerfälle) |
| `tests/test_fs.py` | 21 | 0,012 s | Superblock, Datei-/Text-Roundtrip, Verzeichnisse, Löschen/Inode-Reuse, Namen, Wachstum, Voll-Disk, Korruption (Superblock/Inode/Bitmap/Root), Disk-Image-Layout/Extraktion, Truncation, strukturelle fsck-Prüfungen inkl. übergroßer Verzeichnisgröße ohne Hänger |
| `tests/test_debug.py` | 10 | 0,078 s | Breakpoints/Step/History, Watchpoints, Speicher/Disasm/Stack/State/Backtrace (RAM-Grenzen, Zyklen), Stop-Gründe (Limit/Fault/Halted), Opcode-Profil (Factory, illegal, misaligned PC) |
| `tests/test_boot.py` | **33** | 3 neue Tests (~8,5 s, ~18 s, ~18 s) | Boot+Shell+Persistenz+fsck, `touch`/`cp`/`mv`/mehrfaches `cat`, Gast-Verzeichnis-Löschen, App-Suite, Bootloader-Fehler (3), Recovery-Shell, Snapshot-Resume, Host-App-Trampolin, Desktop-GUI, 3D-Demo; **neu (20.12.2026):** `test_user_isolation_fault_recovery_and_syscall_abi` (MMIO-/Kernel-RAM-/Illegal-Opcode-Faults nur für die App, Shell bleibt intakt, Syscall-ABI `-1`/`-2`/`-3`/gültiges `WRITE`/`GETPID`/`EXIT`), `test_round_robin_timer_preemption_and_process_table` (zwei User-Apps mit getrennten Globals, Timer-Präemption `ABAB…`, PCB `ps`, `sysinfo`-Zähler inkl. Faults), `test_user_yield_scheduling_and_per_pid_wait` (kooperatives `SYS_YIELD`, `wait PID`, Reap), `test_process_table_limits_seven_user_slots` (7 User-Slots, 8. `spawn` → `process table full`), `test_slot_reuse_zeroes_previous_process_memory` (PID-/Slot-Reuse nach normalem Exit: Restbytes im gesamten geprüften Slotbereich 0, `SCRATCH=0`, eigenes Global bleibt intakt) |
| `tests/test_cli.py` | 20 | 10,998 s | Version/isa-doc, compile/run/info/Fehler, asm/link/disasm/run, debug/profile, `info`-Fälle, `compile --backend`, Linkerfehler ohne Traceback, fehlende Dateien, `profile --json`, Roh-`disasm`, `isa-doc -o`, `mkfs --help`, einheitliche Fehler (unbekannter Befehl, fehlendes Argument), `test --help/--list`, Manifest-Konsistenz, `bench --help --ir-opt` |
| `tests/test_runner.py` | 3 | 0,002 s | `summarize_records` (Zähler/Schema/Flags, unexpected success als Fehlschlag, expected failures), fehlgeschlagene Subtests am Elternrecord, `--list` |
| **Gesamt** | **235** | Summe nicht separat erfasst (Runner 121,148 s) | |

## Langsame Tests (Host-Wandzeit, voller Lauf 20.12.2026)

| Test | Dauer |
|---|---:|
| `test_boot.TestBootIntegration.test_3d_shapes_demo_renders_frames` | 98,18 s (6 Frames) |
| `test_boot.TestBootIntegration.test_desktop_gui_renders_native_framebuffer` | 54,13 s (1 Frame) |
| `test_boot.TestBootIntegration.test_native_app_suite` | 32,47 s |
| `test_boot.TestBootIntegration.test_user_isolation_fault_recovery_and_syscall_abi` | 23,56 s |
| `test_boot.TestBootIntegration.test_process_table_limits_seven_user_slots` | 22,38 s |
| `test_boot.TestBootIntegration.test_boot_shell_commands_persistence_and_fsck` | 19,18 s |
| `test_boot.TestBootIntegration.test_slot_reuse_zeroes_previous_process_memory` | 10,72 s |
| `test_boot.TestBootIntegration.test_round_robin_timer_preemption_and_process_table` | 10,16 s |
| `test_boot.TestBootIntegration.test_user_yield_scheduling_and_per_pid_wait` | 7,59 s |
| `test_boot.TestBootIntegration.test_boot_snapshot_resume_matches_uninterrupted_run` | 4,36 s |

Die Wandzeiten lagen in diesem Lauf höher als am 19.12.2026 (u. a. GUI-Tests und
`test_native_app_suite`); die User-Mode-/Timerprüfung, die zusätzlichen
Isolationsprüfungen (Slot-Nullung/`SCRATCH`) und die Host-Last kosten Zeit. Es wurde
keine neue Geschwindigkeitsoptimierung gemessen oder behauptet. `--fast` überspringt
die beiden GUI/3D-Tests (174 bestanden, 2 skipped in 163,132 s,
`build/test_results_fast.json`); `--fast` setzt `GENESIS_FAST_TESTS=1` vor der
Test-Discovery.

## Testarten und Abdeckung

- **Unit:** ISA, CPU inkl. User-Fenster/Kontext/Timer (auch nicht-deterministische
  Uhrbasis), Assembler, Linker, Formate, FS,
  Compiler (inkl. IR/CFG/Liveness/Regalloc/IR-Optimierer/System-Builtins), Debugger,
  Test-Runner-Helfer.
- **Integration:** Boot→Kernel→Shell→User-Apps; Shell-Skript; Persistenz mit
  Host-`extract_fs`; App-Suite (`guess`, `calc`, `fib`, `sort`, `monitor`, GUI);
  CLI-Ende-zu-Ende; Debugger-Session; Kernel+Apps mit IR-Backend; neue Shell-Datei-
  operationen mit fsck/Persistenz; **User-Isolation/Fault-Recovery/Syscall-ABI;
  Round-Robin-Timer-Präemption; kooperatives Yield/`wait PID`; 7-Slot-Grenze.**
- **Regression:** u. a. App-Entry-Trampolin (NOP-Slide), Bounds-Traps (Stack und IR),
  ABI 8 Argumente, Makro-Arity, B-Format, FNV, Boot-Fehlerfälle, uninitialisiertes
  skalares `let`, Gast-Verzeichnis-Löschen, `wfi`/`fence`-No-ops, Call-Clobber über
  Schleifenkante, fehlgeschlagene Subtests im Runner, `fsck` bei übergroßer
  Verzeichnisgröße, CLI-Fehlerpfade ohne Traceback, User-Modus-`ecall`-Trap,
  Slot-Wiederverwendung/`SCRATCH`-Nullung und Timer-Uhrbasis (Review 20.12.2026).
- **Fuzzing (ohne Coverage):** 233 GENO-Fälle, 270 GEX-Fälle, 190 Quell-/Token-Fälle;
  nur definierte Fehler.
- **Property-artig:** keine echte Property-Test-Bibliothek; einige Invarianten werden
  beispielbasiert geprüft (Snapshot-Gleichheit, fsck nach Fehlern, Format-Roundtrips,
  Manifest-SHA/Größen).
- **Differential:** 9 feste Feature-Quellen und 24 generierte Programme O1 Stack vs.
  O2 IR vs. O3 IR; Apps `fib`/`sort` O2 vs. O3; O3-Snapshot/Resume identisch. Der
  O3/O2-Benchmark (`benchmarks/`-Berichte vom 19.12.2026) misst vier Apps; er wurde
  nach den User-Mode-/Scheduler-Änderungen **nicht neu gemessen**.
- **Nicht vorhanden:** Lasttests, echte Crash-/Power-Loss-Simulation, Netzwerk,
  Datenbank, Bootstrapping, formale Verifikation, Sicherheitspenetrationstests, native
  Hardwaretests, pixelweiser GUI-Vergleich Stack vs. IR, Benchmark für Scheduler/
  Kontextwechsel.

## Bekannte Lücken und rote Fälle

Im letzten Lauf gab es keine fehlgeschlagenen Tests. Das bedeutet nicht, dass das
System vollständig korrekt ist: Die Tests decken nur die oben genannten Bereiche ab.
Bekannte, nicht durch Tests abgedeckte Einschränkungen stehen in `LIMITATIONS.md` und
`TECHNICAL_DEBT.md`; aufgetretene und behobene Fehler in `ERRORS.md` (E-31 bis
E-40 zu User-Mode/Timer/Scheduler/Slots und Review-Härtung).

## Reproduktion

```bash
python3 -m genesis build
python3 -m genesis test --json build/test_results.json
# schneller Lauf ohne GUI/3D-Frames:
python3 -m genesis test --fast --json build/test_results_fast.json
# weitere Runner-Optionen:
python3 -m genesis test --list --pattern test_cli.py
```

Der Test-Runner baut `build/genesis.img` automatisch neu, wenn Quellen in `genesis/`,
`lib/`, `os/`, `apps/`, `spec/`, `tools/build.py` oder `tools/mkfs.py` neuer sind als das Image
(`--no-build` überspringt das).
