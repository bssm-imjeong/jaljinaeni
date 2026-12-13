#!/usr/bin/env bash
# 맥(공유 프린터)이 자기 IP를 서버에 알린다. 서버가 우체통 프린터 주소를 자동으로 맞춘다 (PUT /api/print-host).
#
#   설치(맥에서 한 번):  bash device/scripts/mac_print_host.sh install https://jal.imjemin.co.kr YXQ_HM_24_28_2
#   지우기:              bash device/scripts/mac_print_host.sh uninstall
#   지금 한 번 보내기:    bash ~/.config/jaljinaeni/mac_print_host.sh run --force
#
# 설치하면 launchd가 1분마다, 그리고 네트워크가 바뀔 때 run 을 부른다. IP가 바뀌었거나 5분이 지났을 때만 보낸다.
# 토큰은 ~/.config/jaljinaeni/print-host-header(권한 600)에만 두고, 서버에는 sha256 해시만 넣는다.
set -euo pipefail

CONFIG_DIR="$HOME/.config/jaljinaeni"
CONFIG_FILE="$CONFIG_DIR/print-host.conf"
HEADER_FILE="$CONFIG_DIR/print-host-header"
STATE_FILE="$CONFIG_DIR/print-host.last"
INSTALLED_SCRIPT="$CONFIG_DIR/mac_print_host.sh"
LABEL="com.jaljinaeni.printhost"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
RESEND_SECONDS=300

current_ip() {
  ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true
}

run() {
  local force="${1:-}"
  [ -f "$CONFIG_FILE" ] && [ -f "$HEADER_FILE" ] || { echo "먼저 install 하세요" >&2; exit 1; }
  # shellcheck source=/dev/null
  . "$CONFIG_FILE"
  local host now last_host="" last_time=0
  host="$(current_ip)"
  [ -n "$host" ] || exit 0  # 네트워크가 없으면 다음에
  now="$(date +%s)"
  if [ -f "$STATE_FILE" ]; then read -r last_host last_time < "$STATE_FILE" || true; fi
  if [ "$force" != "--force" ] && [ "$host" = "$last_host" ] && [ $((now - last_time)) -lt $RESEND_SECONDS ]; then
    exit 0
  fi
  if curl -fsS --max-time 10 -X PUT "$SERVER_URL/api/print-host" \
      -H @"$HEADER_FILE" -H "Content-Type: application/json" \
      --data "{\"host\":\"$host\",\"queue\":\"$QUEUE\"}"; then
    echo
    echo "$host $now" > "$STATE_FILE"
    echo "$(date '+%F %T') 알림: $host"
  else
    echo "$(date '+%F %T') 서버에 알리지 못했어요 ($host)" >&2
  fi
}

install() {
  local server_url="${1:-}" queue="${2:-}"
  if [ -z "$server_url" ] || [ -z "$queue" ]; then
    echo "사용법: bash mac_print_host.sh install <서버 주소> <맥 프린터 큐 이름>" >&2
    echo "  큐 이름은 맥 터미널 lpstat -p 로 확인 (예: YXQ_HM_24_28_2)" >&2
    exit 1
  fi
  mkdir -p "$CONFIG_DIR" "$HOME/Library/LaunchAgents"
  chmod 700 "$CONFIG_DIR"
  printf 'SERVER_URL=%q\nQUEUE=%q\n' "${server_url%/}" "$queue" > "$CONFIG_FILE"
  if [ ! -f "$HEADER_FILE" ]; then
    local token
    token="$(openssl rand -hex 24)"
    (umask 077; printf 'Authorization: Bearer %s\n' "$token" > "$HEADER_FILE")
    echo "서버 server/.env 에 아래 줄을 넣고 다시 띄우세요:"
    echo "PRINT_HOST_TOKEN_HASH=$(printf '%s' "$token" | shasum -a 256 | cut -d' ' -f1)"
    unset token
  else
    echo "토큰은 이미 있어요 (그대로 씀)"
  fi
  cp "$0" "$INSTALLED_SCRIPT"
  chmod 700 "$INSTALLED_SCRIPT"
  cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>$INSTALLED_SCRIPT</string><string>run</string></array>
  <key>RunAtLoad</key><true/>
  <key>StartInterval</key><integer>60</integer>
  <key>WatchPaths</key><array><string>/Library/Preferences/SystemConfiguration</string></array>
  <key>StandardOutPath</key><string>$CONFIG_DIR/print-host.log</string>
  <key>StandardErrorPath</key><string>$CONFIG_DIR/print-host.log</string>
</dict>
</plist>
PLIST_EOF
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  echo "설치했어요. 로그: $CONFIG_DIR/print-host.log"
}

uninstall() {
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST" "$INSTALLED_SCRIPT" "$STATE_FILE"
  echo "지웠어요. 토큰 파일($HEADER_FILE)과 설정은 남겨 뒀어요."
}

case "${1:-}" in
  run) run "${2:-}" ;;
  install) install "${2:-}" "${3:-}" ;;
  uninstall) uninstall ;;
  *) echo "사용법: bash mac_print_host.sh install|uninstall|run" >&2; exit 1 ;;
esac
