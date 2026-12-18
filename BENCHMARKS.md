# BENCHMARKS

Alle Werte wurden mit `python3 tools/bench.py --json build/benchmarks.json --with-gui`
auf demselben Host gemessen (Linux, Python 3, Cloud-Sandbox, Datum 18.12.2026,
Build-Image-SHA256 `26581d7780be0d2664c9b815e6ee2a32103e4b7f1d08d08168d621a883f8dcb5`).
Maschinenlesbar: `build/benchmarks.json`. Es sind **keine** Hochrechnungen auf native
Hardware oder andere Hosts; Wiederholungen können durch Host-Last schwanken. Es gibt
keinen Vergleich zu einer nativen Baseline (z. B. C-Implementierung), keine
Energiemessung, keine Kontextwechsel-/Scheduler-/DB-/Netzwerkmessungen (nicht implementiert).

## 1. CPU-Interpretation (Host-Wandzeit)

Programm: Assembler-Schleife mit 200.000 Iterationen, 3 Läufe à 400.004 Instruktionen
(`li`/`movi`/`addi`/`bne`/`exit`), `Machine(deterministic=True)`.

| Metrik | Wert |
|---|---|
| Instruktionen gesamt je Lauf | 400.004 |
| Zyklen je Lauf | 400.004 (1,0 Zyklus/Instruktion im Interpreter) |
| Wandzeit (3 Läufe) | 1,008 s / 0,886 s / 0,865 s |
| Median | 0,886 s |
| Bester Durchsatz | **0,462 Mio. Instruktionen/s** (≈ 0,46 Mcyc/s) |
| Schlechteste | 0,397 Mio. Instruktionen/s |

## 2. Boot und App-Start (gesamter Gast, Host-Wandzeit)

| Lauf | Zyklen | Wandzeit | Mio. Zyklen/s | Exit |
|---|---|---|---|---|
| Boot bis Shell `exit` | 789.967 | 1,416 s | 0,558 | 0 (exit) |
| Boot + `run fib.gx` + `exit` | 1.682.973 | 3,127 s | 0,538 | 0 (exit) |

Der Boot umfasst Bootloader, Kernel-Start, GFS-Mount, `fsck` über 12 Dateien und Shell.

## 3. Compiler (Host, `apps/*.gen`, Load 0x300000, Entry `fn_main`)

| App | O0 Bytes / ms | O1 Bytes / ms | O2 Bytes / ms | O3 Bytes / ms | gefaltete Ausdrücke O1 |
|---|---|---|---|---|---|
| fib | 10.788 / 62,6 | 10.788 / 60,2 | 10.788 / 59,7 | 10.788 / 60,6 | 37 |
| sort | 11.372 / 63,0 | 11.372 / 63,2 | 11.372 / 63,0 | 11.372 / 73,0 | 40 |
| desktop | 27.860 / 197,4 | 27.860 / 179,5 | 27.860 / 210,2 | 27.860 / 242,8 | 59 |
| shapes | 23.344 / 171,4 | 23.328 / 143,0 | 23.328 / 143,9 | 23.328 / 145,2 | 43 |

- O1–O3 sind in Codegröße fast identisch mit O0 (nur `shapes` −16 Byte, −0,07 %);
  Branches entfernt: 0 in allen Apps. Compilezeiten liegen bei 60–243 ms und schwanken
  (Messrauschen); aus den Zahlen wird **keine** Beschleunigung abgeleitet.
- Kernel-Größe (O1): Code 47.512 B, Daten 43.684 B, Executable 91.236 B (aus `build/manifest.json`).
- App-Größen O1: 10.072 B (`hello.gx`) bis 27.860 B (`desktop.gx`).

## 4. Debugger/Profiler (`build/apps/fib.gx`, Host)

| Metrik | Wert |
|---|---|
| Schritte | 39.871 |
| Wandzeit | 0,215 s |
| Schritte/s | 0,185 Mio./s (Instrumentierung pro Schritt) |
| Exit-Code / Ausgabe | 25 / 157 Byte (einmal) |
| Top-Opcodes | `addi` 12.451, `lw` 9.153, `sw` 7.361, `movi` 2.344, `jal` 1.714 |
| Kategorien | memory 16.514, arithmetic 13.942, transfer 3.142, jump 2.033, branch 1.986, bitwise 1.166, compare 1.087, control 1 |

## 5. Dateisystem GFS1 (Host-Werkzeug `GFSImage`, im RAM)

**Wichtig:** Diese Zahlen messen die Python-`GFSImage`-Klasse auf einem Bytearray im
Host-RAM, nicht das Gast-Blockgerät über MMIO/LBA. Reads sind ein Bytes-Slice und
daher besonders schnell; die Zahlen sind **nicht** mit realer Disk-I/O vergleichbar.

| Operation | Messwert |
|---|---|
| Datei schreiben (131.072 Byte) | 0,286 ms ≈ **438 MiB/s** |
| Datei lesen (131.072 Byte) | 0,024 ms ≈ **5146 MiB/s** (Slice) |
| Datei löschen | 0,080 ms |
| `fsck` (Image mit 1 Datei) | 0,119 ms |
| 40 kleine Dateien anlegen | 17.455 Dateien/s |
| 40 kleine Dateien lesen | 52.956 Dateien/s |
| Im Boot-Image: `fsck` über 12 Dateien, 252 Blöcke | im Gastboot enthalten; Host-`fsck` < 1 ms |

## 6. GUI/3D (Gast-Software-Rendering, Host-Wandzeit)

| Lauf | Frames | Zyklen | Wandzeit | Effektive Rate | Zyklen/Frame |
|---|---|---|---|---|---|
| `desktop.gx` | 1 | 13.727.256 | 26,19 s | 0,038 fps | 13,7 Mio. |
| `shapes.gx` | 6 | 25.836.264 | 48,55 s | 0,124 fps | 4,31 Mio. |

Vollständig Gastcode (Framebuffer 320×200×32); Host speichert nur PNG. Keine
GPU-Beschleunigung, keine Interaktivität.

## 7. Nicht gemessene Bereiche

| Bereich | Grund |
|---|---|
| Kontextwechsel, Scheduler, Prozess-Start | nicht implementiert |
| Gast-Dateisystemdurchsatz über MMIO | nicht separat gemessen (nur Host-GFS und Boot) |
| Datenbank, virtuelle Netzwerkübertragung | nicht implementiert |
| Host-CPU-/Speicherverbrauch des Python-Prozesses | nicht instrumentiert |
| Energieverbrauch | nicht messbar/erhoben |
| Native Vergleichsimplementierung | nicht erstellt |
| Version-zu-Version-Vergleich | nur O0–O3-Größen/Compilezeiten und die dokumentierten Fixes; keine Laufzeit-Reihe |
