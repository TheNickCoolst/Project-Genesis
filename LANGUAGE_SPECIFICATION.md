# SPRACHSPEZIFIKATION (Genesis 0.1)

Genesis ist eine statisch typisierte, imperative, systemnahe Sprache mit C-ähnlicher
Syntax, aber eigenständigen Regeln (Module, unveränderliche Parameter, `let [mut]`,
`for x in a..b`, eingebaute Low-Level-Funktionen, Array-Bounds-Checks).
Der Compiler ist in Python geschrieben (Stage 0/1); Self-Hosting ist nicht erreicht.

## Lexik

- Schlüsselwörter: `module`, `use`, `const`, `var`, `fn`, `let`, `mut`, `if`, `else`,
  `while`, `for`, `in`, `return`, `break`, `continue`, `true`, `false`, Typen
  `int`, `bool`, `ptr`, `void`.
- Bezeichner: `[A-Za-z_][A-Za-z0-9_]*`; `_` und führende Unterstriche erlaubt.
- Literale: Dezimal-/Hex- (`0x`)/Binär- (`0b`) Ganzzahlen, String-Literale mit Escapes
  (`\n`, `\t`, `\"`, `\\`, `\0`), Boolesche Literale.
- Kommentare: `//` bis Zeilenende und `/* ... */` (nicht verschachtelt; nicht
  geschlossene Blockkommentare sind ein Lexerfehler mit Hinweis).
- Operatoren: `+ - * / % & | ^ << >> < <= > >= == != && || ! ~` (unär `-`, `!`, `~`),
  Zuweisungen `= += -= *= /= %= &= |= ^= <<= >>=`.
- Trennzeichen: `( ) { } [ ] ; , : . .. ..=`.

## Grammatik (Auszug, EBNF)

```
program   := { module_decl | use_decl | const_decl | global_var | fn_decl }
module_decl := "module" IDENT ";"
use_decl  := "use" (IDENT | STRING) ";"
const_decl:= "const" IDENT ":" type "=" const_expr ";"
global_var:= "var" IDENT ":" type ("=" init)? ";"
fn_decl   := "fn" IDENT "(" [param {"," param}] ")" ["->" type] block
param     := IDENT ":" type
type      := "int" | "bool" | "ptr" | "void" | "[" type ";" INT "]"
block     := "{" { stmt } "}"
stmt      := let | assign_or_call ";" | if | while | for | return ";" |
             "break" ";" | "continue" ";" | block | ";" 
let       := "let" ["mut"] IDENT [":" type] ["=" expr] ";"
if        := "if" expr block ["else" (if | block)]
while     := "while" expr block
for       := "for" IDENT "in" expr (".." | "..=") expr block
return    := "return" [expr] ";"
assign    := lvalue ("=" | "+=" | "-=" | "*=" | "/=" | "%=" | "&=" | "|=" |
             "^=" | "<<=" | ">>=") expr
lvalue    := IDENT | IDENT "[" expr "]"
expr      := binary expression with precedence
primary   := INT | "true" | "false" | STRING | IDENT | call | IDENT "[" expr "]" |
             "(" expr ")" | array_lit
array_lit := "[" [expr {"," expr}] [","] "]"
```

`for x in a..b` iteriert `a` bis ausschließlich `b`, `..=` einschließlich `b`; die
Schleifenvariable ist eine eigene, mutierbare Kopie pro Schleife.

## Typen und Typsystem

| Typ | Größe | Regeln |
|---|---|---|
| `int` | 32 Bit | Zweierkomplement, Modulo-Arithmetik; Literale werden auf 32 Bit normalisiert |
| `bool` | 32 Bit (Wort) | `true`=1, `false`=0; Bedingungen in `if`/`while` müssen `bool` sein |
| `ptr` | 32 Bit | nur für Low-Level-Funktionen; `raw(ptr)->int`, `as_ptr(int)->ptr` |
| `void` | – | nur Rückgabetyp; `void`-Funktionen liefern keinen Wert |
| `[T; N]` | `N * 4` Byte | nur lokale/globale Variablen, feste Länge N>0; Index muss `int` sein |

