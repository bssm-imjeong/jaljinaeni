# 인쇄용 폰트

`scripts/download_fonts.sh`로 받는다. 폰트 파일(`*.ttf`)은 커밋하지 않는다.

| 파일 | 쓰는 곳 |
|---|---|
| `Jua-Regular.ttf` | 보낸 사람, 빠른 답장 문구 |
| `GothicA1-Bold.ttf` | 날짜, 본문 |

없으면 시스템의 나눔고딕(`sudo apt install fonts-nanum`)으로 대신 찍는다.
경로를 직접 정하려면 `.env`에 `FONT_DISPLAY_PATH`, `FONT_BODY_PATH`를 넣는다.
