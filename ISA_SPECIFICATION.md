# ISA-SPEZIFIKATION (GENESIS-ISA 1.0)

Wahrheitsquelle: `spec/isa.json`. Maschinell erzeugte Referenz: `python3 -m genesis isa-doc`.
Der Befehl validiert die Spezifikation (eindeutige Opcodes, Formate, Felder). Die
vollständige Semantik steht in `CPU_SPECIFICATION.md`.

## Eckdaten

- 32-Bit-Wörter, 32-Bit-Adressen, Little Endian, feste Befehlsbreite 32 Bit.
- 16 Register (4 Bit): `zero, a0..a7, t0..t2, fp, sp, lr, pc`; `zero` ist unveränderlich.
- 62 Befehlseinträge in 10 Kategorien:

| Kategorie | Anzahl | Mnemonics |
|---|---|---|
| transfer | 3 | `mov`, `movi`, `movhi` |
| arithmetic | 9 | `add`, `sub`, `mul`, `div`, `divu`, `mod`, `modu`, `addi`, `subi` |
| bitwise | 13 | `and`, `or`, `xor`, `not`, `shl`, `shr`, `sar`, `andi`, `ori`, `xori`, `shli`, `shri`, `sari` |
| compare | 2 | `slt`, `sltu` |
| memory | 8 | `lw`, `lb`, `lbu`, `lh`, `lhu`, `sb`, `sh`, `sw` |
| branch | 8 | `beq`, `bne`, `blt`, `bge`, `bltu`, `bgeu`, `bgt`, `ble` |
| jump | 2 | `jal`, `jalr` |
| atomic | 5 | `lr.w`, `sc.w`, `amoadd.w`, `amoswap.w`, `amoxor.w` |
| system | 8 | `syscall`, `iret`, `csrr`, `csrw`, `wfi`, `ebreak`, `fence`, `fence.i` |
| control | 4 | `nop`, `halt` (zwei Kodierungen 0x01 und 0x7F), `exit` |

Hinweis: `bgt`/`ble` werden als eigenständige Mnemonics assembliert; im Encoder werden
sie auf Basisbefehle abgebildet. `halt` erscheint zweimal (U-Format 0x01 und 0x7F);
`exit` (0x7E, SYS) ist der übliche Programmabschluss. `halt`, `exit`, `iret` und `wfi`
sind im User-Modus privilegiert (`EXC_PRIVILEGE`).

## CSRs, User-Modus und Ausnahmen

`spec/isa.json` führt 11 CSRs (`0x100` `STATUS`, `0x101` `EPC`, `0x102` `ECAUSE`,
`0x103` `MTVEC`, `0x104` `SCRATCH`, `0x105` `CYCLE`, `0x106` `UBASE`, `0x107` `USIZE`,
`0x108` `TIMECMP`, `0x109` `KSP`, `0x10A` `CTXPTR`) und 13 Ausnahmen (0–12, inkl.
`10` Privilege und `12` Timer-Interrupt). Im User-Modus sind nur `csrr` auf
`STATUS`/`SCRATCH`/`CYCLE` und `csrw` auf `SCRATCH` erlaubt; RAM-Zugriffe sind auf das
Base-and-Bound-Fenster `[0x00300000, 0x00300000+USIZE)` abgebildet, MMIO ist gesperrt,
der Framebuffer bleibt gemeinsam nutzbar. `syscall 0` mit `a7`=Nummer und `a0..a3`=
Argumenten ist die GENESIS-OS-ABI (siehe `ABI_SPECIFICATION.md`). Die vollständige
Semantik von Kontextblock, Trap-Eintritt, `iret` und Timer-IRQ steht in
`CPU_SPECIFICATION.md`.

## Kodierungsformate

Alle Befehle sind 32 Bit; Bits 31..24 = Opcode.

