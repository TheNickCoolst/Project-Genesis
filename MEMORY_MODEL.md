# SPEICHERMODELL

## Physischer Adressraum (VM)

| Bereich | Größe | Zweck |
|---|---|---|
| `0x00000000`–`0x00000FFF` | 4 KiB | Nullseite/unbenutzt (NOP-Folge bei Fehlläufen sichtbar) |
| `0x00001000`–`0x000011FF` | 512 B | Bootloader |
| `0x00001200`–`0x0000FFFF` | ~60 KiB | frei |
| `0x00010000`–`0x0002EFFF` | ~124 KiB | Kernel-GEX1 (Code + Daten, O1-Build; exakte Größe in `build/manifest.json`) |
| `0x00030000`–`0x0007FFFF` | 320 KiB | frei |
| `0x00080000`–`0x000AEFFF` | ~188 KiB | Loader-Staging (`PROC_STAGE`) für GEX1-Dateien inkl. Header |
| `0x000E0000` | – | Trap-Stack-Obergrenze (`KSP`), wächst nach unten |
| `0x000FF000` | – | Boot-/Kernel-Stack-Obergrenze (`BOOT_STACK_TOP`), wächst nach unten |
| `0x00100000`–`0x0013FFFF` | 256 KiB | User-Slot PID 1 |
| `0x00140000`–`0x0017FFFF` | 256 KiB | User-Slot PID 2 |
| `0x00180000`–`0x001BFFFF` | 256 KiB | User-Slot PID 3 |
| `0x001C0000`–`0x001FFFFF` | 256 KiB | User-Slot PID 4 |
| `0x00200000`–`0x0023FFFF` | 256 KiB | User-Slot PID 5 |
| `0x00240000`–`0x0027FFFF` | 256 KiB | User-Slot PID 6 |
| `0x00280000`–`0x002BFFFF` | 256 KiB | User-Slot PID 7 |
| `0x002C0000`–`0x003FFFFF` | ~1,25 MiB | freier RAM |
| `0x10000000`–`0x10002FFF` | MMIO | Konsole, Timer, RNG, Block, GFX (nur Kernel-Modus) |
| `0x20000000`–`0x2003E7FF` | 256.000 B | Framebuffer 320×200×32 (im User-Modus beschreibbar) |

Der gesamte RAM ist ein flaches `bytearray` von 4 MiB; Zugriffe sind Little Endian.
Es gibt **keine MMU und keine Seitentabellen**. Der Speicherschutz entsteht durch
das Base-and-Bound-Fenster der CPU: Der Kernel setzt pro User-Prozess `UBASE` auf den
Slot und `USIZE=0x40000`; virtuelle User-Adressen `0x00300000..0x0033FFFF` werden auf
`UBASE + (vaddr - 0x00300000)` abgebildet. Zugriffe außerhalb dieses Fensters, auf
Kernel-RAM oder MMIO lösen `EXC_PRIVILEGE` aus. Der Kernel selbst läuft ohne Fenster
(Identitätsabbildung). MMIO und Framebuffer sind getrennte Adressbereiche, die vor
der RAM-Prüfung abgefangen werden.

## User-Slot, Stack und Trampolin

- **Slot-Inhalt:** GEX1-Payload (Code + 16-Byte-ausgerichtete Daten), maximal
  `USER_IMAGE_MAX=0x0002F000` (188 KiB), geladen ab Slot-Offset 0. Das rohe GEX1-
  Header-/Prüfbyte wird im Staging-Puffer validiert und nicht in den Slot kopiert.
- **User-Stack:** initial `sp=0x0033FFF0` (Slot-Offset `0x3FFF0`), wächst nach unten.
  Bei `0x00330000` liegt das 12-Byte-Trampolin (`movi a7,1; syscall 0; nop`), darunter
  setzt sich die App-Payload fort. Es gibt keine Guard-Page: Ein zu tiefer Stack
  überschreibt zuerst das Trampolin/Code im eigenen Slot; erst unterhalb `0x00300000`
  greift die Fensterprüfung (`EXC_PRIVILEGE`).
- **Kernel-Stack:** Boot-Stack ab `0x000FF000` (wächst nach unten), Trap-Stack ab
  `0x000E0000` (CPU lädt `KSP` bei jedem Kontext-Trap). Getrennte Stacks verhindern,
  dass ein User-Stack den Kernel-Stack überschreibt.
- **Kontextblöcke:** 8 × 64 Byte im Kernel-Datenbereich (`proc_ctx`), nur für den
  Kernel erreichbar; die CPU liest/schreibt sie bei Traps und `iret` direkt.
- **Heap:** **nicht vorhanden.** Kein `malloc`/`free`, kein Allokator, kein GC,
  kein Ownership. Alle Daten sind globale Variablen, Stack-Variablen oder
  String-Literale im Datensegment. Die Anforderungen aus Abschnitt 17 (Buddy, Slab,
  Arena, Fragmentierung, Speichermangel-Tests, große Allokationen, parallele Zugriffe)
  sind daher nicht umgesetzt.
- **Globale Daten:** im GEX1-Datensegment, geladen ab `data_addr`; Größe durch
  Compiler/Sema bestimmt. String-Literale sind 32-Bit-Zeichenwörter mit NUL.

