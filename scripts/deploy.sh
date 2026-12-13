#!/usr/bin/env bash
# 서버 파이·우체통 파이에 main을 반영한다 (docs/APPLY.md).
#
#   서버 파이:    bash scripts/deploy.sh server            (터널 없이: --no-tunnel)
#   우체통 파이:  bash scripts/deploy.sh mailbox
#   장치 토큰:    bash scripts/deploy.sh device-token      (우체통 파이에서, 처음 한 번)
#
# 순서: 고친 파일이 있으면 멈춤 → main 받기 → 다시 띄우기 → 상태 보여 주기
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

say() { printf '\n== %s\n' "$*"; }
fail() { printf '\n!! %s\n' "$*" >&2; exit 1; }

pull_main() {
  local branch changed
  branch="$(git rev-parse --abbrev-ref HEAD)"
  [ "$branch" = "main" ] || fail "지금 브랜치가 $branch 예요. git checkout main 하고 다시 하세요."

  # git이 아는 파일을 고쳐 두면 pull이 막힌다. 무엇을 고쳤는지 보여 주고 멈춘다 (지우지 않는다).
  changed="$(git status --porcelain --untracked-files=no)"
  if [ -n "$changed" ]; then
    printf '%s\n' "$changed"
    fail "위 파일을 이 컴퓨터에서 고쳐 뒀어요. 필요 없으면 git checkout -- <파일>, 남기려면 git stash 하고 다시 하세요."
  fi

  say "main 받기"
  OLD_HEAD="$(git rev-parse HEAD)"
  git pull --ff-only origin main
  NEW_HEAD="$(git rev-parse HEAD)"
  if [ "$OLD_HEAD" = "$NEW_HEAD" ]; then
    echo "이미 최신이에요 ($(git log -1 --format='%h %s'))"
  else
    git log --oneline "$OLD_HEAD..$NEW_HEAD"
  fi
}

changed_since_pull() {
  [ "$OLD_HEAD" != "$NEW_HEAD" ] && ! git diff --quiet "$OLD_HEAD" "$NEW_HEAD" -- "$@"
}

deploy_server() {
  local profile=(--profile tunnel)
  [ "${1:-}" = "--no-tunnel" ] && profile=()
  pull_main

  say "다시 띄우기 (마이그레이션은 api가 켜질 때 함)"
  docker compose "${profile[@]}" up -d --build

  say "상태"
  sleep 5
  docker compose "${profile[@]}" ps
  if docker compose exec -T api alembic current 2>/dev/null; then
    echo "api 정상"
  else
    echo "api가 아직 안 떴어요. 최근 로그:"
    docker compose logs --tail 30 api
    exit 1
  fi
}

deploy_mailbox() {
  pull_main

  if changed_since_pull device/requirements.txt; then
    say "파이썬 패키지 설치 (device/requirements.txt가 바뀜)"
    device/.venv/bin/pip install -r device/requirements.txt
  fi

  say "에이전트 다시 켜기"
  sudo systemctl restart jaljinaeni
  sleep 5

  say "상태"
  if systemctl is-active --quiet jaljinaeni; then
    echo "jaljinaeni 실행 중"
  else
    echo "jaljinaeni가 안 켜졌어요"
  fi
  journalctl -u jaljinaeni -n 20 --no-pager
  systemctl is-active --quiet jaljinaeni || exit 1

  if changed_since_pull web; then
    echo
    echo "웹이 바뀌었어요. 우체통 화면은 서버의 웹을 띄우므로 서버 파이도 반영하세요."
  fi
}

# 우체통 장치 토큰을 새로 만든다. 토큰은 device/.env에만 쓰고 화면에는 서버에 넣을 해시만 보여 준다.
device_token() {
  local env_file="${DEVICE_ENV_FILE:-device/.env}" device_id token hash
  [ -f "$env_file" ] || fail "$env_file 이 없어요. device/.env.example을 복사해 먼저 만드세요."
  device_id="$(sed -n 's/^DEVICE_ID=//p' "$env_file" | tail -1 | tr -d '[:space:]')"
  [ -n "$device_id" ] || fail "$env_file 에 DEVICE_ID가 없어요."

  token="$(openssl rand -hex 32)"
  hash="$(printf '%s' "$token" | sha256sum | cut -d' ' -f1)"
  cp "$env_file" "$env_file.bak"
  chmod 600 "$env_file.bak"
  # 있던 DEVICE_TOKEN 줄은 빼고 맨 끝에 새로 쓴다 (리눅스·맥 sed -i 차이를 피하려고 임시 파일로)
  (umask 077; grep -v '^DEVICE_TOKEN=' "$env_file.bak" > "$env_file.new" || true)
  printf 'DEVICE_TOKEN=%s\n' "$token" >> "$env_file.new"
  mv "$env_file.new" "$env_file"
  chmod 600 "$env_file"
  unset token

  say "$device_id 장치 토큰을 $env_file 에 넣었어요 (이전 파일: $env_file.bak)"
  echo "서버 파이 server/.env 의 DEVICE_TOKEN_HASHES 에 아래를 넣으세요 (우체통끼리는 쉼표로 잇기):"
  echo
  echo "  $device_id:$hash"
  echo
  echo "순서: 두 우체통 모두 이걸 하고 sudo systemctl restart jaljinaeni → 서버 .env에 해시를 넣고 bash scripts/deploy.sh server"
  echo "(서버 DEVICE_TOKEN_HASHES가 비어 있는 동안은 토큰을 검사하지 않아서, 우체통을 먼저 바꿔도 끊기지 않아요)"
}

case "${1:-}" in
  server) deploy_server "${2:-}" ;;
  mailbox) deploy_mailbox ;;
  device-token) device_token ;;
  *) echo "사용법: bash scripts/deploy.sh server [--no-tunnel] | mailbox | device-token" >&2; exit 1 ;;
esac
