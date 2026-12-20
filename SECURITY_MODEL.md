# SICHERHEITSMODELL

## Bedrohungsmodell (Ist-Zustand)

GENESIS ist ein **Einzelbenutzer-Demo-System mit Prozessisolation**. Das Sicherheitsmodell
schützt den **Host** vor fehlerhaften Gastprogrammen, das **Betriebssystem** vor
fehlerhaften oder böswilligen Apps und erkennt versehentliche Korruption von Dateien/
Images. Innerhalb der Gastmaschine sind Kernel/Shell (PID 0) und User-Prozesse (PID 1..7)
durch CPU-Fenster und Privilegien getrennt; die Isolation ist Base-and-Bound ohne MMU,
ohne Dateirechte und ohne Kryptografie.

## Umgesetzte Maßnahmen

| Bereich | Maßnahme | Beleg |
|---|---|---|
| Host-Isolation | Gastcode läuft nur im Python-Interpreter; Speicherzugriffe gehen ausschließlich auf RAM (4 MiB), VRAM, MMIO und das Disk-Bytearray. Kein Host-Dateizugriff, kein Socket, kein `eval`/Shell-Aufruf aus Gastcode. | `genesis/cpu.py`; gesamter Gastcode |
| User-Mode-Erzwingung | CPU führt Apps im User-Modus aus (`STATUS` Bit 0). `UBASE`/`USIZE` begrenzen RAM-Zugriffe auf den 256-KiB-Prozessslot; MMIO ist gesperrt; Framebuffer bleibt gemeinsame Ausgabeoberfläche. Kernel- und Trap-Stack sind getrennt (`0x000FF000`/`0x000E0000`). | `cpu.py` `_map_access`, `os/proc.gen`, CPU-Tests `TestUserModeContextAndTimer` |
| Privilegien | Im User-Modus sind `halt`/`exit`/`iret`/`wfi` und alle CSR-Schreibzugriffe außer `SCRATCH` verboten; `csrr` darf nur `STATUS`/`SCRATCH`/`CYCLE` lesen. Verstöße lösen `EXC_ILLEGAL`/`EXC_PRIVILEGE` aus. | `cpu.py` `_execute`, `_csr_read`, `_csr_write`; CPU-Tests |
| Syscall-ABI | Nummer in `a7`, Argumente in `a0..a3`, Ergebnis in `a0`; 11 Nummern (0–10). `WRITE(fd, ptr, words)` prüft fd, Ausrichtung, Fenstergrenzen, Überlauf und Wortzahl, bevor der Kernel User-Speicher liest; ungültige Pointer liefern `-2`, ungültige fds `-3`, unbekannte Nummern `-1`. | `os/proc.gen` `proc_handle_syscall`/`proc_user_range_ok`, Boot-Test `test_user_isolation_fault_recovery_and_syscall_abi` |
| Prozess-/Fault-Isolation | Jeder User-Prozess hat einen eigenen Slot und Kontextblock; Traps speichern den Kontext, nullen GPRs, laden `KSP` und invalidieren `lr.w`-Reservierungen. Ein User-Fault beendet nur den Prozess (`EXITED`, `128+cause`) und weckt die Shell; Kernel-Faults (auch im Trap-Handler, erkannt am gesicherten vorherigen Privilegienmodus in `STATUS` Bit 2) paniken mit `exit(1)`. | `os/proc.gen` `trap_handler`, `proc_mark_exited`; Boot-Test mit MMIO-/Kernel-RAM-/Illegal-Opcode-Apps; CPU-Test prüft gesicherte Modus-Bits |
| Slot-/Register-Hygiene | Vor jeder Wiederverwendung wird der gesamte 256-KiB-Slot vor der Payload-Kopie genullt (`proc_zero_slot`); die Erstnutzung ist durch den beim VM-Start genullten, sonst unbenutzten Slotbereich abgedeckt. `SCRATCH` ist nicht Teil des Kontextblocks und wird bei jedem Prozesswechsel genullt. | `os/proc.gen` `proc_spawn`, `proc_schedule`; Boot-Test `test_slot_reuse_zeroes_previous_process_memory` |
| Scheduler-Integrität | Round-Robin nur über `READY`-Prozesse, PID 0 gibt explizit per `SYS_YIELD` ab, Timer-IRQ präemptiert User-Prozesse nach 2000 Timer-Ticks (`TIMECMP=ticks()+quantum`; deterministisch Zyklen, sonst Host-Mikrosekunden); normale Syscalls setzen `TIMECMP` nicht zurück. | `os/proc.gen` `proc_schedule`; Boot-Tests `test_round_robin_timer_preemption_and_process_table`, `test_user_yield_scheduling_and_per_pid_wait`; CPU-Test `test_timer_compare_uses_timer_clock_in_non_deterministic_mode` |
| Eingabevalidierung | GEX1/GENO1-Parser prüfen Magie, Version, Größen, Ausrichtung, Entry im Code, Datenadresse, exakte Payload-Länge, Prüfsumme, Sektions-/Symbol-/Relokationsgrenzen, keine Trailing-Bytes. Der Kernel-Loader prüft zusätzlich Laufadresse `0x300000`, Payload-Grenze `0x2F000`, Entry im Code und FNV-1a vor dem Kopieren. | `genesis/formats.py`, `os/proc.gen`, Tests + Fuzzing |
| Loader-Grenzen | `Machine.load_executable` prüft Code/Daten gegen RAM-Grenzen; Bootloader/SHELL prüfen GEX1-Header/Grenzen/FNV vor dem Laden. | `cpu.py`, `os/boot.asm`, `os/proc.gen` |
| Speichersicherheit Sprache | Laufzeit-Bounds-Checks auf alle Array-Indizes (`bgeu` → `ebreak 0xBA`); Rohezugriffe nur über explizite Low-Level-Builtins und im User-Modus zusätzlich CPU-geprüft. | `codegen.py`, `cpu.py`, `tests/test_lang.py` |
| CPU-Traps | Ungültige Opcodes, Misalignment, Zugriffe außerhalb des Adressraums/Fensters, Division durch 0, User-MMIO, privilegierte Instruktionen/CSRs und Syscalls führen zu definierten Traps (Codes 0–12). | `cpu.py`, `tests/test_cpu.py` |
| Integrität | FNV-1a-32 erkennt versehentliche Bitfehler in Kernel/Apps (Bootloader, Shell, Host-Loader). **Keine kryptografische Signatur** – bewusst kein Authentizitätsschutz. | `formats.py`, `boot.asm`, Tests |
| Bootloader | Prüft Kernel-Header und -Prüfsumme; bricht mit klaren Meldungen und Exit 1 ab. | `tests/test_boot.py` |
| Dateisystem | `fsck` erkennt korrupte Superblocks, Inode-Checksummen, Bitmap-Inkonsistenzen, ungültige Verzeichniseinträge; fehlerhafte Images werden abgelehnt; `fsck` im Gastboot. | `tests/test_fs.py`, `tests/test_boot.py` |
| Compilerdiagnose | Fehler mit Datei/Zeile/Spalte/Hinweis; Fuzzing mutierter Quellen und Token-Folgen wirft nur `CompileError`, keine Python-Exceptions. | `tests/test_lang.py` |
| Determinismus | Deterministische VM für reproduzierbare Tests; keine echten Host-Uhren/RNG im deterministischen Modus. | `cpu.py`, Snapshot-Test |

