# API — REST와 WebSocket

API가 바뀌면 같은 PR에서 이 문서도 고친다. 노션 API 명세서는 이 문서를 기준으로 맞춘다.

## 공통

- Base URL: `/api`
- 요청과 응답은 JSON
- 시각은 UTC ISO 8601 (`2026-11-18T09:30:00Z`). 화면에 보여줄 때 한국 시간으로 바꾼다.
- 에러 응답: `{"detail": "설명"}`
- 가족 API는 구글 로그인 세션 쿠키(`jal_session`)가 있어야 한다. 웹은 요청에 쿠키를 같이 보낸다 (axios `withCredentials`).

| 코드 | 뜻 |
|---|---|
| 400 | 요청 값이 잘못됨 |
| 401 | 로그인하지 않음 (쿠키가 없거나 틀리거나 기간이 지남) |
| 403 | 그 우체통에 등록한 가족이 아님 |
| 404 | 편지나 우체통이 없음, 등록 코드가 틀림 |
| 422 | 형식 오류, 빈 값·길이 초과 (FastAPI 기본 검증) |

## REST

| 메서드 | 경로 | 설명 | 권한 |
|---|---|---|---|
| POST | `/api/auth/google` | 구글 로그인, 세션 쿠키 발급 | 누구나 |
| GET | `/api/auth/me` | 내 정보와 등록한 우체통 | 로그인 |
| POST | `/api/auth/logout` | 로그아웃 | 누구나 |
| POST | `/api/devices/join` | 등록 코드로 우체통 등록 | 로그인 |
| POST | `/api/devices/{device_id}/letters` | 편지 보내기 | 그 우체통 가족 |
| GET | `/api/devices/{device_id}/letters` | 편지함 | 그 우체통 가족 |
| GET | `/api/letters/{id}` | 편지 하나와 상태 | 편지가 오간 우체통의 가족 |
| POST | `/api/letters/{id}/read` | 읽음 처리 (테스트, 예비용) | |
| GET | `/api/devices/{device_id}` | 우체통 상태와 안부 알림 | 그 우체통 가족 |

## 로그인과 우체통 등록 (SPEC F0)

### POST /api/auth/google

웹의 [Google로 계속하기]가 준 ID 토큰을 보낸다.

```json
{ "credential": "eyJhbGciOiJSUzI1NiIs..." }
```

서버가 구글 공개키로 토큰을 검증한다(발급 대상이 `GOOGLE_CLIENT_ID`인지, 이메일이 인증됐는지 포함). 처음 로그인한 계정이면 사용자를 만들고, 이름과 사진은 로그인할 때마다 구글 값으로 맞춘다.
성공하면 세션 쿠키 `jal_session`(httpOnly, Secure, SameSite=Lax, 30일)을 주고 `GET /api/auth/me`와 같은 응답을 돌려준다.

| 코드 | 경우 |
|---|---|
| 401 | 구글 토큰이 틀리거나 기간이 지남 |
| 503 | 서버에 `GOOGLE_CLIENT_ID` 또는 `SESSION_SECRET`이 없음 |

### GET /api/auth/me

```json
{
  "user": { "id": 1, "email": "doyun@gmail.com", "name": "도윤", "picture_url": "https://..." },
  "devices": [{ "id": "mailbox-a", "name": "할머니 우체통" }]
}
```

`devices`는 등록한 순서다. 비어 있으면 웹은 "우체통 등록하기"를 보여준다. 로그인 안 했으면 401.

### POST /api/auth/logout

세션 쿠키를 지운다. Response `204`.

### POST /api/devices/join

```json
{ "code": "k7Fq2..." }
```

우체통 QR의 등록 코드로 그 우체통의 가족이 된다. 이미 등록했으면 그대로 성공한다. Response `200`: `{ "id": "mailbox-a", "name": "할머니 우체통" }`

| 코드 | 경우 |
|---|---|
| 401 | 로그인 안 함 |
| 404 | 등록 코드가 틀림 |

### Letter 객체

```json
{
  "id": 12,
  "from_device": null,
  "to_device": "mailbox-a",
  "from_user": { "id": 1, "name": "도윤" },
  "type": "text",
  "sender_name": "도윤",
  "content": "할머니 잘 지내세요? 주말에 갈게요.",
  "status": "printed",
  "created_at": "2026-11-18T09:30:00Z",
  "printed_at": "2026-11-18T09:30:06Z",
  "read_at": null
}
```

