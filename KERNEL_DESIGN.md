# KERNEL-DESIGN (GENESIS-KERNEL 0.1, Unikernel mit User-Mode)

## Architekturwahl

Verglichen wurden monolithische, Mikro-, Hybrid-, modulare und capability-basierte
Kernel (siehe `RESEARCH.md`). GENESIS-OS ist ein **monolithischer Unikernel**:
Kernel, GFS1-Treiber, Standardbibliothek und Shell laufen im Kernel-Modus (Ring 0,
PID 0). Anwendungen laufen dagegen **erzwungen im User-Modus** in getrennten
Base-and-Bound-Fensterslots. Eine MMU/Seitentabellen gibt es nicht; die Isolation
basiert auf dem CPU-Fenster (`UBASE`/`USIZE`), dem Kontextblock (`CTXPTR`) und der
Privilegienprüfung in `genesis/cpu.py`. Der Verzicht auf Paging hält Kontextwechsel
und Loader einfach, erlaubt aber nur feste 256-KiB-Slots und keine Copy-on-Write-
Adressräume.

## Speicherlayout (Ist-Stand)

| Bereich | Adresse | Verwendung |
|---|---|---|
| Bootloader | `0x00001000` | LBA 0, 512 B |
| Kernel | `0x00010000` | GEX1-Code + Daten (O1-Build ca. 122 KiB) |
| Staging | `0x00080000` | Loader-Puffer für rohe GEX1-Dateien (max. ca. 0x2F020 B) |
| Trap-Stack | `0x000E0000` | `KSP`, wächst nach unten (nur Kernel-Handler) |
| Boot-/Kernel-Stack | `0x000FF000` | `BOOT_STACK_TOP`, wächst nach unten |
| User-Slots | `0x00100000` + `(PID-1)*0x40000` | 7 Slots à 256 KiB (PID 1..7), physisch |
| User-Fenster | virtuell `0x00300000`–`0x0033FFFF` | pro Prozess auf seinen Slot abgebildet |
| User-Trampolin | virtuell `0x00330000` | `movi a7,1; syscall 0` (Exit-Syscall) |
| User-Stack | virtuell `0x0033FFF0` | wächst nach unten (ca. 64 KiB bis zum Trampolin) |
| MMIO | `0x10000000` | Konsole, Timer, RNG, Block, GFX (nur Kernel-Modus) |
| Framebuffer | `0x20000000` | 320×200×32 Bit, im User-Modus gemeinsam beschreibbar |

`USER_IMAGE_MAX` ist `0x0002F000` (188 KiB Payload). Der Loader validiert GEX1-Header,
Laufadresse `0x00300000`, Größen, Entry und FNV-1a-32 im Staging-Puffer und kopiert
erst dann die Payload in den Slot. Beim ersten Laden ist der Slotbereich durch den
initial genullten RAM abgedeckt (er wird sonst nie beschrieben); vor jeder
Wiederverwendung wird der gesamte 256-KiB-Slot per `proc_zero_slot` genullt. Das
Host-`load_executable` behält für bestehende Tests sein Stack-/Trampolin-Layout
(`RAM-16`).

## Boot-Schnittstelle

- Stage-1-Bootloader `os/boot.asm` (435 Byte, Limit 512) liegt in LBA 0 und wird von der
  VM-Firmware nach `0x1000` geladen.
- Bootloader liest den GEX1-Header aus LBA 1 (32 Byte), prüft Magie `GEX1`, Version 1,
  Grenzen (`code_size`, `data_size`, Ausrichtung, Entry im Code) und lädt die Payload
  ab LBA 2 nach `load_addr = 0x00010000`. Die FNV-1a-32-Prüfsumme über die Payload wird
  byteweise im Gast nachgerechnet. Fehlerfälle: `BOOT: disk I/O error`,
  `BOOT: invalid kernel header`, `BOOT: kernel checksum mismatch`, danach `halt 1`.
- Bei Erfolg springt der Bootloader zum Entry des Kernels. Boot-Parameter werden nicht
  übergeben (kein Boot-Protokoll/Commandline); der Kernel kennt die feste Diskgeometrie.
- Eine Wiederherstellung durch den Bootloader selbst gibt es nicht; der Kernel bietet
  bei fehlgeschlagenem Dateisystem-Mount eine Recovery-Shell an.

