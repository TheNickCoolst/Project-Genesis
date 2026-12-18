# TECHNISCHE SCHULDEN

Priorität: **P1** = blockiert zentrale Meilensteine, **P2** = wichtig für Qualität/
Erweiterbarkeit, **P3** = Komfort/Optimierung. Aufwand grob geschätzt, nicht gemessen.

| ID | Schuld | Auswirkung | Prio | Grober Ausbau |
|---|---|---|---|---|
| TD-01 | Keine Prozess-/Threadverwaltung, kein Scheduler | Level 5 nicht erreicht; keine Mehrprogrammfähigkeit | P1 | PCB/TCB, Zustände, Round-Robin/MLFQ, Kontextwechsel, Timer-IRQ, Syscalls, Tests/Benchmarks |
| TD-02 | Unikernel ohne MMU/User-Mode-Erzwingung | Keine Isolation; Apps können Kernel/MMIO direkt angreifen | P1 | Seitentabellen, U/S-Rechte, Kernel-/User-Stack, Loader im User-Mode, ecall-ABI; danach Capabilities |
| TD-03 | Keine IR, keine Registerallokation im Compiler | Hoher Stack-Traffic (41 % Memory-Opcodes), schwache Optimierung | P1 | 3-Adress-/SSA-IR, CFG, Liveness, Linear-Scan/Graph-Coloring, Peephole; O0/O1/O2 differentialtesten und benchmarken |
| TD-04 | Kein Heap/Allokator | Keine dynamischen Datenstrukturen, Stdlib eingeschränkt | P1 | Freispeicherliste/Buddy im Kernel + Arena für Apps; Speichermangel-/Fragmentierungstests |
| TD-05 | Keine Self-Hosting-Fähigkeit | Ziel Level 8 weit entfernt; Host-Python bleibt nötig | P1 | Sprache erweitern (Structs, Strings, Module, ggf. Generics), IR+Backend, Stage-2-Compiler in Genesis, Reproduzierbarkeitsnachweis |
| TD-06 | Optimierungsstufen O2/O3 ohne Mehrwert | Irreführende Optionen, verschenktes Potenzial | P2 | Passes an IR binden (DCE, CSE, Copy-Prop, LICM, Inlining, Bounds-Check-Elim.) oder Stufen klar als reserviert markieren |
| TD-07 | GFS1 kontiguierlich, keine Transaktionen/Journal | Fragmentierung, kein Power-Loss-Schutz, Root-Grenze | P2 | Extent-/Blocklisten, Journal oder Copy-on-Write, fsck-Reparatur, Crashtests |
| TD-08 | Gast-`fs_delete`-Semantik (Verzeichnisgröße) | Verzeichnisse mit gelöschten Einträgen nicht löschbar | P2 | Lebende Einträge zählen oder Verzeichnis bei Entfernen kompaktieren; Test im Boot |
| TD-09 | Python-Interpreter langsam (~0,46 Mio. Inst./s) | GUI nicht interaktiv, Tests langsam | P2 | Dispatch-Optimierung (Lokalvariablen, Opcode-Cache, Decode-Cache), optional Cython/C-Beschleuniger oder JIT (später) |
| TD-10 | Kein Netzwerkstack | Level-5/6-Anforderungen an Net fehlen | P2 | Isolierter virtueller Switch + NIC + Paketvalidierung + Sockets (siehe `NETWORK_DESIGN.md`) |
| TD-11 | Shell ohne Pipes/Umleitung/Restart/Env/Autocomplete; Systembefehle eingebaut | Benutzerfreundlichkeit gering | P2 | FD-Tabelle, Prozessstart, Pipes/Redirection, eigenständige `/bin`-Programme |
| TD-12 | GUI nur statische Demo | Keine interaktive Oberfläche | P2 | Event-Queue, Fenstermanager, Widgets, Toolkit, Desktop-Apps |
| TD-13 | Keine Paketverwaltung/IDE/Datenbank/Hardware-HDL | Große Teile des Auftrags offen | P2/P3 | Siehe Roadmap; zuerst Paketformat + lokale Repos, DB als App, HDL nach ISA-Freeze |
| TD-14 | Keine 1.000+ Tests, kein Coverage, kein Property/SMT | Qualitätsnachweis begrenzt | P2 | Generative Testprogramme, Differential-Optimierungstests, FS-Power-Loss-Simulation, Coverage messen |
| TD-15 | FNV als einzige Integritätsprüfung; keine Signaturen/Verschlüsselung | Keine Authentizität | P2 | Bei Paketen/Updates etablierte Verfahren (z. B. SHA-256/Ed25519) einsetzen, nie Eigenkrypto |
| TD-16 | Kein Stackschutz, kein Nullseiten-Trap, kein W^X | Speicherfehler schwer erkennbar | P2 | Guard-Page, Canaries, Page-Rechte, Nullseiten-Schutz |
| TD-17 | Bootloader starr (LBA 1/2, feste Geometrie), keine Bootkonfiguration/Mehrstufigkeit | Keine Recovery im Bootloader, keine Bootparameter | P3 | Boot-Protokoll/Parameterblock, Bootmenu/Recovery-Image, Konfigurationsdatei |
| TD-18 | Keine FPU/SIMD/64-Bit/Mehrkern/JIT | Leistung/Anwendungsbreite begrenzt | P3 | Erst nach ISA-/OS-Stabilität; experimentelle Erweiterungen getrennt versionieren |
| TD-19 | Textformat 32-Bit-Wörter | 4× Größe, eingeschränkte C-Interop | P3 | Zusätzlicher Byte-String-Typ oder UTF-8-Layer in Stdlib |
| TD-20 | Doku-/Zahlenpflege manuell | Veraltete Angaben möglich | P3 | Docs-Generator aus Manifest/JSON; CI-Vergleich der Testzahlen |
| TD-21 | Fehlende Multi-User-/Zeit-/Rechte-Metadaten im FS | Keine Berechtigungen | P2 | Inode-Erweiterung (Mode, UID, Zeiten), Rechteprüfung im Kernel |
| TD-22 | Build nicht bitreproduzierbar über Umgebungen | Reproduzierbarkeit nur eingeschränkt | P3 | Deterministische Zeitstempel/Compiler, dokumentierte Host-Version, evtl. Container |
| TD-23 | Fehlende formale Spezifikation/Verifikation zentraler Invarianten | Nur empirische Tests | P3 | Property-Tests, TLA+/Alloy-Modelle für FS/CPU, ggf. SMT für Compilerpasses |
| TD-24 | Keine Installations-/Archivpakete (nur Quellbaum + Build) | „Installation“ = Repo + Python | P3 | Reproduzierbares Archiv/Image, `make install`, Checksummen |
| TD-25 | Kosmetik/CLI: `compile`-Standardausgabe, Hilfetexte teils knapp | Geringe Benutzerfreundlichkeit | P3 | CLI-Politur, `--help`-Beispiele, einheitliche Fehlermeldungen |
