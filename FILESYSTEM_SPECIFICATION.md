# DATEISYSTEM-SPEZIFIKATION (GFS1)

GFS1 ist ein einfaches, statisches, unjournaled Dateisystem mit 512-Byte-Blöcken,
128 Inodes, kontiguierlicher Blockallokation und einer Block-Bitmap. Es ist im Gast
(`os/fs.gen`) und im Host-Werkzeug (`tools/mkfs.py`) implementiert; beide müssen
dasselbe Format erzeugen/lesen.

## Datenträgerlayout

Disk-Image: 1.310.720 Byte = 2560 Sektoren à 512 Byte.

| Bereich | LBAs | Inhalt |
|---|---|---|
| Bootsektor | 0 | Stage-1-Bootloader (max. 512 B) |
| Kernel-Header | 1 | GEX1-Header (32 B + Nullauffüllung) |
| Kernel-Payload | 2..511 | Code/Daten des Kernels (GEX1-Payload) |
| GFS1 | 512..2559 | 2048 Blöcke à 512 Byte (`FS_LBA=512`, `FS_BLOCKS=2048`) |

GFS1-Blocknummern sind relativ zum GFS-Start (Block 0 = LBA 512).

| GFS-Block | Inhalt |
|---|---|
| 0 | Superblock (10 Wörter genutzt, Rest des Blocks Null) |
| 1..8 | Inode-Tabelle: 128 Inodes à 32 Byte = 4096 Byte |
| 9 | Block-Bitmap (512 Byte = 4096 Bits; 2032 Datenblöcke genutzt) |
| 10..15 | reserviert/unbenutzt |
| 16..2047 | Datenblöcke (2032 Blöcke = 1.040.384 Byte Nutzdaten) |

## Superblock (Little Endian, `u32[10]`)

| Wort | Feld | Wert/Bedeutung |
|---|---|---|
| 0 | magic | `0x31465347` (`GFS_MAGIC`, ASCII „GFS1“) |
| 1 | version | 1 |
| 2 | block_size | 512 |
| 3 | total_blocks | 2048 |
| 4 | inode_count | 128 |
| 5 | root_inode | 1 |
| 6 | inode_table_start | 1 |
| 7 | bitmap_start | 9 |
| 8 | data_start | 16 |
| 9 | checksum | Summe der Wörter 0..8 modulo 2^32 |

## Inode (32 Byte, 4 Wörter genutzt)

| Wort | Feld | Bedeutung |
|---|---|---|
| 0 | kind | 0 = frei, 1 = Datei, 2 = Verzeichnis |
| 1 | size | Datei: Länge in Byte; Verzeichnis: Anzahl Eintragsplätze (inkl. Lücken) |
| 2 | first | erste Datenblocknummer (bei leerer Datei 0; Verzeichnis hat einen Datenblock) |
| 3 | reserved | 0 |
| 4 | checksum | `(kind + size + first + reserved) & 0xFFFFFFFF` |
| 5..7 | – | ungenutzt/Null |

Inode 0 ist ungenutzt; Inode 1 ist das Wurzelverzeichnis. Inodes 2..127 werden der Reihe
nach an freie Einträge vergeben (Wiederverwendung nach Löschen). Inode-Tabellenblock =
`1 + ino // 16`, Offset = `(ino % 16) * 32`.

## Verzeichniseintrag (32 Byte)

| Offset | Feld |
|---|---|
| 0..23 | Name als 6×`u32`, ASCII, NUL-terminiert, max. 23 Zeichen |
| 24..27 | Inode-Nummer (`0` = leerer/löschter Slot) |
| 28..31 | kind (1 Datei, 2 Verzeichnis) |

Ein Verzeichnisblock enthält 16 Einträge (`ENTRIES_PER_BLOCK = 16`). Verzeichnisse sind
kontiguierlich; wächst ein Verzeichnis über 16 Einträge hinaus, muss der unmittelbar
folgende Block frei sein und wird angehängt. Lücken durch gelöschte Einträge bleiben
erhalten und werden bei neuen Einträgen wiederverwendet. Die Root-Belegung im
Ausgangs-Image: 12 Einträge (Platz für 4 weitere in Block 1; danach ist eine
Erweiterung nur möglich, wenn Block 2 frei ist – im gebauten Image belegt, daher
schlägt ein 17. Root-Eintrag fehl).

## Blockallokation

- Die Bitmap kennzeichnet belegte Datenblöcke (Bit `block - 16`).
- Dateien und Verzeichnisse werden **kontiguierlich** allokiert: `alloc_contiguous(n)`
  sucht eine zusammenhängende freie Sequenz. Fragmentierung kann trotz freier Blöcke
  zu Fehlern führen; es gibt keine Extent-Listen.
