# 안내음

에이전트(`agent/hardware.py`)가 트는 소리. `<이름>.mp3`(mpg123) 또는 `<이름>.wav`(aplay). 없으면 소리 없이 동작한다.

| 파일 | 언제 | 문구 |
|---|---|---|
| letter_arrived | 편지 인쇄 끝 | 편지가 왔어요. 우체통을 확인해 주세요. |
| letter_from_<보낸 사람> | 편지 인쇄 끝 (이 파일이 있으면 letter_arrived 대신) | <보낸 사람>님에게서 편지가 왔어요. 우체통을 확인해 주세요. |
| reply_thanks / reply_love / reply_miss | 답장 버튼 | 고마워(사랑해/보고 싶어). 답장을 보냈어요. |
| read_done | 다 읽었어요 | 다 읽었다고 알렸어요. |
| no_letter | 안 읽은 편지가 없을 때 답장 버튼 (보내지 않음) | 아직 온 편지가 없어요. |

맥에서 `bash device/scripts/make_sounds_mac.sh`로 다시 만든다. 직접 녹음한 mp3를 같은 이름으로 넣어도 된다 (mp3가 wav보다 먼저).
