# ARCHITEKTUR

## Schichtenmodell

```
+--------------------------------------------------------------+
| Anwendungen (apps/*.gen)   desktop, shapes, monitor, ...     |  User-Modus (PID 1..7)
+--------------------------------------------------------------+
| Genesis-Standardbibliothek (lib/std.gen, lib/gfx.gen)        |  User-/Kernel-Modus
+--------------------------------------------------------------+
| OS-Kernel: kernel.gen, proc.gen, shell.gen, fs.gen           |  Kernel-Modus (PID 0)
+--------------------------------------------------------------+
| Bootloader boot.asm -> Kernel-GEX1 ab LBA 1/2                |  Gastcode
+===================== GENESIS-ISA 1.0 (32 Bit) ===============+
| GENESIS-VM: CPU-Interpreter, 4 MiB RAM, MMIO, Disk, GFX      |  Host (Python)
| Base-and-Bound-User-Fenster, Kontext-Hardware, Timer-IRQ     |
+--------------------------------------------------------------+
| Host-Werkzeuge: asm, linker, disasm, compiler, debugger,     |
| test_runner, bench, mkfs, build, CLI                         |
+--------------------------------------------------------------+
```

Der Gast ist ein **monolithischer Unikernel mit User-Mode-Erzwingung**: Kernel,
Dateisystem, Bibliotheken und Shell laufen im Kernel-Modus (Ring 0), die Shell ist
PID 0. Anwendungen werden vom Loader in getrennte 256-KiB-Slots geladen und laufen
im User-Modus auf einem virtuellen Fenster `0x00300000`–`0x0033FFFF`; die CPU
übersetzt Zugriffe in den physischen Slot (Base-and-Bound, keine MMU/Paging) und
sperrt MMIO, Kernel-RAM und privilegierte Instruktionen/CSRs. Syscalls laufen über
den Kernel-Trap-Handler; ein Timer-IRQ präemptiert User-Prozesse round-robin mit
Quantum 2000 Timer-Ticks (deterministisch Zyklen, sonst Host-Mikrosekunden). Vor jeder
Wiederverwendung eines Slots wird er vollständig genullt. Kontextblöcke (16 Wörter)
und `KSP` trennen User- und Kernel-Stack. Details: `CPU_SPECIFICATION.md`,
`KERNEL_DESIGN.md`, `ABI_SPECIFICATION.md`.

## Laufzeitmodell (VM)

- RAM: 4 MiB (`0x00000000`–`0x003FFFFF`), Little Endian, 32-Bit-Wörter.
- Bootloader wird von virtueller Firmware nach `0x1000` geladen (Sektor 0); Boot-Stack
  `0x000FF000`, Kernel-Trap-Stack `0x000E0000`.
- Kernel-GEX1: Header in LBA 1, Payload ab LBA 2, Laufadresse `0x00010000`.
- GFS1-Dateisystem: LBA 512, 2048 Blöcke à 512 Byte.
- User-Fenster: virtuell `0x00300000`–`0x0033FFFF` (256 KiB), physische Slots ab
  `0x00100000` (7 Slots à `0x40000`); Loader-Staging bei `0x00080000`.
- User-Stack: initial `0x0033FFF0` (wächst nach unten); Exit-Trampolin bei
  `0x00330000` (`movi a7,1; syscall 0`). GEX-Header-Entry zeigt auf `fn_main`.
- Slot-Hygiene: Erstnutzung auf initial genulltem RAM; vor jeder Wiederverwendung wird
  der ganze Slot (256 KiB) vor der Payload-Kopie genullt; `SCRATCH` wird bei jedem
  Prozesswechsel genullt.
- Host-Läufe von Apps: `load_executable` legt weiterhin ein `exit a0`-Trampolin bei
  `RAM-4` an und setzt `sp=RAM-16` (bestehende Host-Tests unverändert).
- MMIO: `0x10000000` Konsole, Timer, RNG, Halt; `0x10001000` Blockgerät;
  `0x10002000` Grafiksteuerung. Nur im Kernel-Modus erlaubt.
- Framebuffer: `0x20000000`, 320×200×32 Bit = 256.000 Byte; im User-Modus gemeinsam
  beschreibbar (Ausgabeoberfläche), Lesen/Schreiben über `gfx_flush`/`gfx_info`-Syscalls.
- CSRs: `STATUS`, `EPC`, `ECAUSE`, `MTVEC`, `SCRATCH`, `CYCLE`, `UBASE`, `USIZE`,
  `TIMECMP`, `KSP`, `CTXPTR`; Timer-IRQ `EXC_TIMER=12`; User-CSR-Zugriff nur auf
  `STATUS`/`SCRATCH`/`CYCLE` (lesen) bzw. `SCRATCH` (schreiben).
- Snapshots: vollständige Kopie von RAM, VRAM, Registern, CSRs, Disk, RNG-Zustand,
  Timing, Eingabepuffer. Restore setzt den Zustand exakt fort (Test vorhanden).

## Komponenten und Status

