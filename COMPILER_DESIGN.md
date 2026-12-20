# COMPILER-DESIGN (GENESIS-CC)

## Pipeline (implementiert)

```
Quelle (.gen)
  └─ use-Expansion   (resolve_uses, max. Tiefe 16, lib/ + -I)
  └─ Lexer           (genesis/lang/lexer.py)      -> Tokens mit Zeile/Spalte
  └─ Parser          (parser.py)                  -> AST (ast.py)
  └─ Sema/Typprüfung (sema.py)                    -> Analysis, Symbole, const_value
  └─ AST-Optimizer   (optimizer.py)               -> AST + OptStats (ab O1)
  ├─ opt_level 0/1 oder backend="stack":
  │    Stack-Codegen (codegen.py)                 -> GENESIS-Assembly (Text)
  └─ opt_level >= 2 und backend="auto"/"ir":
       3-Adress-IR   (ir.py)                      -> Basisblöcke + CFG + IRFunction
       [nur opt_level >= 3] IR-Optimierer (ir_opt.py) -> IR + IROptStats
       Liveness + lineare Scan-Allokation (regalloc.py)
       IR-Codegen    (ir_codegen.py)              -> GENESIS-Assembly (Text)
  └─ GENESIS-ASM     (genesis/asm.py)             -> GENO1-Objekt
  └─ GENESIS-LINK    (genesis/linker.py)          -> GEX1-Executable
```

Backend-Wahl: `Compiler(opt_level=1, include_dirs=None, backend="auto")` und
`compile_source`/`compile_file` akzeptieren `backend` in `"auto" | "stack" | "ir"`
(ungültig → `ValueError`). `"auto"` wählt ab `opt_level >= 2` das IR-Backend, darunter
das Stack-Backend. `"stack"` erzwingt den Stack-Codegen (Referenz/Differentialtests),
`"ir"` erzwingt das IR-Backend. `CompileResult` enthält zusätzlich `backend`,
`ir_stats`, `regalloc_stats` und `ir_opt_stats` (nur O3, sonst `None`; hinten
angehängt). `IRError`/Codegen-Fehler werden als `CompileError` mit Stage `codegen`
gemeldet.

Die gemeinsamen 32-Bit-Faltregeln für Sema, IR-Optimierer und IR-Codegen stehen in
`genesis/lang/constfold.py`.

**Bewusst nicht implementiert:** SSA-Form, CSE, LICM, Inlining, Register Coalescing,
Interval Splitting, Kalibrierung über mehrere Backends, Instruction Scheduling,
Tail-Call-Optimierung, Loop-/Bounds-Check-Elimination für dynamische Indizes, Escape
Analysis, PGO, LTO. Der Compiler ist ein Stage-0/1-Hostcompiler in Python;
Self-Hosting (Stage 2–5) fehlt. Einfache IR-Optimierungen (Falten, Identitäten,
lokale Copy-/Konstanten-Propagation, DCE, CFG-Cleanup) laufen ausschließlich bei O3.

## Lexer und Parser

- Handgeschriebener Lexer mit Zeilen-/Spaltenzählung; Fehler `LexError` mit Hinweis.
- Recursive-Descent-Parser; Präzedenzkletterung für Binäroperatoren:
  `||` < `&&` < `== !=` < `< <= > >=` < `|` < `^` < `&` < `<< >>` < `+ -` < `* / %`,
  unäre Operatoren `- ! ~`; Postfix `[index]`, Calls; Primärliterale, Strings, Arrays.
- `for`-Ranges `..`/`..=` werden in eine Zählschleife mit Abbruchbedingung übersetzt
  (AST behält `inclusive`-Flag).
- Compound-Zuweisungen `+= -= *= /= %= &= |= ^= <<= >>=` werden als Binäroperation plus
  Zuweisung geparst (Lexer: `<<=`, `>>=`, `&=`, `|=`, `^=` als Multi-Ops).
- Fehlermeldungen enthalten erwartete/gefundene Tokens und `help:`-Hinweise
  (z. B. `expected ';'`, `unexpected character`).

## Semantische Analyse

- Deklarationen: `const` (compilezeitkonstant, auch negative/verkettete Ausdrücke),
  globale `var` mit Init (Zahl, Bool, String, Array-Literal, `zeros`), Funktionen.
- Namensauflösung mit lexikalischen Scopes; doppelte Deklarationen in gleicher Ebene
  und Kollisionen zwischen Konstanten/Globals/Funktionen sind Fehler.
