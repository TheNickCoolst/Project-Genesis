# ABI-SPEZIFIKATION (GENESIS-ABI 0.1)

## Registerkonvention

| Register | Nr. | Rolle | Callee-saved |
|---|---|---|---|
| `zero` | 0 | konstante Null | – |
| `a0`–`a7` | 1–8 | Argumente, `a0` Rückgabewert; Syscall: `a0..a3` Argumente, `a7` Nummer | nein |
| `t0`–`t2` | 9–11 | Temporäre | nein |
| `fp` | 12 | Frame-Pointer | ja |
| `sp` | 13 | Stack-Pointer (wächst nach unten) | ja (muss wiederhergestellt werden) |
| `lr` | 14 | Link-Register für `call`/`ret` | nein |
| `pc` | 15 | Programmzähler (schreibgeschützter Blick) | – |

## Aufrufkonvention (Genesis-Compiler)

- Argumente 0..7 in `a0..a7`; mehr als 8 Parameter sind auf Sprachebene verboten.
- Rückgabe in `a0` (auch `bool`: 0/1).
- Aufrufer speichert Temporäre nicht extra; der Codegen hält Ausdrücke auf dem Stack.
- Callee (jede Genesis-Funktion) sichert `fp` und `lr` auf dem Stack:
  ```
  push fp; push lr; mov fp, sp; addi sp, sp, -frame_size
  ... body ...
  mov sp, fp; pop lr; pop fp; ret   # ret = jalr zero, lr, 0
  ```
  `sp` wird über `mov sp, fp` exakt wiederhergestellt.
- `lr` wird durch verschachtelte Aufrufe überschrieben; der Prolog sichert es.
- **User-Prozesse:** Stack beginnt bei `0x0033FFF0`; der Exit-Trampolin-Code liegt bei
  `0x00330000` (ca. 64 KiB Stackraum darunter). `lr` zeigt initial auf das Trampolin,
  das `a7=1` (`SYS_EXIT`) setzt und `syscall 0` ausführt. `sp`/`lr` werden beim Laden
  in den Kontextblock geschrieben.
- **Host-/Kernel-Läufe:** Stack beginnt bei `RAM-16` (Host `load_executable`) bzw.
  `0x000FF000` (Boot), `lr` für App-Hostläufe zeigt auf das `exit a0`-Trampolin bei
  `RAM-4`.
- Lokale Variablen liegen bei negativen Offsets relativ zu `fp` (Slots je 4 Byte bzw.
  `4*N` für Arrays); `frame_size` wird von der Sema bestimmt.

## Programm-Einstiegspunkte

1. **Kernel/Standalone (`entry_symbol="_start"`):** Linker-Entry ist der Codegen-Wrapper
   `_start` bei `load_addr`:
   ```
   _start:
     call fn_main
     exit a0
   ```
   Host-Loader setzen `pc = entry (= load_addr)`, `sp = RAM-16`, `lr = 0`.
2. **App (`entry_symbol="fn_main"`, Load `0x00300000`):** Der GEX1-Header-Entry zeigt auf
   `fn_main`. Die Shell lädt die Datei validiert in einen freien physischen Slot
   (`0x00100000 + (PID-1)*0x40000`) und startet sie als User-Prozess. Die App kehrt aus
   `fn_main` mit `ret` zum Trampolin zurück; das ruft `SYS_EXIT(a0)` auf. Der Kernel
   beendet nur diesen Prozess und die Shell zeigt `[program returned N]` bzw.
   `[program faulted: cause C at pc P]`.
   Für **Host-Läufe** (CLI `run`, Profiler, Debugger) legt `Machine.load_executable`
   bei `entry != load_addr` ein `exit a0`-Trampolin bei `RAM-4` an und setzt `lr` darauf,
   sodass `ret` die Maschine mit dem Rückgabewert beendet (kein NOP-Slide).
   Der Wrapper `_start` bleibt im Code, wird aber vom App-Entry nicht durchlaufen.

