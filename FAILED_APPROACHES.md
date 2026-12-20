# FEHLGESCHLAGENE / VERWORFENE ANSÄTZE

Auch negative Ergebnisse sind dokumentiert. Keine erfundenen Experimente; die Punkte
stammen aus der tatsächlichen Entwicklung.

## 1. CRC32 im Bootloader
- **Ansatz:** Ursprüngliche Notiz sah CRC32 für Executables vor.
- **Problem:** CRC32 benötigt eine Tabelle oder bitweise Polynomdivision; im 512-Byte-
  Bootloader mit vorhandener FNV-Implementierung unnötig komplex und fehleranfällig.
- **Entscheidung:** FNV-1a-32 überall. Konsequenz: keine kryptografische Integrität.

## 2. Beliebige 32-Bit-Konstanten mit `movi`
- **Ansatz:** Benchmarks/Code nutzten `movi` mit 200.000.
- **Problem:** `movi` hat nur 16-Bit-signed-Immediate (-32768..32767).
- **Behebung:** Pseudo `li` (ein `movi` oder `movhi`+`ori`). Ein einwortiger 32-Bit-
  Ladebefehl wurde verworfen (kein Platz im 32-Bit-Befehlswort).

## 3. Host-laufbare Apps über `lr=0`
- **Ansatz:** `Machine.load_executable` lädt App-GEX mit Entry `fn_main`, setzt `lr=0`.
- **Beobachtung:** `ret` springt auf 0; die CPU führt 786.432 NOPs bis `0x300000` aus,
  wo der Wrapper `_start` erneut `fn_main` aufruft und dann `exit a0` ausführt.
  Ausgabe doppelt, Profiler um Faktor ~20 verfälscht.
- **Verworfener Fix:** Header-Entry auf `_start` umstellen — hätte in der Shell
  (`call_ptr` auf `_start`) das gesamte System per `exit a0` angehalten.
- **Übernommener Fix:** Host-Trampolin `exit a0` bei `RAM-4`, `lr` darauf (nur wenn
  `entry != load_addr`). Dokumentiert in `ABI_SPECIFICATION.md`.

## 4. Root-Verzeichnis als Ablage vieler Testdateien
- **Ansatz:** Boot-Testskript sollte nacheinander mehrere Dateien im Root anlegen.
- **Problem:** Root fasst 16 Einträge pro Block; die Verlängerung bräuchte Block 17,
  der im gebauten Image bereits von Dateidaten belegt ist.
- **Lösung:** Testskript löscht `note.txt` vorher, nutzt die Lücke und bleibt bei genau
  16 Einträgen. Ein 17. Eintrag ist eine bewusst dokumentierte Grenze; ein
  nicht-kontiguierliches Verzeichnisformat (Extents) wurde nicht umgesetzt.

## 5. Erwartung, dass O1–O3 allein per AST-Optimizer die App-Größe deutlich senken
- **Ansatz:** AST-Optimizer mit Constant Folding/Branch-Elimination/Identitäten.
- **Messung:** Nur `shapes` wird 16 Byte kleiner; `fib`, `sort`, `desktop` unverändert.
- **Ursache:** Sema/Codegen behandeln Konstanten bereits; die Pipeline hatte keine IR,
  keine Registerallokation, kein DCE/CSE.
- **Konsequenz:** Der AST-Optimizer allein bringt keinen Größen-/Leistungsgewinn (O1
  auf dem Stack-Backend bleibt fast wirkungslos). Erst das IR-Backend ab O2
  (D16, 18.12.2026) senkt die App-Größe um 57–60 % und die dynamischen Instruktionen
  um 62–88 % (siehe `BENCHMARKS.md` Abschnitt 4). Seit 19.12.2026 ergänzt O3 lokale
  IR-Pässe (Falten, Identitäten, Copy-/Konstanten-Propagation, DCE, Jump-Threading);
  O2 bleibt als Baseline unverändert. Der O3-vs-O2-Benchmark vom 19.12.2026 misst
  Größe −0,53 bis −1,05 % und dynamische Instruktionen −0,24 bis −1,44 %
  (`BENCHMARKS.md` Abschnitt 5). Die Stufen bleiben für Differentialtests erhalten.

## 6. Stack-CPU/16-Bit/64-Bit-Prototypen
- **Ansatz:** Vergleich mehrerer CPU-Konzepte (Abschnitt 5).
- **Realität:** Es wurde kein separater Stack-CPU- oder 16/64-Bit-Prototyp gebaut oder
  vermessen; die Entscheidung für 32-Bit-RISC ist analytisch begründet
  (`RESEARCH.md`). Das ist eine Lücke gegenüber dem Auftrag „experimentelle
  Minimalprototypen, sofern sinnvoll“ und wird nicht als Experiment ausgegeben.

## 7. Verzeichnis-Löschen im Gast (erste Fassung)
- **Beobachtung:** Gast-`fs_delete` prüfte `size > 0`; nach dem Löschen von Kindern blieb
  `size` als Slotzahl stehen, daher schlug `rmdir` fehl. Das Host-Werkzeug wurde zuerst
  auf lebende Einträge umgestellt; die Gast-FS blieb zunächst eingeschränkt.
- **Behebung (18.12.2026):** `dir_is_empty` zählt lebende Einträge; `fs_delete` gibt alle
  Verzeichnisblöcke frei. Boot-Test deckt gelöschte Einträge und ein 2-Block-Verzeichnis ab.

## 8. Pipes/Umleitung/Umgebungsvariablen in der Shell
- **Plan:** Abschnitt 20 nennt Pipes, Umleitung, Autovervollständigung, Hintergrundjobs.
- **Entscheidung:** Nicht begonnen, da ohne Prozess-/Scheduler-Modell nicht sinnvoll
  umsetzbar; als Roadmap-Punkt nach Prozess-/Dateideskriptor-Modell vorgemerkt.

## 9. Shapes-Frames weiter reduzieren
- **Überlegung:** 4 statt 6 Frames für kürzere Tests.
- **Entscheidung:** Bei 6 Frames belassen; der vollständige Testlauf dauert je nach
  Host-Last ~110–142 s und ist akzeptabel, `--fast` überspringt GUI/3D. Keine weitere
  Reduktion vorgenommen.

## 10. Self-Hosting in dieser Phase
- **Idee:** Genesis-Compiler in Genesis schreiben.
- **Bewertung:** Ohne Heap, Strukturen, Generics, String-API und IR-Optimierungen wäre
  ein Self-Hosting-Compiler ein zweiter, sehr großer Compiler in einer zu kleinen Sprache.
  Die einfache IR + lineare Regalloc existiert seit 18.12.2026, ändert aber nichts an
  den fehlenden Sprachmitteln.
- **Entscheidung:** Nicht begonnen; ehrlich als Stage 0/1 dokumentiert. Zuerst Sprache,
  Stdlib und IR-Passes erweitern (30/90-Tage-Plan).