- `type`: `text`(웹에서 쓴 편지), `quick`(버튼 답장)
- 가족이 보낸 편지: `from_device`는 `null`, `to_device`는 받는 우체통, `from_user`는 보낸 가족
- 우체통에서 온 편지(버튼 답장): `from_device`는 그 우체통, `from_user`는 `null`. 가족 우체통(짝)이 없으면 `to_device`도 `null`
- `status`: `sent`, `printed`, `read` (DB 컬럼이 아니라 시각으로 계산한 값)

### POST /api/devices/{device_id}/letters

로그인한 가족이 등록한 `device_id` 우체통(예: 할머니 댁 `mailbox-a`)으로 편지를 보낸다.

Request

```json
{
  "content": "할머니 잘 지내세요? 주말에 갈게요."
}
```

- `content`: 1~200자 (앞뒤 공백 제거 후)
- 보낸 사람 이름은 받지 않는다. 로그인한 구글 계정 이름이 `sender_name`이 된다.

Response `201`: Letter 객체 (`status`는 `sent`)

| 코드 | 경우 |
|---|---|
| 401 | 로그인 안 함 |
| 403 | 그 우체통에 등록한 가족이 아님 |
| 404 | `device_id` 우체통이 없음 |
| 422 | 내용이 비었거나 너무 김 |

받는 우체통이 연결돼 있으면 응답 뒤에 바로 `new_letter`를 보낸다. 연결이 없어도 201을 돌려주고, 나중에 연결되면 보낸다.

### GET /api/devices/{device_id}/letters

그 우체통으로 간 편지(가족이 보낸 편지)와 그 우체통에서 온 편지(버튼 답장)를 최신순으로 돌려준다.

| 쿼리 | 기본값 | 설명 |
|---|---|---|
| `limit` | 50 | 1~100 |
| `before` | 없음 | 이 편지 ID보다 오래된 것만. "더 보기"에 쓴다 |

Response `200`

```json
{
  "letters": [
    { "id": 13, "direction": "sent", "type": "text", "content": "응 잘 지낸다", "status": "sent", "...": "..." },
    { "id": 12, "direction": "received", "type": "text", "content": "할머니 잘 지내세요?", "status": "read", "...": "..." }
  ]
}
```

- 각 항목은 Letter 객체에 `direction`이 붙는다. 가족 기준이다: 그 우체통에서 온 편지는 `received`, 나머지(그 우체통으로 간 편지)는 `sent`.
- 주고받은 편지가 없으면 빈 목록을 돌려준다.
- 다음 묶음은 받은 목록의 마지막 `id`를 `before`에 넣어 요청한다.

| 코드 | 경우 |
|---|---|
| 401 | 로그인 안 함 |
| 403 | 그 우체통에 등록한 가족이 아님 |
| 404 | `device_id` 우체통이 없음 |
| 422 | `limit`, `before` 값이 범위를 벗어남 |

### GET /api/letters/{letter_id}

Response `200`: Letter 객체 (편지 보내기 응답과 같은 모양). 웹의 편지 상태 화면이 5초마다 호출한다.

| 코드 | 경우 |
|---|---|
| 401 | 로그인 안 함 |
| 403 | 편지가 오간 우체통(`from_device`, `to_device`) 어디에도 등록하지 않음 |
| 404 | 편지가 없음 |

### POST /api/letters/{id}/read

Request body 없음. `read_at`이 비어 있으면 지금 시각을 넣는다. 이미 읽은 편지면 그대로 둔다.

Response `200`: Letter 객체

실제 읽음 처리는 우체통이 WebSocket `read`로 한다. 이 API는 테스트하거나 센서가 안 될 때 쓴다.

### GET /api/devices/{device_id}

Response `200` (로그인 안 함 `401`, 등록한 가족이 아님 `403`, 없는 우체통 `404`)

