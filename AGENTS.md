# AGENTS.md

Notes for coding agents working in this repo. User documentation, layout, configuration and
API are in `README.md` and are not repeated here.

## Project

Self-hosted web app (FastAPI + static frontend) for local control of LED controllers that
speak the Magic Home/Zengge protocol, via `flux_led`. Python package `led_controller`,
command `led-controller`, Python ≥ 3.12, managed with `uv`.

## Commands

```sh
uv sync                     # install dependencies
uv run pytest               # tests, no hardware needed
LED_HOST=<ip> DATA_DIR=data HOST=127.0.0.1 PORT=8090 uv run led-controller
bash -n ct/ledcontroller.sh install/ledcontroller-install.sh   # syntax check of the installers
```

All tests must pass before every commit.

## Conventions

- **Language:** Code, comments, docstrings, log and error messages, docs and commit messages
  are in English.
- **UI texts:** English and German, in `STRINGS` at the top of `static/app.js`. The language
  follows the browser, English is the fallback. Static texts in `index.html` carry
  `data-i18n` (text content), `data-i18n-aria` (aria-label) or `data-i18n-placeholder`. Every
  new UI text needs an entry in both languages.
- **Errors shown in the UI:** The server sends English messages. The UI translates only by
  stable codes: `error_code` in the state (`no_device`, `connecting`, `unreachable`, `plug_off`) and the
  HTTP status (422, 503). Never let the UI compare message texts.
- **Frontend** (`src/led_controller/static/`): plain HTML/CSS/JS with no build step, no
  frameworks, no npm.
- **Service worker:** Whenever a file in `static/` changes, bump `CACHE` in `sw.js`
  (`led-vN`). Otherwise installed PWAs keep showing the old UI.
- **Tests:** They run against `tests/fakes.py` (`FakeBulb`) instead of real hardware. New
  device features need a counterpart in the fake and an API test in `tests/test_api.py`.
- **Channels:** The controller has five channels (`r`, `g`, `b`, `warm`, `cold`). Which of
  them are present on the strip is configurable (`LED_CHANNELS`, `/api/channels`). The UI
  must work with any subset.
- **New environment variables:** add them to `config.py`, to the table in `README.md` and,
  if relevant, to `install/ledcontroller-install.sh` (`/etc/led-controller.env`).

## Proxmox installer

`ct/ledcontroller.sh` and `install/ledcontroller-install.sh` follow the community-scripts
format. The engine (`build.func` etc.) is loaded at runtime from `community-scripts/core` and
is not copied into this repo. `_CS_DEFAULT_URL` on line 2 must point to this repo.
Installation and `update` fetch the latest **GitHub release**, so changes only reach users
once released (`gh release create vX.Y.Z --generate-notes`; bump the version in
`pyproject.toml` first).

## Real hardware

- Commands to a real controller switch real lights in someone's home. Before testing against
  real hardware, state the exact command sequence and ask.
- `scripts/discover.py` is read-only and may run at any time.
- Docker on macOS (Colima) cannot reach the LAN. Test against real hardware with `uv run`.
- `data/` (the saved device selection) is local state and is in `.gitignore`.