- **Strikte Typen:** keine impliziten Konvertierungen zwischen `int`, `bool`, `ptr`.
  Vergleiche liefern `bool`; `&&`/`||` sind kurzschließend und verlangen `bool`-Operanden.
- **Inferenz (begrenzt):** `let x = 5;` leitet `int` ab; `let b = x < 3;` leitet `bool` ab.
  Array-Literale werden gegen den deklarierten Array-Typ geprüft.
- **Mutabilität:** Variablen mit `let` sind unveränderlich; `let mut` erlaubt Zuweisung.
  Funktionsparameter sind immer unveränderlich (Kopien). Globale `var` sind mutabel.
  `const` ist compilezeitkonstant. Zuweisung an ein Array wird abgelehnt; Elemente eines
  `let mut`-Arrays sind änderbar.
- **Compound-Zuweisungen:** `+= -= *= /= %= &= |= ^= <<= >>=` sind nur für `int`-Ziele
  (Variable oder Array-Element) gültig; der Zielausdruck wird einmal ausgewertet.
  Ein `bool`-Ziel ist ein Typfehler (`compound assignment requires an int target`).
- **Funktionen:** max. 8 Parameter (ABI `a0..a7`); Rekursion erlaubt; `main` muss
  `fn main() -> int` sein (oder `-> void`? Der Compiler verlangt `fn main() -> int`).
  Alle nicht-`void`-Funktionen müssen auf jedem Pfad `return` liefern (einfache Analyse).
- **Sichtbarkeit:** alles im Modul sichtbar; `use std;` / `use "datei.gen";` expandiert
  Quellen (einmalig pro Datei) vor der Analyse. Kein Namensraum-Trenner.
- **Speicher:** kein Heap, kein `new`/`malloc`, keine Strings als eigener Typ außer
  String-Literalen (im Datensegment als 32-Bit-Zeichenwörter mit NUL). Arrays liegen
  lokal auf dem Stack oder global im Datensegment.
- **Bereiche:** Blöcke erzeugen lexikalische Scopes; Variablen sind dort sichtbar, wo
  deklariert. Keine Closures, Structs, Enums, Generics, Module/Interfaces, Exceptions,
  Traits, Concurrency, Destruktoren.

## Eingebaute Funktionen

| Signatur | Semantik |
|---|---|
| `addr(arr) -> ptr` | Adresse eines Arrays (lokal/global) |
| `raw(p: ptr) -> int` | Zeiger als Ganzzahl |
| `as_ptr(x: int) -> ptr` | Ganzzahl als Zeiger |
| `read32(p: int) -> int`, `write32(p: int, v: int)` | 32-Bit-Speicherzugriff (Wort-aligned) |
| `read8(p: int) -> int`, `write8(p: int, v: int)` | 8-Bit-Speicherzugriff |
| `exit(code: int) -> void` | beendet die VM mit Code (`exit a0`); im User-Modus privilegiert (dort `syscall(SYS_EXIT, code, …)` nutzen) |
| `call_ptr(p: ptr) -> int` | indirekter Aufruf (z. B. `fnptr(fn)`), Rückgabe in `a0` |
| `trap(code: int) -> void` | löst Breakpoint-Trap aus (Compiler-Fehlerpfad) |
| `fnptr(fn: Funktion) -> ptr` | Funktionsadresse für `call_ptr`/CSR-Werte (`la a0, fn_NAME`); Ziel muss existieren |
| `syscall(n: int, a0: int, a1: int, a2: int, a3: int) -> int` | fünf Argumente: `a7`=Nummer, `a0..a3`=Argumente, `syscall 0`, Ergebnis in `a0` (Stack- und IR-Backend) |
| `csrr(csr: int) -> int` | liest CSR; `csr` muss eine Konstante 0..0xFFFF sein (User: nur `STATUS`, `SCRATCH`, `CYCLE`) |
| `csrw(csr: int, val: int) -> void` | schreibt CSR; Konstante 0..0xFFFF (User: nur `SCRATCH`) |
| `trap_return() -> void` | `iret` (nur Kernel-Trap-Handler; im User-Modus privilegiert) |

Array-Indexzugriffe erzeugen Laufzeit-Bounds-Checks: Bei `index >= length` (unsigned
Vergleich) wird `ebreak 0xBA` ausgelöst (Trap `EXC_BREAKPOINT`, Exit-Code 131).

