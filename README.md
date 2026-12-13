# LED Controller

Self-hosted web app for local control of WiFi LED controllers that speak the Magic Home
(Zengge) protocol. No cloud, no vendor app, from any device on the home network.

Tested with: Sunix RGB+CCT controller, module `HF-LPB100-ZJ200`, model code `0x25`, firmware 1.

## Features

- On/off, color (hue, saturation, brightness, swatches)
- White light by color temperature (2700–6500 K) and brightness
- Mix: all five channels (red, green, blue, warm white, cold white) individually, color and
  white at the same time
- Strips without cold white (or without RGB): select the LEDs present under "Controller";
  tabs and sliders adapt
- Built-in effects with speed
- Live state via Server-Sent Events: changes, e.g. from the Magic Home app, show up on every
  open device within `POLL_INTERVAL` seconds
- Find controllers on the network and select one in the app, or enter the IP
- Finds the controller again by its MAC address when its IP changes
- Works with a controller on a smart plug: within about `POLL_INTERVAL` + 2 seconds of a power
  cut the controls are greyed out (controller search stays available), and the app reconnects
  on its own once the controller is back on the WiFi
- Optional FRITZ!DECT smart plug in front of the controller (via the FRITZ!Box): switch it
  from the app; while it is off, the power button turns on the plug and then the light. The plug's temperature sensor
  is shown in the status line
- Installable as an app (PWA) on phones and tablets
- User interface in English and German, following the browser language

## Layout

```
src/led_controller/
  app.py        FastAPI: REST API, SSE, static files
  device.py     connection to the controller via flux_led, polling, commands, rediscovery
  discovery.py  search via UDP broadcast (port 48899)
  config.py     settings from environment variables, saved device selection
  fritz.py      optional FRITZ!DECT smart plug via the FRITZ!Box AHA HTTP interface
  static/       web UI (HTML/CSS/JS, no build step)
scripts/discover.py   find controllers on the network and read their state (read-only)
ct/, install/         Proxmox installer (community-scripts format)
tests/                API tests against a simulated controller
```