## Kernelinitialisierung (`os/kernel.gen`)

1. `_start` setzt Stack/Frame und ruft `main`.
2. Bannerausgabe (`GENESIS-OS 0.1.0 ...`) und Bootmeldung.
3. `fs_mount()` liest den GFS1-Superblock ab LBA 512, prüft Magie/Version/Checksumme.
4. `fs_check()` prüft die Integrität und gibt `fsck: files=… dirs=… blocks=… errors=…`
   sowie `fsck: clean` bzw. Fehler aus.
5. Bei Mount-/Checkfehler: Meldung `filesystem mount failed with code N`,
   Start der **Recovery-Shell** (eingeschränkter Modus mit `echo`, `exit`; Test deckt
   kaputte GFS-Magie ab).
6. Sonst `proc_init()`: PCB-Tabelle leeren, PID 0 als Kernel-Shell markieren,
   `KSP=0x000E0000` und `MTVEC=fnptr(trap_handler)` registrieren, Context-Pointer auf
   den PID-0-Kontextblock setzen, `UBASE/USIZE/TIMECMP=0`.
7. `shell_run()`: Prompt `genesis> `, Zeilen lesen, Befehle ausführen.
8. Nach `exit`: `shell exited.`, `KERNEL: halted normally.`, Rückkehr zum Bootloader,
   `halt 0`. Noch aktive User-Prozesse werden beim Maschinenhalt verworfen.

## Prozessverwaltung (`os/proc.gen`)

- **PCB-Tabelle:** `MAX_PROCS=8` (PID 0 Kernel-Shell, PID 1..7 User-Prozesse), Zustände
  `FREE`, `READY`, `RUNNING`, `WAITING`, `EXITED`; pro PID Slotadresse, Exit-Code,
  Fault-Ursache/-PC, Wartebeziehung, Switch-Zähler und ein 16-Wort-Kontextblock
  (`a0..a7`, `t0..t2`, `fp`, `sp`, `lr`, `pc`, `status`).
- **User-Kontext:** initial `sp=0x0033FFF0`, `lr=0x00330000` (Trampolin), `pc=fn_main`,
  `status=3` (User-Modus, Interrupts an). GPRs starten genullt.
- **Loader `proc_spawn`:** Fehlercodes −1 Datei fehlt, −2 zu klein, −3 falsche Magie,
  −4 ungültiger Header/Payload, −5 FNV-Fehler, −6 Prozesstabelle voll; bei jedem Fehler
  bleibt der PID frei. Die Validierung läuft im Staging-Puffer; erst nach Erfolg wird
  der Slot bei Wiederverwendung komplett genullt und die Payload kopiert.
- **Fault-Behandlung:** Ungültige User-Zugriffe/Instruktionen/Syscalls führen über den
  Trap-Handler zum Beenden **nur dieses Prozesses** (Status `EXITED`, Exit-Code
  `128+cause`, Fault-Ursache und PC im PCB, Wecken der wartenden Shell). Der Handler
  unterscheidet User- und Kernel-Traps am gesicherten vorherigen Privilegienmodus
  (`STATUS` Bit 2), nicht an der PID; ein Kernel-Fault (auch innerhalb des
  Trap-Handlers) panikt mit `KERNEL PANIC` (Ursache, `EPC`) und `exit(1)`.
- **Reap/Wait:** `proc_wait_pid`, `shell_wait_all` (in `os/shell.gen`), `proc_reap`; die Shell gibt bei
  normalem Ende `[program returned N]`, bei Fault `[program faulted: cause C at pc P]`
  aus. Externe `wait [pid]`-Aufrufe warten gezielt auf einen PID; beendete Kinder
  bleiben bis zum Reap als `EXITED` sichtbar.

## Syscall-ABI (Kurzfassung, vollständig in `ABI_SPECIFICATION.md`)

