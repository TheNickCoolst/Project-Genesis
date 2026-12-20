# 500 Ideen für GENESIS
Stand: 21.12.2026. Diese Liste ist ein Ideen-Backlog. **Nicht alle Punkte sind umgesetzt.**
Umgesetzt bisher: 12 Ideen — `wc` (mit Wörtern), `head`, `tail`, `grep` (mit `-n` und `-c`),
`rm <file>...`, `touch <file>...`, `calc`, `sleep` (siehe `CHANGELOG.md`). Die übrigen
Punkte sind offen.

## Shell-Befehle
1. Tab-Vervollständigung für Dateinamen
2. Historie mit Pfeiltasten durchblättern
3. tail-Dateiende anzeigen
4. cp für Verzeichnisse rekursiv
5. mv für Verzeichnisse
6. touch mit Zeitstempel
7. date-Befehl (virtuelle Uhr)
8. sleep für n Timer-Ticks
9. calc für Ganzzahl-Rechnung
10. seq für Zahlenfolgen
11. printf mit Formatcodes
12. set/unset für Shell-Variablen
13. alias/unalias für Abkürzungen
14. which zeigt Befehlsart
15. source lädt Skripte (sh vorhanden)
16. Pipes zwischen Befehlen
17. Umleitung > und >> in Dateien
18. Wildcards * und ? in Dateinamen
19. sort sortiert Zeilen
20. uniq entfernt doppelte Zeilen

## Dateisystem
21. Schreiben in Unterverzeichnisse
22. Pfadauflösung mit . und ..
23. seek/tell für Dateien
24. rmdir nur für leere Verzeichnisse
25. rename als echter Umzug
26. Symbolische Links
27. Dateirechte rwx
28. Besitzer und Gruppen
29. Zeitstempel pro Inode
30. Journaling für Absturzsicherheit
31. fsck --repair mit Protokoll
32. Defragmentierung
33. Anhängen an bestehende Dateien
34. Löschen mehrerer Datenblöcke pro Aufruf
35. Extents für große Dateien
36. df zeigt freie Blöcke
37. Lange Dateinamen über 15 Zeichen
38. Groß/klein-Empfindlichkeit prüfen
39. Quota pro Verzeichnis
40. Datei-Versionen speichern

## Prozesse & Scheduler
41. Threads innerhalb eines Prozesses
42. MLFQ mit mehreren Stufen
43. Fair-Share-Scheduling
44. Prioritätsvererbung
45. CPU-Affinität (virtuell)
46. Prozessgruppen
47. Job-Control mit jobs/fg/bg
48. SIGSTOP zum Anhalten
49. SIGCONT zum Fortsetzen
50. Zombie-Reaping verbessern
51. waitpid mit Optionen
52. nice/renice-Befehle
53. CPU-Zeit pro Prozess
54. Start-Tick pro Prozess
55. Parent-PID im PCB
56. Prozessname im PCB
57. mehr als 7 User-Slots (32 PIDs)
58. Kernel-Threads
59. Leerlaufprozess mit HLT
60. Scheduler-Statistik pro Stufe

## Syscalls
61. GETPPID
62. TIME und CLOCK
63. SLEEP in Ticks
64. SBRK als Größen-API
65. MMAP-Minimal für einen Bereich
66. STAT für Inode-Daten
67. SEEK
68. TELL
69. DUP
70. DUP2
71. PIPE
72. POLL/Warten auf Ereignisse
73. WAITPID
74. GETCWD und CHDIR
75. READDIR
76. UNLINK als Syscall
77. RENAME als Syscall
78. MOUNT-Info
79. UMASK
80. GETRANDOM als 32-Bit-Wert

## Speicher & Heap
81. Heap-Koaleszenz freier Blöcke
82. Blockteilung für kleinere Anfragen
83. realloc
84. calloc mit Nullung
85. Alignment-Parameter für heap_alloc
86. Größenklassen (Slab)
87. Debug-Magic im Header
88. Use-after-free-Erkennung
89. Heap-Statistik (frei/belegt)
90. Heap-Check-Befehl
91. Stack-Guard-Seite
92. Stack-Überlauf-Erkennung
93. Shared Memory zwischen Prozessen
94. Copy-on-Write-Seiten
95. Demand Paging
96. Swap in den Disk-Speicher
97. Memory-Mapped Files
98. Zero-Page für frische Seiten
99. Heap-Limit pro Prozess
100. Speicherbericht pro Prozess