## Objektlebensdauer

- String-Literale: statisch für gesamte Programmlaufzeit.
- Globale Variablen: statisch, im Datensegment initialisiert (Zahlen/Bools/Strings/
  Arrays) oder zur Laufzeit durch Code initialisiert (Zero-Fill-Schleife).
- Lokale Variablen: Stackframe der Funktion; nach `ret` ungültig, physisch aber im
  eigenen Slot weiterlesbar.
- **Prozesse:** `spawn`/`run` laden eine App in einen freien Slot (PID 1..7) und
  initialisieren den Kontextblock; nach `EXIT`/Fault bleibt der Slot bis zum Reap
  belegt (`EXITED`). `wait`/`run` reapen das Kind und geben Slot + PID frei. Danach
  kann ein neuer Prozess denselben Slot erhalten. Beim ersten Laden ist der Slotbereich
  durch den beim VM-Start genullten RAM abgedeckt und wird sonst von niemandem benutzt;
  vor jeder **Wiederverwendung** wird der gesamte 256-KiB-Slot genullt (`proc_zero_slot`),
  bevor Payload und Trampolin hineinkopiert werden. Maximal 7 User-Prozesse gleichzeitig;
  der achte `spawn` liefert `process table full`.
- Kernel, Shell und Dateisystem leben dauerhaft in `0x00010000..` und werden von
  User-Prozessen nie überschrieben.

## Speichersicherheit (Ist-Zustand)

- **Array-Bounds:** Compiler fügt bei jedem Indexzugriff einen Laufzeit-Check ein
  (`index >= length` unsigned → `ebreak 0xBA`, Fault-Code 3, Exit 131). Tests decken
  Index == Länge und Index == −1 ab. Es gibt **keine** Bounds-Check-Elimination.
- **Rohe Zeiger:** `ptr`, `raw`, `as_ptr`, `read32`/`write32`/`read8`/`write8` sind
  auf Sprachebene ungeprüft; die **CPU** prüft jedoch jeden Zugriff im User-Modus
  gegen das 256-KiB-Fenster. Systemcode (Kernel/Shell) darf rohe Zeiger auf den
  gesamten RAM nutzen; Syscalls prüfen User-Pointer zusätzlich auf Ausrichtung,
  Fenstergrenzen, Überlauf und Wortzahl (`WRITE`).
- **Stack-Arrays:** Array-Länge ist Teil des Typs; auf lokale Arrays kann nur über
  `addr(arr)` ein Zeiger genommen werden, der dann (innerhalb des User-Fensters)
  ungeprüft bleibt.
- **Nullseite:** Adresse 0 ist gültiges RAM (kein Null-Pointer-Trap), im User-Modus
  aber außerhalb des Fensters und damit `EXC_PRIVILEGE`.
- **Isolation:** Kernel/Shell (Ring 0) und User-Prozesse (PID 1..7) haben getrennte
  Slots und Stacks. Ein User-Prozess kann weder Kernel-Code/Daten noch fremde Slots
  lesen/schreiben, keine MMIO-Register ansprechen und die Maschine nicht über
  `halt`/`exit` stoppen. Der Framebuffer ist bewusst gemeinsam beschreibbar; `SCRATCH`
  ist nicht Teil des Kontextblocks und wird bei jedem Prozesswechsel vom Kernel genullt.
- **Bekannte Grenzen:** Kein NX/W^X (Code und Daten liegen im selben ausführbaren
  Slot); kein Guard zwischen Stack und Payload; kein Copy-on-Write, keine Dateirechte.
  Der Host ist durch die Python-VM getrennt: Gastzugriffe gehen nur auf RAM, VRAM, MMIO
  und das Disk-Bytearray, nie direkt auf Hostdateien oder Netzwerke.

## Speicherverbrauch (gemessen)

- VM-RAM: 4 MiB + 256 KiB VRAM + Disk-Image (1,25 MiB im Test) + Python-Overhead.
- Kernel-Image (O1, Stand 20.12.2026): exakte Code-/Daten-/Gesamtwerte in
  `PROJECT_STATE.md` und `build/manifest.json` (ca. 122 KB).
- Apps: ca. 15–33 KB je GEX1; gesamtes Disk-Image: 1.310.720 Byte.
- User-Slot: 256 KiB pro PID, 7 Slots = 1,75 MiB reserviert; Staging 188 KiB.
- Host-Prozess-Speicher wurde nicht separat gemessen (keine `tracemalloc`-Messung).
- Fragmentierung/Speichermangel der VM: nicht getestet, da kein Allokator existiert;
  GFS1-Speichermangel ist getestet (Datei > Restplatz wirft `FsError` ohne Korruption).

## Entwurf für später (nicht implementiert)

Ein späterer Ausbau benötigt: physischen Page-Allokator (Bitmap/Buddy), Seitentabellen
im RAM, MMU-Prüfung im Loader (U/S-Rechenbit, R/W/X), getrennten Kernel-/User-Stack
(statt fester Slots), Slots mit Guard-Pages, Prozessadressräume mit Copy-on-Write,
sicheren Heap mit Slab/Arena und Bounds-/Capability-Prüfungen. Siehe `ROADMAP.md`
(30/90/365 Tage) und `TECHNICAL_DEBT.md`.
