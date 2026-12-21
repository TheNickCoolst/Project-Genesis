# 100-Ideen-Sprint (Start 21.12.2026)

Diese Datei verfolgt 100 ausgewählte offene Ideen aus `IDEAS_500.md`.
Jede Idee bekommt einen eigenen PR pro Commit; die Cloud-CI (`CI`) testet jeden PR
mit der vollständigen Suite. Erste drei Ideen sind umgesetzt, der Rest ist offen.

| # | Idee | Bereich | Status |
|---:|---|---|---|
| 1 | 403 `genesis test --filter` | CLI | umgesetzt 21.12.2026 |
| 2 | 407 `genesis doctor` | CLI | umgesetzt 21.12.2026 |
| 3 | 408 `genesis stats` | CLI | umgesetzt 21.12.2026 |
| 4 | 406 `genesis clean` | CLI | umgesetzt 21.12.2026 |
| 5 | 410 `genesis trace` | CLI | umgesetzt 21.12.2026 |
| 6 | 412 `genesis new app` | CLI | umgesetzt 21.12.2026 |
| 7 | 414 Watch-Mode | CLI | offen |
| 8 | 415 Farbige Ausgabe | CLI | offen |
| 9 | 416 JSON-Ausgabe für weitere Befehle | CLI | umgesetzt 21.12.2026 (`compile --json`) |
| 10 | 420 Hilfeseite erweitern | CLI | umgesetzt 21.12.2026 |
| 11 | 244 Fuzz für den Parser | Tests | erledigt (Bestand, 21.12.2026 geprüft) |
| 12 | 245 Fuzz für Optimierungen | Tests | umgesetzt 21.12.2026 |
| 13 | 247 Fuzz für Syscall-Nummern | Tests | offen |
| 14 | 248 Fuzz für Dateisystem-Bilder | Tests | umgesetzt 21.12.2026 |
| 15 | 251 Regressionstest-Liste | Tests | umgesetzt 21.12.2026 |
| 16 | 252 Benchmark als Test | Tests | offen |
| 17 | 257 Timeout pro Test | Tests | umgesetzt 21.12.2026 |
| 18 | 260 Fault-Injection für Diskfehler | Tests | offen |
| 19 | 440 Doku-Test im CI | Tests | erledigt (Cloud-CI, 21.12.2026) |
| 20 | 459 Bench-Suite erweitern | Tests | offen |
| 21 | 7 `date` | Shell/Text | offen |
| 22 | 18 Wildcards `*` und `?` | Shell/Text | offen |
| 23 | 23 `seek`/`tell` für Dateien | Shell/Text | offen |
| 24 | 122 `sed` minimal | Shell/Text | offen |
| 25 | 123 `cut` | Shell/Text | offen |
| 26 | 124 `tr` | Shell/Text | offen |
| 27 | 125 `find` | Shell/Text | offen |
| 28 | 127 `hexdump` | Shell/Text | offen |
| 29 | 137 `tee` | Shell/Text | offen |
| 30 | 139 `banner` | Shell/Text | offen |
| 31 | 26 Symbolische Links | Dateisystem | offen |
| 32 | 27 Dateirechte `rwx` | Dateisystem | offen |
| 33 | 28 Besitzer und Gruppen | Dateisystem | offen |
| 34 | 29 Zeitstempel pro Inode | Dateisystem | offen |
| 35 | 33 Anhängen an Dateien | Dateisystem | offen |
| 36 | 34 Mehrere Datenblöcke pro Löschen | Dateisystem | offen |
| 37 | 37 Lange Dateinamen | Dateisystem | offen |
| 38 | 38 Groß/klein-Empfindlichkeit | Dateisystem | offen |
| 39 | 39 Quota pro Verzeichnis | Dateisystem | offen |
| 40 | 40 Datei-Versionen | Dateisystem | offen |
| 41 | 44 Prioritätsvererbung | Prozesse | offen |
| 42 | 47 Job-Control `jobs`/`fg`/`bg` | Prozesse | offen |
| 43 | 48 `SIGSTOP` | Prozesse | offen |
| 44 | 49 `SIGCONT` | Prozesse | offen |
| 45 | 53 CPU-Zeit pro Prozess | Prozesse | offen |
| 46 | 56 Prozessname im PCB | Prozesse | offen |
| 47 | 58 Kernel-Threads | Prozesse | offen |
| 48 | 59 Leerlaufprozess | Prozesse | offen |
| 49 | 66 `STAT`-Syscall | Syscalls | offen |
| 50 | 67 `SEEK`-Syscall | Syscalls | offen |
| 51 | 68 `TELL`-Syscall | Syscalls | offen |
| 52 | 69 `DUP` | Syscalls | offen |
| 53 | 70 `DUP2` | Syscalls | offen |
| 54 | 71 `PIPE` | Syscalls | offen |
| 55 | 72 `POLL` | Syscalls | offen |
| 56 | 74 `GETCWD`/`CHDIR` | Syscalls | offen |
| 57 | 75 `READDIR` | Syscalls | offen |
| 58 | 80 `GETRANDOM` | Syscalls | offen |
| 59 | 101 Signal-Handler per `sigaction` | Signale/IPC | offen |
| 60 | 115 Timeout für `RECV_WAIT` | Signale/IPC | offen |
| 61 | 83 `realloc` | Heap | offen |
| 62 | 85 Alignment-Parameter | Heap | offen |
| 63 | 86 Größenklassen (Slab) | Heap | offen |
| 64 | 87 Debug-Magic im Header | Heap | offen |
| 65 | 88 Use-after-free-Erkennung | Heap | offen |
| 66 | 90 Heap-Check-Befehl | Heap | offen |
| 67 | 93 Shared Memory | Heap | offen |
| 68 | 95 Demand Paging | Heap | offen |
| 69 | 99 Heap-Limit pro Prozess | Heap | offen |
| 70 | 100 Speicherbericht pro Prozess | Heap | offen |
| 71 | 141 Lexer-Fehler mit Zeile/Spalte | Sprache | offen |
| 72 | 142 Parser-Fehler mit Quellzeile | Sprache | offen |
| 73 | 151 `switch` | Sprache | offen |
| 74 | 152 `do-while` | Sprache | offen |
| 75 | 153 `for-in` | Sprache | offen |
| 76 | 161 `byte`-Typ | Sprache | offen |
| 77 | 163 `const`-Ausdrücke | Sprache | offen |
| 78 | 169 `match`-Ausdruck | Sprache | offen |
| 79 | 173 Array-Literale | Sprache | offen |
| 80 | 179 Labels und `goto` | Sprache | offen |
| 81 | 221 Disassembler mit Labels | Toolchain | erledigt (Bestand, 21.12.2026 geprüft) |
| 82 | 225 Symtab-Export | Toolchain | umgesetzt 21.12.2026 |
| 83 | 226 `objdump` | Toolchain | umgesetzt 21.12.2026 |
| 84 | 231 Map-Datei | Toolchain | offen |
| 85 | 232 Compiler-Zeitmessung | Toolchain | umgesetzt 21.12.2026 |
| 86 | 233 Größenreport pro Funktion | Toolchain | offen |
| 87 | 234 `strip` für Symbole | Toolchain | offen |
| 88 | 238 Hex-Patch im Debugger | Toolchain | umgesetzt 21.12.2026 |
| 89 | 240 Profiler mit Hotspots | Toolchain | umgesetzt 21.12.2026 |
| 90 | 199 IR-Dump mit Nummern | Toolchain | offen |
| 91 | 266 Panic-Screen mit Code | Kernel | offen |
| 92 | 267 Kernel-Log-Ringpuffer | Kernel | offen |
| 93 | 269 Selbsttest beim Start | Kernel | offen |
| 94 | 279 Shutdown-Syscall | Kernel | offen |
| 95 | 280 Reboot-Syscall | Kernel | offen |
| 96 | 288 Syscall-Whitelist pro App | Sicherheit | offen |
| 97 | 289 Audit-Log für Syscalls | Sicherheit | offen |
| 98 | 296 Fault-Zähler pro Prozess | Sicherheit | offen |
| 99 | 302 Mauszeiger zeichnen | Grafik | offen |
| 100 | 304 Tastatur-Ereignisse | Grafik | offen |

## Fortschritt

- 20/100 erledigt (Ideen 403, 407, 408, 406, 410, 412, 232, 420, 244, 251, 257, 440,
  416, 245, 248, 225, 226, 221, 238, 240).
- Sprint-Start: Cloud-CI führt die vollständige Testsuite bei jedem PR/Push aus
  (PR #47).
- Nächste Schritte: CLI (414 Watch-Mode, 415 Farbausgabe), Toolchain (233
  Größenreport pro Funktion) und die offenen Sprache-/Shell-/Kernel-Ideen.
