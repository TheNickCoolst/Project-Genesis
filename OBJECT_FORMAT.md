# OBJEKT- UND EXECUTABLE-FORMAT (GENO1 / GEX1)

Implementiert in `genesis/formats.py`; alle Mehrbyte-Felder sind Little Endian.
Prüfsumme ist **FNV-1a-32** (Offset-Basis `0x811C9DC5`, Primzahl `0x01000193`),
nicht CRC32. FNV dient der Erkennung versehentlicher Korruption, nicht als
kryptografischer Integritäts- oder Authentizitätsschutz.

## GENO1-Objektdatei (.geno)

Aufbau:

```
+--------------------------------------------------------------+
| Header (40 Byte)                                             |
|   magic "GENO" (4) | version=1 (u32) | entry_name[32]        |
+--------------------------------------------------------------+
| section_count (u32)                                          |
| je Sektion: name[8] | addr (u32) | size (u32) | data[size]   |
+--------------------------------------------------------------+
| symbol_count (u32)                                           |
| je Symbol: name[32] | value (u32) | flags (u32) | section(i32)|
|   flags Bit 0 = global; section = -1 bedeutet undefiniert    |
+--------------------------------------------------------------+
| reloc_count (u32)                                            |
| je Relokation: section(u32) | offset(u32) | type(u32) |      |
|                symbol_index(u32) | addend(i32)               |
+--------------------------------------------------------------+
```

- Header: `struct.Struct("<4sI32s")` = 40 Byte. Namen sind NUL-terminiert; zu lange
  Namen (> 32 Byte Entry, > 8 Byte Sektion) werfen `FormatError`.
- Der Assembler erzeugt genau zwei Sektionen: `.text` (Index 0) und `.data` (Index 1).
- Validierung beim Lesen: Magie `GENO`, Version 1, Headerlänge, Sektionszahl ≤ 1024,
  Symbol-/Relokationszahl ≤ 100000, jede Länge/Anzahl passt in die Datei, keine
  überschüssigen Bytes am Ende. Fuzzing-Tests in `tests/test_toolchain.py` decken
  zufällige und mutierte Eingaben ab (nur `FormatError`, keine Abstürze).

### Relokationstypen

| Typ | Code | Formel | Verwendung |
|---|---|---|---|
| `R_ABS32` | 1 | `S + A` als 32-Bit-Wort | `.word symbol` |
| `R_HI16` | 2 | `((S + A) >> 16) & 0xFFFF` in `movhi` | `li`/`la` hohes Wort |
| `R_LO16` | 3 | `(S + A) & 0xFFFF` in `ori` | `li`/`la` niedriges Wort |
| `R_BR16` | 4 | `((S + A) - P) >> 2` im 16-Bit-Branch-Offset (signed) | Branches |
| `R_CALL20` | 5 | `((S + A) - P) >> 2` im 20-Bit-JAL-Offset (signed) | `call`, `tail` |

`S` = Symbolwert, `A` = Addend, `P` = Adresse des zu patchenden Befehls/Worts.
Der Linker prüft Bereich und Ausrichtung (Branch-Ziel 4-Byte-align, Offset-Grenzen),
Mengen von Symbolen und Sektionen; unbekannte Typen/Sektionen, Mehrfachdefinitionen
globaler Symbole und unaufgelöste Referenzen sind `LinkError`.

### Linker-Ausgabe (GEX1)

`link_objects(objects, entry="_start", load_addr=0x10000)`:
1. Symbole sammeln (lokal je Objekt, global eindeutig); Entry-Symbol suchen.
2. `.text`-Sektionen hintereinander ab `load_addr` platzieren, `.data`-Sektionen
   hintereinander ab `align16(load_addr + Σ code)`.
3. Symbole auflösen und Relokationen patchen; Code/Data als Bytes kopieren.
4. `Executable(entry, load_addr, data_addr, code, data, version=1)` erzeugen.
Ein-/Mehrdatei-Links werden getestet; es gibt keine Archive, keine Bibliotheken,
keine Linker-Skripte, kein LTO, kein Dead Stripping.

## GEX1-Executable (.gex)

Header 32 Byte, `struct.Struct("<4sIIIIIII")`:

| Offset | Feld | Bedeutung |
|---|---|---|
| 0 | magic | `b"GEX1"` |
| 4 | version | 1 |
| 8 | entry | Einstiegsadresse (absolut, 4-Byte-align, im Codebereich) |
| 12 | load_addr | Ladeadresse des Codes (4-Byte-align) |
| 16 | code_size | Codegröße in Byte (>0, ≤2 MiB, Vielfaches von 4) |
| 20 | data_addr | Ladeadresse der Daten (16-Byte-align) |
| 24 | data_size | Datengröße in Byte (≤2 MiB; 0 erlaubt) |
| 28 | checksum | FNV-1a-32 über die gesamte Payload |

Payload:

```
code[code_size] | Null-Padding auf Vielfaches von 16 | data[data_size]
```

`data_addr` muss exakt `load_addr + code_size + padding` sein. Die Prüfsumme umfasst
Code, Padding und Daten. Bei `data_size=0` wird `data_addr` dennoch auf den erwarteten
Wert geprüft.

### Validierung

`parse_executable(data)` prüft:
- Länge ≥ 32, Magie, Version,
- `0 < code_size ≤ max_code` (Standard 2 MiB), `data_size ≤ max_data`,
- Code-Größe Vielfaches von 4, `load_addr` und `entry` 4-Byte-align,
  `load_addr ≤ entry < load_addr + code_size`,
- `data_addr` 16-Byte-align und gleich dem erwarteten Folgewert,
- exakte Payload-Länge (keine abgeschnittenen/überschüssigen Bytes),
- FNV-1a-32-Prüfsumme.

`Machine.load_executable` prüft zusätzlich, dass Code und Daten vollständig in den
4 MiB RAM passen (`load_addr + code_size ≤ RAM`, `data_addr + data_size ≤ RAM`), und
setzt `pc = entry`. Bei `entry != load_addr` (App-ABI) wird ein `exit a0`-Trampolin
bei `RAM-4` installiert und `lr` darauf gesetzt.

Der Gast-Bootloader (`os/boot.asm`) implementiert eine Teilmenge dieser Prüfungen
(Magie, Version, Grenzen, FNV) für den Kernel; die Shell prüft Apps vor dem Laden
(Header, Grenzen, Ladeadresse, Entry, FNV). Tests: Roundtrip, Korruptionsfälle
(Magie, Version, Größe, Ausrichtung, Entry, Datenadresse, Länge, Prüfsumme),
RAM-Grenzen, Fuzzing.

## Versionierung

Formatversion 1. Änderungen an Header-Layout oder Prüfsumme erfordern eine neue
Version und Anpassung von Bootloader, Shell, Host-Loader und Build. Es gibt keine
Signaturen, keine Verschlüsselung, keine Kompression und keine Debug-Info-Sektionen.
