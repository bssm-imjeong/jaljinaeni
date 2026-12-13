#!/usr/bin/env bash
# 실습실 일반 프린터(A4) 설정. 파이에서 sudo 없이 실행한다. 다시 실행해도 된다.
#   bash device/scripts/setup_printer.sh              프린터가 없으면 설치만, USB 프린터가 1대면 등록까지
#   bash device/scripts/setup_printer.sh <장치주소>   여러 대거나 네트워크 프린터일 때
#   bash device/scripts/setup_printer.sh --off        프린터 없이 시연 (PRINTER_MODE=file)
#   bash device/scripts/setup_printer.sh --mac <맥주소> <맥 큐 이름>
#                                                     맥이 공유한 프린터 (예: --mac imjemin-ui-MacBookAir.local YXQ_HM_24_28_2)
#                                                     파이엔 드라이버가 없으니 raw로 PDF만 넘기고 변환은 맥 드라이버가 한다
# 환경변수: QUEUE=프린터 이름(기본 lab), DRIVER=lpinfo -m 의 드라이버(비우면 자동), ENV_FILE=에이전트 설정 파일
set -euo pipefail

DEVICE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$DEVICE_DIR/.env}"
QUEUE="${QUEUE:-}"
DRIVER="${DRIVER:-}"
URI="${1:-}"

if [ "$(id -u)" = "0" ]; then
  echo "root 말고 에이전트 사용자로 실행하세요 (sudo 없이)" >&2
  exit 1
fi

