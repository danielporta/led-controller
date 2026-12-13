#!/usr/bin/env bash

# Copyright (c) 2026 Daniel Porta
# Based on community-scripts (https://github.com/community-scripts/ProxmoxVE)
# License: MIT
# Source: https://github.com/danielporta/led-controller

source /dev/stdin <<<"$FUNCTIONS_FILE_PATH"
color
verb_ip6
catch_errors
setting_up_container
network_check
update_os

fetch_and_deploy_gh_release "led-controller" "danielporta/led-controller" "tarball"
PYTHON_VERSION="3.12" UV_PROJECT_DIR="/opt/led-controller" setup_uv

msg_info "Installing Dependencies"
cd /opt/led-controller
$STD uv sync --frozen --no-dev
msg_ok "Installed Dependencies"

msg_info "Configuring LED Controller"
mkdir -p /var/lib/led-controller
cat <<EOF >/etc/led-controller.env
# IP of the LED controller. Optional: it can also be selected in the web UI
# ("Controller" section); a selection there takes precedence.
#LED_HOST=192.168.178.50
# LEDs on the strip, e.g. r,g,b,warm for RGB + warm white (default: all five).
#LED_CHANNELS=r,g,b,warm
# Optional FRITZ!DECT smart plug powering the controller. Easier: set it up in
# the web UI ("Controller" -> "Smart plug"); these are only initial values.
#FRITZ_AIN=087610000434
#FRITZ_URL=http://fritz.box
#FRITZ_USER=ledcontroller
#FRITZ_PASSWORD=
PORT=8080
POLL_INTERVAL=5
DATA_DIR=/var/lib/led-controller
EOF
chmod 600 /etc/led-controller.env  # may hold the FRITZ!Box password
msg_ok "Configured LED Controller"

msg_info "Creating Service"
cat <<EOF >/etc/systemd/system/led-controller.service
[Unit]
Description=LED Controller (LED controller web UI)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/led-controller
EnvironmentFile=/etc/led-controller.env
ExecStart=/opt/led-controller/.venv/bin/led-controller
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl enable -q --now led-controller
msg_ok "Created Service"

motd_ssh
customize
cleanup_lxc
