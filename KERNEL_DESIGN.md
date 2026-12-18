# KERNEL-DESIGN (GENESIS-KERNEL 0.1, Unikernel)

## Architekturwahl

Verglichen wurden monolithische, Mikro-, Hybrid-, modulare und capability-basierte
Kernel (siehe `RESEARCH.md`). Für den ersten funktionierenden Stand wurde ein
**Unikernel** gewählt: Kernel, GFS1-Treiber, Standardbibliothek, Shell und Apps laufen
im selben Adressraum (Ring 0), Apps werden kooperativ von der Shell geladen und
aufgerufen. Das minimiert Komplexität (keine MMU, kein Kontextwechsel, keine
User-Copy-Pfade) und macht Boot + Shell + Persistenz früh testbar. Der Preis ist
fehlende Isolation und fehlendes Scheduling; das ist bewusst als technische Schuld
dokumentiert.

## Boot-Schnittstelle

- Stage-1-Bootloader `os/boot.asm` (435 Byte, Limit 512) liegt in LBA 0 und wird von der
  VM-Firmware nach `0x1000` geladen.
- Bootloader liest den GEX1-Header aus LBA 1 (32 Byte), prüft Magie `GEX1`, Version 1,
  Grenzen (`code_size`, `data_size`, Ausrichtung, Entry im Code) und lädt die Payload
  ab LBA 2 nach `load_addr = 0x00010000`. Die FNV-1a-32-Prüfsumme über die Payload wird
  byteweise im Gast nachgerechnet. Fehlerfälle: `BOOT: disk I/O error`,
  `BOOT: invalid kernel header`, `BOOT: kernel checksum mismatch`, danach `halt 1`.
- Bei Erfolg springt der Bootloader zum Entry des Kernels. Boot-Parameter werden nicht
  übergeben (kein Boot-Protokoll/Commandline); der Kernel kennt die feste Diskgeometrie.
- Eine Wiederherstellung durch den Bootloader selbst gibt es nicht; der Kernel bietet
  bei fehlgeschlagenem Dateisystem-Mount eine Recovery-Shell an.

## Kernelinitialisierung (`os/kernel.gen`)

1. `_start` setzt Stack/Frame und ruft `main`.
2. Bannerausgabe (`GENESIS-OS 0.1.0 ...`) und Bootmeldung.
3. `fs_mount()` liest den GFS1-Superblock ab LBA 512, prüft Magie/Version/Checksumme.
4. `fs_check()` prüft die Integrität und gibt `fsck: files=… dirs=… blocks=… errors=…`
   sowie `fsck: clean` bzw. Fehler aus.
5. Bei Mount-/Checkfehler: Meldung `filesystem mount failed with code N`,
   Start der **Recovery-Shell** (eingeschränkter Modus mit `echo`, `exit`; Test deckt
   kaputte GFS-Magie ab).
6. Sonst `shell_run()`: Prompt `genesis> `, Zeilen lesen, Befehle ausführen.
7. Nach `exit`: `shell exited.`, `KERNEL: halted normally.`, Rückkehr zum Bootloader,
   `halt 0`.

## Shell (`os/shell.gen`, Gastcode)

Implementierte Befehle (15): `help`, `echo`, `ls`, `cat`, `write`, `edit`, `rm`, `mkdir`,
`stat`, `run`, `sh`, `fsck`, `history`, `clear`, `sysinfo`, `exit` (16 inkl. exit).
- `run NAME`: liest Datei aus GFS1, prüft GEX1-Header, Laufadresse, Größe, Entry und
  FNV-1a-32, lädt Code/Daten nach `0x300000`, ruft Entry per `call_ptr` auf, gibt
  `[program returned N]` aus. Genau dieses kooperative Modell nutzt die App-ABI.
