# CPU-SPEZIFIKATION (GENESIS-CPU 1.0)

## Überblick

GENESIS-CPU ist eine virtuelle 32-Bit-Registermaschine mit fester Befehlsbreite
(4 Byte), Little-Endian-Speicher und 16 adressierbarem 32-Bit-Registerraum.
Die ausführbare Referenz ist der Interpreter in `genesis/cpu.py`; die ISA-Wahrheitsquelle
ist `spec/isa.json`. Es existiert **keine** Hardwarebeschreibung (Verilog/SystemVerilog).
Seit 20.12.2026 besitzt die CPU User-Mode-Erzwingung über ein Base-and-Bound-Fenster,
Kontext-Speicher/-Laden und einen Timer-Interrupt (keine MMU, kein Paging).

## Architekturentscheidung

Verglichen wurden 16-/32-/64-Bit-, Stack- und Registerarchitekturen sowie feste und
variable Befehlslängen (siehe `DECISIONS.md`, `RESEARCH.md`). Gewählt wurde eine
32-Bit-RISC-nahe Registerarchitektur mit festen 4-Byte-Befehlen, weil sie für einen
eigenen Compiler/Assembler einfach zu kodieren und zu validieren ist, 4 GiB Adressraum
ermöglicht und sich direkt als Python-Interpreter abbilden lässt. Die Prozessisolation
nutzt bewusst ein Base-and-Bound-Fenster statt einer MMU: Der Kernel setzt physische
Basis und Größe; die CPU prüft und übersetzt jeden User-Zugriff.

## Zustand der CPU

- **RAM:** 4 MiB (`0x00000000`–`0x003FFFFF`), 32-Bit-Wörter, Little Endian.
- **Register:** 16 Einträge (`r0`–`r15`), ABI-Namen:
  `zero`, `a0`–`a7`, `t0`–`t2`, `fp`, `sp`, `lr`, `pc`.
  `zero` ist hart auf 0; Schreibzugriffe werden verworfen. `pc` ist ein schreibgeschützter
  Blick auf den Programmzähler (Lesen liefert den Interpreter-PC nach Prefetch, d. h.
  Befehlsadresse + 4).
- **Programmzähler:** eigenes 32-Bit-Feld `pc`; Fetches sind wortausgerichtet.
- **Status/CSRs:** 16-Bit-CSR-Adressraum, implementiert:
  | CSR | Adresse | Bedeutung |
  |---|---|---|
  | `STATUS` | `0x100` | Bit 0: 0=Kernel, 1=User; Bit 1: Interrupts erlaubt (`IE`); Bits 2/3: gespeicherter vorheriger Modus/IE während eines Traps |
  | `EPC` | `0x101` | PC beim Trap |
  | `ECAUSE` | `0x102` | Trap-Ursache |
  | `MTVEC` | `0x103` | Trap-Handler (physische Adresse); `0` = Trap beendet die Maschine (Host-Behandlung) |
  | `SCRATCH` | `0x104` | freies Register; im User-Modus les- und schreibbar (nicht im Kontextblock; der Kernel löscht es bei jedem Prozesswechsel) |
  | `CYCLE` | `0x105` | schreibgeschützter Zähler (retired Instruktionen); im User-Modus lesbar |
  | `UBASE` | `0x106` | physische Basis des User-Fensters (nur Kernel) |
  | `USIZE` | `0x107` | Fenstergröße in Bytes (nur Kernel; `0` = Legacy-Flat-Modus für CPU-Tests) |
  | `TIMECMP` | `0x108` | Timer-Vergleichswert in Timer-Ticks (wie `TIMER_LO/HI`); `0` deaktiviert (nur Kernel) |
  | `KSP` | `0x109` | Kernel-Trap-Stack-Pointer (nur Kernel) |
  | `CTXPTR` | `0x10A` | physische Adresse eines 16-Wort-Kontextblocks; `0` = Legacy-Trap-Modus (nur Kernel) |
