# FORSCHUNG UND TECHNISCHE ANALYSE

Hinweis: Dies ist ein Literatur- und Architekturvergleich (Desk Research, Quellen in
`SOURCES.md`), ergänzt um eigene Experimente, die in `EXPERIMENTS.md`, `BENCHMARKS.md`
und `TEST_RESULTS.md` belegt sind. Es wurden keine fremden Systeme im Rahmen dieses
Projekts vermessen; Aussagen zu x86, ARM, RISC-V usw. sind allgemeine Lehrbuchkenntnisse.

## 1. Vergleichsmatrix Prozessorarchitekturen

| Architektur | Breite/Modell | Kodierung | Stärken | Nachteile | Relevanz für GENESIS |
|---|---|---|---|---|---|
| x86 / x86-64 | CISC, variabel | 1–15 Byte, komplex | Marktverbreitung, Rückwärtskompatibilität, Code-Dichte | sehr komplexer Decoder, Legacy, schwere Hardware-Verifikation | zu komplex für Eigenentwicklung; nur als Negativbeispiel |
| ARM (AArch64) | RISC, 32 Bit fest | Load/Store, bedingte Ausführung teils | Energieeffizienz, einfache Decodierung | Lizenz/Ökosystem, viele Erweiterungen | gutes Vorbild für Load/Store + feste Breite |
| RISC-V | RISC, 32/64, modular | 32 Bit fest | offene Spezifikation, Modularität, Compiler-freundlich | Basis-ISA klein, viele Extensions nötig | wichtigstes Vorbild; GENESIS vereinfacht |
| MIPS | RISC, 32/64 | 32 Bit fest | klare Load/Store-Architektur, Delay Slots | Delay Slots erschweren Compiler/Pipeline | Register-/ABI-Ideen übernommen, keine Delay Slots |
| PowerPC | RISC, 32/64 | 32 Bit fest, viele Opcodes | bedingte Register, Server/Embedded | komplexes Bedingungsmodell | nicht übernommen |
| WebAssembly | Stack-/Register-VM, 32/64 | variabel (LEB128) | sandboxbar, portabel, deterministisch | Stack-Bytecode, Host-Abhängigkeit, SIMD/Threads komplex | Sicherheits-/Portabilitätsidee, aber Register-ISA gewählt |
| JVM | Stack-VM, 32/64 | variabel (Bytecode) | Portabilität, GC, JIT | Stack-Overhead, große Laufzeit, Verifikation nötig | zeigt Stack-VM-Nachteile für kleinen Compiler |
| LLVM IR | SSA-IR, 32/64 | typisiert | mächtige Optimierungen, viele Backends | sehr großer Baukasten, Lernkurve | als Vorbild für spätere IR, nicht implementiert |

**Entscheidung GENESIS:** 32-Bit-RISC-Registerarchitektur, feste 32-Bit-Breite,
Little Endian, 16 Register, Load/Store, 8-Bit-Opcode. Sie ist in wenigen hundert Zeilen
interpretierbar, mit einem einfachen Assembler/Compiler handhabbar und dennoch
allgemein genug für System- und Anwendungscode. 64-Bit und CISC wurden verworfen
(Komplexität, kein Bedarf bei 4 MiB RAM). Ein Stack-CPU-Prototyp wurde nicht gebaut;
die Abwägung ist analytisch (siehe `FAILED_APPROACHES.md`).

## 2. Befehlssatz-Design

- **Feste Breite:** einfacher Fetch/Decode, einfache Adressrechnung, Disassembler und
  Relokationen; Nachteil geringere Code-Dichte als x86/Thumb/Wasm.
- **Formate:** R/I/B/U/SYS. Das B-Format packt zwei 4-Bit-Register über einen vollen
  16-Bit-Offset (Bits 23..16), was die Reichweite gegenüber RISC-V (12 Bit) verdoppelt,
  aber eine Sonderbehandlung im Encoder/Decoder/Assembler verlangt (dokumentiert,
  getestet). Diese Designentscheidung war ein bewusster Kompromiss.