Aufruf über `syscall 0` mit `a7` = Nummer, `a0..a3` = Argumente, Ergebnis in `a0`.
Nummern: `0 YIELD`, `1 EXIT`, `2 PUTC`, `3 GETC`, `4 TICKS`, `5 RANDOM`, `6 GETPID`,
`7 GFX_FLUSH`, `8 GFX_INFO`, `9 WRITE(fd, ptr, words)`, `10 TIMER_HI`.
Unbekannte Nummern liefern `-1`; ungültige User-Pointer (außerhalb des Fensters,
misaligned, Überlauf, falsche Wortzahl) liefern `-2`; ungültige Dateideskriptoren
(nur `fd=1` Konsole) liefern `-3`. Der Kernel prüft Pointer vor dem Zugriff und kopiert
nie blind aus User-Speicher. Der Handler setzt den gespeicherten PC um 4 fort und
schreibt das Ergebnis in den Kontext; nur `YIELD`, `EXIT`, Timer-IRQ und Faults
lösen einen Reschedule aus.

## Round-Robin-Scheduler und Timer

- Quantum: **2000 Timer-Ticks** (`SCHED_QUANTUM`; deterministisch Zyklen/Instruktionen,
  sonst Host-Mikrosekunden). Zähler für Timer-IRQs, Kontextwechsel, Yields und Faults
  (`sysinfo`, `ps`).
- `proc_schedule(current)` sucht ringförmig ab `current+1` den nächsten `READY`-Prozess
  (PID 0 eingeschlossen, wenn er wartet/bereit ist), markiert ihn `RUNNING`, setzt
  `CTXPTR`, `UBASE`, `USIZE` und `TIMECMP=ticks()+quantum` (dieselbe Uhr wie
  `TIMER_LO`/die CPU-Timerprüfung). Bei einem Prozesswechsel wird `SCRATCH` genullt;
  normale Syscalls ohne Reschedule setzen `TIMECMP` nicht zurück, damit Präemption
  erhalten bleibt.
- Die CPU prüft vor jedem Fetch `STATUS.IE` und `TIMECMP`; bei Ablauf entsteht
  `EXC_TIMER (12)`. User-Prozesse werden präemptiert; die Kernel-Shell (PID 0) läuft
  mit Interrupts aus und gibt explizit per `SYS_YIELD` ab, während sie auf Kinder wartet
  (`ST_WAITING`). `proc_wake_waiters` weckt sie bei Exit/Fault eines Kindes.
- Kontextwechsel: Die CPU speichert beim Trap alle User-GPRs, `pc`, `sp`, `lr`, `fp`
  und `status` in den 16-Wort-Block, nullt die GPRs, lädt `KSP` als Stack und springt
  nach `MTVEC`. `trap_return()` führt `iret` aus, das den Kontextblock des nächsten
  Prozesses lädt. Eine Trap invalidiert außerdem eine `lr.w`-Reservierung.
- Legacy-Trap-Modus (`CTXPTR=0`) bleibt für kleine CPU-Tests erhalten; dort werden
  keine Kontexte gespeichert und `iret` stellt nur `STATUS`/`EPC` wieder her. Der
  Kernel setzt `CTXPTR` immer, bevor User-Code läuft.

## Shell (`os/shell.gen`, Gastcode)

Implementierte Befehle (22): `help`, `echo`, `ls`, `cat` (mehrere Dateien), `write`,
`touch`, `cp`, `mv`, `edit`, `rm`, `mkdir`, `stat`, `run`, `spawn`, `wait`, `ps`,
`sh`, `fsck`, `history`, `clear`, `sysinfo`, `exit`.
- `run NAME`: lädt die App als User-Prozess (PID), wartet bis zum Ende, gibt das
  Ergebnis aus und reapt sie. `spawn NAME`: startet sie im Hintergrund und gibt
  `spawned pid N: NAME` aus. `wait` wartet auf alle Kinder; `wait PID` gezielt auf
  einen PID. `ps` zeigt Kernel-Shell und aktive/beendete User-Prozesse mit Zustand,
  Entry, Exit-Code und Switch-Zähler.
- `sh NAME`: führt eine Textdatei zeilenweise als Shell-Skript aus (`demo.sh`).
- `edit NAME`: liest Zeilen bis zu einer einzeligen `.`-Zeile, schreibt 32-Bit-Zeichenwörter.
- `touch NAME` erstellt eine leere Datei; `cp SRC DST` kopiert eine Root-Datei;
  `mv SRC DST` kopiert und löscht die Quelle; `cat A B …` gibt mehrere Dateien aus.
  Fehlercodes von `shell_copy_file`: −1 Quelle fehlt, −2 kein File, −3 zu groß/nicht
  lesbar, −4 Anlegen fehlgeschlagen; Meldungen `cp: source not found` usw.
