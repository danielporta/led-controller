#!/usr/bin/env bash
_CS_DEFAULT_URL="https://raw.githubusercontent.com/danielporta/led-controller/main"
# Engine from community-scripts/core; this repo only ships the scripts (ct/ + install/).
_cs_boot="${COMMUNITY_SCRIPTS_CORE_DIR:-$(dirname "${BASH_SOURCE[0]}")/../../core}/core/build.func"
source "$_cs_boot" 2>/dev/null || source <(curl -fsSL "${COMMUNITY_SCRIPTS_CORE_URL:-https://raw.githubusercontent.com/community-scripts/core/main}/core/build.func")
# Copyright (c) 2026 Daniel Porta
# Based on community-scripts (https://github.com/community-scripts/ProxmoxVE)
# License: MIT
# Source: https://github.com/danielporta/led-controller

APP="LED Controller"
var_tags="${var_tags:-smarthome;led}"
var_cpu="${var_cpu:-1}"
var_ram="${var_ram:-512}"
var_disk="${var_disk:-3}"
var_os="${var_os:-debian}"
var_version="${var_version:-13}"
var_arm64="${var_arm64:-yes}"
var_unprivileged="${var_unprivileged:-1}"

header_info "$APP"
variables
color
catch_errors

function update_script() {
  header_info
  check_container_storage
  check_container_resources

  if [[ ! -d /opt/led-controller ]]; then
    msg_error "No ${APP} Installation Found!"
    exit
  fi

  if check_for_gh_release "led-controller" "danielporta/led-controller"; then
    msg_info "Stopping Service"
    systemctl stop led-controller
    msg_ok "Stopped Service"

    # Die Geräteauswahl liegt in /var/lib/led-controller und bleibt erhalten.
    CLEAN_INSTALL=1 fetch_and_deploy_gh_release "led-controller" "danielporta/led-controller" "tarball"
    PYTHON_VERSION="3.12" UV_PROJECT_DIR="/opt/led-controller" setup_uv

    msg_info "Syncing Dependencies"
    cd /opt/led-controller
    $STD uv sync --frozen --no-dev
    msg_ok "Synced Dependencies"

    msg_info "Starting Service"
    systemctl start led-controller
    msg_ok "Started Service"
    msg_ok "Updated successfully!"
  fi
  exit
}

start
build_container
description

msg_ok "Completed Successfully!\n"
echo -e "${CREATING}${GN}${APP} setup has been successfully initialized!${CL}"
echo -e "${INFO}${YW} Access it using the following URL:${CL}"
echo -e "${TAB}${GATEWAY}${BGN}http://${IP}:8080${CL}"
echo -e "${INFO}${YW} Select your LED controller under \"Controller\" in the web UI.${CL}"
