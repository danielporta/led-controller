# LED Controller

Selbst gehostete Web-App zur lokalen Steuerung von WLAN-LED-Controllern, die das
Magic-Home-Protokoll (Zengge) sprechen – ohne Cloud, ohne App, von jedem Gerät im Heimnetz.

Getestet mit: Sunix RGB+CCT-Controller, Modul `HF-LPB100-ZJ200`, Modellcode `0x25`, Firmware 1.

## Funktionen

- Ein/Aus, Farbe (Farbton, Sättigung, Helligkeit, Farbfelder)
- Weißlicht über Farbtemperatur (2700–6500 K) und Helligkeit
- Mischen: alle fünf Kanäle (Rot, Grün, Blau, Warmweiß, Kaltweiß) einzeln, auch Farbe und Weiß gleichzeitig
- Streifen ohne Kaltweiß (oder ohne RGB): vorhandene LEDs unter „Controller“ wählen; Reiter und Regler passen sich an
- Eingebaute Effekte mit Geschwindigkeit
- Live-Status per Server-Sent Events: Änderungen, z. B. aus der Magic-Home-App, erscheinen
  nach spätestens `POLL_INTERVAL` Sekunden auf allen geöffneten Geräten
- Controller im Netz suchen und in der App auswählen, alternativ IP eingeben
- Findet den Controller anhand seiner MAC-Adresse automatisch wieder, wenn sich seine IP ändert
- Installierbar als App (PWA) auf Handy und Tablet

## Aufbau

```
src/led_controller/
  app.py      FastAPI: REST-API, SSE, statische Dateien
  device.py     Verbindung zum Controller über flux_led, Polling, Befehle, Wiederfinden
  discovery.py  Suche per UDP-Broadcast (Port 48899)
  config.py     Einstellungen aus Umgebungsvariablen, gespeicherte Geräteauswahl
  static/     Weboberfläche (HTML/CSS/JS ohne Build-Schritt)
scripts/discover.py   Controller im Netz finden und Zustand auslesen (nur lesend)
ct/, install/         Proxmox-Installer (community-scripts-Format)
tests/                API-Tests mit simuliertem Controller
```

