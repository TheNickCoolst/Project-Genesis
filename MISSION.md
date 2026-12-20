# MISSION

## Auftrag

Ein vollständiges, eigenständiges Computerökosystem „GENESIS“ entwickeln: eigene
Prozessorarchitektur, eigener Maschinenbefehlssatz, VM/Emulator, Assembler, Linker,
Programmiersprache, Compiler, Laufzeit, Standardbibliothek, Bootloader, Kernel,
Dateisystem, Shell, GUI, Entwicklungswerkzeuge und native Anwendungen. Die Komponenten
müssen tatsächlich zusammen funktionieren; Ergebnisse, Tests und Benchmarks dürfen nicht
erfunden werden. Der langfristige Höhepunkt ist ein in Genesis geschriebener Compiler,
der seinen eigenen Quellcode kompiliert (Self-Hosting).

Der ursprüngliche Auftrag ist auf 336 Stunden und einen langfristigen Ausbau angelegt.
Dieser Arbeitsstand ist ein ehrlicher, reproduzierbarer Meilenstein innerhalb dieses
Auftrags – kein fertiges Endprodukt. Es wurde nur das umgesetzt und beansprucht, was in
diesem Repository tatsächlich implementiert und überprüft ist.

## Leitprinzipien

1. **Ehrliche Statusangaben:** Jede Komponente ist als implementiert/getestet, teilweise,
   Demo, geplant oder nicht implementiert gekennzeichnet.
2. **Eigene Technik statt Umbenennung:** Der Gast läuft ausschließlich als GENESIS-
   Maschinencode auf der eigenen 32-Bit-VM. Python ist nur Host-Werkzeug.
3. **Kleiner funktionierender Kern vor großer unfertiger Breite:** Boot → Kernel → Shell →
   Dateisystem → native Apps → GUI-Demo funktioniert Ende-zu-Ende.
4. **Reproduzierbarkeit:** Fester Build-Befehl, deterministische VM, gespeicherte
   Testergebnisse und Benchmarks, versionierte Quellen.
5. **Sicherheit durch Validierung:** Formate, Loader, Dateisystem und Compiler prüfen
   Eingaben; Fuzzing-Tests decken Parser/Formatleser ab.

## Erreichte Meilensteine (Level 1–10)

| Level | Name | Status | Begründung |
|---|---|---|---|
| 1 | Virtueller Prozessor | **erreicht** | Eigene ISA/CPU führt Maschinenprogramme aus; 18 ISA- und 39 CPU/VM-Tests. |
| 2 | Assembler-System | **erreicht** | Assembler, Disassembler, Linker, GENO1/GEX1; mehrstufige Programme, Relokationen, Roundtrips. |
| 3 | Eigene Programmiersprache | **erreicht (Kern)** | Genesis-Quellen werden über eigenen Compiler in lauffähigen Maschinencode übersetzt; Sprachumfang begrenzt. |
| 4 | Bootfähiger Kernel | **erreicht** | Stage-1-Bootloader prüft Header/FNV und startet Kernel aus dem Disk-Image; Recovery-Shell bei FS-Fehler. |
| 5 | Eigenständiges Betriebssystem | **teilweise** | Dateisystem, Shell, native Programme, Speicherung funktionieren; Prozesse, Threads, Scheduler und Isolation fehlen. |
| 6 | Grafisches Betriebssystem | **Demo** | Nativer Framebuffer, Desktop-Demo und 3D-Demo aus Gastcode; keine interaktive Fensterverwaltung, Maus oder Widgets. |
| 7 | Entwicklungsplattform | **nicht erreicht** | Host-Toolchain (Compiler, Debugger, Test-Runner) funktioniert; innerhalb von GENESIS gibt es keinen Compiler/Editor-Workflow zum Kompilieren und Testen. |
| 8 | Selbstkompilierung | **nicht erreicht** | Nur Stage 0/1: Compiler in Python. Kein in Genesis geschriebener Compiler. |
| 9 | Hardwarekompatibilität | **nicht erreicht** | Keine Verilog-/SystemVerilog-Beschreibung, keine Hardware-Testbench, keine FPGA-Synthese. |
| 10 | Reproduzierbares Ökosystem | **teilweise** | Dokumentierte Schnittstellen, feste Build-/Test-/Benchmark-Befehle, gespeicherte JSON-Ergebnisse; Builds nicht bit-reproduzierbar über Umgebungen garantiert, keine vollständige Abdeckung aller Ökosystemteile. |

## Abgrenzung

Nicht Bestandteil dieses Stands und nicht als erledigt beansprucht: Netzwerkstack,
Paketmanager, Datenbank, IDE, Self-Hosting, Multicore, JIT, MMU/Prozessisolation,
Hardwarebeschreibung, formale Verifikation mit Beweisen, 1.000+ Tests, 150+ dokumentierte
Iterationen. Diese Punkte sind in [ROADMAP.md](ROADMAP.md), [NEXT_STEPS.md](NEXT_STEPS.md)
und [TECHNICAL_DEBT.md](TECHNICAL_DEBT.md) priorisiert.