## Signale & IPC
101. Signal-Handler per sigaction
102. SIG_IGN zum Ignorieren
103. Signalmaske blockieren
104. SIGUSR1 und SIGUSR2
105. Pending-Signale nachliefern
106. SIGCHLD beim Kind-Ende
107. Signal an Prozessgruppe
108. Pipes als IPC
109. Shared-Memory-IPC
110. Message-Ports mit Namen
111. Priorität in Nachrichten
112. größere Warteschlange (16 Nachrichten)
113. SEND mit Fehler statt Blockieren
114. blockierendes SEND bei voller Schlange
115. Timeout für RECV_WAIT
116. Urheber-PID mitspeichern
117. Broadcast an alle Prozesse
118. Warten auf mehrere Quellen
119. Ereignis-Flags pro Prozess
120. Zustellungszähler pro Prozess

## Textwerkzeuge
121. tail <file> [lines]
122. sed-Minimal für Textersetzen
123. cut für Spalten
124. tr für Zeichenersetzung
125. find über Verzeichnisse
126. du-Größen pro Datei
127. hexdump
128. od mit Offsets
129. cmp für zwei Dateien
130. diff für zwei Dateien
131. sort mit Optionen
132. uniq mit Zählung
133. grep -n mit Zeilennummer
134. grep -c mit Trefferzahl
135. wc -w für Wörter
136. wc -l für Zeilen
137. tee schreibt und zeigt
138. more als Pager
139. banner erzeugt Textbanner
140. textcount als Testbefehl

## Compiler Frontend
141. Lexer-Fehler mit Zeile und Spalte
142. Parser-Fehler mit Quelltextzeile
143. #define-Präprozessor
144. Include-Pfade
145. Modulnamen mit Punkten
146. Generics für Funktionen
147. Structs
148. Enums
149. Unions
150. Bitfelder
151. switch-Anweisung
152. do-while-Schleife
153. for-in über Arrays
154. Tupel-Typen
155. Lambdas
156. Closures
157. Default-Argumente
158. benannte Argumente
159. Operator-Überladung
160. Traits/Interfaces

## Sprache
161. byte als eigener Typ
162. Strings als Byte-Puffer
163. const-Ausdrücke beim Kompilieren
164. globale Initialisierer
165. static-Variablen
166. defer-Anweisung
167. Result/Try-Fehlerbehandlung
168. Exceptions
169. match-Ausdruck
170. Pattern Matching
171. Option-Typ
172. Slice-Syntax arr[a..b]
173. Array-Literale
174. Indexprüfung optional
175. String-Methoden
176. Methodenaufruf x.f()
177. Namespaces
178. pub/priv-Sichtbarkeit
179. Labels und goto
180. comptime-Auswertung

## IR & Optimierung
181. Konstantenpropagierung
182. Dead-Code-Eliminierung
183. Copy-Propagation
184. Common Subexpression Elimination
185. Loop-Invariant Code Motion
186. Strength Reduction
187. Funktions-Inlining
188. Tail-Call-Optimierung
189. Loop-Unrolling
190. Peephole-Optimierung
191. Escape-Analyse
192. Alias-Analyse
193. SSA-Form
194. Graph-Coloring-Registerzuweisung
195. Rematerialisierung
196. Bounds-Check-Eliminierung
197. Minikopie von Funktionen
198. Debug-Info im IR
199. IR-Dump mit Nummern
200. Optimierungs-Zähler im Bericht

## CPU & ISA
201. MULH für obere 32 Bit
202. DIV-Ergebnis prüfen
203. MOD als eigene Instruktion
204. BSET/BCLR für Bits
205. CLZ/CTZ
206. POPCNT
207. REV für Byte-Reihenfolge
208. SEXT für Vorzeichen
209. MIN/MAX
210. CSRRW für CSRs
211. WFI im Leerlauf
212. FPU Q16.16 addieren
213. FPU Q16.16 multiplizieren
214. Vektorerweiterung minimal
215. BREAK-Instruktion für Debugger
216. Watchdog-Instruktion
217. I-Cache-Erweiterung
218. Pipeline-Stall-Zähler
219. Branch-Vorhersage-Statistik
220. Trap-Ursache im CSR

