# GRAFIK-DESIGN (GENESIS-GUI / GFX)

## Implementiert und getestet

- **Virtuelles Grafikgerät:** MMIO `GFX_INFO` (`0x10002000`, liefert `(200<<16)|320`)
  und `GFX_FLUSH` (`0x10002004`); Schreiben auf `GFX_FLUSH` veröffentlicht den
  Framebuffer als Frame (`Machine.frame_count`, `last_frame`, Callback `on_frame`).
  320×200 Pixel, 32 Bit pro Pixel, Format `0x00RRGGBB`, Little Endian, 256.000 Byte.
- **Framebuffer:** `0x20000000`–`0x2003E7FF` im RAM der VM; Gastcode schreibt Pixel
  direkt. Der Host speichert Frames nur als PNG (`genesis/png.py`, zlib) – das
  Rendering selbst läuft vollständig im Gastcode.
- **Grafikbibliothek `lib/gfx.gen` (Gastcode):**
  Pixel setzen/lesen, Rechtecke füllen, Linien (Bresenham), Kreise, 5×7-Bitmap-Font
  mit 48 Zeichen (Großbuchstaben, Ziffern, Satzzeichen), Textausgabe mit Farbwahl,
  Farbverläufe, `flush()`.
- **Desktop-Demo `apps/desktop.gen`:** rendert einen 320×200-Desktop mit Hintergrund,
  Titelleiste (`GENESIS DESKTOP`, Uhrzeit `12:00`), vier Desktop-Icons
  (`FILES`, `SHELL`, `CALC`, `GAMES`), Fenstern `TERMINAL`, `FILES`, `CLOCK` (analoge
  Uhr), Taskleiste (`START`, Farbflächen, `GENESIS-OS 0.1`, `320X200`) und einem
  dekorativen Kreis. Ein Frame pro Lauf; Ausgabe `build/desktop.png`.
- **3D-Demo `apps/shapes.gen`:** softwaregerenderter rotierender Drahtgitterwürfel.
  Gastcode führt Fixed-Point-Transformationen aus (Cos-/Sin-Tabellen für 0°–360° in
  45°-Schritten, Skalierung 1024), Rotation um Y und X, Perspektivprojektion
  (`x1*380/(z2+1000)`), Clipping auf den Bildbereich und Bresenham-Linien in
  12 Farben; 6 Frames, Sterne im Hintergrund, Titel- und Fußzeile. Ausgabe
  `build/shapes.png`.

Screenshots sind echte Gast-Framebuffer: `build/desktop.png` und `build/shapes.png`
werden von `tests/test_boot.py` aus `Machine.last_frame` erzeugt (nicht im Host
vorgezeichnet); die Tests prüfen Farbanzahl und Nicht-Hintergrund-Pixel.

## Messwerte (gemessen, `tools/bench.py --with-gui`, Host-Linux/Python)

| Lauf | Frames | Zyklen | Host-Wandzeit | Effektive Rate |
|---|---|---|---|---|
| Desktop-Demo (1 Frame) | 1 | 13.727.256 | 26,2 s | 0,038 fps |
| 3D-Demo (6 Frames) | 6 | 25.836.240 | 48,6 s | 0,124 fps (≈ 4,3 Mio. Zyklen/Frame) |

Die Zahlen sind **Software-Rendering auf dem Host-Interpreter**, keine native GPU-
Leistung. Die Bildrate ist für interaktive Nutzung unbrauchbar; sie belegt nur die
Funktionsfähigkeit der Pipeline. Der Flaschenhals ist der Python-Interpreter
(≈ 0,5 Mio. Zyklen/s), nicht der Framebuffer selbst.

## Nicht implementiert (gegenüber Abschnitt 21/22)

- Keine Fensterverwaltung, kein Event-Loop, keine Maus/Tastatur-Ereignisverteilung
  (Tastatur existiert nur als Konsolen-Byte-Strom), kein Fokus, kein Drag&Drop.
- Keine Widgets (Buttons, Textfelder, Menüs, Dialoge, Scrollbereiche, Checkboxen),
  kein Toolkit, kein Compositing, keine Transparenz, keine Bilder/Texturen.
- Kein Dateimanager/Terminal/Editor/Taschenrechner/Einstellungen als interaktive
  GUI-Apps; die Desktop-Demo zeigt nur ein statisches gerendertes Bild. `calc.gen`
  und `monitor.gx` sind Konsolen-Apps, kein GUI-Terminalemulator.
- Keine 3D-Engine mit Rasterisierung gefüllter Polygone, Z-Buffer, Beleuchtung,
  Texturierung, Clipping gegen 3D-Ebenen, Kollisionserkennung oder Partikelsysteme;
  vorhanden ist nur der Wireframe-Renderer mit 2D-Clipping.
- Keine virtuelle GPU, kein SIMD/Vektor-Beschleuniger, kein Blitting/Scrolling.
- Keine Speicher-/Grafikbeschleunigung; jede Pixeloperation kostet viele VM-Zyklen.

## Designnotizen für den Ausbau

1. **Event-Queue:** MMIO-Ringpuffer für Tastatur-/Mausereignisse, IRQ-fähig machen
   (CPU hat CSR-Interrupt-Bit, aber noch keine Interruptleitung).
2. **Fenster-Manager im Gast:** Rechteckliste mit Z-Ordnung, Schatten, Fokus; nur
   beschädigte Regionen neu zeichnen (Dirty Rects), Doppelbuffer im VRAM.
3. **Toolkit:** gemeinsame Widget-Basis (draw/hit-test/event), Theme-Farben, 5×7-Font
   erweitern oder 8×8-Font; Textfeld mit Cursor.
4. **Rasterizer:** Fixed-Point-Dreiecke mit Edge-Funktionen, Z-Buffer (16 Bit),
   Backface-Culling, Clipping; zuerst auf kleinen Auflösungen/Frames testen.
5. **Beschleunigung:** zuerst Interpreter-Optimierung (Dispatch-Tabelle, Decode-Cache),
   später optionale Host-Blit-Operationen als MMIO-Kommandos (klar als Host-
   Beschleunigung kennzeichnen) oder FPGA/Verilog-Grafikmodul.

Diese Punkte sind **geplant**, nicht umgesetzt.