## Speicherlayout (Apps/Kernel)

| Bereich | Adresse | Verwendung |
|---|---|---|
| Bootloader | `0x00001000` | LBA 0, 512 B |
| Kernel | `0x00010000` | GEX1-Code + Daten (O1 ca. 122 KiB); Kernel-Stack ab `0x000FF000` |
| Loader-Staging | `0x00080000` | temporärer GEX1-Puffer (`proc_spawn`) |
| Trap-Stack | `0x000E0000` | `KSP`, Kernel-Handler |
| User-Slots | `0x00100000` + `(PID-1)*0x40000` | 7 Slots à 256 KiB physisch |
| User-Fenster | virtuell `0x00300000`–`0x0033FFFF` | pro Prozess auf Slot abgebildet |
| User-Trampolin | `0x00330000` (virtuell) | `movi a7,1; syscall 0` |
| User-Stack | `0x0033FFF0` (virtuell) | wächst nach unten |
| MMIO | `0x10000000` | Konsole, Timer, RNG, Block, GFX (nur Kernel-Modus) |
| Framebuffer | `0x20000000` | 320×200×32 Bit, im User-Modus beschreibbar |

Kernel und User-Prozesse sind durch das CPU-Fenster getrennt: User-Zugriffe außerhalb
des eigenen 256-KiB-Fensters (und MMIO) lösen `EXC_PRIVILEGE` aus; ein Fault beendet nur
den Prozess. Die Slots sind statisch, es gibt keine MMU/Paging und kein Copy-on-Write.
Beim ersten Laden ist der Slotbereich durch den initial genullten RAM abgedeckt; vor
jeder Wiederverwendung wird der gesamte 256-KiB-Slot vor der Payload-Kopie genullt
(`proc_zero_slot`). `SCRATCH` ist nicht Teil des Kontextblocks und wird bei jedem
Prozesswechsel genullt.

## Syscall-ABI (GENESIS-OS 0.1)

Aufruf: `syscall 0` (imm16=0) mit `a7` = Syscall-Nummer, `a0..a3` = Argumente;
Ergebnis in `a0`. Der Kernel liest die Werte aus dem gespeicherten Kontextblock,
prüft sie und schreibt das Ergebnis in `a0` zurück; der gespeicherte PC wird um 4
erhöht. Die Sprache stellt dafür das Builtin `syscall(num, a0, a1, a2, a3)` bereit
(Stack- und IR-Backend), `lib/std.gen` passende Wrapper.

| Nr. | Name | Argumente | Ergebnis / Semantik |
|---:|---|---|---|
| 0 | `YIELD` | – | 0; Prozess wird `READY`, Scheduler wählt neu (kooperativ) |
| 1 | `EXIT` | `a0`=Exit-Code | beendet den Prozess; Code `a0 & 255`; Status `EXITED`, Shell wird geweckt |
| 2 | `PUTC` | `a0`=Zeichen | 0; gibt `a0 & 255` auf der Konsole aus |
| 3 | `GETC` | – | nächstes Eingabe-Byte oder `-1` (nicht blockierend) |
| 4 | `TICKS` | – | niederes 32-Bit des Timer-Zählers |
| 5 | `RANDOM` | – | nächster xorshift32-Wert |
| 6 | `GETPID` | – | PID des aufrufenden Prozesses |
| 7 | `GFX_FLUSH` | – | 0; veröffentlicht den Framebuffer als Frame |
| 8 | `GFX_INFO` | – | `(Höhe << 16) | Breite` = `0x00C80140` |
| 9 | `WRITE` | `a0`=fd, `a1`=User-Pointer (virtuell), `a2`=Wortzahl | Anzahl Wörter oder Fehlercode |
| 10 | `TIMER_HI` | – | oberes 32-Bit des Timer-Zählers |