## Toolchain & Debugger
221. Disassembler mit Labels
222. Breakpoints per Adresse
223. Watchpoints auf Schreibzugriff
224. Stacktrace aus FP-Kette
225. Symtab-Export
226. Obdump-Befehl
227. Linker mit Symbolauflösung
228. Relocation-Tabelle
229. Statische Bibliotheken
230. GEX aus ELF konvertieren
231. Map-Datei für Speicherlayout
232. Compiler-Zeitmessung
233. Größenreport pro Funktion
234. Strip für Symbole
235. Debug-Symbole im Image
236. Register-Dump-Befehl
237. Speicher-Dump-Befehl
238. Hex-Patch im Debugger
239. Ausführungs-Trace
240. Profiler mit Hotspots

## Tests & Fuzzing
241. Coverage-Messung für Python-Tests
242. Mutationstests für Kernlogik
243. Fuzz für den Lexer
244. Fuzz für den Parser
245. Fuzz für Optimierungen
246. Fuzz für CPU-Opcodes
247. Fuzz für Syscall-Nummern
248. Fuzz für Dateisystem-Bilder
249. Property-based Tests
250. Golden-File-Tests
251. Regressionstest-Liste
252. Benchmark als Test
253. CI-Skript für alle Läufe
254. Tests parallel starten
255. Test-Sharding
256. Feste Seeds für Zufall
257. Timeout pro Test
258. Vergleich gegen Python-Referenz
259. Zufällige ISA-Programme
260. Fault-Injection für Diskfehler

## Bootloader & Kernel
261. Boot-Menü mit Auswahl
262. Mehrere Kernel-Images
263. Kernel-Parameter vom Bootloader
264. Initramfs
265. Recovery-Shell
266. Panic-Screen mit Code
267. Kernel-Log-Ringpuffer
268. Backtrace bei Panic
269. Selbsttest beim Start
270. Schnellstart-Modus
271. A/B-Boot
272. Konfigurationsdatei lesen
273. Speichertest beim Boot
274. Tastaturtreiber im Bootloader
275. Timer-Kalibrierung
276. Modul-Loader
277. Kernel-Symboltabelle
278. Watchdog-Timer
279. Shutdown-Syscall
280. Reboot-Syscall

## Sicherheit & Isolation
281. MMU mit Seitentabellen
282. ASID für Adressräume
283. NX/W^X-Schutz
284. Guard Pages
285. Stack-Canary
286. Capabilities für Syscalls
287. Dateirechte prüfen
288. Syscall-Whitelist pro App
289. Audit-Log für Syscalls
290. Signatur für Boot-Image
291. Passwort-Hash
292. Festplattenverschlüsselung (XOR-Test)
293. Sandbox-Flags beim Spawn
294. Ressourcenlimit Speicher
295. Ressourcenlimit Syscalls
296. Fault-Zähler pro Prozess
297. Panic bei Kernel-Fehler
298. User-Pointer-Prüfung erweitern
299. Kernel-Stack-Kanarienvogel
300. Rechteprüfung für KILL

## Grafik & GUI
301. Fenster-Manager mit Fokus
302. Mauszeiger zeichnen
303. Maus-Treiber
304. Tastatur-Ereignisse
305. Button-Widget
306. Textfeld-Widget
307. Dialogfenster
308. Themes (hell/dunkel)
309. Double-Buffering
310. Clipping-Rechtecke
311. Bitmap-Schrift
312. Text-Rendering mit Umbruch
313. Icons
314. Bildformat GIMG
315. PNG-Decoder minimal
316. Fenster verschieben
317. Scrollbars
318. Menüleiste
319. Taskleiste
320. Minimieren und Wiederherstellen

## Apps
321. Taschenrechner
322. Texteditor mit Cursor
323. Uhr-App
324. Timer-App
325. Snake
326. Pong
327. Tetris
328. Malprogramm
329. Dateimanager
330. Systemmonitor
331. Notizen-App
332. Kalender
333. Wetter (offline)
334. 3D-Betrachter
335. Beep-Musikplayer
336. Terminal-App
337. Passwort-Liste (lokal)
338. Aufgabenliste
339. Banner-Generator
340. Demo-Galerie

## Netzwerk
341. Virtuelle NIC per MMIO
342. Frame-Format definieren
343. MAC-Adresse
344. ARP
345. IPv4
346. ICMP Echo
347. UDP
348. TCP minimal
349. Socket-Syscalls
350. Loopback
351. DHCP
352. DNS minimal
353. HTTP GET
354. Paket-Capture
355. Checksummen
356. Routing-Tabelle
357. Socket-Optionen
358. non-blocking Sockets
359. select
360. virtueller Switch im Emulator