- **Loads/Stores mit 12-Bit-Offset:** Standard-R-Format mit `rs1` als Basis, `rs2` als
  Datenregister und 12-Bit-Offset; Assembler-Syntax `lw rd, imm(rs1)`.
- **Keine Delay Slots:** Compiler und Interpreter bleiben einfach, keine Pseudo-No-Ops.
- **Division durch 0:** Trap statt undefiniertem Wert; `INT_MIN/-1` definiert.
- **Exit/Halt getrennt:** `exit rd` (Programm-Rückgabewert) und `halt imm20`
  (Boot-/Kernelende); `halt` hat zwei Kodierungen (Altlast, in der Spezifikation sichtbar).
- **Atomics:** `lr.w/sc.w` + `amoadd/amoswap/amoxor` vorhanden, aber im Unikernel nicht
  genutzt; nützlich für spätere Threads.
- **Keine FPU/SIMD/Vektor:** nicht implementiert, da kein Bedarf für die Demo-Apps und
  hohe Komplexität; Forschungspunkt für später.
- **Interrupts:** `STATUS`-Bit und `wfi` vorhanden, aber keine Interruptleitungen;
  Traps werden nur durch Instruktionen/Fehler ausgelöst.

## 3. Betriebssystem- und Kernelarchitekturen

| Ansatz | Beispiele | Vorteile | Nachteile | GENESIS-Entscheidung |
|---|---|---|---|---|
| Monolithisch | Linux, BSD | einfache schnelle Aufrufe, ein Adressraum | Fehlerpropagation, große Angriffsfläche | als Unikernel-Variante umgesetzt, ohne MMU |
| Mikrokernel | L4, seL4, MINIX 3 | Isolation, kleine TCB, Wiederstart von Diensten | IPC-Overhead, Komplexität der Dienste | als Zielarchitektur geplant, nicht umgesetzt |
| Hybrid/Modular | Windows NT, macOS/XNU | Kompromiss, Treiber im User-Mode möglich | mehr Mechanismen | verworfen für Prototyp |
| Capability-basiert | seL4, Genode | feingranulare Rechte, Least Privilege | Rechteverwaltung, Aufruf-Overhead | geplant (Capabilities für Dateien/MMIO) |
| Unikernel | MirageOS, IncludeOS | kleine Angriffsfläche, einfaches Booten, keine Kontextwechsel | keine Isolation zwischen Apps, keine Mehrprozessfähigkeit | **gewählt für Meilenstein 5/6** |
| Plan 9 / Unix | Plan 9, xv6 | alles ist Datei, einfache Namen, klare ABI | andere Ziele (Netz, Verteilung) | Ideen für Namespaces/Dateischnittstellen später |

**Konsequenz:** Der aktuelle Kernel erfüllt Meilenstein 4 vollständig und Meilenstein 5
nur teilweise (Dateisystem/Shell/Apps ja, Prozesse/Scheduler/Isolation nein). Der
nächste große Schritt ist ein Microkernel-fähiger Kern mit User-Mode und Nachrichten-IPC.

## 4. Programmiersprachen und Typsysteme

| Sprache/Paradigma | Typen/Speicher | Stärken | Nachteile | Einfluss auf Genesis |
|---|---|---|---|---|
| C | statisch, manuell, schwach | systemnah, klein, portabel | UB, keine Bounds, manuelle Fehler | Syntaxnähe, Low-Level-Builtins, aber striktere Typen |
| C++ | statisch, RAII, Templates | Abstraktion ohne Laufzeitkosten | enorme Komplexität | nicht als Vorbild |
| Rust | statisch, Ownership/Borrowing | Speichersicherheit ohne GC | Lernkurve, Compilerkomplexität | Ownership als Forschungsidee, nicht umgesetzt |
| Go | statisch, GC, Interfaces | einfache Nebenläufigkeit, schnelle Compiles | GC, Laufzeit, nicht systemnah genug | schlichte Syntax, Module/`use` |
| Zig | statisch, manuell, comptime | explizit, kein verstecktes Verhalten | junges Ökosystem | `comptime`-Idee (const folding), keine Übernahme |
| Forth | stackbasiert, untypisiert | extrem klein, interaktiv | schwer lesbar, keine Typsicherheit | verworfen (Stack-VM nur analysiert) |
| Lisp | dynamisch, Makros, Listen | Homoikonizität, Metaprogrammierung | Laufzeit/Performance, ungewohnte Syntax | keine Übernahme |
| WebAssembly | typsicher, sandboxed | Portabilität, Verifikation | Stack-Bytecode, Host-API nötig | Sicherheitsvorbild |
| Java/JVM | statisch, GC, Bytecode | Portabilität, JIT, Tools | Startup, Speicher, Komplexität | verworfen |
| Genesis (gewählt) | statisch, strikt, manuell | kleine Compilerfläche, Bounds-Checks, Low-Level | wenig Ausdrucksstärke, kein Heap/Generics | **umgesetzt** |