## Bewusst nicht umgesetzte Maßnahmen / offene Risiken

1. **Keine MMU/Paging/Adressräume:** Isolation besteht nur aus festen 256-KiB-Slots,
   Base-and-Bound und Privilegienbits. Kein Copy-on-Write, kein NX/W^X (Code und Daten
   sind im selben ausführbaren Slot), keine Guard-Page zwischen Stack und Payload.
   (Altbytes einer Slot-Wiederverwendung werden vollständig genullt; fremde aktive Slots
   und Kernel-RAM bleiben außerhalb des Fensters.)
2. **Kein Stack-Schutz:** Keine Canaries, kein Stack-Overflow-Trap; ein zu tiefer
   Stack überschreibt zuerst das Trampolin/Code im eigenen Slot und löst erst unterhalb
   `0x00300000` einen Privilege-Trap aus.
3. **Keine Dateiberechtigungen, Benutzer, Capabilities, ACLs, Zeitstempel.** Jeder
   User-Prozess kann über die Shell-Syscalls (bzw. deren eingebauten App-Funktionen)
   nur die Dateien nutzen, die die Shell ihm über ihren Code erlaubt; die App-ABI
   kennt derzeit keine Datei-Syscalls, die Shell selbst hat vollen GFS-Zugriff. Ein
   Rechtesystem fehlt.
