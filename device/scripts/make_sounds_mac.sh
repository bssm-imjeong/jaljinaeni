#!/usr/bin/env bash
# 안내음을 맥 기본 한국어 음성(Yuna)으로 만든다. 결과: assets/sounds/*.wav (에이전트는 aplay로 튼다)
#   bash device/scripts/make_sounds_mac.sh
# 문구를 바꾸면 다시 실행하고 커밋한다. 실행할 때 TTS를 쓰지 않으려고 미리 만들어 둔다.
set -euo pipefail

OUT="$(cd "$(dirname "$0")/.." && pwd)/assets/sounds"
VOICE="${VOICE:-Yuna}"
RATE="${RATE:-150}"  # 어르신이 알아듣게 조금 천천히
mkdir -p "$OUT"

make() {
  local name="$1" text="$2" tmp
  tmp="$(mktemp -t jal).aiff"
  say -v "$VOICE" -r "$RATE" -o "$tmp" "$text"
  afconvert -f WAVE -d LEI16@22050 -c 1 "$tmp" "$OUT/$name.wav"
  rm -f "$tmp"
  echo "$OUT/$name.wav  ($text)"
}

make letter_arrived "편지가 왔어요. 우체통을 확인해 주세요."
make reply_thanks   "고마워. 답장을 보냈어요."
make reply_love     "사랑해. 답장을 보냈어요."
make reply_miss     "보고 싶어. 답장을 보냈어요."
make read_done      "다 읽었다고 알렸어요."
make no_letter      "아직 온 편지가 없어요."

# 보낸 사람 이름 안내음: letter_from_<이름> (에이전트가 편지의 sender_name으로 찾고, 없으면 letter_arrived)
#   NAMES="BSSM1 BSSM2" bash device/scripts/make_sounds_mac.sh
for name in ${NAMES:-}; do
  make "letter_from_$name" "${name}님에게서 편지가 왔어요. 우체통을 확인해 주세요."
done