**Sprachkern:** imperativ, statisch typisiert (`int`, `bool`, `ptr`, `void`,
`[T; N]`), `let [mut]`, Funktionen, Rekursion, `if/while/for..`, Module per `use`,
Array-Bounds-Checks, konstante Ausdrücke, Low-Level-Builtins. Forscherische Ideen aus
Abschnitt 10 (Ressourcenbudgets, Seiteneffektprüfung, Vor-/Nachbedingungen, Contracts,
Capability-Typen, Compile-Time-Tests, deterministische Modi) wurden **nicht** in die
Sprache integriert; sie bleiben Hypothesen (siehe `HYPOTHESES.md`).

## 5. Speicherverwaltung

| Verfahren | Eigenschaften | Eignung | Status |
|---|---|---|---|
| Stack + statische Daten | O(1), kein Allokator, keine Fragmentierung | perfekt für Unikernel/kleine Apps | **implementiert** |
| Manueller Heap (Free-List, Buddy, Slab, Arena) | Flexibilität, Fragmentierung, Fehlerquellen | nötig für dynamische Daten | nicht implementiert |
| Paging + MMU | Isolation, Schutz, Copy-on-Write | Voraussetzung für Prozesse | nicht implementiert |
| Garbage Collection | automatische Freigabe | Komfort, Laufzeit/Overhead | verworfen für Systemsprache, nicht implementiert |
| Ownership/Borrowing (Rust-artig) | statische Speichersicherheit | hohe Compilerkomplexität | nicht implementiert |

## 6. Compiler- und Optimierungsforschung

- **IR-Wahl:** Stack-IR, TAC, SSA, CFG, High-/Low-Level-IR wurden verglichen;
  GENESIS nutzt derzeit **keine IR** (AST → Assembly), was die Implementation klein
  hält, aber Optimierungen begrenzt. SSA/CFG-IR ist der geplante nächste Schritt.
- **Optimierungen:** Constant Folding, Constant Propagation, Branch Elimination,
  Algebraic Identities und Dead Statements sind im AST-Optimizer ab O1 aktiv;
  Messungen zeigen auf den Apps kaum Größenänderung (siehe `BENCHMARKS.md`).
  DCE, CSE, Copy Propagation, Inlining, TCO, Loop Unrolling, LICM, Strength Reduction,
  Peephole, Escape Analysis, Register Allocation, Scheduling, PGO, LTO und
  Bounds-Check-Elimination sind **nicht implementiert**.
- **Registerallokation:** nicht vorhanden; der Codegen nutzt `a0`/Stack. Das ist
  langsam, aber korrekt und deterministisch.
- **Differentialtesting:** O0 vs. O2/O3 auf Testprogrammen (Ausgabe/Exit-Code gleich)
  vorhanden; kein flächendeckendes generatives Differentialtesting.

## 7. Determinismus, Virtualisierung, Sicherheit

- Deterministische VM (Timer = Zyklen, fester RNG-Seed, keine echte Zeit) ermöglicht
  exakte Snapshot-/Resume-Tests.