- **Weitere Zustände:** `halted`, `exit_code`, `fault`, `cycles`, `retired`,
  RNG-Zustand (xorshift32), Reservierungsadresse für `lr.w`/`sc.w`, Eingabepuffer,
  Ausgabepuffer, Disk-Bytearray, letzter Frame.

## Zustandsautomat

```
RESET -> RUNNING --(halt/exit/MMIO-HALT)--> HALTED
             |  \--(Trap, MTVEC=0)--------> FAULTED (exit_code = 128 + cause)
             |  \--(Trap, MTVEC!=0)-------> RUNNING (Kernel-Modus, PC=MTVEC, EPC= alte PC)
             \--(Step-Limit)--------------> RUNNING (StopReason limit)
```

- **Reset:** Firmware (`boot_disk`) lädt LBA 0 nach `0x1000`, setzt `pc=0x1000`,
  `sp=0x000FF000` (`BOOT_STACK_TOP`), `lr=fp=0`, `STATUS=0`, nullt alle CSRs.
  Der Konstruktor `Machine()` setzt für Host-Tests `sp=ram_size-16`.
- **Fetch:** `pc` muss 4-Byte-ausgerichtet und im erlaubten Speicher liegen; sonst Trap
  `PC_MISALIGNED`/`FETCH_FAULT` bzw. im User-Modus `PRIVILEGE`. Ein Wort wird als
  Little-Endian-32-Bit gelesen.
- **Decode/Execute:** 8-Bit-Opcode; Formate R/I/B/U/SYS. Jeder ausgeführte Befehl erhöht
  `cycles` und `retired`; ein Trap beendet den Schritt ohne Retirement.
- **Stopp:** `halt`, `exit`, MMIO-Halt, unbehandelter Fault oder Step-Limit.

## Befehlssemantik und Fehlerfälle

- Arithmetik ist 32-Bit-Modulo (`(a op b) & 0xFFFFFFFF`); es gibt kein Overflow-Flag.
- `div`/`mod` sind vorzeichenbehaftet (C-Semantik, Rundung Richtung null),
  `divu`/`modu` vorzeichenlos. Division/Modulo durch 0 wirft `EXC_ARITHMETIC` (9).
  `INT_MIN / -1` und `INT_MIN % -1` liefern `INT_MIN` bzw. 0 (definiert, kein Trap).
- Shifts: `shl`, `shr` logisch, `sar` arithmetisch; Shift-Betrag wird auf 5 Bit
  maskiert (0–31). `slt`/`sltu` vergleichen vorzeichenbehaftet/vorzeichenlos.
- Loads/Stores: `lb/lbu/lh/lhu/lw/sb/sh/sw`; Speicherzugriffe müssen natürlich
  ausgerichtet sein (Wort: 4, Half: 2), sonst `LOAD/STORE_MISALIGNED`; außerhalb des
  erlaubten Adressraums, im User-Modus außerhalb des Fensters oder bei MMIO ->
  `*_FAULT`/`PRIVILEGE`.
- Branches: B-Format mit 16-Bit-signiertem Wort-Offset, Ziel muss 4-Byte-ausgerichtet
  sein (`PC_MISALIGNED`). `bgt`/`ble` sind Assembler-Pseudos für `blt`/`bge` mit
  vertauschten Operanden.
- Sprünge/Aufrufe: `jal rd, label` (20-Bit-signed-Byte-Offset, Ziel wortausgerichtet),
  `jalr rd, rs1, imm16`; `call`/`ret`/`j` sind Pseudos (`jal lr`, `jalr zero, lr, 0`,
  `jal zero`).
- Atomics: `lr.w`, `sc.w`, `amoadd.w`, `amoswap.w`, `amoxor.w` arbeiten auf einem
  Einzelkern-Reservierungsregister; `fence`/`fence.i` sind No-ops. `wfi` ist im
  Kernel-Modus ein No-op, im User-Modus privilegiert.