4. **Keine Threads/IPC/Signale/Ressourcenlimits.** Maximal 7 User-Prozesse; eine App
   kann in einer Endlosschleife laufen, wird aber vom Timer präemptiert und kann von
   der Shell nicht zwangsweise beendet werden (kein Kill-Syscall).
5. **Keine Kryptografie:** FNV-1a-32 und die GFS-Inode-Summe sind keine kryptografischen
   Hashes; sie erkennen keine gezielten Manipulationen. Es werden keine eigenen
   kryptografischen Verfahren eingesetzt (die Anforderung nennt etablierte Verfahren;
   für Authentifizierung/Verschlüsselung ist nichts implementiert).
6. **Keine Netzwerkangriffsfläche:** Es gibt keinen Netzwerkstack (siehe `NETWORK_DESIGN.md`);
   Gastcode kann keine Verbindungen öffnen.
7. **Host-Sandbox nur auf Prozessebene:** Die VM ist in Python geschrieben; ein
   Fehler im Python-Interpreter oder in Host-Tools ist nicht formal ausgeschlossen.
   Die CLI liest explizit übergebene Host-Dateien; Gastcode hat keinen Pfad dorthin.
8. **Unbekannte Syscalls liefern `-1` statt zu trappen** (wie in der ABI festgelegt);
   `EXC_INVALID_SYSCALL (11)` ist reserviert. Ein bösartiger Prozess kann beliebig
   viele Syscalls ausführen, wird aber vom Timer präemptiert.

## Tests zu Sicherheit/Fehlertoleranz (tatsächlich vorhanden)

- Format-Fuzzing (GENO1, GEX1): zufällige und mutierte Bytes → nur `FormatError`.
- Compiler-Fuzzing: 90 mutierte Quellen, 100 Token-Folgen → nur `CompileError`.
- CPU: ungültige Opcodes, Division durch 0, Misalignment, Fault-Adressen, User-MMIO,
  Fensterübersetzung und -grenzen (unterer/oberer Rand, Kernel-RAM, MMIO), User-FB,
  CSR-/Instruktionsprivilegien, Kontext-Save/-Restore mit `KSP`, Timer-IRQ mit/ohne
  `STATUS.IE` und `TIMECMP` (in `tests/test_cpu.py`).
- Boot: bösartige Apps (MMIO-Schreibversuch, Kernel-RAM-Schreibversuch, Illegal-Opcode)
  werden isoliert beendet; die Shell bleibt funktionsfähig, Hello läuft danach weiter;
  Syscall-ABI-Fehlerfälle (`-1`, `-2`, `-3`), gültiger `WRITE`, `GETPID`, `EXIT`;
  Round-Robin-Timer-Präemption mit PCB-/Zählerprüfung; kooperatives Yield/`wait PID`;
  7-Slot-Grenze mit `process table full`; Slot-Wiederverwendung nullt alte Bytes
  (`test_slot_reuse_zeroes_previous_process_memory` prüft Restbytes und `SCRATCH=0`
  nach Exit und PID-Reuse mit demselben Slot). CPU: Timer-Uhrbasis auch im
  nicht-deterministischen Modus (`test_timer_compare_uses_timer_clock_in_non_deterministic_mode`).
- Loader: kaputte Header/Prüfsummen/Größen, Out-of-RAM-Image, Bootloader-Fehlerfälle.
- FS: korrupte Checksummen, Bitmap, Root-Typ, abgeschnittene/überlange Images,
  Voll-Disk-Fehler ohne Korruption.
- Boot: Recovery-Shell bei defektem GFS, Kernel-Checksum-Fehler, ungültige Magie/Version.
- Es gibt **keinen** Sicherheitsnachweis, keinen Penetrationstest, kein Fuzzing mit
  Coverage-Feedback und keine statische Analyse.

## Priorisierte Maßnahmen (siehe ROADMAP)

1. Guard-Page/Stackschutz, NX/W^X (z. B. per Slot-Regionen).
2. Paging/Adressräume für Apps, Copy-on-Write, dynamischer Speicher/Heap.
3. Threads, IPC, Signale, Ressourcenlimits und Kill-Syscall.
4. Dateiberechtigungen/Capabilities, Benutzerkonten.
5. Kryptografische Signatur der Pakete/Images mit etablierten Verfahren (z. B. Ed25519
   oder SHA-256) statt FNV, sobald ein Paket-/Update-Mechanismus existiert.
6. Fuzzing mit Coverage und Property-Tests für CPU/FS/Parser/Scheduler.