The protocol (TCP 5577) is handled by [flux_led](https://github.com/lightinglibs/flux_led),
the same library Home Assistant uses.

## Configuration

| Variable        | Default   | Meaning                                                      |
|-----------------|-----------|--------------------------------------------------------------|
| `LED_HOST`      | –         | IP address of the controller (initial value)                 |
| `LED_MAC`       | –         | MAC address (optional, detected automatically otherwise)     |
| `LED_CHANNELS`  | all       | LEDs present, e.g. `r,g,b,warm` for RGB + warm white         |
| `REDISCOVER`    | `1`       | Search for the controller by MAC when it stops answering     |
| `DATA_DIR`      | `data`    | Where the device selection (`device.json`) and the FRITZ!Box settings (`fritz.json`) are stored; `/data` in the container |
| `POLL_INTERVAL` | `5`       | Seconds between state queries and reconnection attempts     |
| `FRITZ_AIN`     | –         | AIN of the FRITZ!DECT plug powering the controller (initial value; usually selected in the app) |
| `FRITZ_URL`     | `http://fritz.box` | Address of the FRITZ!Box                             |
| `FRITZ_USER`    | –         | FRITZ!Box user with the "Smart Home" permission              |
| `FRITZ_PASSWORD`| –         | Password of that user                                        |
| `HOST`          | `0.0.0.0` | Address the web server binds to                              |
| `PORT`          | `8080`    | Port of the web server                                       |

Without `LED_HOST` the app starts without a controller; search for one or enter its IP under
"Controller". A selection made in the app is stored in `DATA_DIR/device.json` and takes
precedence over `LED_HOST`/`LED_MAC`. Delete the file to reset it.

### Smart plug (FRITZ!DECT)

If the controller is powered by a FRITZ!DECT plug (e.g. FRITZ!Smart Energy 200/210), the
app can switch it. In the FRITZ!Box, create a user with only the "Smart Home" permission
(System → FRITZ!Box Users). Then, in the app under "Controller" → "Smart plug (FRITZ!Box)",
enter the FRITZ!Box address, user and password, press "Find plugs" and select the plug.
There is no need to look up its AIN. The settings, including the password, are stored in
`DATA_DIR/fritz.json` (readable by the service only) and take precedence over the `FRITZ_*`
variables; the password is never sent back to the browser. A plug button appears next
to the power button; while the plug is off, the status reads "Smart plug off" and the power
button switches the plug on and, once the controller has booted, the light (the controller
may have been switched off before the power cut). After power-on the controller needs about
10 seconds to join the WiFi before the app reconnects. Without load, the power supply keeps
the controller running for a few seconds after the plug is switched off. The plug state is polled every `POLL_INTERVAL` seconds, at
least every 10 s. The plug's temperature sensor is shown in the status line.

### Finding the controller again

After the first connection the app determines the controller's MAC address and stores it.
If the controller stops answering, the app searches for it by broadcast (at most every 30 s).
If it answers under a new IP, the app connects there and stores the new IP. The search ends
as soon as exactly this controller answers (typically < 0.1 s). A fixed IP in the router is
still a good idea.

## Finding controllers (command line)

For troubleshooting there is also a standalone script:

```sh
python3 scripts/discover.py                # broadcast search on the local network
python3 scripts/discover.py 192.168.178.50   # query one known IP directly
```

The script needs only the Python standard library and changes nothing on the device. The
broadcast search always waits the full time (`--timeout`, default 3 s) for answers; querying
a known IP takes about 0.3 s.

## Development

```sh
uv sync
LED_HOST=192.168.178.50 uv run led-controller   # http://localhost:8080
uv run pytest
```

## Homelab installation

### Proxmox (LXC, recommended)

Run in the shell of the **Proxmox host**:

```sh
bash -c "$(curl -fsSL https://raw.githubusercontent.com/danielporta/led-controller/main/ct/ledcontroller.sh)"
```

The script uses the [community-scripts](https://github.com/community-scripts/core) engine and
creates an unprivileged Debian 13 container (1 CPU, 512 MB RAM, 3 GB disk). Inside, it
installs the latest release to `/opt/led-controller` and sets up the `led-controller`
service. The app is then available at `http://<container-ip>:8080`; search for and select the
controller under "Controller".

- Settings: `/etc/led-controller.env`, then `systemctl restart led-controller`
- Device selection: `/var/lib/led-controller/device.json`
- Update: run `update` in the container (fetches the latest release, keeps the device selection)

The container must be attached to the same bridge as the LED controller (usually `vmbr0`)
so that search and rediscovery work.

### Docker (Ubuntu VM or Proxmox LXC with Docker)

```sh
git clone https://github.com/danielporta/led-controller.git && cd led-controller
# check LED_HOST in compose.yaml
docker compose up -d --build
```

The app is then available at `http://<server-ip>:8080`. The compose file uses
`network_mode: host` because Docker's default network does not forward broadcasts to the
home network. Without search and rediscovery the normal network would also work, with
`ports: ["8080:8080"]` and `REDISCOVER=0`. The device selection is kept in the
`led-controller-data` volume.

### Without Docker (systemd)

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone https://github.com/danielporta/led-controller.git /opt/led-controller && cd /opt/led-controller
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
Environment=LED_HOST=192.168.178.50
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

### Network

- For control the server only needs a TCP connection to `LED_HOST:5577`. For search and
  rediscovery (UDP broadcast) it must be on the same network segment as the controller,
  e.g. a Proxmox VM or LXC on `vmbr0`.
- The app has no login. Keep it on the home network or behind a VPN, not on the internet.
- Installing as an app: "Add to Home Screen" in the browser. The offline cache (service
  worker) only works over HTTPS, e.g. behind a reverse proxy. Control itself also works over
  HTTP.

## Publishing a new version

Installation and `update` in the container fetch the latest **GitHub release** (a tag alone
is not enough):

```sh
gh release create v0.2.0 --generate-notes
```

## API

| Method | Path            | Body                                                  |
|--------|-----------------|-------------------------------------------------------|
| GET    | `/api/state`    | –                                                     |
| GET    | `/api/events`   | – (Server-Sent Events, state on every change)         |
| POST   | `/api/power`    | `{"on": true}`                                        |
| POST   | `/api/color`    | `{"r": 255, "g": 80, "b": 0, "brightness": 70}`       |
| POST   | `/api/white`    | `{"kelvin": 3000, "brightness": 80}`                  |
| POST   | `/api/levels`   | `{"r": 0, "g": 0, "b": 0, "warm": 255, "cold": 40}`   |
| POST   | `/api/effect`   | `{"name": "colorloop", "speed": 50, "brightness": 100}` |
| POST   | `/api/discover` | `{"timeout": 3}` – search the network for controllers |
| POST   | `/api/device`   | `{"host": "192.168.178.50", "mac": "AABBCCDDEEFF"}` – select a controller |
| POST   | `/api/channels` | `{"channels": ["r", "g", "b", "warm"]}` – LEDs present |
| POST   | `/api/plug`     | `{"on": true}` – switch the smart plug (404 if not configured) |
| GET    | `/api/fritz`    | – FRITZ!Box settings: `url`, `user`, `password_set`, `ain` |
| POST   | `/api/fritz/plugs` | `{"url": "http://fritz.box", "user": "led", "password": "…"}` – list the plugs (401: login failed) |
| POST   | `/api/fritz`    | `{"url": …, "user": …, "password": …, "ain": "087610000434"}` – save; `ain` null: no plug; empty password keeps the saved one |

Brightness and speed are in percent, channel values 0–255. While the controller is
unavailable, the state carries `error` (a message) and `error_code` (`no_device`,
`connecting`, `unreachable` or `plug_off`). With a smart plug configured, the state also
carries `plug` (`available`, `on`, `name`, `temperature` in °C, `error`), otherwise `plug` is `null`. The API also works for automations, e.g. with `curl` from a
cron job.
