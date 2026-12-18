# NETZWERK-DESIGN (GENESIS-NET) — ENTWURF, NICHT IMPLEMENTIERT

**Status: geplant. Es existiert kein Netzwerkcode, keine virtuelle NIC, keine Sockets,
keine Protokolle, keine Tests und keine Durchsatzmessungen.** Dieses Dokument beschreibt
den beabsichtigten Entwurf und die Sicherheitsgrenzen für eine spätere Umsetzung.

## Grundsätze

- Standardmäßig **vollständig isoliert**: Nur virtuelle GENESIS-Instanzen im selben
  Host-Prozess/Testlauf können miteinander kommunizieren (Loopback-Switch des
  Hosts). Keine Anbindung an Host-Netzwerkkarten, kein Internet, keine externen Scans
  oder Dienste, keine öffentliche Bereitstellung.
- Kein Gastzugriff auf Host-Sockets; die VM stellt nur virtuelle Register/Queues bereit.
- Jede externe Freigabe wäre eine ausdrückliche, separate Host-Funktion (nicht Teil
  dieses Entwurfs).

## Vorgeschlagenes virtuelles Gerät

- MMIO-Basis z. B. `0x10003000` (im aktuellen MMIO-Decoder **nicht belegt**; bei
  Umsetzung zu reservieren):
  | Offset | Register | Funktion |
  |---|---|---|
  | `0x00` | CTRL | Reset, Enable, Interrupt-Maske |
  | `0x04` | STATUS | Link up/down, Queue-Füllstände, Fehlerflags |
  | `0x08` | MAC_LO / `0x0C` MAC_HI | virtuelle 64-Bit-Adresse (z. B. `GEN:xx:yy:zz`) |
  | `0x10` | TX_DESC | RAM-Adresse einer Sende-Deskriptor-Queue |
  | `0x14` | RX_DESC | RAM-Adresse einer Empfangs-Deskriptor-Queue |
  | `0x18` | TX_KICK | Senden anstoßen (Queue abarbeiten) |
  | `0x1C` | IRQ_STATUS/ACK | Empfangs-/Fehlerereignisse |
- Packet-Buffer im RAM: Descriptor `{addr, len, flags, next}` (16 Byte), Daten als
  Bytes. Queues als Ringpuffer fester Größe (z. B. 16 Deskriptoren), Überlauf → Fehlerflag.

## Paketformat (Vorschlag)

```
+----------+----------+----------+----------+---------+----------+----------+
| magic 2B | version  | type 2B  | src 4B   | dst 4B  | length 2B| flags 2B |
+----------+----------+----------+----------+---------+----------+----------+
| payload[length]                                                           |
+---------------------------------------------------------------------------+
| FNV-1a-32 oder CRC-32 über Header+Payload (4B)   [Integrität, nicht Auth] |
+---------------------------------------------------------------------------+
```

- Virtuelle Adressen: 32-Bit-Knoten-IDs (`0` Broadcast, `1` Switch, `2..` Instanzen).
- Typen: `DATA`, `ECHO_REQ`, `ECHO_REP`, `ARP_REQ/REP` (virtueller Adressauflösungs-
  dienst), später `IPV4/UDP/TCP`-artige Protokolle über eigenen EtherType.
- Validierung: Magic/Version, Länge ≤ MTU (z. B. 1500 B), Queue-Grenzen, Prüfsumme;
  fehlerhafte Pakete werden verworfen und gezählt.

## Höhere Schichten (später)

1. **Framing/ARP:** dynamische Zuordnung Knoten-ID ↔ virtuelle MAC; Broadcast nur im
   isolierten Switch.
2. **UDP-artige Datagramme:** Ports, Länge, Prüfsumme; Socket-API `net_socket`,
   `net_bind`, `net_sendto`, `net_recvfrom`, `net_close`.
3. **TCP-artige zuverlässige Verbindung:** Sequenznummern, ACKs, Retransmission mit
   deterministischem Timer, Sliding Window, Verbindungszustände (CLOSED, SYN_SENT,
   ESTABLISHED, CLOSE_WAIT, TIME_WAIT); zunächst vereinfacht (Stop-and-Wait).
4. **Testanwendungen:** Echo-Server, virtueller Chat, Dateiübertragung zwischen zwei
   VM-Instanzen, einfacher HTTP-Server (nur im isolierten virtuellen Netz).
5. **Diagnose:** `netstat`-artige Shell-Ausgabe (Sockets, Zähler), Paket-Trace im Host.

## Geplante Tests (noch nicht vorhanden)

- Host-Switch: Paketweiterleitung zwischen zwei isolierten `Machine`-Instanzen,
  Broadcast, unbekannter Empfänger (Drop), Queue-Voll/Überlauf, korrupte Prüfsumme.
- Protokoll: Handshake, Reihenfolge, Duplikate, Verlust/Timeout (deterministisch),
  Verbindungsabbruch, Puffer-Grenzen.
- End-to-End: Echo, Chat, Dateitransfer mit Hash-Vergleich, HTTP-GET.
- Sicherheit: kein Host-Socket-Zugriff, kein externer Netzwerkpfad, MTU-/Längen-
  grenzen, Fuzzing von Paket-Parsern.
- Benchmarks: Durchsatz/Latenz im virtuellen Switch (erst messen, wenn implementiert).

## Abgrenzung

Netzwerk ist **nicht** Teil des funktionierenden Kerns. Die Umsetzung ist für die
90-Tage-Phase in `ROADMAP.md` vorgesehen, hat aber niedrigere Priorität als
Prozessisolation, Scheduler und Self-Hosting-Vorbereitung. Es werden keine
Durchsatzwerte behauptet.
