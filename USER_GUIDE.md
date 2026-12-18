# BENUTZERHANDBUCH (GENESIS 0.1.0)

## 1. Voraussetzungen und Installation

- Python ≥ 3.10 (nur Standardbibliothek; keine `pip`-Pakete).
- Linux/macOS/Windows mit Terminal; getestet in einer Linux-Cloud-Sandbox.
- Kein Installationsschritt nötig: Repository/Ordner verwenden und aus dem
  Projektwurzelverzeichnis arbeiten. Alle Befehle sind `python3 -m genesis …` oder
  `python3 tools/…`.

## 2. Schnellstart

```bash
python3 -m genesis build                 # baut Bootloader, Kernel, Apps, build/genesis.img
python3 -m genesis boot build/genesis.img   # startet GENESIS interaktiv (TTY)
```

Nicht-interaktive Beispiele:

```bash
# Shell-Skript aus Datei oder inline (\n wird zu Zeilenumbruch)
python3 -m genesis boot build/genesis.img --input "help\nrun hello.gx\nexit\n"
python3 -m genesis boot build/genesis.img --script meine_befehle.txt

# Desktop-/3D-Demo rendern und letzten Frame als PNG speichern (dauert ~26 s bzw. ~49 s)
python3 -m genesis boot build/genesis.img --input "run desktop.gx\nexit\n" --frame build/desktop.png
python3 -m genesis boot build/genesis.img --input "run shapes.gx\nexit\n" --frame build/shapes.png
```

Im interaktiven Terminal lesen/schreiben die VM und der Host byteweise. Bei langen
Läufen ggf. `--max-steps 100000000` (Standard für `boot`) erhöhen. Für eigene Skripte
beendet `exit` die Shell; danach halted der Kernel.

## 3. Shell

Prompt `genesis> `. Befehle (Groß-/Kleinschreibung egal, Argumente durch Leerzeichen
getrennt, kein Quoting):

| Befehl | Wirkung |
|---|---|
| `help` | Befehlsübersicht |
| `echo TEXT …` | gibt den Rest der Zeile aus |
| `ls` | listet das Wurzelverzeichnis (Inode, Typ, Größe, Name) |
| `cat NAME` | gibt Textdatei (32-Bit-Wörter) aus (ohne automatisches Newline) |
| `write NAME TEXT …` | erstellt/überschreibt Textdatei im Root; Text = Rest der Zeile; Meldung `wrote N bytes` (N = 4·(Zeichen+1)) |
| `edit NAME` | liest Zeilen bis zu einer Zeile mit nur `.`, schreibt sie mit `\n`; `edit: wrote N bytes` |
| `rm NAME` | löscht Datei oder leeres Root-Verzeichnis (Verzeichnisse mit gelöschten Einträgen im Gast derzeit nicht löschbar) |
| `mkdir NAME` | erstellt Root-Verzeichnis |
| `stat NAME` | Inode, Typ, Größe, erster Block, Checksumme |
| `run NAME.gx` | prüft GEX1-Header/Grenzen/FNV, lädt App nach 0x300000, ruft `fn_main`, zeigt `[program returned N]` |
| `sh NAME` | führt Textdatei als Skript aus (ein Befehl pro Zeile, rekursiv bis Tiefe begrenzt) |
| `fsck` | prüft GFS1 im Gast (`fsck: clean` oder Fehler) |
| `history` | zeigt die letzten 5 Befehle |
| `clear` | Terminal-Clear-Sequenz |
| `sysinfo` | ISA/CPU/Speicher/FS/Disk-Infos |
| `exit` | beendet die Shell, Kernel halted normal |

Textdateien im Root: `hello.txt`, `readme.txt`, `demo.sh`, `bench.sh`; Apps:
`hello.gx, calc.gx, fib.gx, guess.gx, sort.gx, monitor.gx, desktop.gx, shapes.gx`.
Das Root-Verzeichnis hat im gebauten Image 12 Einträge und fasst 16; mehr als 4 neue
Root-Einträge schlagen fehl. Textausgaben von `cat`/`write` haben kein automatisches
Newline (Prompt schließt direkt an).

## 4. Native Apps

- `hello.gx`: Begrüßung, Rückgabe 0.
- `calc.gx`: Zeilenrechner; Eingaben wie `12 + 5`, `100 / 7`, `9 / 0` (Division durch 0
  wird gemeldet), `q` beendet; Rückgabe letztes Ergebnis?
- `fib.gx`: Fibonacci-Zahlen 0..15 und Primzahlen unter 100; Rückgabe 25.
- `guess.gx`: Zahlenspiel 1..100; bei frischem Boot (deterministischer Seed) ist die
  erste Zahl 64; Eingaben sind Zeilen.
- `sort.gx`: Sortier-/Suchdemo; Rückgabe 0.
- `monitor.gx`: Systemmonitor (Konsolenausgabe).
- `desktop.gx`: rendert einen 320×200-Desktop (ein Frame) und kehrt zurück; sichtbar
  nur über `--frame`/PNG, da die interaktive Konsole den Framebuffer nicht anzeigt.