- System: `syscall [code]` wirft `EXC_SYSCALL` (8), Code steht in der Trap-Meldung;
  `ebreak [code]` wirft `EXC_BREAKPOINT` (3); `csrr`/`csrw` lesen/schreiben CSRs.
  **User-Beschränkung:** `csrr` darf nur `STATUS`, `SCRATCH`, `CYCLE` lesen; `csrw`
  darf nur `SCRATCH` schreiben; alles andere wirft `EXC_PRIVILEGE`. `iret` lädt bei
  `CTXPTR != 0` den Kontextblock (siehe unten), sonst `pc=EPC` und stellt `STATUS` aus
  Bits 2/3 wieder her; im User-Modus ist `iret` privilegiert.
- **Privilegierte Instruktionen im User-Modus:** `halt` (0x01/0x7F), `exit` (0x7E),
  `iret` (0x61), `wfi` (0x64) werfen `EXC_PRIVILEGE`, statt die Maschine anzuhalten
  oder Kernelzustand zu ändern.
- `halt imm20` / `exit rd`: Maschine im Kernel-Modus anhalten, Exit-Code =
  `imm20 & 0xFF` bzw. `rd & 0xFF`.
- Unbekannter Opcode: `EXC_ILLEGAL` (2).

## Ausnahmen (Codes)

`0` PC misaligned, `1` Fetch-Fault, `2` Illegal Instruction, `3` Breakpoint,
`4` Load misaligned, `5` Load-Fault, `6` Store misaligned, `7` Store-Fault,
`8` Syscall, `9` Arithmetic (Div/0), `10` Privilege (User-MMIO, Fenstergrenze,
privilegierte Instruktion/CSR), `11` invalid syscall (reserviert; die GENESIS-OS-ABI
liefert für unbekannte Nummern `-1`), `12` Timer-Interrupt.

## Adressierung, MMIO und User-Modus

Vollständige Wort-MMIO-Karte (nur Kernel-Modus):

| Adresse | Name | Verhalten |
|---|---|---|
| `0x10000000` | CONSOLE_TX | Schreiben: niedriges Byte ausgeben |
| `0x10000004` | CONSOLE_RX | Lesen: nächstes Eingabe-Byte oder `-1` |
| `0x10000008/0C` | TIMER_LO/HI | Zähler: deterministisch `cycles`, sonst Host-Monotonie |
| `0x10000010` | HALT | Schreiben: Maschine mit `value & 0xFF` beenden |
| `0x10000014` | RANDOM | Lesen: xorshift32-Zufallswert; Schreiben wird ignoriert |
| `0x10001000..0C` | BLK_SECTOR/ADDR/COUNT/CMD | Blockgerät: Sektor, RAM-Adresse, Anzahl, Befehl 1=Read 2=Write |
| `0x10001010` | BLK_STATUS | 0=ok, sonst Fehler |
| `0x10002000` | GFX_INFO | `(Höhe << 16) | Breite` = `(200<<16)|320` |
| `0x10002004` | GFX_FLUSH | Schreiben: Framebuffer als Frame veröffentlichen |
| `0x20000000..0x2003E7FF` | Framebuffer | 320×200×32 Bit, Format `0x00RRGGBB` |

**User-Fenster (`STATUS` Bit 0 = 1):**

1. MMIO (`0x10000000`–`0x100FFFFF`) ist gesperrt -> `EXC_PRIVILEGE`.
2. Der Framebuffer (`0x20000000`–`0x2003E7FF`) bleibt als gemeinsame Ausgabeoberfläche
   beschreibbar/lesbar, sofern der Zugriff vollständig im Bereich liegt.
3. Bei `USIZE != 0` muss die virtuelle Adresse (inkl. Zugriffsbreite) in
   `[0x00300000, 0x00300000 + USIZE)` liegen, sonst `EXC_PRIVILEGE`. `UBASE + USIZE`
   und die physische Zieladresse müssen in den RAM passen. Die physische Adresse ist
   `UBASE + (vaddr - 0x00300000)`. Damit liegen Kernel-RAM und fremde Slots außerhalb
   des Zugriffs.