- Typprüfung aller Ausdrücke/Statements; strikte Gleichheit; `&&`/`||` nur `bool`;
  Array-Länge im Typ; Index `int`; Funktionsargumentanzahl/-typen; Rückgabepfad-Analyse
  (`_always_returns`: `return`, `if/else` mit beiden Pfaden, Blöcke).
- Konstantenauswertung (`const_value` an AST-Knoten) mit Schutz vor Division/Modulo
  durch 0; Shift-Beträge werden mit `& 31` maskiert (keine Fehler).
- Mutabilitätsprüfung: Zuweisung an `let`/Parameter/`const`/Funktion ist Fehler mit
  Hinweis „declare it with `let mut`“; Array-Ganzzuweisung verboten.
- Compound-Zuweisungen sind nur für die Operatoren `+ - * / % & | ^ << >>` und nur
  für `int`-Ziele erlaubt (auch Array-Elemente von `let mut`-Arrays); ein Bool-Ziel
  ergibt `compound assignment requires an int target`.
- Sema reserviert Stack-Offsets pro Funktion (`VariableSymbol.offset`, `frame_size`),
  String-Interning im Datensegment und globale Layouts.

## Optimierungen (Stand)

Der AST-Optimizer läuft ab `opt_level >= 1` und zählt:
- **Constant Folding** (AST-Knoten mit `const_value` werden durch Literale ersetzt;
  Boolesche Konstanten, Unäres, Binäres) und
- **Algebraische Identitäten** (`x + 0`, `0 + x`, `x * 1`, `1 * x`, `false && x`,
  `true || x`).
Ab `opt_level >= 2` kommt **Constant Branch Elimination** (`if true/false`,
`while false`) hinzu. Constant Propagation und Dead-Statement-Entfernung sind nicht
implementiert (`removed_statements` bleibt 0).
- `opt_level >= 2` aktiviert zusätzlich das IR-Backend (lineare Registerallokation,
  Peepholes bei der Senkung, Bounds-Check-Elimination für konstante Indizes).
  O2 führt **keine** IR-Optimierungspässe aus (`ir_opt_stats is None`) und bleibt
  dadurch die unveränderte Benchmark-Baseline.
- `opt_level >= 3` führt zusätzlich den IR-Optimierer (`genesis/lang/ir_opt.py`) aus
  (Details unten); O3 ist damit nicht mehr identisch mit O2.

**Messergebnis (siehe `BENCHMARKS.md`):** Der AST-Optimizer allein (O1/Stack) ändert die
Executable-Größe kaum (aktuell nur `shapes` −32 Byte; 26.464 → 26.432 B). Das
IR-Backend ab O2 verkleinert `fib`, `sort`, `desktop`, `shapes` gegenüber O0 um
58,4–60,7 % (z. B. `fib` 13.908 → 5.572 Byte) und reduziert die dynamischen
Instruktionen gegenüber Stack O2 um 62–88 % (historische Baseline 18.12.2026: `fib`
39.871 → 15.123). O3 senkt gegenüber O2 am 19.12.2026 die Größe um 0,53–1,05 % und
die dynamischen Instruktionen um 0,24–1,44 % (`fib` 5.572 → 5.540 B, 15.006 → 14.790
Instruktionen; Exit/Frames/Ausgabe identisch; `BENCHMARKS.md` Abschnitt 5). Die
18.12.-Werte in Abschnitt 4 bleiben die reproduzierbare O2-Baseline.

## IR-Optimierer (`genesis/lang/ir_opt.py`, nur O3)

`optimize_ir(program, max_rounds=8)` iteriert bis zum Fixpunkt (maximal 8 Runden) über
alle Funktionen und liefert `(program, IROptStats)`. Die Pässe sind bewusst konservativ
und blocklokal bzw. CFG-weit ohne Datenflussanalyse über Schleifen hinweg:

- **Konstantenfalten:** unäre (`-`, `!`, `~`) und binäre Operationen mit zwei
  Immediates; Division/Modulo durch 0 oder mit unbekanntem Divisor werden nie gefaltet.
- **Identitäten:** `x + 0`, `0 + x`, `x - 0`, `x * 1`, `1 * x`, `x * 0`, `0 * x`,
  `x / 1`, `x % 1`, `x & 0`, `x | 0`, `x ^ 0`, `x << 0`, `x >> 0`, `x & 0xFFFFFFFF`
  sowie `x - x` (→ 0), `x & x` (→ `x`), `x | x` (→ `x`), `x ^ x` (→ 0) und
  Vergleiche mit identischen Operanden (`x == x`, `x <= x`, `x >= x` → `true`;
  `x != x`, `x < x`, `x > x` → `false`).
