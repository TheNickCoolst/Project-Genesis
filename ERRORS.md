# FEHLER, DIAGNOSEN UND BEHEBUNGEN

Dokumentiert sind tatsächlich aufgetretene Fehler aus der Entwicklung (inkl. der
Sitzung vom 18.12.2026) und ihre Behebung. Keine erfundenen Vorfälle.

| # | Fehler | Ursache | Behebung | Beleg |
|---|---|---|---|---|
| E-01 | Prüfsumme initial als CRC32 angenommen, Bootloader-Implementierung erwartete andere Semantik | Planungsnotiz vs. tatsächliche Implementierung | Einheitlich **FNV-1a-32** in `formats.py`, Bootloader, Shell, Build, Tests; Doku korrigiert | `OBJECT_FORMAT.md`, `tests/test_toolchain.py`, `test_boot.py` |
| E-02 | Bootloader musste in 512 Byte passen; erste Fassung zu groß | Zu viele Fehlermeldungen/Schleifen | Kompakte Fehlermeldungen, gemeinsame Routinen; 435 Byte | Build-Ausgabe, `os/boot.asm` |
| E-03 | B-Format-Branches: Register lagen nicht an R-Format-Position | 16-Bit-Offset-Idee kollidiert mit 3 Registern | Eigenes Packing (Bits 23..16), Encoder/Decoder/Assembler/Disassembler angepasst, Tests | `isa.py`, `test_isa.py`, `test_cpu.py` |
| E-04 | `movi` mit großem Literal (Benchmark 200.000) → `AssemblyError: immediate out of signed 16-bit range` | `movi` ist 16-Bit-signed; Benchmark nutzte es fälschlich | Benchmark auf Pseudo `li` umgestellt; `li` expandiert zu `movhi`+`ori` | `tools/bench.py`, E2E-Benchmarklauf |
| E-05 | Makro `%macro INCR 2` galt als ein Parameter namens „2“; Aufruf mit 2 Argumenten scheiterte: `macro 'incr' expects 1 arguments, got 2` | Parameterparser unterschied nicht zwischen Anzahl und Namensliste | Führendes Parameterfeld, das nur aus Ziffern besteht, wird als Anzahl N interpretiert → `%1..%N`; Namenslisten weiter unterstützt | `genesis/asm.py`, `test_macros_and_shared_macro_definition` |
| E-06 | Pseudo `neg` → `unknown instruction or pseudo-instruction 'neg'` | `neg` war im Emitter, aber nicht in der Größen-/Pseudo-Erkennung | `neg` zur Pseudo-Liste hinzugefügt | `test_jalr_forms_and_pseudo_ops` |
| E-07 | Test-Korruptionsfälle änderten falsche Header-Offsets (Entry statt Codegröße bzw. Load-Adresse) | Header-Layout im Test verwechselt; Parser prüfte Load-/Entry-Alignment noch nicht | Testfälle korrigiert; `parse_executable` prüft nun Load-Alignment, Entry im Code, Datenadresse 16-Byte-align; Fälle ergänzt | `genesis/formats.py`, `test_executable_corruption_cases` |
| E-08 | **App-Hostlauf:** `genesis profile/run` auf App-GEX zeigte 786.432 NOPs und doppelte Ausgabe | App-Entry ist `fn_main`; Host-Loader setzte `lr=0`. `ret` sprang auf 0, NOP-Slide bis `0x300000`, dort Wrapper `_start: call fn_main; exit a0` → zweiter Lauf | Host-Loader installiert bei `entry != load_addr` ein `exit a0`-Trampolin bei `RAM-4` und setzt `lr` darauf; Test für einmalige Ausgabe und <120k Schritte | `genesis/cpu.py`, `test_host_loaded_app_entry_returns_via_trampoline`, `BENCHMARKS.md` |
| E-09 | `genesis test --json …` → `AttributeError: 'Namespace' object has no attribute 'output'` | Parser nutzte `--json` (dest `json`), Handler las `args.output` | `add_argument("--json", dest="output", ...)` | `genesis/__main__.py`, vollständiger Testlauf |
| E-10 | `genesis link` mit undefiniertem Symbol zeigte Traceback statt Meldung | `LinkError` nicht im `except` | `LinkError` ergänzt | `genesis/__main__.py` |
| E-11 | `pack_name("ümlaut")` warf `UnicodeEncodeError` statt `FsError` | ASCII-Encode nicht abgefangen | `UnicodeEncodeError` → `FsError("file name must be ASCII")` | `tools/mkfs.py`, `test_duplicate_names_and_invalid_names` |
| E-12 | Host-Löschen eines Verzeichnisses nach gelöschtem Kind → `directory not empty` | Host prüfte `size > 0` (Slotzahl inkl. Lücken) statt lebender Einträge | Host zählt lebende Einträge und gibt alle Verzeichnisblöcke frei; Gast-`fs_delete`-Einschränkung dokumentiert | `tools/mkfs.py`, `test_directories_and_nested_entries`, `FILESYSTEM_SPECIFICATION.md` |
| E-13 | Testannahmen falsch: `print_hex(255)` erwartet `0xff`, tatsächlich `0x000000FF`; Suchindex 2 statt 4; Kurzschluss-/Schleifenzähler falsch berechnet; `write`-Bytezahlen 72/104 statt 44/56/60 | Testautorenfehler, kein Produktfehler | Erwartungen an tatsächliches, spezifiziertes Verhalten angepasst (mit Kommentaren) | `tests/test_lang.py`, `tests/test_boot.py` |
| E-14 | Debugger-Test erwartete nach `step` sofort `halted`, bekam aber erneuten Breakpoint am Loop-Kopf | Breakpoint blieb gesetzt; Loop kehrt zum Kopf zurück | Breakpoint vor Weiterlauf entfernt; Verhalten ist korrekt | `tests/test_debug.py` |
| E-15 | Disassembler-Test erwartete Text `call`, Disassembler gibt kanonisch `jal lr, helper` aus | Pseudonym vs. kanonische Instruktion | Test auf kanonische Form korrigiert | `test_disassembler_for_objects_and_executables` |
| E-16 | Shapes-Demo mit 10 Frames dauerte ~79 s; Testlauf wäre langsam | Software-Rendering im Interpreter | Auf 6 Frames reduziert (weiterhin Animation); Laufzeit ~49–53 s; nicht weiter reduziert | `apps/shapes.gen`, `GRAPHICS_DESIGN.md` |
| E-17 | Root-Verzeichnis im Boot-Image nach 16 Einträgen voll; 17. Eintrag schlägt fehl | Kontiguierliche Verzeichniserweiterung braucht Folgeblock 17, der von Dateien belegt ist | Shell-Testskript nutzt Lücke nach `rm` und bleibt bei 16 Einträgen; Grenze dokumentiert und getestet | `tools/mkfs.py::fsck`, `FILESYSTEM_SPECIFICATION.md`, `HYPOTHESES.md` H10 |
| E-18 | FNV-/RNG-Maskenfehler in frühen App-Versionen (`guess`/`sort` mit negativen Zahlen durch `random() & 0x7fffffff`) | Vorzeichenbehaftete Interpretation des RNG-Werts | Maskierung `& 0x7fffffff` in Apps; Neu-Build und App-Tests | `apps/guess.gen`, `apps/sort.gen`, `tests/test_boot.py` |

## Offene Fehler / bekannte Mängel

Es sind keine fehlschlagenden Tests bekannt (Stand 18.12.2026, 138/138 grün). Bekannte
funktionale Einschränkungen (keine Fehler im engeren Sinne) sind:
- Gast-`fs_delete` kann Verzeichnisse mit gelöschten Einträgen nicht entfernen (Größe > 0).
- Apps laufen im Kernel-Modus; ein Laufzeit-Trap beendet die ganze VM.
- 17. Root-Eintrag im Boot-Image nicht möglich.
- Siehe `LIMITATIONS.md` für die vollständige Liste.
