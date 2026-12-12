# DB — 테이블 설계

외부 서버에서 따로 운영하는 PostgreSQL을 쓴다. Docker Compose에서 DB 컨테이너는 만들지 않는다.
접속 정보는 `server/.env`의 `DATABASE_URL`(`postgresql+psycopg://...`)에 두고 코드에 적지 않는다.
모델은 SQLAlchemy 2.x로 만들고, 테스트(pytest)는 DB 서버 없이 SQLite 파일로 돌린다.
시각은 모두 UTC로 저장한다 (PostgreSQL `timestamptz`).

테이블 변경은 Alembic 마이그레이션(`server/migrations/`)으로 한다. 서버 컨테이너가 켜질 때 `alembic upgrade head`를 먼저 돌린다.
직접 돌릴 때는 `cd server && alembic upgrade head`. 테스트(SQLite)는 `create_all`로 만든다.

## 관계

```
devices 1 ── N letters (from_device)
devices 1 ── N letters (to_device)
users   1 ── N letters (from_user_id)
devices N ── N users (device_members: 우체통에 등록한 가족)
users   1 ── N relationships (편지 주고받는 상대와 호칭)
devices 1 ── N relationships (내 우체통)
devices 1 ── N residents (우체통을 같이 쓰는 어르신)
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
| `pair_id` | TEXT, FK → devices.id, NULL | 가족 우체통(B)과의 짝. 새 설계에서는 쓰지 않고 남겨 둔다 |
| `last_seen` | TIMESTAMPTZ, NULL | 마지막 heartbeat 시각 |
| `join_code` | TEXT, 고유, NULL | 가족이 우체통 QR로 등록할 때 쓰는 코드 (무작위 43자). 새 우체통이면 자동으로 만든다 |

## residents

우체통을 같이 쓰는 어르신 (SPEC "어르신(resident)"). 우체통마다 1명 이상이다. 로그인은 없고, 우체통 화면에서 이름 버튼으로 고른다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | INTEGER, PK | 자동 증가 |
| `device_id` | TEXT, FK → devices.id | 어느 우체통의 어르신인지. 인덱스 있음 |
| `name` | TEXT (20자) | 호칭. 화면 버튼과 인쇄 머리말("할머니께")에 쓴다 (예: 할머니, 할아버지) |
| `sort_order` | INTEGER | 화면에 놓는 순서. 작은 것부터 |
| `created_at` | TIMESTAMPTZ | |

- 한 우체통 안에서 이름은 겹치지 않는다 (`device_id`, `name` 고유).
- 지금은 `seed.py`로 넣는다. 관리자 페이지에서 고치는 기능은 아래 "바뀔 테이블"과 API.md "바뀔 API"에 있다.
- 어르신이 한 명도 없는 우체통은 "한 명"으로 보고 받는 분을 묻지 않는다.

## users

구글로 로그인한 가족. 회원가입 화면 없이 첫 로그인 때 만든다 (SPEC F0).

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | INTEGER, PK | 자동 증가 |
| `google_sub` | TEXT, 고유 | 구글 계정 고유 ID. 이메일은 바뀔 수 있어서 이 값으로 사람을 찾는다 |
| `email` | TEXT | 구글 이메일 |
| `name` | TEXT | 구글 이름. 로그인할 때마다 구글 값으로 맞춘다 |
| `nickname` | VARCHAR(20), NULL | 직접 정한 닉네임. 편지의 보낸 사람 이름이 된다. NULL이면 웹이 닉네임 정하기 화면을 먼저 보여준다 |
| `voice_state` | VARCHAR(10), NULL | 보낸 사람 이름 안내음 상태 `queued` / `done` / `failed`. 만든 적 없으면 NULL (API.md "보낸 사람 이름 안내음") |
| `voice_name` | VARCHAR(50), NULL | 안내음을 만들 때 쓴 이름. 편지의 `sender_name`과 같을 때만 우체통에 보낸다. 파일은 `VOICES_DIR/<id>.wav` (마이그레이션 0004) |
| `picture_url` | TEXT, NULL | 프로필 사진 |
| `created_at` | TIMESTAMPTZ | 처음 로그인한 시각 |
| `last_login_at` | TIMESTAMPTZ | 마지막 로그인 시각 |

## device_members

우체통에 등록한 가족. 한 우체통에 여러 가족, 한 가족이 여러 우체통에 등록할 수 있다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `device_id` | TEXT, FK → devices.id, PK | |
| `user_id` | INTEGER, FK → users.id, PK | 인덱스 있음 |
| `joined_at` | TIMESTAMPTZ | 등록한 시각 |

## relationships

내가 편지를 주고받는 상대 한 사람과의 관계. 상대는 내 우체통(`device_id`)의 짝, 곧 상대 우체통 쪽 사람이다.
호칭은 양쪽 다 내가 정한다. 가족, 연인, 친구 모두 같은 모양이라 관계 종류는 두지 않는다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | INTEGER, PK | 자동 증가 |
| `user_id` | INTEGER, FK → users.id | 관계를 만든 사람. 본인만 보고 고친다 |
| `device_id` | TEXT, FK → devices.id | 내 우체통. 편지는 이 우체통의 짝으로 간다 |
| `title_for_them` | VARCHAR(10) | 내가 상대를 부르는 호칭 ("할아버지", "자기") |
| `title_for_me` | VARCHAR(10) | 상대가 나를 부르는 호칭 ("손자", "여보") |
| `created_at` | TIMESTAMPTZ | 만든 시각 |

- 고유: `(user_id, device_id, title_for_them)` (`uq_relationships_user_device_title`). 같은 호칭으로 두 사람을 만들면 받는 사람을 고를 때 헷갈린다.
- 인덱스: `(user_id, device_id)`
- 관계를 고치거나 지워도 이미 보낸 편지의 호칭은 `letters`에 따로 저장돼 있어서 바뀌지 않는다.

## letters

웹 편지와 버튼 답장을 모두 여기에 저장한다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | INTEGER, PK | 자동 증가 (identity) |
| `from_device` | TEXT, FK → devices.id, NULL | 편지가 나간 우체통. 웹 편지는 보낸 사람의 내 우체통, 버튼 답장은 버튼을 누른 우체통. 상대 우체통 구조 전에 보낸 웹 편지는 NULL |
| `to_device` | TEXT, FK → devices.id, NULL | 편지가 인쇄되는 우체통 (나간 우체통의 짝). 짝이 없는 우체통의 답장은 NULL |
| `from_user_id` | INTEGER, FK → users.id, NULL | 웹에서 보낸 가족. 인덱스 있음 |
| `type` | TEXT | `text`, `quick` (`scan`은 나중에) |
| `sender_name` | TEXT, NULL | 보낸 사람 이름. 웹 편지는 닉네임(없으면 구글 이름), `quick`이면 우체통 이름을 넣는다 |
| `recipient_title` | VARCHAR(10), NULL | 받는 사람 호칭 ("할아버지"). 보낼 때 관계의 `title_for_them`을 복사한다. 받는 사람을 고르지 않은 편지와 버튼 답장은 NULL |
| `sender_title` | VARCHAR(10), NULL | 받는 사람이 보낸 사람을 부르는 호칭 ("손자"). 관계의 `title_for_me`를 복사한다 |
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
| `device_id` | TEXT, FK → devices.id | 알림이 붙는 우체통. 그 우체통에 등록한 가족이 본다 |
| `letter_id` | INTEGER, FK → letters.id, NULL | 어떤 편지 때문인지. `offline`이면 NULL |
| `type` | TEXT | `unread`, `offline` |
| `sent_at` | TIMESTAMPTZ | 알림이 생긴 시각 |
| `resolved_at` | TIMESTAMPTZ, NULL | 해결된 시각 (편지를 읽음, 다시 연결됨) |

## 알림 규칙

서버 안의 스케줄러가 `ALERT_CHECK_SECONDS`초(기본 60초)마다 검사한다. 기준 시간은 `.env`로 바꾼다 (시연 때는 분 단위로 줄인다).

| type | 생기는 조건 | 사라지는 조건 |
|---|---|---|
| `unread` | `printed_at`이 있고 `read_at`이 없는 편지가 `ALERT_UNREAD_MINUTES`분(기본 2880분 = 2일) 지남. 알림은 받는 우체통(`to_device`)에 생기고, 한 편지로는 한 번만 생긴다 | 그 편지가 읽음이 됨 |
| `offline` | 우체통의 `last_seen`이 `ALERT_OFFLINE_MINUTES`분(기본 10분) 넘게 안 바뀜. 한 번도 연결된 적 없으면(`last_seen` 없음) 알리지 않는다 | 다시 heartbeat가 옴 |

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
mailbox-a  할머니 우체통    pair: mailbox-b   어르신: 할머니, 할아버지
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
| `devices` | 추가 | `token_hash` text NULL (장치 토큰 SHA-256) |
| `letters` | 추가·변경 | `type`에 `handwriting`, `image_path` 사용 (손글씨 PNG). 우체통 → 가족 편지는 `from_device`만 있고 `to_device`는 NULL |
| `letters` | 추가 (어르신) | `to_resident_id` FK residents NULL: 받는 분. NULL이면 "모두에게". 가족 편지에만 쓴다 |
| `letters` | 추가 (어르신) | `from_resident_id` FK residents NULL: 답장·손글씨를 보낸 어르신. 고르지 않았으면 NULL ("우리 집") |
| `letters` | 추가 (어르신) | `read_by_resident_id` FK residents NULL: 읽은 어르신. NULL이면 "둘 다" 또는 모름 (아래 규칙) |

- 누가 읽었나 (SPEC F4): 화면 "다 읽었어요"에서 고른 사람, 답장 버튼이면 답장을 고른 사람, 센서면 그 편지의 받는 분(`to_resident_id`)을 넣는다. "둘 다"를 고르거나 모르면 NULL이다. 어르신이 한 명이면 그 사람을 넣는다.
- 받는 분이 정해진 편지의 안부 알림은 그 사람 이름으로 낸다 (SPEC F6, "할아버지가 2일째 편지를 안 읽으셨어요").
- 가족 각자 읽음(`letter_reads`)은 이번에 만들지 않는다. 어르신 편지의 `read_at`은 가족 중 누군가 연 시각이다.
- 손글씨 PNG는 서버 도커 볼륨 `/data/images/{letter_id}.png`에 저장한다. `compose.yaml`에 볼륨을 추가해야 한다.