```json
{
  "id": "mailbox-b",
  "name": "도윤이네 우체통",
  "pair": {
    "id": "mailbox-a",
    "name": "할머니 우체통",
    "online": true,
    "last_seen": "2026-11-18T09:41:10Z",
    "last_activity_at": "2026-11-18T08:02:00Z"
  },
  "online": true,
  "last_seen": "2026-11-18T09:41:12Z",
  "alerts": [
    {
      "id": 3,
      "type": "unread",
      "letter_id": 12,
      "message": "보낸 편지를 2일째 읽지 않았어요",
      "sent_at": "2026-11-20T09:30:00Z"
    }
  ]
}
```

- `online`: 마지막 heartbeat가 90초 이내면 true
- `last_activity_at`: 짝 우체통에서 마지막으로 읽음이나 버튼 답장이 있었던 시각
- `pair`: 짝이 없으면 `null`
- `alerts`: 이 우체통에 붙은 알림. 등록한 가족이 본다. `type`은 `unread`(이 우체통으로 간 편지를 안 읽음), `offline`(이 우체통 연결 끊김)
  - 해결되지 않은 알림만 오래된 순서로 나온다. 생기고 사라지는 규칙은 [DB.md 알림 규칙](DB.md#알림-규칙)을 따른다.
  - `message`는 화면에 그대로 보여줄 문구다. `unread`는 하루가 넘으면 "보낸 편지를 N일째 읽지 않았어요", 아니면 "보낸 편지를 아직 읽지 않았어요". `offline`은 "할머니 우체통이 10분 넘게 연결되지 않았어요"

### GET /api/admin/device-errors (관리자)

헤더 `X-Admin-Token`이 서버 `.env`의 `ADMIN_TOKEN`과 같아야 한다. 우체통이 3번 다시 해도 안 돼서 포기한 오류를 최신순으로 돌려준다.

| 쿼리 | 기본값 | 설명 |
|---|---|---|
| `limit` | 50 | 1~200 |

Response `200`: `{"errors": [{"id", "device_id", "letter_id", "code", "detail", "attempts", "created_at"}]}`

| 코드 | 경우 |
|---|---|
| 401 | 토큰이 없거나 틀림 |
| 503 | 서버에 `ADMIN_TOKEN`이 없음 |

## WebSocket

- 경로: `/ws/device/{device_id}`
- 우체통만 접속한다. 같은 ID로 새 연결이 오면 이전 연결을 끊는다.
- 메시지 형식은 양쪽 모두 같다.

```json
{ "event": "이벤트 이름", "data": { } }
```

### 이벤트 목록

| 이벤트 | 방향 | data | 설명 |
|---|---|---|---|
| `hello` | 우체통 → 서버 | `{ "version": "0.1.0", "printer_ok": true }` | 연결 직후 한 번. 서버는 안 인쇄된 편지를 다시 보낸다 |
| `heartbeat` | 우체통 → 서버 | `{}` | 30초마다. 서버는 `last_seen`을 갱신한다 |
| `new_letter` | 서버 → 우체통 | `{ "id", "type", "sender_name", "content", "created_at" }` | 인쇄할 편지 |
| `printed` | 우체통 → 서버 | `{ "letter_id": 12 }` | 인쇄가 끝남. 서버는 `printed_at`을 기록한다 |
| `read` | 우체통 → 서버 | `{ "source": "sensor" }` | 종이를 꺼냄. `source`는 `sensor` 또는 `button` |
| `quick_reply` | 우체통 → 서버 | `{ "reply": "love" }` | 버튼 답장. `thanks` / `love` / `miss` |
| `error` | 우체통 → 서버 | `{ "code": "render_failed", "letter_id": 12, "attempts": 3, "gave_up": true, "detail": "FontNotFoundError: ..." }` | 인쇄 실패 등. `letter_id`, `detail`은 없을 수 있다. 3번째 실패에 `gave_up: true` |

### 서버 동작

- `hello`: 이 우체통 앞으로 온 편지 중 `printed_at`이 없는 것을 오래된 순서로 `new_letter`로 보낸다.
- `printed`: 해당 편지의 `printed_at`을 채운다.
- `read`: 이 우체통이 받은 편지 중 인쇄됐고 안 읽은 것을 모두 읽음(`read_at`)으로 바꾼다. 인쇄 전 편지와 이미 읽은 편지는 그대로 둔다. `source`는 로그에만 남기고 DB에는 저장하지 않는다. `source`가 `sensor`, `button`이 아니어도 읽음 처리는 한다.
- `quick_reply`: `quick` 편지를 만들어 저장하고 짝 우체통에 `new_letter`로 보낸다. 그리고 `read`와 같은 읽음 처리를 한다. `sender_name`에는 보낸 우체통 이름을 넣는다. 짝 우체통이 꺼져 있으면 다음 `hello` 때 보내진다. `reply`가 `thanks`, `love`, `miss`가 아니거나 짝 우체통이 없으면 아무것도 하지 않고 로그만 남긴다.
- `error`: 로그에 남긴다. `gave_up`이 `true`면 `device_errors`에 저장해서 관리자 페이지(`/admin`)에 보여준다. `printed_at`은 채우지 않아서 다음 `hello` 때 다시 보내진다.

### 빠른 답장 문구

| reply | 인쇄 문구 |
|---|---|
| `thanks` | 고마워 |
| `love` | 사랑해 |
| `miss` | 보고싶어 |

### error 코드

| code | 뜻 |
|---|---|
| `printer_offline` | 프린터가 꺼졌거나 USB에서 안 보임 |
| `paper_out` | 용지 없음 (프린터가 알려줄 때만) |
| `print_failed` | 그 밖의 인쇄 실패 |
| `render_failed` | 편지를 이미지로 만들지 못함 (폰트 없음 등) |

## 확인이 필요한 것

- 노션 API 명세서에 넣어 둔 이벤트 7개와 이름이나 data가 다르면 한쪽으로 맞춘다.
- 우체통 인증은 아래 "바뀔 API"의 장치 토큰으로 넣는다 (SPEC F8).

## 바뀔 API (SPEC F0·F8·F9·F10, 아직 구현 전)

[SPEC](SPEC.md) 2026-11-25 변경(구글 로그인, 우체통 등록, 손글씨)에 따라 바뀐다. 자세한 이유는 [PLAN-LOGIN-HANDWRITING.md](PLAN-LOGIN-HANDWRITING.md).
**구현하는 PR에서 위 본문으로 옮기고 이 절에서 지운다.**

### REST

| 메서드 | 경로 | 설명 | 권한 |
|---|---|---|---|
| GET | `/api/letters/{id}/image` | 손글씨 PNG | 그 우체통 가족 |
| POST | `/api/letters/{id}/read` | 어르신 편지(`quick`, `handwriting`)를 가족이 읽음 | 그 우체통 가족 |
| GET | `/api/admin/devices` | 우체통, 연결 상태, 가족 목록 | 관리자 |
| POST | `/api/admin/devices/{id}/join-code` | 등록 코드 재발급 | 관리자 |
| DELETE | `/api/admin/devices/{id}/members/{user_id}` | 가족 빼기 | 관리자 |
| GET | `/api/admin/device-errors` | 우체통 오류 (`ADMIN_TOKEN` → 구글 로그인) | 관리자 |

- 관리자 아님: 403
- Letter 객체에 `has_image`(손글씨) 추가. `type`에 `handwriting` 추가
- 로그인, 우체통 등록, 편지 API 권한은 구현해서 위 본문으로 옮겼다.

### WebSocket

- 접속: `/ws/device/{device_id}?token={DEVICE_TOKEN}`. 토큰이 `devices.token_hash`와 다르면 코드 4401로 끊는다.
- `handwritten_letter` (우체통 → 서버) 추가: `{ "image": "<PNG base64>", "width": 600, "height": 1024, "resident": "할머니" }`. 최대 500KB. 넘거나 PNG가 아니면 저장하지 않고 로그만 남긴다 (이미지 내용은 로그에 넣지 않는다).
- `quick_reply`: 짝 우체통 대신 그 우체통에 등록한 가족 웹 편지함에 남긴다 (짝 우체통이 연결돼 있으면 거기서도 인쇄).

### 환경 변수 (server/.env)

`ADMIN_EMAILS`(쉼표로 구분). `GOOGLE_CLIENT_ID`, `SESSION_SECRET`, `SESSION_COOKIE_SECURE`, `SESSION_MAX_AGE_DAYS`는 구현했다 (`server/.env.example`). 의존성 `google-auth==2.60.0`, `requests==2.33.1`, `itsdangerous==2.2.0`을 추가했다.
