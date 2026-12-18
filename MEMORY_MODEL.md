# SPEICHERMODELL

## Physischer Adressraum (VM)

| Bereich | Größe | Zweck |
|---|---|---|
| `0x00000000`–`0x00000FFF` | 4 KiB | Nullseite/unbenutzt (NOP-Folge bei Fehlläufen sichtbar) |
| `0x00001000`–`0x000011FF` | 512 B | Bootloader |
| `0x00001200`–`0x0000FFFF` | ~60 KiB | frei |
| `0x00010000`–`0x003FFFFF` | ~4 MiB − 64 KiB | Kernel (Code+Daten+Stack) und freier RAM |
| `0x00100000`–`0x001FFFFF` | – | (Teil des freien RAM) |
| `0x00300000` | – | Ladeadresse für Apps |
| `0x003FFFF0` | – | initialer Stack-Pointer |
| `0x003FFFFC` | 4 B | Host-Trampolin `exit a0` für App-Entrys |
| `0x10000000`–`0x10002FFF` | MMIO | Konsole, Timer, RNG, Block, GFX |
| `0x20000000`–`0x2003E7FF` | 256.000 B | Framebuffer 320×200×32 |

Der gesamte RAM ist ein flaches `bytearray` von 4 MiB; Zugriffe sind Little Endian.
Es gibt keine Seitentabellen, keine MMU, keinen virtuellen Adressraum, keine
Speicherschutzbits und keine Copy-on-Write-Semantik. MMIO ist ein separater
Adressbereich, der in der CPU abgefangen wird; RAM-Adressen außerhalb der 4 MiB
(außerhalb des MMIO-/FB-Fensters) lösen einen Access-Fault aus.

## Stack und Heap

- **Stack:** wächst nach unten; `sp` startet bei `RAM-16`. Jede Funktion reserviert
  einen Frame unter `fp`; Ausdrücke werden zusätzlich mit `push`/`pop` auf dem Stack
  temporär gespeichert. Stack-Überlauf wird nicht abgefangen; er überschreibt
  Nachbarspeicher (keine Guard-Page).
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
- Lokale Variablen: Stackframe der Funktion; nach `ret` ungültig, aber physisch
  weiterlesbar (keine Isolation).
- Apps: von der Shell nach `0x300000` geladen; ein erneutes `run` überschreibt den
  Speicher. Kein Laden mehrerer Apps gleichzeitig, keine Freigabe nötig.

## Speichersicherheit (Ist-Zustand)

- **Array-Bounds:** Compiler fügt bei jedem Indexzugriff einen Laufzeit-Check ein
  (`index >= length` unsigned → `ebreak 0xBA`, Fault-Code 3, Exit 131). Tests decken
  Index == Länge und Index == −1 ab. Es gibt **keine** Bounds-Check-Elimination.
- **Rohe Zeiger:** `ptr`, `raw`, `as_ptr`, `read32`/`write32`/`read8`/`write8` sind
  ungeprüft; jeder Wert kann als Adresse benutzt werden. Sie sind für Systemcode
  (Shell, Bibliothek) gedacht; die Sprache bietet keine sicheren Referenzen.
- **Stack-Arrays:** Array-Länge ist Teil des Typs; auf lokale Arrays kann nur über
  `addr(arr)` ein Zeiger genommen werden, der dann ungeprüft bleibt.
- **Nullseite:** Adresse 0 ist gültiges RAM (kein Null-Pointer-Trap).
- **Keine Isolation:** Kernel, Shell und Apps teilen Adressraum und Stack. Eine
  fehlerhafte App kann Kernel-Code/Daten überschreiben. Der Host ist durch die
  Python-VM getrennt: Gastzugriffe gehen nur auf RAM, VRAM, MMIO und das
  Disk-Bytearray, nie direkt auf Hostdateien oder Netzwerke.

## Speicherverbrauch (gemessen)

- VM-RAM: 4 MiB + 256 KiB VRAM + Disk-Image (1,25 MiB im Test) + Python-Overhead.
- Kernel-Image: 91.236 Byte (Code 47.512, Daten 43.684) im letzten Build.
- Apps: 10.072–27.860 Byte je GEX1; gesamtes Disk-Image: 1.310.720 Byte.
- Host-Prozess-Speicher wurde nicht separat gemessen (keine `tracemalloc`-Messung).
- Fragmentierung/Speichermangel der VM: nicht getestet, da kein Allokator existiert;
  GFS1-Speichermangel ist getestet (Datei > Restplatz wirft `FsError` ohne Korruption).

## Entwurf für später (nicht implementiert)

Ein späterer Ausbau benötigt: physischen Page-Allokator (Bitmap/Buddy), Seitentabellen
im RAM, MMU-Prüfung im Loader (U/S-Rechenbit, R/W/X), getrennten Kernel-/User-Stack,
Prozessadressräume mit Copy-on-Write, sicheren Heap mit Slab/Arena und
Bounds-/Capability-Prüfungen. Siehe `ROADMAP.md` (30/90/365 Tage) und `TECHNICAL_DEBT.md`.