| Komponente | Dateien | Status |
|---|---|---|
| ISA-Spezifikation | `spec/isa.json`, `genesis/isa.py` | implementiert, validiert, 62 Einträge, 11 CSRs, 13 Exception-Codes, Roundtrip-Tests |
| CPU/VM | `genesis/cpu.py` | implementiert, 46 Tests; Interpreter, User-Fenster, Kontext-Hardware, Timer-IRQ, keine JIT-Optimierung |
| Assembler | `genesis/asm.py` | implementiert; Labels, Direktiven, Makros, `%include`, Pseudos, Relokationen |
| Linker | `genesis/linker.py` | implementiert; Symbole, ABS32/HI16/LO16/BR16/CALL20, Mehrdatei-Links |
| Formate | `genesis/formats.py` | GENO1 + GEX1 mit FNV-1a-32, Validierung, Fuzzing-Tests |
| Disassembler | `genesis/disasm.py` | implementiert für Objekte, Executables, Rohcode |
| Sprache/Compiler | `genesis/lang/` | implementiert (Kern): Lexer, Parser, AST, Sema, Optimizer, 3-Adress-IR/CFG, lineare Registerallokation ab O2, Stack- und IR-Codegen; Builtins `syscall`, `csrr`, `csrw`, `trap_return`, `fnptr` |
| Laufzeit/STD | `lib/std.gen`, `lib/gfx.gen` | implementiert (Teilmenge); I/O, Strings, Mathe, Sortieren/Suchen, GFX; modusabhängige Syscall-Wrapper |
| Bootloader | `os/boot.asm` | implementiert, 435 B; Header-/FNV-Prüfung, Fehlermeldungen |
| Kernel | `os/kernel.gen`, `os/fs.gen`, `os/proc.gen`, `os/shell.gen` | Unikernel mit User-Mode, PCB, Syscall-Handler, Round-Robin-Scheduler, Recovery-Shell |
| Prozessverwaltung | `os/proc.gen` | 8 PIDs (0 Kernel, 1..7 User), Zustände, Loader, Kontext, Wait/Reap, Fault-Recovery |
| Scheduler | `os/proc.gen` | Round-Robin, Quantum 2000 Timer-Ticks, Timer-Präemption, kooperatives `SYS_YIELD`, Zähler inkl. Faults |
| Dateisystem | GFS1 in `os/fs.gen` + `tools/mkfs.py` | implementiert; Superblock, Inodes, Bitmap, Verzeichnisse, fsck |
| Shell | `os/shell.gen` | implementiert (Teilmenge); 22 Befehle inkl. `run`, `spawn`, `wait`, `ps`, Skripte, Historie |
| Apps | `apps/*.gen` | 8 native Programme, laufen im User-Modus, im Boot integriert getestet |
| GUI | `lib/gfx.gen`, `apps/desktop.gen`, `apps/shapes.gen` | Framebuffer + Primitiven + 5×7-Font; Desktop-/3D-Demo über User-Mode-Syscalls |
| Debugger/Profiler | `genesis/debug.py` | implementiert; Break-/Watchpoints, Step, Historie, Backtrace, Opcode-Profil |
| Build/Test/Bench | `tools/build.py`, `tools/test_runner.py`, `tools/bench.py`, `tools/mkfs.py` | implementiert, getestet |
| Netz, PKG, IDE, DB, HDL | – | nicht implementiert, nur Entwürfe/Dokumentation |

## Build- und Boot-Ablauf

1. `tools/build.py` übersetzt `os/boot.asm` mit dem eigenen Assembler/Linker zu
   `build/boot.bin` (≤ 512 Byte).
2. Kernel (`os/kernel.gen`, Entry `_start`, inkludiert `fs.gen`/`proc.gen`) und acht Apps
   (`entry_symbol="fn_main"`, Load `0x300000`) werden mit dem Genesis-Compiler zu GEX1 gebaut.
3. `tools/mkfs.py` erzeugt ein GFS1-Image im Host und legt Textdateien, Skripte und
   Apps hinein; `fsck` muss sauber sein.
4. `build_disk_image` setzt Bootsektor (LBA 0), Kernel-Header (LBA 1), Kernel-Payload
   (ab LBA 2) und GFS1 (ab LBA 512, 2048 Blöcke) zu `build/genesis.img` (1.310.720 B) zusammen.
5. Beim Boot kopiert die virtuelle Firmware LBA 0 nach `0x1000` und startet dort.
   Der Bootloader liest Header und Payload, prüft Magie/Version/Grenzen/FNV-1a, zeigt
   sonst `BOOT: ...` und beendet mit Code 1, sonst Sprung zum Kernel-Entry.
6. Der Kernel initialisiert Konsole, hängt GFS1 ein, führt `fs_check` aus, zeigt Banner,
   initialisiert Prozessverwaltung/Trap-Handler (`proc_init`) und startet die Shell
   (bei Mountfehler die Recovery-Shell). PID 0 ist die Shell; sie gibt per `SYS_YIELD`
   ab, sobald sie auf Kinder wartet.
7. `run app.gx` prüft GEX1 im Staging-Puffer, nullt bei Wiederverwendung den ganzen
   Slot, lädt die Payload, setzt den User-Kontext und wartet; `spawn app.gx` startet
   denselben Ablauf im Hintergrund. Timer und Syscalls wechseln zwischen User-Prozessen
   und Shell.

## Abhängigkeiten

Nur Python-Standardbibliothek (`argparse`, `struct`, `json`, `hashlib`, `zlib`, `unittest`,
`pathlib`, `time`, `random`, `subprocess`, `tempfile` u. a.). Keine externen Pakete, keine
Netzwerkdienste, keine Cloud. Der Build ist auf Linux/macOS/Windows mit Python ≥ 3.10
lauffähig; getestet wurde auf Linux (Python 3, Cloud-Sandbox).