- `history`: speichert die letzten 5 Befehle (Ringpuffer im RAM, nicht persistent).
- `sysinfo`: ISA/CPU, Timer-Ticks, Display, RAM/Disk, Scheduler-Quantum, Context-
  Switches, Timer-IRQs, Yields, Faults und Anzahl User-Prozesse/Slots.
- Textdateien werden als NUL-terminierte 32-Bit-Wörter gespeichert; `write`-Daten
  erhalten kein automatisches Zeilenende.

**Nicht implementiert:** Umgebungsvariablen, Ein-/Ausgabeumleitung, Pipes, Autovervoll-
ständigung, Wildcards, Quoting über einfache Leerzeichen-Trennung hinaus, separate
Systemprogramme (`ls`, `cat` usw. sind Shell-eingebaute Funktionen), Signale, IPC,
Threads, Prioritäten/MLFQ, Ressourcenlimits, Paging/MMU.

## Kernel-Dienste und Geräte

- **Geräte:** Konsole (MMIO TX/RX), Timer, RNG, Blockgerät (LBA-basiert), Grafik-Framebuffer.
  User-Prozesse erreichen Geräte nur über Syscalls; MMIO-Zugriffe im User-Modus lösen
  `EXC_PRIVILEGE` aus. Der Framebuffer bleibt als gemeinsame Ausgabeoberfläche auch im
  User-Modus beschreibbar. Treiber sind direkte MMIO-Wrapper in `lib/std.gen`/`lib/gfx.gen`.
- **Dateisystem:** `os/fs.gen`, siehe `FILESYSTEM_SPECIFICATION.md`.
- **Ausnahmen/CSRs:** Der Gastkernel installiert mit `MTVEC` einen Trap-Handler und
  nutzt Kontext-Hardware (`CTXPTR`, `KSP`). Details in `CPU_SPECIFICATION.md`.
- **Speicherverwaltung:** Fester Boot-Stack, fester Trap-Stack, feste User-Slots, keine
  dynamische Allokation im Kernel außer statischen Buffern und Stack. Kein Heap, kein
  Paging, kein Buddy/Slab, keine Freigabe.

## Nicht implementiert (Anforderungen aus Abschnitt 16–18)

Threads, Prioritäten/MLFQ/Fair/Deadline-Scheduler, Zeitlimits/Ressourcenlimits,
Interprozesskommunikation, Nachrichtenwarteschlangen, Signale, Synchronisationsprimitive,
Kernelobjekte, Capability-Rechte, MMU/Paging, Copy-on-Write, Heap, Dateiberechtigungen,
Architekturportierung. Entsprechende Entwürfe und Priorisierung stehen in
`TECHNICAL_DEBT.md`, `ROADMAP.md` und `NEXT_STEPS.md`.

## Tests

`tests/test_boot.py` (17 Tests inkl. GUI, davon 2 im `--fast`-Modus übersprungen):
kompletter Boot, fsck, Shell-Befehle, Persistenzprüfung mit Host-`extract_fs`, Skripte,
Edit, `touch`/`cp`/`mv`/mehrfaches `cat` inkl. Fehlerfall und fsck, Gast-Verzeichnis-
Löschen mit gelöschten Einträgen, App-Suite (`guess`, `calc`, `fib`, `sort`, `monitor`),
Bootloader-Fehlerfälle, Recovery-Shell, Snapshot-Resume, Host-App-Trampolin, Desktop-
Frame, 3D-Frames sowie die Tests für User-Isolation/Fault-Recovery/Syscall-ABI,
Round-Robin-Timer-Präemption mit Prozess- und PCB-Anzeige, kooperatives Yield/
`wait PID`, die 7-Slot-Prozesstabellengrenze und Slot-Wiederverwendung mit
vollständiger Nullung (inkl. `SCRATCH=0`). CPU-Tests decken Fensterübersetzung,
Grenzen, CSR-/Instruktionsprivilegien, Kontext-Save/-Restore, Timer-IRQ sowie die
Timer-Uhrbasis im nicht-deterministischen Modus ab.