Das Protokoll (TCP 5577) übernimmt [flux_led](https://github.com/lightinglibs/flux_led),
dieselbe Bibliothek, die auch Home Assistant nutzt.

## Konfiguration

| Variable        | Standard  | Bedeutung                                                   |
|-----------------|-----------|-------------------------------------------------------------|
| `LED_HOST`      | –         | IP-Adresse des Controllers (Startwert)                      |
| `LED_MAC`       | –         | MAC-Adresse (optional, wird sonst automatisch ermittelt)    |
| `LED_CHANNELS`  | alle      | Vorhandene LEDs, z. B. `r,g,b,warm` für RGB + Warmweiß      |
| `REDISCOVER`    | `1`       | Controller per MAC suchen, wenn er nicht mehr antwortet     |
| `DATA_DIR`      | `data`    | Ablage der Geräteauswahl (`device.json`); im Container `/data` |
| `POLL_INTERVAL` | `5`       | Sekunden zwischen Statusabfragen                            |
| `HOST`          | `0.0.0.0` | Adresse, an die der Webserver bindet                        |
| `PORT`          | `8080`    | Port des Webservers                                         |

Ohne `LED_HOST` startet die App ohne Controller; dann im Bereich „Controller“ suchen oder
die IP eingeben. Eine Auswahl in der App wird in `DATA_DIR/device.json` gespeichert und hat
Vorrang vor `LED_HOST`/`LED_MAC`. Zum Zurücksetzen die Datei löschen.

### Controller wiederfinden

Nach der ersten Verbindung ermittelt die App die MAC-Adresse des Controllers und speichert
sie. Antwortet er später nicht mehr, sucht sie ihn per Broadcast (höchstens alle 30 s).
Meldet er sich unter einer neuen IP, verbindet sie sich dorthin und speichert die neue IP.
Die Suche endet, sobald genau dieser Controller antwortet (typisch < 0,1 s). Die feste
IP im Router bleibt trotzdem sinnvoll.

## Controller finden (Kommandozeile)

Für die Fehlersuche gibt es zusätzlich ein eigenständiges Skript:

```sh
python3 scripts/discover.py                # Broadcast-Suche im lokalen Netz
python3 scripts/discover.py 192.168.1.15   # eine bekannte IP direkt abfragen
```

Das Skript braucht nur die Python-Standardbibliothek und ändert nichts am Gerät. Die
Broadcast-Suche wartet immer die volle Zeit (`--timeout`, Standard 3 s) auf Antworten; die
Abfrage einer bekannten IP dauert etwa 0,3 s.

## Entwicklung

```sh
uv sync
LED_HOST=192.168.1.15 uv run led-controller   # http://localhost:8080
uv run pytest
```

## Installation im Homelab

### Proxmox (LXC, empfohlen)

Auf dem **Proxmox-Host** in der Shell ausführen:

```sh
bash -c "$(curl -fsSL https://raw.githubusercontent.com/danielporta/led-controller/main/ct/ledcontroller.sh)"
```

Das Skript nutzt die Engine der [community-scripts](https://github.com/community-scripts/core)
und legt einen unprivilegierten Debian-13-Container an (1 CPU, 512 MB RAM, 3 GB Disk).
Darin installiert es das neueste Release nach `/opt/led-controller` und richtet den Dienst
`led-controller` ein. Danach ist die App unter `http://<container-ip>:8080` erreichbar; den
Controller im Bereich „Controller“ suchen und auswählen.

- Einstellungen: `/etc/led-controller.env`, danach `systemctl restart led-controller`
- Geräteauswahl: `/var/lib/led-controller/device.json`
- Update: im Container `update` ausführen (holt das neueste Release, die Geräteauswahl bleibt)

Der Container muss an derselben Bridge wie der LED-Controller hängen (meist `vmbr0`),
damit Suche und Wiederfinden funktionieren.

### Docker (Ubuntu-VM oder Proxmox-LXC mit Docker)

```sh
git clone <repo> led-controller && cd led-controller
# LED_HOST in compose.yaml prüfen
docker compose up -d --build
```

Danach erreichbar unter `http://<server-ip>:8080`. Die Compose-Datei nutzt
`network_mode: host`, weil das Standard-Netz von Docker keine Broadcasts ins Heimnetz
weiterleitet. Ohne Suche und Wiederfinden ginge auch das normale Netz mit
`ports: ["8080:8080"]` und `REDISCOVER=0`. Die Geräteauswahl liegt im Volume
`led-controller-data`.

### Ohne Docker (systemd)

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone <repo> /opt/led-controller && cd /opt/led-controller
uv sync --no-dev
```

`/etc/systemd/system/led-controller.service`:

```ini
[Unit]
Description=LED Controller
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=/opt/led-controller
Environment=LED_HOST=192.168.1.15
Environment=DATA_DIR=/var/lib/led-controller
ExecStart=/opt/led-controller/.venv/bin/led-controller
Restart=on-failure
DynamicUser=yes
StateDirectory=led-controller

[Install]
WantedBy=multi-user.target
```

```sh
sudo systemctl enable --now led-controller
```

### Netzwerk

- Für die Steuerung braucht der Server nur eine TCP-Verbindung zu `LED_HOST:5577`. Für
  Suche und Wiederfinden (UDP-Broadcast) muss er im selben Netzsegment wie der Controller
  liegen, z. B. eine Proxmox-VM oder ein LXC an `vmbr0`.
- Die App hat keine Anmeldung. Sie gehört ins Heimnetz bzw. hinter VPN, nicht ins Internet.
- Als App installieren: Im Browser „Zum Startbildschirm hinzufügen“. Der Offline-Cache
  (Service Worker) funktioniert nur über HTTPS, z. B. hinter einem Reverse Proxy. Die
  Steuerung selbst läuft auch über HTTP.

## Neue Version veröffentlichen

Installation und `update` im Container holen das neueste **GitHub-Release** (nicht nur einen
Tag):

```sh
gh release create v0.2.0 --generate-notes
```

## API

| Methode | Pfad          | Body                                             |
|---------|---------------|--------------------------------------------------|
| GET     | `/api/state`  | –                                                |
| GET     | `/api/events` | – (Server-Sent Events, Zustand bei jeder Änderung) |
| POST    | `/api/power`  | `{"on": true}`                                   |
| POST    | `/api/color`  | `{"r": 255, "g": 80, "b": 0, "brightness": 70}`  |
| POST    | `/api/white`  | `{"kelvin": 3000, "brightness": 80}`             |
| POST    | `/api/levels` | `{"r": 0, "g": 0, "b": 0, "warm": 255, "cold": 40}` |
| POST    | `/api/effect` | `{"name": "colorloop", "speed": 50, "brightness": 100}` |
| POST    | `/api/discover` | `{"timeout": 3}` – Controller im Netz suchen    |
| POST    | `/api/device` | `{"host": "192.168.1.15", "mac": "F0FE6BA66394"}` – Controller wählen |
| POST    | `/api/channels` | `{"channels": ["r", "g", "b", "warm"]}` – vorhandene LEDs |

Helligkeit und Geschwindigkeit in Prozent, Kanalwerte 0–255. Die API eignet sich auch für
Automationen, z. B. per `curl` aus einem Cronjob.