## Standardbibliothek (`use std;`)

`lib/std.gen` stellt Ein-/Ausgabe, String-, Speicher-, Block- und Mathe-Helfer bereit.
Zu den älteren Funktionen gehören `putc`, `getc`, `puts`, `println`, `print_int`,
`print_ln_int`, `print_bool`, `print_hex`, `str_len`, `str_eq`, `str_cmp`, `str_copy`,
`str_starts`, `mem_zero`, `mem_copy`, `read_line`, `parse_int`, `sort_ints`,
`search_ints`, `clamp`, `gcd`, `min_int`, `max_int`, `abs_int` sowie Low-Level-Helfer
(`blk_read`, `blk_write`, `fnv1a`, `ticks`, `random`). Am 19.12.2026 ergänzt wurden: `lcm(a, b)`, `sign_int(x)`, `pow_int(base, exp)`,
`is_digit(c)`, `is_space(c)`, `str_find(haystack, needle) -> int`,
`str_contains(haystack, needle) -> bool`, `str_ends(s, suffix) -> bool`,
`str_index_of_char(s, ch) -> int`, `str_count_char(s, ch) -> int`,
`print_ln_hex(x)` und `print_ln_bool(b)`. Sie arbeiten auf den 32-Bit-Zeichenwörtern
bzw. `int`/`bool` und benötigen keine Heap-Allokation.

## Fehlerbehandlung

Es gibt keine Exceptions im Sprachkern. Fehler werden über Rückgabewerte (z. B.
`-1` bei `read_line` am EOF) oder `exit` signalisiert. Compilezeitfehler sind
Diagnosen mit Datei, Zeile, Spalte, Kategorie (`lexer`, `parser`, `types`, `codegen`,
`backend`, `linker`) und optional einem `help:`-Hinweis.

## Speicherverwaltung

Keine automatische Speicherverwaltung, kein GC, kein Ownership-System. Lokale Variablen
liegen im Stackframe (`fp`-relativ), globale im Datensegment, String-Literale im
Datensegment. Der Stack wächst nach unten: Host/Kernel ab `RAM-16` bzw. `0x000FF000`,
User-Prozesse ab `0x0033FFF0` in ihrem 256-KiB-Slot. Für Host-Läufe mit
`fn_main`-Entry setzt der Host-Loader `lr` auf ein `exit a0`-Trampolin bei `RAM-4`; im
Kernel startet die Shell Apps im User-Modus mit `lr` auf das Trampolin bei virtuell
`0x00330000` (`movi a7,1; syscall 0`). Die App kehrt mit `ret` zurück; der Kernel
beendet nur den Prozess und die Shell zeigt das Ergebnis. Rohe Zeiger sind im
User-Modus durch die CPU auf das 256-KiB-Fenster begrenzt; Systemcode (Kernel/Shell)
läuft ohne Fenster. Details: `ABI_SPECIFICATION.md`, `MEMORY_MODEL.md`.

## Nebenläufigkeit

Nicht vorhanden. Keine Threads, Atomics auf Sprach-Ebene, `async`, Sperren oder
Nachrichten. (Die ISA besitzt atomare Instruktionen; die Sprache nutzt sie nicht.)

## Interoperabilität mit Assembler

- Der Compiler erzeugt GENESIS-Assembly und nutzt denselben Assembler/Linker wie
  Hand-Assembler-Code. Konvention: `fn_NAME`-Labels, `_start`-Wrapper, `call`/`ret`,
  `a0..a7`-Argumente, `a0`-Rückgabe, `t0..t2` als Temporäre, `fp/sp/lr` callee-saved
  bzw. Link-Register. Der Codegen speichert `fp` und `lr` im Prolog und stellt `sp` im
  Epilog wieder her; `t0..t2` sowie `a0..a7` sind caller-saved.
- `.global`, `.text`, `.data`, `.word` usw. sind dokumentiert in `ISA_SPECIFICATION.md`.

## Standardkonventionen

4 Leerzeichen Einrückung, `snake_case` für Funktionen/Variablen, `UPPER_CASE` für
Konstanten, Kommentare `//`. Dateiendung `.gen`; Bibliotheken unter `lib/`.
