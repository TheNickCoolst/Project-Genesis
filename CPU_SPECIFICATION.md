# CPU-SPEZIFIKATION (GENESIS-CPU 1.0)

## Überblick

GENESIS-CPU ist eine virtuelle 32-Bit-Registermaschine mit fester Befehlsbreite
(4 Byte), Little-Endian-Speicher und 16 adressierbarem 32-Bit-Registerraum.
Die ausführbare Referenz ist der Interpreter in `genesis/cpu.py`; die ISA-Wahrheitsquelle
ist `spec/isa.json`. Es existiert **keine** Hardwarebeschreibung (Verilog/SystemVerilog).

## Architekturentscheidung

Verglichen wurden 16-/32-/64-Bit-, Stack- und Registerarchitekturen sowie feste und
variable Befehlslängen (siehe `DECISIONS.md`, `RESEARCH.md`). Gewählt wurde eine
32-Bit-RISC-nahe Registerarchitektur mit festen 4-Byte-Befehlen, weil sie für einen
eigenen Compiler/Assembler einfach zu kodieren und zu validieren ist, 4 GiB Adressraum
ermöglicht und sich direkt als Python-Interpreter abbilden lässt. Ein experimenteller
Stack-CPU-Prototyp wurde nicht gesondert implementiert; die Bewertung ist analytisch.

## Zustand der CPU

- **RAM:** 4 MiB (`0x00000000`–`0x003FFFFF`), 32-Bit-Wörter, Little Endian.
- **Register:** 16 Einträge (`r0`–`r15`), ABI-Namen:
  `zero`, `a0`–`a7`, `t0`–`t2`, `fp`, `sp`, `lr`, `pc`.
  `zero` ist hart auf 0; Schreibzugriffe werden verworfen. `pc` ist ein schreibgeschützter
  Blick auf den Programmzähler (Lesen liefert den Interpreter-PC nach Prefetch, d. h.
  Befehlsadresse + 4).
- **Programmzähler:** eigenes 32-Bit-Feld `pc`; Fetches sind wortausgerichtet.
- **Status/CSRs:** 12-Bit-CSR-Adressraum, implementiert:
  | CSR | Adresse | Bedeutung |
  |---|---|---|
  | `STATUS` | `0x100` | Bit 0: 0=Kernel, 1=User; Bit 1: Interrupts erlaubt; höhere Bits speichern vorherigen Zustand für `iret` |
  | `EPC` | `0x101` | PC beim Trap |
  | `ECAUSE` | `0x102` | Trap-Ursache |
  | `MTVEC` | `0x103` | Trap-Handler; `0` = Trap beendet die Maschine (Host-Behandlung) |
  | `SCRATCH` | `0x104` | freies Kernel-Register |
  | `CYCLE` | `0x105` | schreibgeschützter Zähler |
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
  `sp=RAM-16`, `lr=fp=0`, `STATUS=0`.
- **Fetch:** `pc` muss 4-Byte-ausgerichtet und im RAM liegen; sonst Trap
  `PC_MISALIGNED`/`FETCH_FAULT`. Ein Wort wird als Little-Endian-32-Bit gelesen.
- **Decode/Execute:** 8-Bit-Opcode; Formate R/I/B/U/SYS. Jeder Befehl erhöht `cycles`
  und `retired`; ein Trap beendet den Schritt ohne Retirement.
- **Stopp:** `halt`, `exit`, MMIO-Halt, unbehandelter Fault oder Step-Limit.

## Befehlssemantik und Fehlerfälle

- Arithmetik ist 32-Bit-Modulo (`(a op b) & 0xFFFFFFFF`); es gibt kein Overflow-Flag.
- `div`/`mod` sind vorzeichenbehaftet (C-Semantik, Rundung Richtung null),
  `divu`/`modu` vorzeichenlos. Division/Modulo durch 0 wirft `EXC_ARITHMETIC` (9).
  `INT_MIN / -1` und `INT_MIN % -1` liefern `INT_MIN` bzw. 0 (definiert, kein Trap).
- Schifts: `shl`, `shr` logisch, `sar` arithmetisch; Shift-Betrag wird auf 5 Bit
  maskiert (0–31). `slt`/`sltu` vergleichen vorzeichenbehaftet/vorzeichenlos.
- Loads/Stores: `lb/lbu/lh/lhu/lw/sb/sh/sw`; Speicherzugriffe müssen natürlich
  ausgerichtet sein (Wort: 4, Half: 2), sonst `LOAD/STORE_MISALIGNED`; außerhalb des
  erlaubten Adressraums oder unzulässiges MMIO im User-Modus -> `*_FAULT`/`PRIVILEGE`.
