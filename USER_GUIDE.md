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

# Desktop-/3D-Demo rendern und letzten Frame als PNG speichern (hostabhängig, ca. 0,5–1,5 min)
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
| `cat NAME …` | gibt eine oder mehrere Textdateien (32-Bit-Wörter) aus (ohne automatisches Newline) |
| `write NAME TEXT …` | erstellt/überschreibt Textdatei im Root; Text = Rest der Zeile; Meldung `wrote N bytes` (N = 4·(Zeichen+1)) |
| `touch NAME` | erstellt leere Datei im Root (`created NAME`); existiert sie bereits: `touch: file exists or failed` |
| `cp SRC DST` | kopiert Root-Datei (`copied SRC to DST`); Fehler `cp: source not found` usw. |
| `mv SRC DST` | kopiert Root-Datei nach `DST` und löscht `SRC` (`moved SRC to DST`) |
| `edit NAME` | liest Zeilen bis zu einer Zeile mit nur `.`, schreibt sie mit `\n`; `edit: wrote N bytes` |
| `rm NAME` | löscht Datei oder leeres Root-Verzeichnis (auch nach gelöschten Kind-Einträgen) |
| `mkdir NAME` | erstellt Root-Verzeichnis |
| `stat NAME` | Inode, Typ, Größe, erster Block, Checksumme |
| `run NAME.gx` | prüft GEX1-Header/Grenzen/FNV, lädt App in einen User-Slot, startet `fn_main` im User-Modus, wartet, zeigt `[program returned N]` oder `[program faulted: cause C at pc P]` |
| `spawn NAME.gx` | startet App im Hintergrund als User-Prozess (PID 1..7), meldet `spawned pid N: NAME`; ausgeführt wird sie, sobald die Shell per `wait`/`run` abgibt; 8. Prozess: `process table full` |
| `wait [PID]` | wartet auf alle Kinder oder einen PID, gibt Ergebnisse aus und reapt sie |
| `ps` | zeigt Kernel-Shell (PID 0) und User-Prozesse mit Zustand, Entry, Exit-Code, Switch-Zähler |
| `sh NAME` | führt Textdatei als Skript aus (ein Befehl pro Zeile, rekursiv bis Tiefe begrenzt) |
| `fsck` | prüft GFS1 im Gast (`fsck: clean` oder Fehler) |
| `history` | zeigt die letzten 5 Befehle |
| `clear` | Terminal-Clear-Sequenz |
| `sysinfo` | ISA/CPU/Speicher/FS/Disk-Infos, Scheduler-Quantum, Context-Switches, Timer-IRQs, Yields, Faults, User-Prozesse/Slots |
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

Alle Apps laufen im **User-Modus** in einem eigenen 256-KiB-Slot (virtuell
`0x00300000`–`0x0033FFFF`); Kernel und Shell laufen als PID 0 im Kernel-Modus. MMIO,
Kernel-RAM und fremde Slots sind für Apps gesperrt (Base-and-Bound, `EXC_PRIVILEGE`).
Ein Fault in einer App beendet nur diesen Prozess; die Shell läuft weiter und zeigt
`[program faulted: cause C at pc P]`. Vor jeder Wiederverwendung eines Slots nullt der
Kernel den gesamten 256-KiB-Slot; `SCRATCH` wird bei jedem Prozesswechsel genullt.

Beispiele:

```
spawn fib.gx
spawn fib.gx
ps
wait
sysinfo
exit
```

Der Scheduler ist Prioritäts-Round-Robin mit drei Stufen (0 hoch, 1 normal, 2 niedrig) und
Quantum 1000/2000/4000 Timer-Ticks (deterministisch Zyklen, sonst Host-Mikrosekunden)
sowie Timer-Präemption; zusätzlich gibt `SYS_YIELD` freiwillig ab. Maximal 7 User-Prozesse laufen gleichzeitig; die Shell selbst ist PID 0, läuft mit
Interrupts aus und gibt per `SYS_YIELD` ab, während sie auf Kinder wartet. User-Apps
können GFS1-Dateien über `sys_open/sys_read/sys_write/sys_close` (Wortdateien, fds
`3..6`, ein Writer global) lesen/schreiben und einen Bump-Heap (`heap_init`,
`heap_alloc` auf `SYS_BRK`) nutzen. Es gibt noch keine Signale/Kill, keine
Threads und kein Paging (siehe `ABI_SPECIFICATION.md`, `LIMITATIONS.md`). Weitere
Shell-Befehle: `prio <pid> <0..2>` (0 hoch, 1 normal, 2 niedrig; Quantum 1000/2000/4000
Timer-Ticks), `limit <pid> <n>` (höchstens n Timer-Quanten, 0 = aus; danach Timeout mit
Exit 124). User-Apps haben eine FIFO-IPC-Warteschlange (bis 4 Nachrichten à 32 Wörter;
`sys_send`/`sys_recv` nicht blockierend, `sys_recv_wait` blockierend), Signale
(`sys_kill`/Shell `kill <pid> [sig]`, Signale 1..31, Exit `128+sig`, Meldung
`[program killed by signal N]`) sowie `sys_setprio`/`sys_getprio`.
Shell-Werkzeuge: `wc`, `head`, `tail`, `grep [-n|-c|-v]`, `calc`, `sleep <ticks>`,
Mehrfach-Argumente für `rm` und `touch`.
Der Heap hat `heap_alloc` und `heap_free` (8-Byte-Header, First-Fit-Frei-Liste,
Nutzbytes werden bei jeder Zuteilung genullt; keine Koaleszenz/`realloc`).

