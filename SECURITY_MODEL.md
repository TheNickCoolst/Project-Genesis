# SICHERHEITSMODELL

## Bedrohungsmodell (Ist-Zustand)

GENESIS ist derzeit ein **Einzelbenutzer-, Ein-Prozess-Demo-System**. Das Sicherheitsmodell
schützt den **Host** vor fehlerhaften Gastprogrammen und erkennt versehentliche
Korruption von Dateien/Images. Es schützt **nicht** vor bösartigem Gastcode innerhalb
der Gastmaschine, weil es keine Prozessisolation gibt.

## Umgesetzte Maßnahmen

| Bereich | Maßnahme | Beleg |
|---|---|---|
| Host-Isolation | Gastcode läuft nur im Python-Interpreter; Speicherzugriffe gehen ausschließlich auf RAM (4 MiB), VRAM, MMIO und das Disk-Bytearray. Kein Host-Dateizugriff, kein Socket, kein `eval`/Shell-Aufruf aus Gastcode. | `genesis/cpu.py`; gesamter Gastcode |
| Eingabevalidierung | GEX1/GENO1-Parser prüfen Magie, Version, Größen, Ausrichtung, Entry im Code, Datenadresse, exakte Payload-Länge, Prüfsumme, Sektions-/Symbol-/Relokationsgrenzen, keine Trailing-Bytes. | `genesis/formats.py`, Tests + Fuzzing |
| Loader-Grenzen | `Machine.load_executable` prüft Code/Daten gegen RAM-Grenzen; Bootloader/SHELL prüfen GEX1-Header/Grenzen/FNV vor dem Laden. | `cpu.py`, `os/boot.asm`, `os/shell.gen` |
| Speichersicherheit Sprache | Laufzeit-Bounds-Checks auf alle Array-Indizes (`bgeu` → `ebreak 0xBA`); ungetestete Rohezugriffe nur über explizite Low-Level-Builtins. | `codegen.py`, `tests/test_lang.py` |
| CPU-Traps | Ungültige Opcodes, Misalignment, Zugriffe außerhalb des Adressraums, Division durch 0, User-MMIO-Zugriff und Syscalls führen zu definierten Traps (Codes 0–11) statt zu undefiniertem Verhalten. | `cpu.py`, `tests/test_cpu.py` |
| Integrität | FNV-1a-32 erkennt versehentliche Bitfehler in Kernel/Apps (Bootloader, Shell, Host-Loader). **Keine kryptografische Signatur** – bewusst kein Authentizitätsschutz. | `formats.py`, `boot.asm`, Tests |
| Bootloader | Prüft Kernel-Header und -Prüfsumme; bricht mit klaren Meldungen und Exit 1 ab. | `tests/test_boot.py` |
| Dateisystem | `fsck` erkennt korrupte Superblocks, Inode-Checksummen, Bitmap-Inkonsistenzen, ungültige Verzeichniseinträge; fehlerhafte Images werden abgelehnt; `fsck` im Gastboot. | `tests/test_fs.py`, `tests/test_boot.py` |
| Compilerdiagnose | Fehler mit Datei/Zeile/Spalte/Hinweis; Fuzzing mutierter Quellen und Token-Folgen wirft nur `CompileError`, keine Python-Exceptions. | `tests/test_lang.py` |
| Determinismus | Deterministische VM für reproduzierbare Tests; keine echten Host-Uhren/RNG im deterministischen Modus. | `cpu.py`, Snapshot-Test |

## Bewusst nicht umgesetzte Maßnahmen / offene Risiken

1. **Keine Prozess-/Speicherisolation:** Apps laufen im selben Adressraum wie Kernel und
   Shell; eine App kann beliebigen RAM überschreiben (z. B. per `write32` oder
   Stack-Überlauf). Ein Bounds-Trap beendet die ganze VM, nicht nur die App.
2. **Kein User-Modus-Zwang:** CPU unterstützt User/Kernel-Bits und sperrt MMIO im
   User-Modus; Kernel/Shell/Apps laufen aber kooperativ im Kernel-Modus. Apps können
   direkt MMIO schreiben (z. B. HALT) statt über Syscalls zu gehen.
3. **Keine Syscall-Validierung:** Es gibt keine Syscall-Tabelle des Kerns; `syscall`
   wirft nur `EXC_SYSCALL`. Low-Level-Operationen sind Bibliotheksfunktionen/MMIO.
4. **Keine Dateiberechtigungen, Benutzer, Capabilities, ACLs, Zeitstempel.** Jeder
   Gastcode kann jede Datei lesen/schreiben/löschen.
5. **Kein Stack-Schutz:** Keine Guard-Page, keine Canaries, kein NX/W^X (einheitlicher
   RAM); Stack-Überlauf überschreibt Speicher.
6. **Keine Kryptografie:** FNV-1a-32 und die GFS-Inode-Summe sind keine kryptografischen
   Hashes; sie erkennen keine gezielten Manipulationen. Es werden keine eigenen
   kryptografischen Verfahren eingesetzt (die Anforderung nennt etablierte Verfahren;
   für Authentifizierung/Verschlüsselung ist nichts implementiert).
7. **Keine Netzwerkangriffsfläche:** Es gibt keinen Netzwerkstack (siehe `NETWORK_DESIGN.md`);
   Gastcode kann keine Verbindungen öffnen.
8. **Host-Sandbox nur auf Prozessebene:** Die VM ist in Python geschrieben; ein
   Fehler im Python-Interpreter oder in Host-Tools ist nicht formal ausgeschlossen.
   Die CLI liest explizit übergebene Host-Dateien; Gastcode hat keinen Pfad dorthin.

## Tests zu Sicherheit/Fehlertoleranz (tatsächlich vorhanden)

- Format-Fuzzing (GENO1, GEX1): zufällige und mutierte Bytes → nur `FormatError`.
- Compiler-Fuzzing: 90 mutierte Quellen, 100 Token-Folgen → nur `CompileError`.
- CPU: ungültige Opcodes, Division durch 0, Misalignment, Fault-Adressen, User-MMIO,
  Trap-CSRs, `iret` (in `tests/test_cpu.py`).
- Loader: kaputte Header/Prüfsummen/Größen, Out-of-RAM-Image, Bootloader-Fehlerfälle.
- FS: korrupte Checksummen, Bitmap, Root-Typ, abgeschnittene/überlange Images,
  Voll-Disk-Fehler ohne Korruption.
- Boot: Recovery-Shell bei defektem GFS, Kernel-Checksum-Fehler, ungültige Magie/Version.
- Es gibt **keinen** Sicherheitsnachweis, keinen Penetrationstest, kein Fuzzing mit
  Coverage-Feedback und keine statische Analyse.

## Priorisierte Maßnahmen (siehe ROADMAP)

1. User-Mode-Erzwingung + Syscall-ABI + Speicherbereichsprüfungen im Kernel.
2. Paging/Adressräume für Apps, getrennte Stacks, W^X.
3. Stack-Guard/Canaries, Nullseiten-Schutz.
4. Dateiberechtigungen/Capabilities, Benutzerkonten.
5. Kryptografische Signatur der Pakete/Images mit etablierten Verfahren (z. B. Ed25519
   oder SHA-256) statt FNV, sobald ein Paket-/Update-Mechanismus existiert.
6. Fuzzing mit Coverage und Property-Tests für CPU/FS/Parser.