- **Kontrollfluss-Falten:** `Branch(Imm)` → `Jump`/entfernt, `BranchCmp(Imm, Imm)`
  → `Jump` (oder entfernt), `BranchCmp`/`Branch` mit identischen Operanden/Zielen.
- **Lokale Copy- und Konstanten-Propagation:** pro Basisblock werden `Copy`- und
  `Const`-Zuordnungen auf spätere Leseoperanden und Terminatoren angewandt und bei
  Neudefinition des Registers invalidiert; Selbst-Copies werden entfernt.
- **Dead-Code-Elimination:** Liveness-basiert werden reine Instruktionen ohne lebendes
  Ziel entfernt. Calls, Stores, Bounds-Checks, Traps und Exits gelten immer als
  Seiteneffekt und bleiben erhalten; division by zero wird nie entfernt.
- **CFG-Cleanup:** unerreichbare Basisblöcke werden entfernt; Sprungketten über Blöcke,
  die nur aus einem `Jump` bestehen, werden gefädelt (Jump Threading).

`IROptStats` zählt `folded`, `identities`, `propagated`, `dead_removed`,
`blocks_removed`, `jumps_threaded` und `rounds`. Bewusste Grenzen: keine CSE, kein
LICM, kein Inlining, keine globale Propagation über Blockgrenzen, keine SSA-Form,
keine Bereichsanalyse für Bounds-Checks.

## IR und CFG (`genesis/lang/ir.py`)

- **Form:** 3-Adress-Code (TAC), **nicht SSA**; Werte liegen in virtuellen Registern
  oder als Immediates vor. Jede Funktion hat `BasicBlock`s mit eindeutigen `.L`-Labels,
  Fallthrough bzw. expliziten Terminatoren (`Jump`, `Branch`, `BranchCmp`, `Return`);
  `Trap`/`Exit` sind Instruktionen.
- **Aufbau:** `IRBuilder` übersetzt den typgeprüften AST in IR-Instruktionen
  (Arithmetik, Vergleiche, Loads/Stores, Array-Zugriffe mit BoundsCheck, Call/CallIndirect;
  Parameter- und Call-Argumente werden per Parallel-Move bewegt, Rückgaben stehen in
  `a0`) und schließt Basisblöcke an Kontrollfluss- und Terminator-Grenzen.
  Kurzschlussoperatoren, `if`/`while`/`for`, `break`/`continue` erzeugen explizite Kanten.
- **Speichermodell:** Skalare lokale Variablen, nicht-adressgenommene Parameter und
  For-Variablen werden zu virtuellen Registern befördert. Arrays, globale Variablen,
  String-Literale und Variablen, deren Adresse mit `addr(x)` genommen wird, bleiben im
  Stack-Frame bzw. Datensegment. Lokale Zugriffe nutzen `LoadFrame`/`StoreFrame`/
  `FrameAddr`, globale `LoadGlobal`/`StoreGlobal`/`GlobalAddr` (fp/sp-relativ bzw.
  absolut).
- **CFG/Liveness:** `compute_cfg` erzeugt Nachfolgerkanten je Terminator;
  `compute_liveness` iteriert Use/Def-Mengen bis zum Fixpunkt (Live-in/Live-out pro
  Block). `IRStats` zählt Funktionen, Basisblöcke, Kanten, Instruktionen, Terminatoren
  und Calls.
- **Bounds-Check-Elimination (nur konstante Indizes):** Ein `BoundsCheck` mit
  `Imm < Arraylänge` wird entfernt; `Imm >= Länge` wird als `ebreak 0xBA` ausgegeben.
  Für dynamische Indizes bleibt der Laufzeit-Check (`bltu index, length, ok; ebreak 0xBA;
  ok:`) erhalten; eine Bereichsanalyse für Schleifenindizes fehlt.
- **Phasenstatistik:** `ir_stats` (Funktionen, Blöcke, Kanten, Instruktionen, Terminatoren,
  Calls), `regalloc_stats` und `ir_opt_stats` (nur O3: `folded`, `identities`,
  `propagated`, `dead_removed`, `blocks_removed`, `jumps_threaded`, `rounds`) stehen
  im `CompileResult`.

## Registerallokation (`genesis/lang/regalloc.py`)

- **Interfaces:** 16 ISA-Register (inkl. read-only `pc`); fix reserviert sind `zero`,
  `fp`, `sp`, `lr`, `pc` sowie Scratch `t1`, `t2`. Allokierbar sind **`a0..a7` und
  `t0`** (10 Register).