4. `USIZE == 0` ist ein Legacy-Flat-Modus (nur für kleine CPU-Tests, die nur das
   Privilegienbit setzen): RAM bleibt direkt erreichbar, MMIO bleibt gesperrt.
   Der Kernel setzt für User-Prozesse immer `USIZE=0x40000`, für PID 0 `USIZE=0`.

## Kontext-Hardware, Traps und Timer

- **Kontextblock (16 Wörter, 64 Byte, physisch):** `[0..7]`=a0..a7, `[8..10]`=t0..t2,
  `[11]`=fp, `[12]`=sp, `[13]`=lr, `[14]`=pc, `[15]`=status (Bit 0 User, Bit 1 IE).
- **Trap-Eintritt:** `EPC=fault_pc`, `ECAUSE=cause`. Ist `MTVEC=0`, stoppt die Maschine
  mit `fault` und `exit_code=128+cause`. Sonst gilt: Bei `CTXPTR != 0` speichert die CPU
  die aktuellen Register/PC/Status in den Block (bei ungültigem Pointer: Host-Fault),
  nullt alle GPRs, setzt `sp=KSP` und verwirft eine LR/SC-Reservierung. Danach läuft
  der Handler im Kernel-Modus mit Interrupts aus; der vorherige Modus/IE wird in
  `STATUS` Bits 2/3 gesichert. Bei `CTXPTR=0` bleiben die Register unverändert (Legacy).
- **Kontext-Laden:** `iret` mit `CTXPTR != 0` lädt alle 14 GPRs, `pc` und `status` aus
  dem Block und löscht die Reservierung. Im User-Modus ist `iret` gesperrt.
- **Timer-IRQ:** Vor jedem Fetch prüft die CPU: `STATUS.IE=1`, `TIMECMP != 0` und
  `_timer_value() >= TIMECMP`. Dann löst sie `EXC_TIMER (12)` mit `EPC=pc` aus, ohne
  eine Instruktion auszuführen. `_timer_value()` ist im deterministischen Modus
  `cycles`, sonst die Host-Monotonie (Mikrosekunden). Der Kernel setzt `TIMECMP` nur
  beim Reschedule auf `ticks(TIMER_LO) + Quantum` (dieselbe Uhrbasis wie die
  CPU-Prüfung); normale Syscalls lassen die Deadline unverändert.
- **Getrennte Stacks:** Beim Kontext-Trap läuft der Handler auf `KSP` (Kernel setzt
  `0x000E0000`); der User-Stack bleibt im Kontextblock gespeichert.

## Determinismus und Snapshots

Mit `deterministic=True` (Standard in Tests/CLI) liefert der Timer ausschließlich
`cycles`; RNG ist xorshift32 mit festem Initialwert. Netzwerk existiert nicht.
`Machine.snapshot()` kopiert den vollständigen Zustand (RAM, VRAM, Register, CSRs
inkl. der neuen Fenster-/Kontext-CSRs, Disk, RNG, Eingaben, Zyklen, Exit/Fault).
`restore()` setzt ihn exakt zurück; ein Test vergleicht fortgesetzte Ausführung
byte- und registergenau mit einem ununterbrochenen Lauf.

## Grenzen

Keine Pipeline, Caches, Branch-Prediction, Mehrkern-Simulation, FPU, SIMD, MMU oder
Seitentabellen; feste 256-KiB-Slots (max. 7 User-Prozesse), kein Copy-on-Write, kein
NX/W^X. Traps und Timer sind im Python-Interpreter simuliert; die Kontext-/Timerlogik
ist deterministisch, aber nicht hardwarebeschleunigt. Mehr zu Messwerten siehe
`BENCHMARKS.md`.