- Branches: B-Format mit 16-Bit-signiertem Wort-Offset, Ziel muss 4-Byte-ausgerichtet
  sein (`PC_MISALIGNED`). `bgt`/`ble` sind Assembler-Pseudos für `blt`/`bge` mit
  vertauschten Operanden.
- Sprünge/Aufrufe: `jal rd, label` (20-Bit-signed-Byte-Offset, Ziel wortausgerichtet),
  `jalr rd, rs1, imm16`; `call`/`ret`/`j` sind Pseudos (`jal lr`, `jalr zero, lr, 0`, `jal zero`).
- Atomics: `lr.w`, `sc.w`, `amoadd.w`, `amoswap.w`, `amoxor.w` arbeiten auf einem
  Einzelkern-Reservierungsregister; `fence`/`fence.i`/`wfi` sind im Interpreter No-ops
  (bzw. `wfi` prüft Interrupts).
- System: `syscall [code]` wirft `EXC_SYSCALL` (8) mit Code in `ECAUSE`-Detail;
  `ebreak [code]` wirft `EXC_BREAKPOINT` (3); `csrr`/`csrw` lesen/schreiben CSRs
  (User-Zugriff nur auf `SCRATCH` erlaubt, sonst `PRIVILEGE`); `iret` stellt `STATUS` wieder her.
- `halt imm20` / `exit rd`: Maschine anzuhalten, Exit-Code = `imm20 & 0xFF` bzw. `rd & 0xFF`.
- Unbekannter Opcode: `EXC_ILLEGAL` (2).

## Ausnahmen (Codes)

`0` PC misaligned, `1` Fetch-Fault, `2` Illegal Instruction, `3` Breakpoint,
`4` Load misaligned, `5` Load-Fault, `6` Store misaligned, `7` Store-Fault,
`8` Syscall, `9` Arithmetic (Div/0), `10` Privilege, `11` ungültiger Syscall.

## Adressierung, MMIO und Privilegien

Vollständige Wort-MMIO-Karte:

| Adresse | Name | Verhalten |
|---|---|---|
| `0x10000000` | CONSOLE_TX | Schreiben: niedriges Byte ausgeben |
| `0x10000004` | CONSOLE_RX | Lesen: nächstes Eingabe-Byte oder `-1` |
| `0x10000008/0C` | TIMER_LO/HI | Zähler: deterministisch `cycles`, sonst Host-Monotonie |
| `0x10000010` | HALT | Schreiben: Maschine mit `value & 0xFF` beenden |
| `0x10000014` | RANDOM | Lesen: xorshift32-Zufallswert; Schreiben setzt Seed |
| `0x10001000..0C` | BLK_SECTOR/ADDR/COUNT/CMD | Blockgerät: Sektor, RAM-Adresse, Anzahl, Befehl 1=Read 2=Write |
| `0x10001010` | BLK_STATUS | 0=ok, sonst Fehler |
| `0x10002000` | GFX_INFO | `(Höhe << 16) | Breite` = `(200<<16)|320` |
| `0x10002004` | GFX_FLUSH | Schreiben: Framebuffer als Frame veröffentlichen |
| `0x20000000..0x2003E7FF` | Framebuffer | 320×200×32 Bit, Format `0x00RRGGBB` |

Im User-Modus (`STATUS` Bit 0 = 1) sind MMIO-Zugriffe außer `SCRATCH`-CSR gesperrt.
Der Kernel läuft tatsächlich im Kernel-Modus; Apps werden von der Shell im selben
Adressraum kooperativ aufgerufen, ein Wechsel in User-Modus ist nicht erzwungen.

## Determinismus und Snapshots

Mit `deterministic=True` (Standard in Tests/CLI) liefert der Timer ausschließlich
`cycles`; RNG ist xorshift32 mit festem Initialwert. Netzwerk existiert nicht.
`Machine.snapshot()` kopiert den vollständigen Zustand (RAM, VRAM, Register, CSRs,
Disk, RNG, Eingaben, Zyklen, Exit/Fault). `restore()` setzt ihn exakt zurück; ein Test
vergleicht fortgesetzte Ausführung byte- und registergenau mit einem ununterbrochenen Lauf.

## Grenzen

Keine Pipeline, Caches, Branch-Prediction, Mehrkern-Simulation, FPU, SIMD, virtuelle
MMU oder Hardware-Interruptleitungen. Traps sind kooperativ/softwarebasiert. Mehr zu
Messwerten siehe `BENCHMARKS.md`.
