#!/usr/bin/env bash
# 잘지내니 우체통 키오스크 한 번에 설치 (Raspberry Pi 4 + Ubuntu 24.04 Server)
# 이 파일 하나만 파이에 복사해서 실행하면 된다. sudo 없이 키오스크 사용자(ubuntu)로:
#   bash install.sh <DEVICE_ID> [WEB_URL]
#   예) bash install.sh mailbox-a                          (웹 주소 기본값: https://jal.imjemin.co.kr)
#       bash install.sh mailbox-a http://localhost:18080   (서버와 같은 파이에서 띄울 때)
#   화면 방향 기본은 세로(left). 가로: ROTATE=normal bash install.sh mailbox-a  (normal|left|right|inverted)
# 다시 실행해도 된다 (설정 덮어쓰기).
set -euo pipefail

DEVICE_ID="${1:-}"
WEB_URL="${2:-https://jal.imjemin.co.kr}"
LOCAL_API_URL="${LOCAL_API_URL:-http://localhost:8765}"
ROTATE="${ROTATE:-left}"

if [ -z "$DEVICE_ID" ]; then
  echo "사용법: bash install.sh <DEVICE_ID> [WEB_URL]" >&2
  exit 1
fi
if [ "$(id -u)" = "0" ]; then
  echo "root 말고 키오스크 사용자로 실행하세요 (sudo 없이)" >&2
  exit 1
fi

KIOSK_DIR="$HOME/kiosk"
mkdir -p "$KIOSK_DIR"

echo "[1/6] 패키지 설치"
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  xserver-xorg xinit openbox unclutter x11-xserver-utils xinput curl fonts-noto-cjk fonts-nanum \
  mpg123 ffmpeg alsa-utils python3-venv \
  cups-client liblgpio-dev swig python3-dev build-essential
snap list chromium >/dev/null 2>&1 || sudo snap install chromium

# Chrome 142부터 공개 사이트가 localhost(에이전트 로컬 API)를 부르면 "로컬 네트워크 접근" 허용 팝업이 뜬다.
# 키오스크에서는 누를 사람이 없으므로 화면 주소에 미리 허용해 둔다. 확인: chrome://policy
WEB_ORIGIN="$(printf '%s' "$WEB_URL" | sed -E 's#^(https?://[^/]+).*#\1#')"
for POLICY_DIR in /etc/chromium-browser/policies/managed /etc/chromium/policies/managed; do
  sudo mkdir -p "$POLICY_DIR"
  printf '{\n  "LocalNetworkAccessAllowedForUrls": ["%s"]\n}\n' "$WEB_ORIGIN" | sudo tee "$POLICY_DIR/jaljinaeni.json" >/dev/null
done

# 편지 인쇄용 폰트 (Jua, Gothic A1). 없으면 에이전트가 편지를 이미지로 못 만든다.
# 받지 못해도 위에서 설치한 나눔고딕(fonts-nanum)으로 대신 인쇄한다.
FONT_SCRIPT="$(cd "$(dirname "$0")/.." 2>/dev/null && pwd)/scripts/download_fonts.sh"
if [ -f "$FONT_SCRIPT" ]; then
  bash "$FONT_SCRIPT" || echo "인쇄용 폰트를 받지 못했어요. 나눔고딕으로 대신 인쇄합니다." >&2
else
  echo "scripts/download_fonts.sh 가 없어서 나눔고딕으로 인쇄합니다 (레포 안에서 실행하면 받아요)." >&2
fi

# 스피커 소리 테스트(/device/<id>/sound-test)의 유튜브 재생용 yt-dlp. 에이전트 venv에 넣는다.
# Ubuntu 24.04는 시스템 pip 설치를 막아서(externally-managed) venv를 쓴다.
DEVICE_DIR="$(cd "$(dirname "$0")/.." 2>/dev/null && pwd)"
if [ -f "$DEVICE_DIR/requirements.txt" ]; then
  [ -x "$DEVICE_DIR/.venv/bin/pip" ] || python3 -m venv "$DEVICE_DIR/.venv"
  "$DEVICE_DIR/.venv/bin/pip" install -q -r "$DEVICE_DIR/requirements.txt" yt-dlp ||
    echo "에이전트 패키지(yt-dlp 등)를 설치하지 못했어요." >&2
  # 아케이드 버튼·LED용 (gpiozero 핀 팩토리). 실패해도 화면 버튼은 동작한다
  "$DEVICE_DIR/.venv/bin/pip" install -q "lgpio>=0.2" ||
    echo "lgpio를 설치하지 못했어요. 아케이드 버튼 없이 화면 버튼만 동작합니다." >&2
else
  echo "레포 밖에서 실행해서 에이전트 venv(yt-dlp)는 건너뜁니다." >&2
fi

echo "[2/6] $KIOSK_DIR/kiosk.env"
cat > "$KIOSK_DIR/kiosk.env" <<ENV
DEVICE_ID=$DEVICE_ID
# React 웹 주소 (끝에 / 없이). 화면 = {KIOSK_WEB_URL}/device/{DEVICE_ID}
KIOSK_WEB_URL=$WEB_URL
# 파이 에이전트 localhost API
LOCAL_API_URL=$LOCAL_API_URL
WAIT_LOCAL_API=30
# 화면 방향: normal(가로 1024x600) | left·right(세로 600x1024) | inverted
ROTATE=$ROTATE
ENV