- **Intervalle:** Aus Block-Liveness und Layoutpositionen werden Intervalle pro
  virtuellem Register gebildet (`start`, `end`); `touch` hält das Minimum/Maximum über
  Blockgrenzen monoton. Ein Intervall endet am letzten Gebrauch; Expiry mit
  `end <= start` erlaubt Register-Reuse am selben Befehl (Lowerings lesen Operanden vor
  dem Schreiben des Ziels).
- **Linearer Scan:** Sortierung nach Start, aktive Intervalle, Freigabe abgelaufener
  Register, Zuteilung eines freien Registers oder Spill. Alle allokierbaren Register
  sind caller-saved; daher wird jedes über einen `Call`/`CallIndirect` hinweg lebende
  virtuelle Register **erzwungen gespillt** (Spill-Everywhere, keine Save/Restore-
  Optimierung um Calls). Ob ein Wert einen Call überlebt, wird instr-genau mit einer
  Rückwärts-Liveness-Analyse bestimmt (`_live_across_calls`); das erfasst auch
  schleifengetragene Werte, deren lineares Intervall erst am Call beginnt, und nimmt
  Call-Ziele aus. Zusätzlich entstehen **Druck-Spills**, wenn mehr als 10 virtuelle
  Register gleichzeitig aktiv sind.
- **Spill-Slots:** Jeder gespillte Wert erhält einen eigenen 4-Byte-Slot unterhalb des
  Original-Frames. Der IR-Rumpf hält `sp = fp - total_frame` konstant; Spill-Slots
  werden sp-relativ adressiert (`lw/sw off(sp)`), Original-Frame-Slots fp-relativ
  (`sp`-Fallback bzw. `li`-Adressbildung bei großen Frames). Wegen des 16-Bit-Offsets
  sind höchstens 8192 Spill-Slots pro Funktion adressierbar; darüber meldet der
  Codegen einen `IRError` (CompileError, Stage `codegen`).
- **Statistik:** `virtual_registers`, `intervals`, `allocated_registers`, `spilled`,
  `forced_spills`, `pressure_spills`, `spill_slots`, `call_sites`, `max_active`,
  `registers_used`.
- **Grenzen:** keine Intervall-Aufspaltung (ein durchgehend gespilter Wert bleibt im
  ganzen Intervall gespilt), kein Coalescing, keine SSA-basierte Allokation, feste
  Registerklassen (keine FPU/SIMD). In `fib`/`sort` sind alle Spills call-bedingt; in
  `desktop`/`shapes` kommen 3 bzw. 4 Druck-Spills hinzu.

## IR-Codegen (`genesis/lang/ir_codegen.py`)

- **Prolog/Epilog:** `push fp`, `push lr`, `mov fp, sp`, Frame-Reservierung inkl.
  Spill-Slots; Epilog stellt `sp = fp` wieder her, `pop lr`, `pop fp`, `ret`.
- **Parallel Moves:** Parameter werden aus `a0..a7` in Zielregister/Slots bewegt;
  Call-Argumente aus virtuellen Registern nach `a0..a7`. Zyklen werden über das
  Scratch-Register `t1` gebrochen; ungenutzte Parameter werden übersprungen.
  Rückgabe in `a0`.
- **Lowering/Peepholes:** Direkte Immediate-Formen (`addi`, `subi`, `andi`, `ori`,
  `xori`, `shli`, `sari`) statt Materialisierung + Registeroperation; `Imm(0)` nutzt
  das `zero`-Register, andere Immediates und gespillte Werte werden für Leseoperanden
  über `_operand_reg` in Scratch-Register geladen; `_operand_to_reg` materialisiert in
  ein festes Zielregister (`Return`/`Exit`). Fallthrough zwischen Blöcken vermeidet
  unnötige Sprünge; `BranchCmp` mit konstanten Operanden wird gefaltet; Calls nutzen
  `call`/`jalr`; Zusatzlabels der IR-Codegen-Stufe heißen `.Lretir_*`/`.Lzf_*`/
  `.Lze_*`/`.Lbc_*` (Block-Labels `.L*` kommen aus dem Builder).
- **Speicher/Bounds:** Frame- und Spill-Zugriffe wie oben; globale Variablen und Arrays
  über absolute Adressen; Arrayzugriffe prüfen dynamische Indizes mit `bltu ...`
  (Sprung über `ebreak 0xBA`); nicht mit Array-Literal initialisierte lokale Arrays
  werden per Zero-Fill-Schleife (`ZeroFrame`) genullt, Array-Literale elementweise
  gespeichert.
- **Entry:** Wrapper `_start: call fn_main; exit a0`; Apps werden mit
  `entry_symbol=fn_main` gelinkt, damit die Shell `fn_main` per `call_ptr` aufrufen kann.

## Stack-Backend (`genesis/lang/codegen.py`)