## Treiber & Geräte
361. Blockgerät-Treiber
362. ATA/IDE-Treiber
363. UART/seriell
364. PS/2-Tastatur
365. Maus
366. RTC-Uhr
367. PIT-Timer
368. Sound/Beep
369. DMA
370. Interrupt-Controller
371. Geräte-Bus
372. Treiber-Registry
373. Hotplug
374. Temperatursensor (virtuell)
375. Batterieanzeige
376. Lautstärke
377. Display-Modi
378. Zweite virtuelle Disk
379. Partitionen
380. Geräte-Statistiken

## Persistenz & Snapshots
381. Snapshot speichern
382. Snapshot laden (vorhanden, CLI)
383. COW-Snapshot
384. Snapshot-Diff
385. Rollback auf alten Stand
386. Journal
387. Crash-Konsistenz-Test
388. Versionierung pro Datei
389. Backup-Befehl
390. Restore-Befehl
391. Disk-Image-Version
392. Metadaten-Prüfsumme
393. Inode-Prüfsumme
394. Boot-Log auf Disk
395. Shell-Historie auf Disk
396. Konfigurationsdatei
397. Alias-Datei
398. Umgebungsvariablen persistent
399. Benutzerkonten
400. Autostart-Skript

## Build & CLI
401. genesis build
402. genesis run
403. genesis test --filter
404. genesis fmt
405. genesis docs
406. genesis clean
407. genesis doctor
408. genesis stats
409. genesis disasm
410. genesis trace
411. genesis repl
412. genesis new app
413. App-Template
414. Watch-Mode
415. Farbige Ausgabe
416. JSON-Ausgabe
417. Verbosity-Level
418. Fortschrittsbalken
419. Exit-Codes dokumentieren
420. Hilfeseite erweitern

## Doku & Lernpfad
421. README-Schnellstart
422. Architektur-Diagramm
423. Syscall-Tabelle (vorhanden)
424. ISA-Karte
425. Schritt-für-Schritt-Tutorial
426. Beispiel-Apps dokumentieren
427. FAQ
428. Glossar
429. Fehlercode-Index
430. Upgrade-Guide
431. Kernel-Entwurfsdoku
432. Roadmap
433. Changelog
434. Benchmark-Methodik
435. Testplan
436. Sicherheitsmodell
437. Speichermodell
438. Compiler-Pipeline-Bild
439. Lernpfad-Liste
440. Doku-Test im CI

## Performance
441. Cache für Blockzugriffe
442. Freie-Block-Bitmap im RAM
443. Inode-Cache
444. Syscall-Batching
445. Schneller Kontextwechsel
446. Lazy FPU-Save
447. Optimierte Speicherkopie
448. Kleine Memcpy-Varianten
449. ISR mit weniger Zyklen
450. Frame-Zeit optimieren
451. Boot-Zeit messen
452. Kernel-Größe reduzieren
453. Direkte Konsolenausgabe
454. Schnelleres fsck
455. Inline-Cache für Pfade
456. Scheduler-Kosten senken
457. Branch-Statistik
458. IRQ-Batching
459. Bench-Suite erweitern
460. Regressionsgrenzen dokumentieren

## Entwicklererfahrung
461. Einheitliches Fehlerformat
462. Quelltext-Ausschnitt bei Fehler
463. --explain für Fehlercodes
464. Code-Lint
465. Formatter
466. Editor-Syntaxdatei
467. VSCode-Extension
468. LSP minimal
469. Autovervollständigung
470. Snippets
471. Makefile
472. GitHub-Actions
473. Pre-commit-Hook
474. Issue-Templates
475. Mitwirkenden-Guide
476. ADR-Template
477. API-Doku-Generator
478. Beispiel-Galerie
479. Lernvideo-Skript
480. Debug-Tipps in Doku

## Vision & Experimente
481. RISC-V-Port
482. WASM-ähnlicher Bytecode
483. JIT-Compiler
484. Garbage Collector
485. Microkernel-Refactor
486. Exokernel
487. Unikernel-Variante
488. Multicore-SMP
489. VM in der VM
490. 64-Bit-Erweiterung
491. Assembler in Genesis
492. Self-Hosting-Compiler
493. Genesis als Host-Prozess
494. FPU vollständig
495. GPU-Emulation
496. Vollständiger Netzwerk-Stack
497. Package-Manager
498. App-Store
499. Cloud-Sync-Simulation
500. Abschlussbericht-Update