| Format | Aufteilung (Bits) | Verwendung |
|---|---|---|
| R | 8 Opcode + 4 `rd` + 4 `rs1` + 4 `rs2` + 12 frei (0) | ALU, Shifts, Atomics, `fence`/`fence.i`, `wfi` (kein Immediate) |
| I | 8 Opcode + 4 `rd` + 4 `rs1` + 16 `imm` | Immediate-ALUs, `movi`, Loads/Stores (Ziel/Quelle in `rd`, Basis in `rs1`, Offset 16 Bit signed), Sprung-/Call-Registervarianten |
| B | 8 Opcode + 4 `rs1` + 4 `rs2` + 4 `rd` + 12 … | **Achtung:** Branch-Format nutzt 16-Bit-Offset; die beiden 4-Bit-Register liegen bei Bits 23..16 (rs1 in 23..20, rs2 in 19..16), `rd` ist 0; Offset 16 Bit signed in Bits 15..0. Abweichung von RISC-V, dokumentiert und getestet. |
| U | 8 Opcode + 4 `rd` + 20 `imm` | `halt` (Status), `jal` (`rd`, 20-Bit-Wortoffset signed) |
| SYS | 8 Opcode + 4 `rd` + 4 `rs1` + 16 `imm` | `syscall`, `ebreak` (Code in imm), `csrr`/`csrw` (CSR-Adresse in imm), `iret`, `exit` (rd) |

Registerfelder kodieren die Registernummer 1..15 direkt (0 = `zero`). Loads speichern
den Zielwert in `rd`, Stores das Quellregister in `rd`; der Offset ist ein 16-Bit-
signed-Immediate (`sext(imm16)`). Immediates sind im I-Format 16 Bit signed (`addi`,
`andi`, `movi`, Load-/Store-Offset) oder unsigned (`ori`, `xori`, `movhi`, Shiftbetrag);
`movhi` setzt die oberen 16 Bit; `li`/`la` sind Assembler-Pseudos (1 oder 2 Befehle).

## Roundtrip und Validierung

- `genesis.isa.encode()` serialisiert aus Mnemonic + Feldern; `decode()` liest
  Opcode/Format zurück; Disassembler erzeugt Text; der Assembler erzeugt Binärcode.
- Tests (`tests/test_isa.py`, 18 Tests): alle Kategorien, Feldgrenzen, ungültige Opcodes,
  Registerbereich, Immediate-Grenzen, Branch-/JAL-Alignment, Roundtrip über alle Befehle,
  Spezifikationskonsistenz (`validate_spec() == []`).
- Unbekannte Opcodes werden in `decode()` abgelehnt und vom Disassembler als
  `illegal opcode` ausgegeben; die CPU wirft `EXC_ILLEGAL`.

## Assembler-Pseudos und Direktiven

- Pseudos: `li`, `la`, `call`, `tail`, `j`, `jr`, `ret`, `push`, `pop`, `neg`, `not`
  (2-Operanden-Form), `nop`, `movi`, `mov`, `bgt`, `ble`, `beqz`, `bnez`, `ecall`,
  `break`, `halt`.
- Direktiven: `.equ`, `.word`, `.half`, `.byte`, `.ascii`, `.asciz`, `.zero`, `.align`,
  `.global`, `.text`, `.data`, `.entry`; Makros `%macro NAME PARAMS ... %endmacro`
  (Parameter als Namen oder Anzahl; Aufruf mit `%1`…), `%include "datei"`.
- Kommentare: `;`, `#` und `//` am Zeilenanfang bzw. inline (`;`).
- Labels inkl. lokaler `.L...`-Labels; mehrdateiige Assemblierung über
  `Assembler.assemble_sources([...])` mit gemeinsamem Makro-Speicher.

## Objekt- und Executable-Format

GENO1-Objekte (Header, Symboltabelle, Sektionen `.text`/`.data`, Relokationen
`ABS32`, `HI16`, `LO16`, `BR16`, `CALL20`) und GEX1-Executables (32-Byte-Header,
Code, 16-Byte-ausgerichtete Daten, FNV-1a-32-Prüfsumme) sind in `OBJECT_FORMAT.md`
spezifiziert. Entgegen einer früheren Arbeitsnotiz wird **FNV-1a-32** verwendet, nicht CRC32.