MAC_HOST=""
if [ "$URI" = "--mac" ]; then
  if [ $# -lt 3 ]; then
    echo "사용: bash $0 --mac <맥주소> <맥 큐 이름>   (맥에서 lpstat -p 로 큐 이름 확인)" >&2
    exit 1
  fi
  MAC_HOST="$2"
  QUEUE="${QUEUE:-mac_a4}"
  DRIVER="raw"
  URI="ipp://$2:631/printers/$3"
fi
QUEUE="${QUEUE:-lab}"

set_env() {  # set_env 이름 값: 설정 파일에서 그 줄만 바꾼다
  local rest
  rest="$(grep -v "^$1=" "$ENV_FILE" || true)"
  printf '%s\n%s=%s\n' "$rest" "$1" "$2" > "$ENV_FILE"
}

apply_mode() {  # apply_mode 인쇄방식 프린터이름
  if [ ! -f "$ENV_FILE" ]; then
    echo "$ENV_FILE 이 없어요. .env.example을 복사해 채운 뒤 다시 실행하세요." >&2
    exit 1
  fi
  set_env PRINTER_MODE "$1"
  set_env PRINTER_CUPS_NAME "$2"
  set_env PRINTER_CUPS_HOST "${3:-}"
  if systemctl cat jaljinaeni >/dev/null 2>&1; then
    sudo systemctl restart jaljinaeni
    echo "완료: PRINTER_MODE=$1, 에이전트를 재시작했어요."
  else
    echo "완료: PRINTER_MODE=$1. 에이전트를 직접 재시작하세요."
  fi
}

if [ "$URI" = "--off" ]; then
  apply_mode file "" ""
  exit 0
fi

echo "[1/3] CUPS 설치"
if ! dpkg -s cups >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y cups cups-client cups-filters
fi
# 프린터 회사마다 필요한 드라이버가 달라서 미리 넣어 둔다. 하나가 안 깔려도 계속한다
for package in ipp-usb printer-driver-hpcups printer-driver-gutenprint printer-driver-brlaser printer-driver-splix; do
  dpkg -s "$package" >/dev/null 2>&1 || sudo apt-get install -y "$package" || echo "$package 설치 실패 (건너뜀)" >&2
done
sudo usermod -aG lpadmin "$(id -un)"
sudo systemctl enable --now cups
if [ -n "$MAC_HOST" ]; then
  # 맥의 .local 이름을 찾으려면 mDNS가 필요하다
  dpkg -s libnss-mdns >/dev/null 2>&1 || { sudo apt-get update && sudo apt-get install -y avahi-daemon libnss-mdns; }
  sudo systemctl enable --now avahi-daemon || true
  if ! getent ahosts "$MAC_HOST" >/dev/null; then
    echo "맥 주소 $MAC_HOST 를 못 찾았어요. 맥 IP로 다시 실행해 보세요 (맥에서 ipconfig getifaddr en0)." >&2
    exit 1
  fi
  if ! timeout 3 bash -c "</dev/tcp/$MAC_HOST/631" 2>/dev/null; then
    echo "맥 $MAC_HOST:631 에 연결이 안 돼요. 맥 시스템 설정 > 일반 > 공유 > 프린터 공유를 켜세요." >&2
    exit 1
  fi
fi

echo "[2/3] 프린터 찾기"
if [ -z "$URI" ]; then
  DEVICES="$(sudo lpinfo -v || true)"
  # 학교 네트워크에는 다른 프린터도 보이므로 USB로 꽂은 것만 자동으로 고른다
  USB_URIS="$(printf '%s\n' "$DEVICES" | awk '$2 ~ /^usb:\/\// || $2 ~ /^ipps?:\/\/(localhost|127\.0\.0\.1)[:\/]/ || ($2 ~ /^(dnssd|ipps?):/ && $2 ~ /USB/) {print $2}')"
  COUNT="$(printf '%s\n' "$USB_URIS" | grep -c . || true)"
  if [ "$COUNT" != "1" ]; then
    if [ "$COUNT" = "0" ]; then
      echo "USB 프린터가 아직 없어요. 설치는 끝났으니 프린터를 꽂고 다시 실행하세요. (인쇄 설정은 그대로)"
    else
      echo "프린터 주소가 여러 개예요. 하나를 골라 다시 실행하세요. (인쇄 설정은 그대로)"
    fi
    printf '%s\n' "$DEVICES" | grep '://' || true
    echo "  bash $0 '<장치주소>'"
    exit 0
  fi
  URI="$USB_URIS"
fi
echo "프린터: $URI"

echo "[3/3] 등록"
if [ -z "$DRIVER" ]; then
  case "$URI" in
    usb://*)
      # usb://회사/모델?serial=... → "회사 모델"로 드라이버를 찾는다
      MODEL="$(printf '%s' "${URI#usb://}" | sed -e 's/?.*//' -e 's#/# #' -e 's/%20/ /g')"
      DRIVERS="$(sudo lpinfo --make-and-model "$MODEL" -m || true)"
      DRIVER="$(printf '%s\n' "$DRIVERS" | awk 'NF && $1 != "everywhere" && $1 != "raw" && !found {print $1; found = 1}')"
      ;;
    *) DRIVER="everywhere" ;;
  esac
fi
if [ -z "$DRIVER" ] || ! sudo lpadmin -p "$QUEUE" -E -v "$URI" -m "$DRIVER"; then
  echo "맞는 드라이버를 못 찾았어요. lpinfo -m 에서 골라 DRIVER='...' 로 다시 실행하세요. (인쇄 설정은 그대로)" >&2
  exit 1
fi
if [ -n "$MAC_HOST" ]; then
  # 원격 큐는 printer-is-shared를 못 바꾼다 ("Cannot change printer-is-shared for remote queues")
  # 맥이 잠깐 꺼져도 큐가 멈추지 않고 다시 시도한다
  sudo lpadmin -p "$QUEUE" -o media-default=A4 -o printer-error-policy=retry-job
else
  sudo lpadmin -p "$QUEUE" -o media-default=A4 -o printer-is-shared=false
fi
sudo lpadmin -d "$QUEUE"
echo "드라이버: $DRIVER"
lpstat -p "$QUEUE"

apply_mode cups "$QUEUE" "$MAC_HOST"
echo "시험 인쇄:"
echo "  curl -X POST localhost:8765/demo/letter -H 'Content-Type: application/json' -d '{\"sender_name\":\"BSSM\",\"content\":\"잘 지내니?\"}'"