- Bleibt Referenzpfad für O0/O1 und Differentialtests: Ausdrücke werden auf dem Stack
  gehalten, Ergebnisse nach `a0`; Funktionsargumente werden von links nach rechts
  ausgewertet und auf den Stack gelegt, danach in umgekehrter Reihenfolge nach `a0..a7`
  gepoppt; Statements mit Labels und `beq a0, zero, ...`; Arrayzugriffe mit
  `bltu index, length, ok; ebreak 0xBA; ok:`.
- Enthält seit 18.12.2026 einen Fix für uninitialisierte skalare `let`-Deklarationen
  (`let mut x: int;` initialisiert mit `movi a0, 0` statt eines `NoneType`-Fehlers).
- Prolog `push fp; push lr; mov fp, sp; addi sp, sp, -frame_size`; Parameter werden in
  Slots gespeichert; Epilog `mov sp, fp; pop lr; pop fp; ret`.

## Diagnosemodell

`Diagnostic(file, line, col, stage, message, hint)`; `CompileError` trägt zusätzlich
`.stage`, `.message`, `.hint` und formatiert `datei:zeile:spalte: error[stage]: ...`.
Die Fehlerkategorien werden in `tests/test_lang.py` (18 Diagnosefälle plus Fuzzing)
geprüft. Backend-/Assembler-Fehler werden als „internal compiler bug“ markiert;
IR-/Codegen-Fehler werden mit Stage `codegen` gemeldet.

## Teststrategie (`tests/test_lang.py`, 39 Tests)

- Lexer/Parser/Sema-Fehlerfälle, Mutabilität, Bounds-Traps, Rekursion, 8-Argumente-ABI,
  Arrays, Zeiger-Builtins, Stdlib-Aufrufe, Compound-Zuweisungen (`&= |= ^= <<= >>=`
  inkl. Array-Elemente, Stack und IR) und 12 neue Stdlib-Helfer.
- **IR direkt:** CFG-Kanten und Liveness, Backend-Wahl/Statistiken, Registerdruck-
  Spills (`pressure_spills > 0`), Call-Clobber-Spills (`forced_spills >= 1`).
- **IR-Optimierer direkt:** Falten, Identitäten, Copy-/Konstanten-Propagation,
  Branch-Faltung, unreachable Blöcke, Jump-Threading, DCE; separater Test, dass
  Division durch 0, Bounds-Checks, Stores und Calls erhalten bleiben.
- **Differential:** 9 feste Feature-Quellen (Arithmetik/Bool, Kurzschluss, Schleifen,
  Rekursion/8-Arg-ABI, Arrays/Globals/`addr`, Zero-Array/uninit, Stdlib,
  Pointer-Builtins, `exit`) gegen O1 Stack, O2 Stack und O2 IR; 24 generierte
  Programme O1 Stack vs. O2 IR; Apps
  `fib`/`sort` differentiell inklusive ≥ 20 %-Instruktionscheck (`fib`);
  `sort`-Ausgabe mit normalisierter Timer-Zeile. Traps werden in Stack und IR geprüft.
- **O3:** dieselben 9 festen Quellen plus dieselben 24 generierten Programme (gleiche
  Seeds wie O2) differentiell O1 Stack vs. O2 IR vs. O3 IR (Output/Exit/Fault gleich);
  Apps `fib`/`sort` O2 vs. O3 inkl. `code_size(O3) <= code_size(O2)`;
  Snapshot/Resume mitten im Lauf liefert identischen Zustand; O2 hat
  `ir_opt_stats is None`, O3 nicht. Der Regalloc-Regressionstest prüft zusätzlich
  direktes Custom-IR-Programm mit Call-Clobber in einer Schleife.
- **Integration:** Alle 8 Apps kompilieren mit IR; Kernel mit O2/IR bootet und ruft
  `fib.gx` per Shell/`call_ptr` auf (Exit 25, `25 primes`).
- **Grenzen:** Differentialtests sind stichprobenartig (24 generierte Programme, ein
  Generator), keine formale Semantikreferenz, keine Coverage-Messung; GUI-Framebuffer
  werden mit IR nur auf Frames/Exit/Output geprüft, nicht pixelweise gegen Stack
  verglichen; die O3-Pässe sind lokal/konservativ, und der O3/O2-Benchmark umfasst
  vier Apps (0,53–1,05 % kleinere Executables, 0,24–1,44 % weniger dynamische
  Instruktionen).
- **Fuzzing:** 90 zufällig mutierte Quellen und 100 zufällige Token-Folgen dürfen nur
  `CompileError` werfen, keinen Python-Absturz.