- `sh NAME`: führt eine Textdatei zeilenweise als Shell-Skript aus (`demo.sh`).
- `edit NAME`: liest Zeilen bis zu einer einzeligen `.`-Zeile, schreibt 32-Bit-Zeichenwörter.
- `history`: speichert die letzten 5 Befehle (Ringpuffer im RAM, nicht persistent).
- Textdateien werden als NUL-terminierte 32-Bit-Wörter gespeichert; `write`-Daten
  erhalten kein automatisches Zeilenende.

**Nicht implementiert:** Umgebungsvariablen, Ein-/Ausgabeumleitung, Pipes, Autovervoll-
ständigung, Hintergrundprozesse, Wildcards, Quoting über einfache Leerzeichen-Trennung
hinaus, separate Systemprogramme (`ls`, `cat` usw. sind Shell-eingebaute Funktionen,
keine eigenständigen Binärprogramme), native Texteditor-Anwendung außer `edit`-Befehl.

## Kernel-Dienste und Geräte

- **Geräte:** Konsole (MMIO TX/RX), Timer, RNG, Blockgerät (LBA-basiert), Grafik-Framebuffer.
  Treiber sind direkte MMIO-Wrapper in `lib/std.gen`/`lib/gfx.gen` (keine Treiber-
  schnittstelle, kein Gerätebaum, keine Erkennung/Enumeration).
- **Dateisystem:** `os/fs.gen`, siehe `FILESYSTEM_SPECIFICATION.md`.
- **Kernel-Logging/Diagnose:** Direkte Konsolenausgabe; `sysinfo` zeigt ISA, 32-Bit-CPU,
  Specs, Speichergröße, Cyclen usw. Kein Logger-Puffer.
- **Ausnahmen:** Die CPU kennt Traps/CSRs (`MTVEC`); der Gastkernel installiert keinen
  Trap-Handler, sondern nutzt die Host-Behandlung (Fault beendet die VM mit Code 128+cause).
  Die Shell prüft App-Header selbst; Laufzeitfehler in Apps (z. B. Bounds-Trap) beenden
  die VM statt in die Shell zurückzukehren.
- **Systemaufrufe:** ISA hat `syscall`/`ecall`, aber es gibt keine Syscall-Tabelle des
  Kernels und keine User-Programme, die sie nutzen; alle Gastprogramme laufen im selben
  Modus und greifen direkt auf MMIO zu.
- **Speicherverwaltung:** Fester Stack `0x3FFFF0`, keine Allokation im Kernel außer
  statischen Buffern und Stack. Kein Heap, kein Paging, kein Buddy/Slab, keine Freigabe.

## Nicht implementiert (Anforderungen aus Abschnitt 16–18)

Prozess-/Threadverwaltung, Prozesszustände, PIDs, Kontextwechsel, Scheduler (FCFS,
Round Robin, Priority, MLFQ, Fair, Deadline), Prioritäten, Zeitlimits, Ressourcenlimits,
Interprozesskommunikation, Nachrichtenwarteschlangen, Signale, Synchronisationsprimitive,
Kernelobjekte, Capability-Rechte, Geräteschnittstellen, User/Kernel-Isolation,
Prozessisolierung, MMU/Paging, Copy-on-Write, echte User-Mode-Ausführung von Apps.
Entsprechende Entwürfe und Priorisierung stehen in `TECHNICAL_DEBT.md`, `ROADMAP.md`
und `NEXT_STEPS.md`.

## Tests

`tests/test_boot.py` (9 Tests inkl. GUI): kompletter Boot, fsck, Shell-Befehle,
Persistenzprüfung mit Host-`extract_fs`, Skripte, Edit, App-Suite (`guess`, `calc`,
`fib`, `sort`, `monitor`), Bootloader-Fehlerfälle, Recovery-Shell, Snapshot-Resume,
Host-App-Trampolin, Desktop-Frame, 3D-Frames. Zusätzlich manuell beobachtete Boots im
Rahmen der Entwicklung; keine versteckten Erfolge.