- `shapes.gx`: rendert 6 Frames eines rotierenden Drahtgitterwürfels; sichtbar über
  `--frame build/shapes.png` (letzter Frame).

Alle Apps laufen im selben Adressraum wie der Kernel (keine Isolation); ein Trap in
einer App beendet die VM.

## 5. Host-Werkzeuge

```bash
python3 -m genesis compile apps/hello.gen -o build/hello.gex --app --asm
python3 -m genesis compile prog.gen --obj prog.geno -o prog.gex --opt 2 --emit-asm prog.asm
python3 -m genesis asm prog.asm -o prog.geno
python3 -m genesis link a.geno b.geno -o prog.gex --entry _start --load 0x10000
python3 -m genesis disasm prog.gex --info
python3 -m genesis info prog.gex          # oder prog.geno
python3 -m genesis run prog.gex --input "…" --frame out.png
python3 -m genesis profile prog.gex --json build/profile.json --top 12
python3 -m genesis debug prog.gex          # interaktiv; Befehle siehe unten
python3 -m genesis fsck build/genesis.img
python3 -m genesis mkfs --help             # new/add/add-text/mkdir/ls/cat/rm/fsck/info/makedisk
python3 -m genesis isa-doc -o build/isa.md
python3 -m genesis test --json build/test_results.json [--fast] [--pattern test_cpu.py]
python3 tools/bench.py --json build/benchmarks.json [--with-gui]
python3 tools/build.py --opt 1
```

- `compile --app` setzt Entry `fn_main` und Load `0x300000`; ohne `--app` entsteht ein
  eigenständiges Programm mit `_start`-Wrapper.
- Der Exit-Code von `genesis run prog.gex` ist der Programm-Rückgabewert (0–255); ein
  Nicht-Null-Code ist daher kein Werkzeugfehler. Bei App-GEX (`entry != load_addr`)
  setzt der Host-Loader ein `exit a0`-Trampolin, sodass die App einmal läuft.
- `--trace` gibt Ausführungsspuren aus (sehr verbose).
- Debugger-Befehle: `h` Hilfe, `b ADDR`/`bd ADDR` Breakpoint setzen/entfernen, `bl`
  listen, `w ADDR` Watchpoint, `s [N]` Schritte, `c [N]` weiterlaufen, `r` Register,
  `m ADDR [N]` Speicher, `d [ADDR [N]]` Disassembler, `st` Zustand, `stk [N]` Stack,
  `bt` Backtrace, `hist [N]` Historie, `q` beenden. Adressen dezimal oder `0x…`.

## 6. Dateien und Images

- `build/genesis.img`: bootfähiges Image (1.310.720 Byte). Layout: LBA 0 Bootloader,
  LBA 1 Kernel-Header, LBA 2..511 Kernel-Payload, LBA 512..2559 GFS1 (2048×512 B).
- GFS1-Textdateien: 32-Bit-Wörter (ein ASCII-Zeichen pro Wort, NUL-terminiert);
  Binärdateien (Apps) roh. Namen max. 23 ASCII-Zeichen, keine Schrägstriche.
- `fsck` prüft Superblock, Inodes, Bitmap, Verzeichniseinträge; es repariert nichts.
- `mkfs`-Beispiele:
  ```bash
  python3 tools/mkfs.py new fs.img
  python3 tools/mkfs.py add-text fs.img note.txt "Hallo"
  python3 tools/mkfs.py add fs.img hello.gx build/apps/hello.gx
  python3 tools/mkfs.py ls fs.img
  python3 tools/mkfs.py fsck fs.img
  python3 tools/mkfs.py makedisk build/boot.bin build/kernel.gex fs.img disk.img
  ```

## 7. Fehlersuche und bekannte Stolpersteine

- **GUI langsam:** Desktop ~26 s, Shapes ~49 s auf dem getesteten Host; `--fast`
  überspringt diese Tests.
- **`--max-steps` erreicht:** VM stoppt mit `limit` und Exit-Code 2 (`[vm] limit…`).
  Grenze erhöhen oder Endlosschleife im Gast prüfen.
- **Bootfehler:** `BOOT: kernel checksum mismatch` / `invalid kernel header` deuten auf
  ein beschädigtes Image; mit `python3 -m genesis build` neu bauen.
- **Recovery-Shell:** Bei kaputtem GFS zeigt der Kernel
  `filesystem mount failed with code 2` und startet die Recovery-Shell (`echo`, `exit`).
- **App-Eingaben:** `guess`/`calc` lesen Zeilen; bei nicht-interaktivem Lauf Eingaben
  über `--input` mit `\n` mitgeben.
- **Root voll:** 12/16 Einträge belegt; weitere Root-Dateien/Apps schlagen fehl.
- **Python-Version:** < 3.10 führt zu Syntaxfehlern (`X | None`).

Weitere Grenzen: `LIMITATIONS.md`; technische Details: `ARCHITECTURE.md`, `ABI_SPECIFICATION.md`.