## 5. Host-Werkzeuge

```bash
python3 -m genesis compile apps/hello.gen -o build/hello.gex --app --asm
python3 -m genesis compile prog.gen --obj prog.geno -o prog.gex --opt 2 --emit-asm prog.asm
python3 -m genesis compile prog.gen -o prog.gex --opt 3 --backend ir   # auto|stack|ir
python3 -m genesis asm prog.asm -o prog.geno
python3 -m genesis link a.geno b.geno -o prog.gex --entry _start --load 0x10000
python3 -m genesis disasm prog.gex --info
python3 -m genesis info prog.gex          # GEX1/GENO1; auch GFS1- und Disk-Images
python3 -m genesis run prog.gex --input "…" --frame out.png
python3 -m genesis profile prog.gex --json build/profile.json --top 12
python3 -m genesis debug prog.gex          # interaktiv; Befehle siehe unten
python3 -m genesis fsck build/genesis.img
python3 -m genesis mkfs --help             # new/add/add-text/mkdir/ls/cat/rm/fsck/info/makedisk
python3 -m genesis isa-doc -o build/isa.md
python3 -m genesis test --json build/test_results.json [--fast] [--pattern test_cpu.py] [--list] [--no-build] [--failfast]
python3 tools/bench.py --json build/benchmarks.json [--with-gui]
python3 tools/bench.py --ir-only --ir-opt 3 --ir-json build/ir_o3.json   # O2/O3-Vergleich, siehe BENCHMARKS.md
python3 tools/build.py --opt 1
```

- `compile --app` setzt Entry `fn_main` und Load `0x300000`; ohne `--app` entsteht ein
  eigenständiges Programm mit `_start`-Wrapper. `--backend auto` wählt ab `--opt 2`
  das IR-Backend, `stack` erzwingt das Stack-Backend, `ir` das IR-Backend; `--opt 3`
  aktiviert zusätzlich die IR-Optimierer-Pässe (Ausgabe enthält `backend=…`, `opt=…`,
  bei O3 `ir_opt_…`-Zähler).
- Der Exit-Code von `genesis run prog.gex` ist der Programm-Rückgabewert (0–255); ein
  Nicht-Null-Code ist daher kein Werkzeugfehler. Bei App-GEX (`entry != load_addr`)
  setzt der Host-Loader ein `exit a0`-Trampolin, sodass die App einmal läuft.
- `info` erkennt GEX1/GENO1, rohe GFS1-Images und Disk-Images (Bootloader+Kernel+GFS1
  ab LBA 512) und gibt bei Dateisystemen einen `genesis fsck`-Hinweis aus.
- `test` reicht `--list` (nur Tests auflisten, ohne Build/Ausführung), `--no-build`
  (kein Auto-Rebuild) und `--failfast` (Stopp beim ersten Fehler) an den Runner durch.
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
- `fsck` prüft Superblock, Inodes, Bitmap und Verzeichniseinträge; zusätzlich
  überlappende Block-Extents, doppelte Namen, Kind-Widersprüche zwischen Eintrag und
  Inode sowie ungültige Inode-Referenzen. Es repariert nichts.
- `test`-Optionen: `--fast` überspringt die beiden langen GUI/3D-Tests, `--pattern`
  wählt Testmodule, `--json` schreibt den Bericht.

### Exit-Codes der CLI

| Befehl | 0 | 1 | 2 |
|---|---|---|---|
| `compile`, `asm`, `link`, `disasm`, `info`, `debug`, `mkfs` | Erfolg | Fehler (z. B. Compile-/Link-/Formatfehler, Datei fehlt) | Argparse-Fehler |
| `run`, `boot` | Programm-Exit-Code (bei `boot` normal 0) | Trap/Fault oder Lade-/Bootfehler | Step-Limit/kein Exit |
| `profile` | kein Fault | Fault | – |
| `fsck` | `fsck: clean` | Fehler gefunden | – |
| `test` | alle Tests grün | Testfehler | Argparse-Fehler |

Die CLI-Handler melden fehlende/unlesbare Dateien und Format-/Compile-/Link-/Fsck-
Fehler auf stderr ohne Traceback (Exit 1); `info` behandelt auch abgeschnittene
GFS-Superblöcke sauber. `run` gibt den Programm-Exit-Code 0–255 zurück (ein Wert
ungleich 0 ist also kein Werkzeugfehler). Strg+C beendet die CLI mit 130.
- `mkfs`-Beispiele:
  ```bash
  python3 -m genesis mkfs new fs.img
  python3 -m genesis mkfs add-text fs.img "Hallo" note.txt
  python3 -m genesis mkfs add fs.img build/apps/hello.gx hello.gx
  python3 -m genesis mkfs ls fs.img
  python3 -m genesis mkfs fsck fs.img
  python3 -m genesis mkfs makedisk --boot build/boot.bin --kernel build/kernel.gex --fs fs.img --output disk.img
  ```

## 7. Fehlersuche und bekannte Stolpersteine

- **GUI langsam:** Desktop/Shapes dauern auf dem getesteten Host ca. 0,5–1,5 min
  (User-Mode + Timerprüfung); `--fast` überspringt diese Tests.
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
