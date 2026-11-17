#!/usr/bin/env bash
# 인쇄용 폰트(Jua, Gothic A1 Bold)를 assets/fonts/ 에 받는다. 둘 다 SIL Open Font License.
set -euo pipefail

FONT_DIR="$(cd "$(dirname "$0")/.." && pwd)/assets/fonts"
BASE_URL="https://raw.githubusercontent.com/google/fonts/main/ofl"
mkdir -p "$FONT_DIR"

curl -fL -o "$FONT_DIR/Jua-Regular.ttf" "$BASE_URL/jua/Jua-Regular.ttf"
curl -fL -o "$FONT_DIR/GothicA1-Bold.ttf" "$BASE_URL/gothica1/GothicA1-Bold.ttf"
ls -l "$FONT_DIR"
