# DB — 테이블 설계

외부 서버에서 따로 운영하는 PostgreSQL을 쓴다. Docker Compose에서 DB 컨테이너는 만들지 않는다.
접속 정보는 `server/.env`의 `DATABASE_URL`(`postgresql+psycopg://...`)에 두고 코드에 적지 않는다.
모델은 SQLAlchemy 2.x로 만들고, 테스트(pytest)는 DB 서버 없이 SQLite 파일로 돌린다.
시각은 모두 UTC로 저장한다 (PostgreSQL `timestamptz`).

테이블은 지금은 서버가 시작할 때 `create_all`로 만든다. 운영 데이터가 생기면 Alembic 마이그레이션으로 바꾼다.

## 관계

```
devices 1 ── N letters (from_device)
devices 1 ── N letters (to_device)
devices 1 ── N alerts
letters 1 ── N alerts
devices.pair_id ── devices.id (서로를 가리킴)
```

## devices

우체통. 처음에 `seed.py`로 2대를 넣는다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | TEXT, PK | `mailbox-a`, `mailbox-b`. QR과 WebSocket 경로에 쓴다 |
| `name` | TEXT | 화면에 보이는 이름 (예: 할머니 우체통) |
| `pair_id` | TEXT, FK → devices.id | 짝 우체통 |
| `last_seen` | TIMESTAMPTZ, NULL | 마지막 heartbeat 시각 |

## letters

웹 편지와 버튼 답장을 모두 여기에 저장한다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | INTEGER, PK | 자동 증가 (identity) |
| `from_device` | TEXT, FK → devices.id | 보낸 쪽 우체통 |
| `to_device` | TEXT, FK → devices.id | 받는 쪽 우체통 |
| `type` | TEXT | `text`, `quick` (`scan`은 나중에) |
| `sender_name` | TEXT, NULL | 보낸 사람 이름. `quick`이면 우체통 이름을 넣는다 |
| `content` | TEXT | 본문 또는 답장 문구 |
| `image_path` | TEXT, NULL | 손편지 스캔용. 지금은 쓰지 않는다 |
| `created_at` | TIMESTAMPTZ | 보낸 시각 |
| `printed_at` | TIMESTAMPTZ, NULL | 인쇄가 끝난 시각 |
| `read_at` | TIMESTAMPTZ, NULL | 읽은 시각 |

인덱스

- `(to_device, printed_at)`: 재연결 때 안 인쇄된 편지 찾기
- `(to_device, read_at)`: 읽음 처리, 알림 검사
- `created_at`: 편지함 정렬

## alerts

안부 알림 기록. 같은 편지로 알림이 여러 번 생기지 않게 하는 용도다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | INTEGER, PK | 자동 증가 (identity) |
| `device_id` | TEXT, FK → devices.id | 알림을 봐야 하는 쪽 (편지를 보낸 우체통) |
| `letter_id` | INTEGER, FK → letters.id, NULL | 어떤 편지 때문인지. `offline`이면 NULL |
| `type` | TEXT | `unread`, `offline` |
| `sent_at` | TIMESTAMPTZ | 알림이 생긴 시각 |
| `resolved_at` | TIMESTAMPTZ, NULL | 해결된 시각 (편지를 읽음, 다시 연결됨) |

## 알림 규칙

서버 안의 스케줄러가 `ALERT_CHECK_SECONDS`초(기본 60초)마다 검사한다. 기준 시간은 `.env`로 바꾼다 (시연 때는 분 단위로 줄인다).

| type | 생기는 조건 | 사라지는 조건 |
|---|---|---|
| `unread` | `printed_at`이 있고 `read_at`이 없는 편지가 `ALERT_UNREAD_MINUTES`분(기본 2880분 = 2일) 지남. 알림은 보낸 우체통(`from_device`)에 생기고, 한 편지로는 한 번만 생긴다 | 그 편지가 읽음이 됨 |
| `offline` | 짝 우체통의 `last_seen`이 `ALERT_OFFLINE_MINUTES`분(기본 10분) 넘게 안 바뀜. 한 번도 연결된 적 없으면(`last_seen` 없음) 알리지 않는다 | 다시 heartbeat가 옴 |

`resolved_at`이 비어 있는 알림만 `GET /api/devices/{id}`에 나온다.

## 처음 설계에서 추가한 컬럼

계획 발표 때의 설계(노션 DB설계)에 없던 것들이다. 노션 문서도 같이 고친다.

| 테이블 | 컬럼 | 이유 |
|---|---|---|
| letters | `sender_name` | 인쇄물과 편지함에 보낸 사람을 표시해야 한다 |
| letters | `printed_at` | 우체통이 꺼져 있을 때 온 편지를 나중에 다시 보내려면 인쇄 여부를 알아야 한다 |
| alerts | `letter_id`, `resolved_at` | 같은 알림이 반복해서 생기지 않게 하고, 해결된 알림을 숨기기 위해서다 |

## 초기 데이터

```
mailbox-a  할머니 우체통    pair: mailbox-b
mailbox-b  가족 우체통      pair: mailbox-a
```

## device_errors

우체통이 3번 다시 해도 안 돼서 포기한 오류 (WebSocket `error`의 `gave_up: true`). 관리자 페이지(`/admin`)에서 본다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | int PK | |
| `device_id` | FK devices | 오류가 난 우체통 |
| `letter_id` | FK letters, NULL | 그 우체통이 받은 편지일 때만 연결 |
| `code` | varchar(30) | `render_failed`, `paper_out`, `printer_offline`, `print_failed` |
| `detail` | text, NULL | 예외 이름과 메시지 (최대 1000자). 편지 본문은 넣지 않는다 |
| `attempts` | int, NULL | 몇 번째 시도에서 포기했는지 |
| `created_at` | timestamptz | |

## 바뀔 테이블 (SPEC F0·F8·F9, 아직 구현 전)

[SPEC](SPEC.md) 2026-11-25 변경에 따른 설계다. **구현하는 PR에서 위 본문으로 옮기고 이 절에서 지운다.**
운영 DB에 데이터가 있으므로 `create_all`이 아니라 Alembic 마이그레이션으로 추가한다.

| 테이블 | 변경 | 컬럼 |
|---|---|---|
| `users` | 새로 | `id` int PK, `google_sub` text 고유, `email` text, `name` text, `picture_url` text NULL, `created_at`, `last_login_at` |
| `device_members` | 새로 | `device_id` FK devices, `user_id` FK users, `joined_at`. PK (`device_id`, `user_id`) |
| `devices` | 추가 | `join_code` text 고유 (32자 이상 무작위), `token_hash` text NULL (장치 토큰 SHA-256). `pair_id`는 남기되 쓰지 않는다 |
| `letters` | 추가·변경 | `from_user_id` FK users NULL (가족이 보낸 편지), `type`에 `handwriting`, `image_path` 사용 (손글씨 PNG). 우체통 → 가족 편지는 `from_device`만 있고 `to_device`는 NULL |

- 가족 각자 읽음(`letter_reads`)은 이번에 만들지 않는다. 어르신 편지의 `read_at`은 가족 중 누군가 연 시각이다.
- 손글씨 PNG는 서버 도커 볼륨 `/data/images/{letter_id}.png`에 저장한다. `compose.yaml`에 볼륨을 추가해야 한다.
- 인덱스: `device_members(user_id)`, `letters(from_user_id)`