**Fehlercodes:** unbekannte Syscall-Nummer → `-1`; ungültiger User-Pointer → `-2`
(misaligned, unterhalb `0x00300000`, oberhalb `0x0033FFFF`, Überlauf oder Wortzahl
< 0 / > 16384); ungültiger fd → `-3` (nur `fd=1` Konsole wird unterstützt).
`WRITE` kopiert wortweise aus dem geprüften User-Fenster auf die Konsole; ungültige
Pointer werden nie gelesen. Ein unbekannter Syscall beendet den Prozess nicht.

**Reschedule:** `YIELD`, `EXIT` und Faults/Timer-IRQs lösen einen Kontextwechsel aus;
alle anderen Syscalls kehren ohne Wechsel zurück und lassen `TIMECMP` unverändert.
Die Kernel-Shell (PID 0) nutzt `SYS_YIELD` über `sched_yield_kernel()`, während sie
auf Kinder wartet; User-Prozesse werden vom Timer nach 2000 Timer-Ticks präemptiert
(`TIMECMP = ticks() + quantum`; im deterministischen Modus Zyklen, sonst
Host-Mikrosekunden).

**Fault-Exit:** Ungültige User-Zugriffe/Instruktionen/CSRs oder ein User-`halt`/`exit`
führen über den Trap-Handler zu Exit-Code `128 + cause` (Status `EXITED`, Fault-Ursache
und PC im PCB); die Shell läuft weiter. Ein Kernel-Fault (auch innerhalb des
Trap-Handlers; unterschieden am gesicherten vorherigen Privilegienmodus in `STATUS`
Bit 2) panikt mit `exit(1)`.

## Low-Level-Funktionen und inline Sequenzen

- `call_ptr(ptr)` → `jalr lr, rs1, 0` (Rückkehr über `lr`).
- `exit(code)` → `exit a0` (nur Kernel/Host; im User-Modus privilegiert).
- `syscall(n, a0, a1, a2, a3)` → fünf Argumente auf Stack, Pop nach `a7,a0,a1,a2,a3`,
  `syscall 0`; Ergebnis in `a0`.
- `csrr(csr)`/`csrw(csr, val)` → CSR-Adresse muss Konstante 0..0xFFFF sein; im
  User-Modus nur die oben erlaubten CSRs.
- `fnptr(fn)` → `la a0, fn_name`; `trap_return()` → `iret` (nur Kernel).
- Array-Index: `index` und `length` werden vorzeichenlos verglichen; bei
  `index >= length` → `ebreak 0xBA`.
- `.data`-Layout: String-Literale zuerst (`.align 4`, Wörter `ord(ch)`, abschließend 0),
  danach globale Variablen in Deklarationsreihenfolge (`.align 4`).

## Assembler-Konventionen

- Symbole sind standardmäßig lokal; `.global NAME` exportiert sie für andere Objekte.
- Undefinierte Symbole werden als externe Referenzen geführt und vom Linker aufgelöst.
- Relokationstypen: `ABS32`, `HI16`, `LO16`, `BR16`, `CALL20` (siehe `OBJECT_FORMAT.md`).
- `li rd, imm` wird 1 Befehl (`movi`, wenn signed 16 Bit passt) oder 2 Befehle
  (`movhi` + `ori`); `la` nutzt `HI16`/`LO16`-Relokationen.
- `call`/`tail` nutzen `CALL20` (20-Bit-Wortoffset, ±1 MiB); `j` nutzt `jal zero`.
  Größere Aufrufweiten sind ein Linkerfehler (`CALL20 out of range`) und nicht
  implementiert (keine Veneers/Long-Calls).
- Ausnahmebehandlung: siehe `CPU_SPECIFICATION.md` (CSRs, Trap-Codes, Kontextblock).

## Versionsstabilität

ABI 0.1 ist experimentell; es gibt keine Stabilitätsgarantie. Änderungen an
Registerrollen, Stack-Layout, Entry-Konvention oder Syscall-Nummern erfordern
Neuübersetzung aller Gastartefakte mit `tools/build.py`. Das Executable-Format trägt
`version = 1`; Loader und Bootloader lehnen andere Versionen ab.
