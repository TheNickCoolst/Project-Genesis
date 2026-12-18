# ARCHITEKTUR

## Schichtenmodell

```
+--------------------------------------------------------------+
| Anwendungen (apps/*.gen)   desktop, shapes, monitor, ...     |  Gastcode
+--------------------------------------------------------------+
| Genesis-Standardbibliothek (lib/std.gen, lib/gfx.gen)        |  Gastcode
+--------------------------------------------------------------+
| OS-Unikernel: kernel.gen, shell.gen, fs.gen (Ring 0)         |  Gastcode
+--------------------------------------------------------------+
| Bootloader boot.asm -> Kernel-GEX1 ab LBA 1/2                |  Gastcode
+===================== GENESIS-ISA 1.0 (32 Bit) ===============+
| GENESIS-VM: CPU-Interpreter, 4 MiB RAM, MMIO, Disk, GFX      |  Host (Python)
+--------------------------------------------------------------+
| Host-Werkzeuge: asm, linker, disasm, compiler, debugger,     |
| test_runner, bench, mkfs, build, CLI                         |
+--------------------------------------------------------------+
```

Der Gast ist ein **Unikernel**: Kernel, Dateisystem, Bibliotheken, Shell und Apps liegen im
selben Adressraum. Apps werden kooperativ von der Shell geladen und über `call_ptr`
aufgerufen. Es gibt Benutzer-/Kernelmodus-Bits im CPU-Statusregister, aber keine
Adressraumisolierung, keine MMU und keinen Scheduler.

## Laufzeitmodell (VM)

- RAM: 4 MiB (`0x00000000`–`0x003FFFFF`), Little Endian, 32-Bit-Wörter.
- Bootloader wird von virtueller Firmware nach `0x1000` geladen (Sektor 0).
- Kernel-GEX1: Header in LBA 1, Payload ab LBA 2, Laufadresse `0x00010000`.
- GFS1-Dateisystem: LBA 512, 2048 Blöcke à 512 Byte.
- Apps: Laufadresse `0x00300000`; GEX-Header-Entry zeigt auf `fn_main`.
- Stack: beginnt bei `0x003FFFF0` und wächst nach unten; oberstes Wort (`0x003FFFFC`)
  dient als `exit a0`-Trampolin für App-Hostläufe.
- MMIO: `0x10000000` Konsole, Timer, RNG, Halt; `0x10001000` Blockgerät;
  `0x10002000` Grafiksteuerung.
- Framebuffer: `0x20000000`, 320×200×32 Bit = 256.000 Byte.
- Snapshots: vollständige Kopie von RAM, VRAM, Registern, CSRs, Disk, RNG-Zustand,
  Timing, Eingabepuffer. Restore setzt den Zustand exakt fort (Test vorhanden).

## Komponenten und Status

| Komponente | Dateien | Status |
|---|---|---|
| ISA-Spezifikation | `spec/isa.json`, `genesis/isa.py` | implementiert, validiert, 62 Einträge, Roundtrip-Tests |
| CPU/VM | `genesis/cpu.py` | implementiert, 39 Tests; Interpreter, keine JIT/Optimierung |
| Assembler | `genesis/asm.py` | implementiert; Labels, Direktiven, Makros, `%include`, Pseudos, Relokationen |
| Linker | `genesis/linker.py` | implementiert; Symbole, ABS32/HI16/LO16/BR16/CALL20, Mehrdatei-Links |
| Formate | `genesis/formats.py` | GENO1 + GEX1 mit FNV-1a-32, Validierung, Fuzzing-Tests |
| Disassembler | `genesis/disasm.py` | implementiert für Objekte, Executables, Rohcode |
| Sprache/Compiler | `genesis/lang/` | implementiert (Kern): Lexer, Parser, AST, Sema, Optimizer, Codegen |
| Laufzeit/STD | `lib/std.gen`, `lib/gfx.gen` | implementiert (Teilmenge); I/O, Strings, Mathe, Sortieren/Suchen, GFX |
| Bootloader | `os/boot.asm` | implementiert, 435 B; Header-/FNV-Prüfung, Fehlermeldungen |
| Kernel | `os/kernel.gen`, `os/fs.gen`, `os/shell.gen` | implementiert als Unikernel mit Recovery-Shell |
| Dateisystem | GFS1 in `os/fs.gen` + `tools/mkfs.py` | implementiert; Superblock, Inodes, Bitmap, Verzeichnisse, fsck |
| Shell | `os/shell.gen` | implementiert (Teilmenge); 15 Befehle, Skripte, Historie |
| Apps | `apps/*.gen` | 8 native Programme, im Boot integriert getestet |
| GUI | `lib/gfx.gen`, `apps/desktop.gen`, `apps/shapes.gen` | Framebuffer + Primitiven + 5×7-Font; Desktop-/3D-Demo |
| Debugger/Profiler | `genesis/debug.py` | implementiert; Break-/Watchpoints, Step, Historie, Backtrace, Opcode-Profil |
| Build/Test/Bench | `tools/build.py`, `tools/test_runner.py`, `tools/bench.py`, `tools/mkfs.py` | implementiert, getestet |
| Netz, PKG, IDE, DB, HDL | – | nicht implementiert, nur Entwürfe/Dokumentation |

## Build- und Boot-Ablauf

1. `tools/build.py` übersetzt `os/boot.asm` mit dem eigenen Assembler/Linker zu
   `build/boot.bin` (≤ 512 Byte).
2. Kernel (`os/kernel.gen`, Entry `_start`) und acht Apps (`entry_symbol="fn_main"`,
   Load `0x300000`) werden mit dem Genesis-Compiler zu GEX1 gebaut.
3. `tools/mkfs.py` erzeugt ein GFS1-Image im Host und legt Textdateien, Skripte und
   Apps hinein; `fsck` muss sauber sein.
4. `build_disk_image` setzt Bootsektor (LBA 0), Kernel-Header (LBA 1), Kernel-Payload
   (ab LBA 2) und GFS1 (ab LBA 512, 2048 Blöcke) zu `build/genesis.img` (1.310.720 B) zusammen.
5. Beim Boot kopiert die virtuelle Firmware LBA 0 nach `0x1000` und startet dort.
   Der Bootloader liest Header und Payload, prüft Magie/Version/Grenzen/FNV-1a, zeigt
   sonst `BOOT: ...` und beendet mit Code 1, sonst Sprung zum Kernel-Entry.
6. Der Kernel initialisiert Konsole, hängt GFS1 ein, führt `fs_check` aus, zeigt Banner,
   startet die Shell (bei Mountfehler die Recovery-Shell).
7. `run app.gx` in der Shell liest die Datei, prüft GEX1-Header/Grenzen/FNV, lädt den
   Code nach `0x300000` und ruft den Entry mit `call_ptr` auf.

## Abhängigkeiten

Nur Python-Standardbibliothek (`argparse`, `struct`, `json`, `hashlib`, `zlib`, `unittest`,
`pathlib`, `time`, `random`, `subprocess`, `tempfile` u. a.). Keine externen Pakete, keine
Netzwerkdienste, keine Cloud. Der Build ist auf Linux/macOS/Windows mit Python ≥ 3.10
lauffähig; getestet wurde auf Linux (Python 3, Cloud-Sandbox).
