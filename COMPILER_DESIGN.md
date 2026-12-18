# COMPILER-DESIGN (GENESIS-CC)

## Pipeline (implementiert)

```
Quelle (.gen)
  └─ use-Expansion (resolve_uses, max. Tiefe 16, lib/ + -I)
  └─ Lexer            (genesis/lang/lexer.py)  -> Tokens mit Zeile/Spalte
  └─ Parser           (parser.py)              -> AST (ast.py)
  └─ Sema/Typprüfung  (sema.py)                -> Analysis, Symbole, const_value
  └─ AST-Optimizer    (optimizer.py)           -> AST + OptStats
  └─ Codegen          (codegen.py)             -> GENESIS-Assembly (Text)
  └─ GENESIS-ASM      (genesis/asm.py)         -> GENO1-Objekt
  └─ GENESIS-LINK     (genesis/linker.py)      -> GEX1-Executable
```

**Nicht implementiert:** eigene Intermediate Representation (SSA/TAC/CFG),
IR-Optimierungen, Registerallokation (Codegen ist stackorientiert: Ausdrücke werden
auf dem Stack gehalten, Ergebnisse nach `a0`), Instruction Scheduling, Inlining,
Tail-Call-Optimierung, Loop-Optimierungen, Peephole, Escape Analysis, PGO, LTO,
Bounds-Check-Elimination. Der Compiler ist ein Stage-0/1-Hostcompiler in Python;
Self-Hosting (Stage 2–5) ist nicht enthalten.

## Lexer und Parser

- Handgeschriebener Lexer mit Zeilen-/Spaltenzählung; Fehler `LexError` mit Hinweis.
- Recursive-Descent-Parser; Präzedenzkletterung für Binäroperatoren:
  `||` < `&&` < `== !=` < `< <= > >=` < `|` < `^` < `&` < `<< >>` < `+ -` < `* / %`,
  unäre Operatoren `- ! ~`; Postfix `[index]`, Calls; Primärliterale, Strings, Arrays.
- `for`-Ranges `..`/`..=` werden in eine Zählschleife mit Abbruchbedingung übersetzt
  (AST behält `inclusive`-Flag).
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
  durch 0 und ungültigen Shift-Werten; `_const_expr_value` für `const` und Array-Längen.
- Mutabilitätsprüfung: Zuweisung an `let`/Parameter/`const`/Funktion ist Fehler mit
  Hinweis „declare it with `let mut`“; Array-Ganzzuweisung verboten.
- Sema reserviert Stack-Offsets pro Funktion (`VariableSymbol.offset`, `frame_size`),
  String-Interning im Datensegment und globale Layouts.

## Optimierungen (Stand)

Der Optimizer läuft ab `opt_level >= 1` und zählt:
- **Constant Folding** (AST-Knoten mit `const_value` werden durch Literale ersetzt;
  Boolesche Konstanten, Unäres, Binäres),
- **Constant Branch Elimination** (`if true/false`, `while false`),
- **Dead Statement Removal** (Statements ohne Effekt in konstanten Branches),
- **Algebraische Identitäten** (`x + 0`, `x * 1`, `x * 0` soweit typkorrekt).
- `opt_level >= 2` und `>= 3` sind derzeit funktional nahezu identisch mit Level 1;
  es gibt keine zusätzlichen Passes.

**Messergebnis (siehe `BENCHMARKS.md`):** Bei den vier vermessenen Apps ändern O0–O3
die Executable-Größe kaum (nur `shapes` wird um 16 Byte kleiner); die Zahl gefalteter
Ausdrücke steigt von 0 auf 37–59. Ursache: Sema/Codegen emittieren Konstanten bereits
direkt, der AST-Optimizer entfernt nur redundante Hüllen. Eine echte Größen-/Laufzeit-
verbesserung ist damit für diese Apps nicht belegt. Der Differentialtest in
`tests/test_lang.py` prüft, dass O0 und O2/O3 identische Ausgabe und Exit-Codes liefern.

## Codegen und Aufrufkonvention

- Pro Funktion: Prolog `push fp; push lr; mov fp, sp; addi sp, sp, -frame_size`;
  Parameter `a0..a7` werden in ihre Slots gespeichert; Epilog `mov sp, fp; pop lr;
  pop fp; ret`; Rückgabewert in `a0`.
- Ausdrücke: linke Teilausdrücke auf den Stack, dann rechte; Ergebnisse in `a0`;
  Binäroperationen laden Operanden und berechnen. Funktionsaufrufe: Argumente von
  rechts nach links auf den Stack, dann nach `a0..a7` poppen, `call fn_NAME`.
- Statements: `if`/`while` mit Labels und `beq a0, zero, ...`; `for` mit lokalen
  Grenz-/Zählvariablen; `break`/`continue` über Label-Stack; `&&`/`||` kurzschließend.
- Arrays: Initialisierung mit elementweisen Stores, sonst Zero-Fill-Schleife;
  Indexzugriff mit Bounds-Check (`bgeu index, length` → `ebreak 0xBA`), dann
  `lw`/`sw` über `addr + index*4`.
- Strings: Datensegment-Wörter (32 Bit pro Zeichen, NUL-terminiert); `puts`/`putc` in
  `lib/std.gen` dereferenzieren wortweise. Rohe C-Strings sind kompatibel, weil
  `lbu` auf Little-Endian-Wörtern das erste Zeichen eines Wortes liest; `puts` nutzt
  jedoch die Wortdarstellung.
- Entry: Wrapper `_start: call fn_main; exit a0`; Apps werden mit `entry_symbol=fn_main`
  gelinkt, damit die Shell `fn_main` per `call_ptr` aufrufen kann (siehe ABI).

## Diagnosemodell

`Diagnostic(file, line, col, stage, message, hint)`; `CompileError` trägt zusätzlich
`.stage`, `.message`, `.hint` und formatiert `datei:zeile:spalte: error[stage]: ...`.
Die Fehlerkategorien werden in `tests/test_lang.py` (18 Diagnosefälle plus Fuzzing)
geprüft. Backend-/Assembler-Fehler werden als „internal compiler bug“ markiert.

## Teststrategie

- Lexer/Parser/Sema-Fehlerfälle, Mutabilität, Bounds-Traps, Rekursion, 8-Argumente-ABI,
  Arrays, Zeiger-Builtins, Stdlib-Aufrufe.
- Differentialtests O0 vs. O2/O3 für Ausgabe und Exit-Code.
- Fuzzing: 90 zufällig mutierte Quellen und 100 zufällige Token-Folgen dürfen nur
  `CompileError` werfen, keinen Python-Absturz.
- Bekannte Grenze: keine Testabdeckung für alle Operator-/Typkombinationen; keine
  generierten Programme mit formaler Semantikreferenz.