echo "[3/6] $KIOSK_DIR/kiosk.sh"
cat > "$KIOSK_DIR/kiosk.sh" <<'KIOSK'
#!/usr/bin/env bash
# Chromium 키오스크로 우체통 화면(1024x600, ROTATE 로 세로 가능)을 띄운다. ~/.xinitrc 가 실행한다.
set -u
set -a; . "$HOME/kiosk/kiosk.env"; set +a

URL="${KIOSK_WEB_URL%/}/device/${DEVICE_ID}?local=${LOCAL_API_URL}"
echo "[kiosk] $URL"

# 화면 꺼짐·화면보호기 끄기, 커서 숨기기
xset s off; xset s noblank; xset -dpms
unclutter -idle 0.5 -root &
openbox &

# 화면 회전 + 터치 좌표도 같이 돌린다
case "${ROTATE:-normal}" in
  left)     MATRIX="0 -1 1 1 0 0 0 0 1" ;;
  right)    MATRIX="0 1 0 -1 0 1 0 0 1" ;;
  inverted) MATRIX="-1 0 1 0 -1 1 0 0 1" ;;
  *)        ROTATE=normal; MATRIX="1 0 0 0 1 0 0 0 1" ;;
esac
OUTPUT="$(xrandr | awk '/ connected/{print $1; exit}')"
[ -n "$OUTPUT" ] && xrandr --output "$OUTPUT" --rotate "$ROTATE"
xinput list --id-only 2>/dev/null | while read -r id; do
  xinput list-props "$id" 2>/dev/null | grep -q "Coordinate Transformation Matrix" &&
    xinput set-prop "$id" "Coordinate Transformation Matrix" $MATRIX 2>/dev/null
done
SIZE="$(xrandr | awk '/current/{gsub(",","",$10); print $8","$10; exit}')"
echo "[kiosk] rotate=$ROTATE output=$OUTPUT size=$SIZE"

# 에이전트가 뜰 때까지 잠깐 기다린다 (안 떠도 화면은 띄운다)
for _ in $(seq "${WAIT_LOCAL_API:-30}"); do
  curl -s -m 2 -o /dev/null "$LOCAL_API_URL" && break
  sleep 1
done

# Chromium 이 죽으면 3초 뒤 다시 띄운다
while true; do
  /snap/bin/chromium \
    --kiosk "$URL" \
    --incognito \
    --window-size="${SIZE:-1024,600}" --window-position=0,0 \
    --noerrdialogs --disable-infobars --no-first-run \
    --disable-session-crashed-bubble \
    --disable-features=Translate \
    --disable-pinch --overscroll-history-navigation=0 \
    --check-for-update-interval=31536000 \
    --touch-events=enabled
  echo "[kiosk] chromium 종료, 3초 후 재시작" >&2
  sleep 3
done
KIOSK
chmod +x "$KIOSK_DIR/kiosk.sh"

echo "[4/6] ~/.xinitrc"
cat > "$HOME/.xinitrc" <<XINIT
#!/bin/sh
exec "$KIOSK_DIR/kiosk.sh" >"\$HOME/.kiosk.log" 2>&1
XINIT
chmod +x "$HOME/.xinitrc"

echo "[5/6] tty1 자동 로그인 + startx"
sudo mkdir -p /etc/systemd/system/getty@tty1.service.d
sudo tee /etc/systemd/system/getty@tty1.service.d/autologin.conf >/dev/null <<AUTO
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin $USER --noclear %I \$TERM
AUTO
sudo systemctl daemon-reload

MARK="# jaljinaeni kiosk"
if ! grep -q "$MARK" "$HOME/.bash_profile" 2>/dev/null; then
  [ -f "$HOME/.bash_profile" ] || echo '[ -f ~/.profile ] && . ~/.profile' > "$HOME/.bash_profile"
  cat >> "$HOME/.bash_profile" <<'PROFILE'
# jaljinaeni kiosk: tty1 에서만 X 를 띄운다 (SSH 는 영향 없음)
if [ -z "${DISPLAY:-}" ] && [ "$(tty)" = "/dev/tty1" ]; then
  exec startx -- -nocursor >/dev/null 2>&1
fi
PROFILE
fi

echo "[6/6] X 실행 권한"
printf "allowed_users=anybody\nneeds_root_rights=yes\n" | sudo tee /etc/X11/Xwrapper.config >/dev/null
# GPU(/dev/dri), 스피커(/dev/snd) 접근 권한
sudo usermod -aG video,render,audio "$USER"

echo
echo "완료: $DEVICE_ID → ${WEB_URL%/}/device/$DEVICE_ID"
echo "설정 변경은 $KIOSK_DIR/kiosk.env, 적용은 sudo reboot"
echo "스피커 확인: aplay -l → 3.5mm가 아니면 에이전트 .env에 SOUND_DEVICE=hw:<card>,0"