- Dateigröße ist exakt gespeichert (nicht auf Blockgröße gerundet); Padding-Bytes im
  letzten Block sind Null.
- Textdateien (`.txt`, `.sh`) werden als Folge von 32-Bit-Zeichenwörtern gespeichert,
  jeweils ein Zeichen pro Wort in den niedrigen 8 Bit, terminiert durch ein Nullwort.
  Binärdateien (Apps, `.gx`) werden roh gespeichert.

## Gast-API (`os/fs.gen`)

`fs_mount`, `fs_resolve`/`fs_lookup`, `fs_list`, `fs_create_file`, `fs_create_dir`,
`fs_mkdir`, `fs_delete`, `fs_write_text`, `fs_load_file`, `fs_read_inode`, `fs_check` u. a.
Die Shell nutzt diese Funktionen für `ls`, `cat`, `write`, `edit`, `rm`, `mkdir`, `stat`,
`run`, `sh`, `fsck`. `fs_mkdir` und `fs_delete` arbeiten im Gast auf dem Wurzel-
verzeichnis (Root); das Host-Werkzeug unterstützt verschachtelte Verzeichnisse.
Schreibzugriffe gehen über das virtuelle Blockgerät auf das Disk-Bytearray der VM;
die Persistenz wird im Host durch `extract_fs(m.disk)` geprüft.

## Integritätsprüfung (fsck)

`fsck` prüft:
1. Superblock magisch/Version/Blockgröße/Geometrie und Checksumme.
2. Alle 128 Inodes: Checksumme, gültiger Typ, Größe/Blockgrenzen, erster Block im
   Datenbereich, belegte Blöcke innerhalb `[data_start, total_blocks)`.
3. Bitmap-Konsistenz: jeder von einer Datei/einem Verzeichnis belegte Block muss in der
   Bitmap gesetzt sein; keine doppelt belegten Blöcke; Bitmap-Bits außerhalb des
   Datenbereichs/Geometrie müssen frei sein (Details in `tools/mkfs.py::fsck`).
4. Verzeichnisse: jeder gültige Eintrag verweist auf einen belegten Inode passenden
   Typs; Typ im Eintrag passt zum Inode; keine Einträge auf freie Inodes.
5. Blöcke hinter dem Dateiende/zusätzliche Verzeichnisblöcke werden als Fehler gewertet.

Rückgabe: 0 = sauber, 1 = Fehler (mit Meldungen). Das Gastsystem führt `fs_check` beim
Boot aus und zeigt Fehler an; bei Mountfehler startet die Recovery-Shell.

## Werkzeuge

`tools/mkfs.py`:
`new`, `add`, `add-text`, `mkdir`, `ls`, `cat`, `rm`, `fsck`, `info`, `makedisk`
sowie Python-API `GFSImage` (mit `validate=True`-Prüfung im Konstruktor),
`build_disk_image`, `extract_fs`, `text_to_words`, `pack_name`/`unpack_name`.
Der Test-Runner baut das Image neu, wenn Quellen neuer sind als `build/genesis.img`.

## Was nicht implementiert ist (gegenüber Abschnitt 19)

Keine Journaling-, Copy-on-Write-, Transaktions- oder Snapshot-Unterstützung; keine
Zeitstempel, Berechtigungen/ACLs, Besitzer, symbolischen Links, Kompression,
Deduplizierung, defekte-Block-Behandlung oder automatische Reparatur (nur Erkennung).
Unterbrochene Schreibvorgänge werden nicht simuliert; getestet werden korrupte
Superblocks/Inodes/Verzeichniseinträge/Bitmaps und abgeschnittene Disk-Images
(`tests/test_fs.py`, 19 Tests). Recovery beschränkt sich auf die Recovery-Shell bei
nicht mountbarem Dateisystem.

## Bekannte Grenzen

- Root-Verzeichnis kann im ausgelieferten Image nicht über 16 Einträge wachsen, weil
  der Folgeblock belegt ist; generell ist Verzeichniswachstum nur bei freiem Folgeblock
  möglich.
- Verzeichnisgröße zählt Slots inklusive Lücken. Gast-`fs_delete` prüft `size > 0`
  (nicht lebende Einträge): Ein Verzeichnis mit gelöschten Einträgen kann im Gast
  deshalb nicht entfernt werden. Das Host-Werkzeug zählt lebende Einträge und
  unterstützt das Löschen.
- Gast-`fs_delete` gibt bei Verzeichnissen nur einen Block frei (Host gibt alle Blöcke frei).
- Kontiguierliche Allokation führt zu externer Fragmentierung; kein Defragmentierer.
- Keine Partitions-/Multi-Mount-Unterstützung; genau ein GFS1-Volume pro Disk.