- Interpretation ist einfach und portabel, aber langsam (≈ 0,5 Mio. Instruktionen/s;
  Dispatch-Optimierung, Decode-Cache, Block-/JIT-Kompilierung sind nicht implementiert).
- Isolation Host/Gast: nur über die begrenzte Python-VM (RAM/VRAM/MMIO/Disk-Bytearray);
  innerhalb des Gasts keine Isolation.
- Formale Verifikation: keine Beweise; nur Property-/Fuzz-/Unit-Tests. Dijkstra/Hoare
  und CompCert/seL4 zeigen den Weg für spätere formale Kerne (siehe `SOURCES.md`).

## 8. Forschungsfragen (Abschnitt 32) — Antwortstatus

| # | Frage | Status im Projekt |
|---|---|---|
| 1 | Befehlsformate für kleine Compiler | **teils belegt:** feste 32-Bit-Formate + Load/Store vereinfachen Codegen/Assembler; B-Format-Sonderfall dokumentiert. Kein Vergleich zu variablen Formaten implementiert. |
| 2 | Stack- vs. Registerarchitektur | **analytisch:** Register gewählt; kein Stack-Prototyp vermessen. |
| 3 | Instruktionen für kleinere Programme | **offen:** nur konstatiert, dass 16-Bit-Immediates/`li`-Expansion Größe sparen; keine systematische Studie. |
| 4 | Effiziente Interpretation | **gemessen:** aktueller Interpreter ≈ 0,46–0,56 Mio. Zyklen/s; Dispatch-Cache/JIT nicht umgesetzt. |
| 5 | Größter Nutzen eigener Optimierungen | **teilweise gemessen:** AST-Folding zählt 37–59 Ausdrücke, ändert App-Größe aber kaum (nur shapes −16 B). |
| 6 | Robustes OS mit wenig Speicher | **teilweise:** kleiner Kernel (91 KB) robust gegen FS-Fehler (Recovery-Shell); keine Prozessisolation. |
| 7 | Speicherstrategie für kleine VMs | **belegt für Prototyp:** Stack/statisch reicht für Apps; Heap/Paging offen. |
| 8 | Seiteneffekte beim Kompilieren prüfen | **nicht implementiert**, Hypothese H8. |
| 9 | Sprachfeatures gegen Fehler | **teilweise:** strikte Typen, Immutabilität, Bounds-Checks; Wirkung nicht in Studien gemessen. |
| 10 | Reproduzierbares Bootstrapping | **offen:** Stage 0/1; deterministische Kompilierung nicht als Bit-Identität nachgewiesen. |
| 11 | Scheduler für gemischte Lasten | **nicht untersucht:** kein Scheduler implementiert. |
| 12 | Dateisystem gegen Schreibabbruch | **nicht belegt:** keine Journaling/COW; nur Korruptionserkennung. |
| 13 | Dynamische Rekompilierung | **nicht implementiert**, keine Messung. |
| 14 | Optimierungen zur Instruktionsreduktion | **offen:** nur AST-Folding/Branch-Elimination; Wirkung auf dynamische Instruktionen nicht gemessen. |
| 15 | Compiler erkennt eigene Optimierungsfehler | **nicht implementiert:** Differentialtest O0/O2 als Ansatz. |
| 16 | HW/OS gemeinsam optimieren | **theoretisch:** MMIO/Framebuffer-Kosten sichtbar; keine Co-Optimierung. |
| 17 | Deterministisch testen | **belegt:** deterministische VM, Snapshots, feste Seeds; Snapshot-Resume-Test grün. |
| 18 | Native Software unabhängig vom Host | **teilweise:** Gastcode/OS/Toolchain laufen auf eigener ISA; VM/Compiler in Python als Host-Abhängigkeit. |
| 19 | Langfristige technische Schulden | **dokumentiert:** Unikernel, fehlende IR/Regalloc, kontiguierliches FS, Python-Interpreter u. a. in `TECHNICAL_DEBT.md`. |
| 20 | Plattform mit minimalen Abhängigkeiten | **teilweise:** nur Python-Stdlib; Host-Python und POSIX-Terminal bleiben nötig. |
