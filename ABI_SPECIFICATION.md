# ABI-SPEZIFIKATION (GENESIS-ABI 0.1)

## Registerkonvention

| Register | Nr. | Rolle | Callee-saved |
|---|---|---|---|
| `zero` | 0 | konstante Null | – |
| `a0`–`a7` | 1–8 | Argumente, `a0` Rückgabewert | nein |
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
- Der Stack beginnt bei `0x003FFFF0`; der Bereich oberhalb ist für das Host-Trampolin
  (`exit a0` bei `0x003FFFFC`) reserviert.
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
2. **App (`entry_symbol="fn_main"`, Load `0x300000`):** Der GEX1-Header-Entry zeigt auf
   `fn_main`. Die Shell lädt die Datei und ruft `fn_main` per `call_ptr` auf; `call_ptr`
   setzt `lr` auf die Rückkehradresse in der Shell. Die App kehrt mit `ret` zurück,
   Rückgabewert in `a0`; die Shell zeigt `[program returned N]`.
   Für **Host-Läufe** (CLI `run`, Profiler, Debugger) legt `Machine.load_executable`
   bei `entry != load_addr` ein `exit a0`-Trampolin bei `RAM-4` an und setzt `lr` darauf,
   sodass `ret` die Maschine mit dem Rückgabewert beendet (kein NOP-Slide).
   Der Wrapper `_start` bleibt im Code, wird aber vom App-Entry nicht durchlaufen.

## Speicherlayout (Apps/Kernel)

| Bereich | Adresse | Verwendung |
|---|---|---|
| Bootloader | `0x00001000` | LBA 0, 512 B |
| Kernel | `0x00010000` | GEX1-Code + Daten, Stack ab `0x3FFFF0` |
| freier RAM | dazwischen | – |
| Apps | `0x00300000` | Code/Daten der geladenen App; Stack gemeinsam bei `0x3FFFF0` |
| Trampolin | `0x003FFFFC` | `exit a0` für App-Hostläufe |
| MMIO | `0x10000000` | Konsole, Timer, RNG, Block, GFX |
| Framebuffer | `0x20000000` | 320×200×32 Bit |

Kernel und App teilen sich Stack und Adressraum; eine App kann den Kernel-Speicher
überschreiben (keine Isolation, siehe `SECURITY_MODEL.md`).

## Low-Level-Funktionen und inline Sequenzen

- `call_ptr(ptr)` → `jalr lr, rs1, 0` (Rückkehr über `lr`).
- `exit(code)` → `exit a0`.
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
- Ausnahmebehandlung: siehe `CPU_SPECIFICATION.md` (CSRs, Trap-Codes).

## Versionsstabilität

ABI 0.1 ist experimentell; es gibt keine Stabilitätsgarantie. Änderungen an
Registerrollen, Stack-Layout oder Entry-Konvention erfordern Neuübersetzung aller
Gastartefakte mit `tools/build.py`. Das Executable-Format trägt `version = 1`;
Loader und Bootloader lehnen andere Versionen ab.
