# AGENTS.md

Hinweise für Coding-Agents in diesem Repo. Die Nutzerdoku steht in `README.md`. Dort sind
auch Aufbau, Konfiguration und API beschrieben. Diese Angaben werden hier nicht wiederholt.

## Projekt

Selbst gehostete Web-App (FastAPI + statisches Frontend) zur lokalen Steuerung von
LED-Controllern mit Magic-Home-/Zengge-Protokoll. Für das Protokoll wird `flux_led` verwendet.
Python-Paket `led_controller`, Kommando `led-controller`, Python ≥ 3.12, verwaltet mit `uv`.

## Befehle

```sh
uv sync                     # Abhängigkeiten installieren
uv run pytest               # Tests, brauchen keine Hardware
LED_HOST=<ip> DATA_DIR=data HOST=127.0.0.1 PORT=8090 uv run led-controller
bash -n ct/ledcontroller.sh install/ledcontroller-install.sh   # Syntax der Installer prüfen
```

Vor jedem Commit müssen alle Tests grün sein.

## Konventionen

- **Sprache:** Oberfläche, README und Commit-Nachrichten sind auf Deutsch (mit korrekten
  Umlauten). Python-Code mit Bezeichnern, Kommentaren und Docstrings ist auf Englisch.
- **Frontend** (`src/led_controller/static/`): reines HTML/CSS/JS ohne Build-Schritt und ohne
  Frameworks oder npm.
- **Service Worker:** Wird eine Datei in `static/` geändert, muss `CACHE` in `sw.js` hochgezählt
  werden (`led-vN`). Sonst sehen installierte PWAs die alte Oberfläche.
- **Tests:** Sie laufen gegen `tests/fakes.py` (`FakeBulb`) statt gegen echte Hardware. Neue
  Gerätefunktionen brauchen ein Gegenstück im Fake und einen API-Test in `tests/test_api.py`.
- **Kanäle:** Der Controller hat fünf Kanäle (`r`, `g`, `b`, `warm`, `cold`). Welche davon am
  Streifen tatsächlich vorhanden sind, ist konfigurierbar (`LED_CHANNELS`, `/api/channels`).
  Die Oberfläche muss mit jeder Teilmenge funktionieren.
- **Neue Umgebungsvariablen** in `config.py`, in der Tabelle in `README.md` und, falls relevant,
  in `install/ledcontroller-install.sh` (`/etc/led-controller.env`) eintragen.

## Proxmox-Installer

`ct/ledcontroller.sh` und `install/ledcontroller-install.sh` folgen dem Format der
community-scripts. Die Engine (`build.func` usw.) kommt zur Laufzeit aus
`community-scripts/core` und wird nicht in dieses Repo kopiert. `_CS_DEFAULT_URL` in Zeile 2
muss auf dieses Repo zeigen. Installation und `update` holen das neueste **GitHub-Release**,
deshalb müssen Änderungen am Installationsweg als Release veröffentlicht werden
(`gh release create vX.Y.Z --generate-notes`, Version vorher in `pyproject.toml` anheben).

## Echte Hardware

- Befehle an einen echten Controller schalten reales Licht in einer Wohnung. Vor jedem Test
  gegen echte Hardware die genaue Befehlsfolge nennen und nachfragen.
- `scripts/discover.py` liest nur und darf jederzeit laufen.
- Docker auf macOS (Colima) erreicht das LAN nicht. Gegen echte Hardware deshalb mit
  `uv run` testen.
- `data/` (gespeicherte Geräteauswahl) ist lokaler Zustand und steht in `.gitignore`.
