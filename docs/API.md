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
| PATCH | `/api/users/me` | 내 닉네임 정하기 | 로그인 |
| GET | `/api/devices/{device_id}/relationships` | 내 관계(편지 주고받는 사람) 목록 | 그 우체통 가족 |
| POST | `/api/devices/{device_id}/relationships` | 관계 만들기 | 그 우체통 가족 |
| PUT | `/api/relationships/{id}` | 관계 호칭 고치기 | 만든 사람 |
| DELETE | `/api/relationships/{id}` | 관계 지우기 | 만든 사람 |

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
  "user": { "id": 1, "email": "doyun@gmail.com", "name": "김도윤", "nickname": "도윤", "picture_url": "https://..." },
  "devices": [{ "id": "mailbox-a", "name": "할머니 우체통" }]
}
```

`devices`는 등록한 순서다. 비어 있으면 웹은 "우체통 등록하기"를 보여준다. 로그인 안 했으면 401.

- `name`: 구글 계정 이름
- `nickname`: 직접 정한 닉네임. 아직 안 정했으면 `null`이고, 웹은 다른 화면보다 닉네임 정하기 화면(`/nickname`)을 먼저 보여준다.

### PATCH /api/users/me

내 닉네임을 정하거나 바꾼다. 이후 보내는 편지의 `sender_name`이 된다. 이미 보낸 편지는 그대로다.

Request `{ "nickname": "도윤" }` (1~20자, 앞뒤 공백 제거 후)

Response `200`: `GET /api/auth/me`와 같은 모양

| 코드 | 경우 |
|---|---|
| 401 | 로그인 안 함 |
| 422 | 닉네임이 비었거나 너무 김 |

이름이 바뀌면 서버가 백그라운드로 보낸 사람 이름 안내음을 새로 만든다 (아래 "보낸 사람 이름 안내음"). 처음 가입(`POST /api/auth/google`)할 때도 같다.

### GET /api/voices/{token} (우체통용)

보낸 사람 이름 안내음 wav (`audio/wav`). 로그인 대신 `new_letter.sender_voice_url`의 서명 링크로 확인한다 (`SESSION_SECRET`으로 서명, `VOICE_LINK_MAX_AGE_DAYS`일 유효).

| 코드 | 경우 |
|---|---|
| 404 | 링크가 틀렸거나 기간이 지났거나 파일이 없음 |

### 보낸 사람 이름 안내음

- 가입하거나 닉네임을 바꾸면 서버가 TTS 서버(`TTS_API_URL`)에 "<이름>님에게서 편지가 왔어요. 우체통을 확인해 주세요."를 요청하고, 끝나면 `VOICES_DIR/<user_id>.wav`로 저장한다. 상태는 `users.voice_state`.
- `new_letter`를 보낼 때 보낸 사용자의 `voice_state`가 `done`이고 `voice_name`이 편지의 `sender_name`과 같으면 `sender_voice_url`을 넣는다.
- 우체통은 편지를 받자마자 그 링크로 받아 `assets/sounds/cache/letter_from_<이름>.wav`에 둔다 (하루 지나면 다시 받음). 알릴 때 이 파일이 있으면 틀고, 없으면 `letter_arrived`를 튼다.
- `TTS_API_KEY`가 비면 기능을 끈다. 실패(429 등)는 `failed`로 두고 로그만 남긴다. 다시 만들려면 이름을 바꾼다.

## 관계 (편지 주고받는 사람과 호칭)

내 우체통의 짝, 곧 상대 우체통 쪽 사람을 어떻게 부르는지 정한다. 호칭은 양쪽 다 내가 정한다.
예: 나는 상대를 "할아버지"(`title_for_them`)라고 부르고, 할아버지는 나를 "손자"(`title_for_me`)라고 부른다.
편지를 보낼 때 받는 사람으로 고르면 "할아버지께", "손자 도윤 드림"처럼 인쇄된다.

### Relationship 객체

```json
{
  "id": 3,
  "device_id": "mailbox-a",
  "title_for_them": "할아버지",
  "title_for_me": "손자",
  "created_at": "2026-12-07T09:00:00Z"
}
```

### GET /api/devices/{device_id}/relationships

내가 이 우체통에서 만든 관계를 만든 순서대로 돌려준다. 다른 사람이 만든 관계는 보이지 않는다.

Response `200`: `{ "relationships": [Relationship, ...] }` (로그인 안 함 `401`, 등록하지 않은 우체통 `403`, 없는 우체통 `404`)

### POST /api/devices/{device_id}/relationships

Request `{ "title_for_them": "할아버지", "title_for_me": "손자" }` (각각 1~10자, 앞뒤 공백 제거 후)

Response `201`: Relationship 객체

| 코드 | 경우 |
|---|---|
| 401 | 로그인 안 함 |
| 403 | 그 우체통에 등록하지 않음 |
| 404 | 우체통이 없음 |
| 409 | 이 우체통에 같은 `title_for_them`이 이미 있음 |
| 422 | 호칭이 비었거나 너무 김 |

### PUT /api/relationships/{id}

호칭 두 개를 고친다. Request와 오류는 만들기와 같다. 내 관계가 아니면 `404`.

### DELETE /api/relationships/{id}

Response `204`. 내 관계가 아니면 `404`. 이미 보낸 편지의 호칭은 남는다.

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
  "from_device": "mailbox-a",
  "to_device": "mailbox-b",
  "from_user": { "id": 1, "name": "도윤" },
  "type": "text",
  "sender_name": "도윤",
  "recipient_title": "할머니",
  "sender_title": "손자",
  "content": "할머니 잘 지내세요? 주말에 갈게요.",
  "status": "printed",
  "created_at": "2026-11-18T09:30:00Z",
  "printed_at": "2026-11-18T09:30:06Z",
  "read_at": null
}
```

- `type`: `text`(웹에서 쓴 편지), `quick`(버튼 답장)
- 웹에서 보낸 편지: `from_device`는 보낸 사람이 QR로 등록한 내 우체통, `to_device`는 그 짝(상대 우체통), `from_user`는 보낸 사람
- 우체통에서 온 편지(버튼 답장): `from_device`는 그 우체통, `to_device`는 그 짝, `from_user`는 `null`. 짝이 없으면 `to_device`는 `null`
- 이 변경 전에 보낸 웹 편지는 `from_device`가 `null`이다
- `status`: `sent`, `printed`, `read` (DB 컬럼이 아니라 시각으로 계산한 값)
- `recipient_title`, `sender_title`: 받는 사람을 골라 보낸 편지만 있다. 보낼 때 관계에서 복사한 값이라 관계를 고쳐도 바뀌지 않는다. 버튼 답장은 `null`

### POST /api/devices/{device_id}/letters

`device_id`는 로그인한 사람이 QR로 등록한 **내 우체통**이다. 편지는 내 우체통의 짝(`pair_id`), 곧 **상대 우체통**으로 가서 인쇄된다.

시연 모드(관리자 화면 `/admin`에서 켬)에서는 짝이 아니라 **`device_id` 우체통 자신**에서 인쇄된다 (`from_device`와 `to_device`가 같다). 짝이 없어도 보낼 수 있다. 편지함에서는 웹 편지가 `sent`, 버튼 답장이 `received`로 나온다.

예: `mailbox-a`에 등록한 사람이 `POST /api/devices/mailbox-a/letters`를 부르면 `mailbox-b`에서 인쇄된다.

Request

```json
{
  "content": "할머니 잘 지내세요? 주말에 갈게요.",
  "relationship_id": 3
}
```

- `content`: 1~200자 (앞뒤 공백 제거 후)
- `relationship_id`: 받는 사람(내 관계). 없어도 된다. 주면 그 관계의 호칭이 `recipient_title`, `sender_title`로 저장되고 인쇄된다. 내 관계가 아니거나 이 우체통의 관계가 아니면 `422`
- 보낸 사람 이름은 받지 않는다. 내 닉네임(없으면 구글 이름)이 `sender_name`이 된다.

Response `201`: Letter 객체 (`status`는 `sent`)

| 코드 | 경우 |
|---|---|
| 401 | 로그인 안 함 |
| 403 | 그 우체통에 등록한 가족이 아님 |
| 404 | `device_id` 우체통이 없음 |
| 409 | 내 우체통에 짝(상대 우체통)이 없음 (시연 모드에서는 나지 않음) |
| 422 | 내용이 비었거나 너무 김 |

상대 우체통이 연결돼 있으면 응답 뒤에 바로 `new_letter`를 보낸다. 연결이 없어도 201을 돌려주고, 나중에 연결되면 보낸다.

### GET /api/devices/{device_id}/letters

내 우체통(`device_id`)에서 나간 편지와 내 우체통으로 온 편지를 최신순으로 돌려준다.

| 쿼리 | 기본값 | 설명 |
|---|---|---|
| `limit` | 50 | 1~100 |
| `before` | 없음 | 이 편지 ID보다 오래된 것만. "더 보기"에 쓴다 |

Response `200`

```json
{
  "letters": [
    { "id": 13, "direction": "received", "type": "quick", "content": "사랑해", "status": "sent", "...": "..." },
    { "id": 12, "direction": "sent", "type": "text", "content": "할머니 잘 지내세요?", "status": "read", "...": "..." }
  ]
}
```

- 각 항목은 Letter 객체에 `direction`이 붙는다. 내 우체통 기준이다: 내 우체통에서 나간 편지(`from_device`가 `device_id`)는 `sent`, 나머지(내 우체통으로 온 편지)는 `received`.
  - 상대가 웹에서 보낸 편지와 상대 우체통의 버튼 답장은 `received`, 내가 보낸 편지와 내 우체통의 버튼 답장은 `sent`이다.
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

내 우체통과 짝(상대) 우체통의 정보와 상태. 웹의 편지 쓰기, 편지함, 상대, 내 우체통 화면이 쓴다.

Response `200` (로그인 안 함 `401`, 등록한 가족이 아님 `403`, 없는 우체통 `404`)

```json
{
  "id": "mailbox-a",
  "name": "할머니 우체통",
  "residents": [
    { "id": 1, "name": "할머니" },
    { "id": 2, "name": "할아버지" }
  ],
  "pair": {
    "id": "mailbox-b",
    "name": "가족 우체통",
    "online": false,
    "last_seen": "2026-11-18T08:00:00Z",
    "last_activity_at": "2026-11-18T07:55:00Z",
    "alerts": [
      {
        "id": 3,
        "type": "unread",
        "letter_id": 12,
        "message": "보낸 편지를 2일째 읽지 않았어요",
        "sent_at": "2026-11-20T09:30:00Z"
      }
    ]
  },
  "letter_destination": { "id": "mailbox-b", "name": "가족 우체통", "online": false },
  "online": true,
  "last_seen": "2026-11-18T09:41:12Z",
  "alerts": []
}
```

- `residents`: 이 우체통을 같이 쓰는 어르신 ([DB.md residents](DB.md#residents)). 화면 순서(`sort_order`)대로 나온다. 정하지 않은 우체통은 빈 목록이다.
  - 웹은 2명 이상이면 편지 쓰기에서 받는 분(이름 / 모두에게)을 고르게 하고, 0~1명이면 묻지 않는다.
- `online`: 마지막 heartbeat가 90초 이내면 true
- `letter_destination`: 내 편지가 인쇄될 우체통 `{ id, name, online }`. 보통은 `pair`와 같고, 시연 모드면 이 우체통이다. `null`이면 편지를 보낼 수 없다(`409`).
- `pair`: 짝(상대) 우체통. 짝이 없으면 `null`이다. 있으면 `{ id, name, online, last_seen, last_activity_at, alerts }`
  - `last_activity_at`: 짝 우체통에서 마지막으로 읽음이나 버튼 답장이 있었던 시각
  - `alerts`: 상대 우체통에 붙은 알림 (내가 보낸 편지를 안 읽음, 상대 우체통 연결 끊김). 모양은 아래 `alerts`와 같다. 웹의 상대 화면이 보여준다.
- `alerts`: 내 우체통에 붙은 알림. 등록한 사람이 본다. `type`은 `unread`(이 우체통으로 간 편지를 안 읽음), `offline`(이 우체통 연결 끊김)
  - 해결되지 않은 알림만 오래된 순서로 나온다. 생기고 사라지는 규칙은 [DB.md 알림 규칙](DB.md#알림-규칙)을 따른다.
  - `message`는 화면에 그대로 보여줄 문구다. `unread`는 하루가 넘으면 "보낸 편지를 N일째 읽지 않았어요", 아니면 "보낸 편지를 아직 읽지 않았어요". `offline`은 "할머니 우체통이 10분 넘게 연결되지 않았어요"

### GET /api/pickup/{code} (공공장소 우체통, SPEC F11)

받기 QR을 찍은 폰에 보여줄 정보. 로그인 필요(401). 코드를 쓰지 않는다.

```json
{ "device_id": "mailbox-b", "device_name": "가족 우체통", "waiting_count": 2, "expires_at": "2026-12-13T09:02:00Z", "is_member": true }
```

- 코드가 없거나 만료됐으면 `410`.

### POST /api/pickup/{code}

그 우체통에 등록한 사람이 [인쇄하기]를 눌렀다. 응답 `{ "printing": 2 }` (우체통으로 보낸 편지 수).

순서: 코드 확인(없거나 만료 `410`) → 등록 확인(아니면 `403`, 코드는 쓰지 않음) → 우체통 연결 확인(꺼짐 `409`, 쓰지 않음) → 기다리는 편지 확인(0통 `409`, 쓰지 않음) → 코드 사용 → `pickup_ok` 전송 → 안 인쇄된 편지를 오래된 순서로 `new_letter`.

| 상태 | detail |
|---|---|
| 403 | 이 우체통에 등록한 사람만 받을 수 있어요 |
| 409 | 우체통이 꺼져 있어요 / 기다리는 편지가 없어요 |
| 410 | QR이 만료됐어요. 우체통에서 [편지 받기]를 다시 눌러 주세요 |

받기 코드는 서버 메모리에만 둔다 (서버 재시작하면 무효). 우체통마다 살아 있는 코드는 1개다.

### 관리자 인증

`(관리자)` API는 둘 중 하나로 들어온다.

1. **구글 로그인**: 세션 쿠키의 사용자 이메일이 서버 `.env`의 `ADMIN_EMAILS`(쉼표 구분, 대소문자 무시)에 있으면 된다. 헤더는 필요 없다.
2. **관리자 토큰(비상용)**: 헤더 `X-Admin-Token`이 지금 관리자 토큰과 같아야 한다. 토큰을 보냈으면 토큰을 먼저 보고, 틀리면 구글 로그인이어도 `401`이다. 토큰을 보냈는데 서버에 토큰이 없으면 `503`.

둘 다 아니면 `401`. 웹 관리자 화면(`/admin`, `/admin/printer`, `/admin/sound`)은 [구글로 로그인]을 먼저 보여 주고, 토큰은 접힌 "비상용" 칸에 넣는다.

### GET /api/admin/me (관리자)

Response `200`: `{ "via": "google", "email": "me@example.com" }` 또는 `{ "via": "token", "email": null }`. 관리자 화면이 들어올 수 있는지 볼 때 쓴다.

### GET · PUT /api/admin/demo-mode (관리자)

시연 모드 상태를 보거나 켜고 끈다 (`/admin`의 스위치). [관리자 인증](#관리자-인증) 필요(401). 켜면 편지가 짝이 아니라 QR을 찍은 그 우체통에서 인쇄된다. 다음 편지부터 바로 적용되고, 서버를 다시 켜도 남는다.

- PUT Request: `{ "enabled": true }`
- Response `200`: `{ "enabled": true }`
- 저장 위치: `DEMO_MODE_FILE`(기본 `data/admin/demo_mode.json`, 루트 compose의 `admin` 볼륨). 파일이 있으면 `.env`의 `PRINT_AT_SCANNED_MAILBOX`보다 우선

### POST · GET /api/admin/devices/{device_id}/self-test (관리자)

우체통이 바로 쓸 수 있는 상태인지 시험한다 (`/admin`의 [테스트]). [관리자 인증](#관리자-인증) 필요(401).

- POST: 우체통에 `self_test_command`를 보낸다. Response `200`: `{ "test_id": "…" }`. 우체통이 연결돼 있지 않으면 `409`
- GET: `{ "connected": true, "status": <마지막 self_test_status 또는 null> }`. `status.test_id`가 POST가 준 값과 같으면 이번 결과다. 서버 메모리에만 둔다

### GET /api/admin/device-errors (관리자)

[관리자 인증](#관리자-인증) 필요. 우체통이 3번 다시 해도 안 돼서 포기한 오류를 최신순으로 돌려준다.

| 쿼리 | 기본값 | 설명 |
|---|---|---|
| `limit` | 50 | 1~200 |

Response `200`: `{"errors": [{"id", "device_id", "letter_id", "code", "detail", "attempts", "created_at"}]}`

| 코드 | 경우 |
|---|---|
| 401 | 토큰이 없거나 틀림 |
| 503 | 관리자 토큰이 없거나 토큰 파일을 못 읽음 |

### GET /api/admin/letter-stats (관리자)

[관리자 인증](#관리자-인증) 필요(401). 웹에서 편지를 한 번이라도 보낸 계정 수(`writers`)와 그 편지 수(`letters`). 보낸 계정이 없는 버튼 답장은 세지 않는다. `/admin` 위쪽에 보여 준다.

Response `200`: `{ "writers": 2, "letters": 3 }`

### PUT /api/admin/token (관리자)

관리자 토큰을 바꾼다. [관리자 인증](#관리자-인증) 필요 (지금 토큰, 또는 토큰을 잊었으면 구글 관리자 로그인). 관리자 화면 `/admin`의 [토큰 바꾸기]가 부른다.

- 지금 토큰: `ADMIN_TOKEN_FILE`(기본 컨테이너 `/app/data/admin/admin_token.json`, 루트 compose의 `admin` 볼륨)이 있으면 그 해시, 없으면 `.env`의 `ADMIN_TOKEN`
- 바꾸면 새 토큰의 sha256 해시만 파일에 저장한다 (토큰 값은 저장·로그 안 함). 이전 토큰은 바로 401
- 토큰을 잊으면 `docker compose exec api rm data/admin/admin_token.json` 하면 `.env`의 `ADMIN_TOKEN`으로 돌아간다

Request: `{"new_token": "..."}` — 16~200자, 앞뒤 공백 없음

Response `204`

| 코드 | 경우 |
|---|---|
| 401 | 지금 토큰이 없거나 틀림 |
| 422 | 새 토큰이 짧거나 길거나 앞뒤에 공백 |
| 500 | 파일에 저장 못 함 |
| 503 | 관리자 토큰이 없거나 토큰 파일을 못 읽음 |

### POST /api/admin/devices/{device_id}/printer (관리자)

맥 공유 프린터 주소 바꾸기 (`/admin/printer`). [관리자 인증](#관리자-인증) 필요(401). 서버는 저장하지 않고 우체통에 `printer_command`로 보낸다.

```json
{ "mode": "cups", "host": "192.168.0.12", "queue": "YXQ_HM_24_28_2" }
```

- `mode`: `cups`(맥 공유 프린터) / `file`(프린터 없이 PNG 저장). `file`이면 `host`, `queue`는 버린다.
- `host`는 `^[A-Za-z0-9.-]{1,253}$`(IP·`.local` 이름), `queue`는 `^[A-Za-z0-9_.-]{1,127}$`. `cups`면 둘 다 필요. 아니면 `422`.
- 우체통이 연결돼 있지 않으면 `409`. 응답 `{ "sent": true }`.

### POST /api/admin/devices/{device_id}/print-layout (관리자)

인쇄 크기 바꾸기 (`/admin/printer`). [관리자 인증](#관리자-인증) 필요(401). 서버는 저장하지 않고 우체통에 `print_layout_command`로 보낸다.

Request: `{ "layout": "a4", "paper": "roll" }` — `layout`은 `receipt`(58mm 감열지 모양, A4 프린터에서는 13cm 폭) 또는 `a4`(A4 한 장 꽉 차게). `paper`(선택)는 `a4`(A4 낱장) · `roll`(A4 폭 롤지, 편지 길이만큼만) · `narrow57` · `narrow37`(프린터 가운데에 넣은 57mm · 37mm 감열 롤) 중 하나. 없으면 우체통의 지금 용지 그대로

Response `200`: `{ "sent": true }`

| 코드 | 경우 |
|---|---|
| 409 | 우체통이 연결돼 있지 않음 |
| 422 | `layout`이 `receipt`·`a4`가 아님 |

### PUT /api/print-host (맥 스크립트)

맥(공유 프린터)이 자기 주소를 알린다. 맥의 `device/scripts/mac_print_host.sh`가 1분마다·네트워크가 바뀔 때 부르고, 주소가 바뀌었거나 5분이 지났을 때만 보낸다.

- 헤더 `Authorization: Bearer {맥 토큰}`. 서버 `.env`의 `PRINT_HOST_TOKEN_HASH`(토큰 sha256 hex)와 비교한다. 비어 있으면 `503`, 틀리면 `401`
- Request: `{ "host": "10.150.0.181", "queue": "YXQ_HM_24_28_2" }` (형식은 `printer_command`와 같다, 아니면 `422`)
- Response `200`: `{ "updated_devices": ["mailbox-a"] }`
- 서버는 `PRINT_HOST_DEVICES`(기본 `mailbox-a,mailbox-b`) 중 연결돼 있고 다른 주소를 쓰는(또는 설정이 실패한) 우체통에 `printer_command {mode: cups, host, queue}`를 보낸다. 늦게 연결된 우체통은 `printer_status`를 받을 때 맞춘다. 같은 주소는 우체통마다 5분에 한 번까지만 다시 보낸다. 주소는 서버 메모리에만 둔다.

### GET /api/admin/print-host (관리자)

맥이 마지막으로 알린 주소. `{ "host", "queue", "reported_at" }`, 아직 없으면 모두 `null`.

### GET /api/admin/printer-problems (관리자)

지금 안 되는 우체통 프린터. [관리자 인증](#관리자-인증) 필요(401). `/admin` 맨 위 경고에 쓴다.

Response `200`: `{"problems": [{"device_id", "since", "host", "error"}]}` (오래된 순서)

- 우체통이 보낸 `printer_status`가 `reachable: false`(맥 631 포트에 안 닿음)거나 `ok: false`(설정 실패)면 들어가고, 정상 상태가 오거나 우체통 연결이 끊기면 빠진다. 서버 메모리에만 둔다.
- `PRINTER_ALERT_MINUTES`(기본 5분) 넘게 이어지면 `device_errors`에 `code: printer_unreachable`로 한 번 남긴다 (알림 검사 주기 `ALERT_CHECK_SECONDS`마다 확인).

### GET /api/admin/devices/{device_id}/printer (관리자)

`{ "connected": true, "status": { printer_status data } | null }`. 우체통이 마지막으로 보낸 `printer_status`(서버 메모리, 재시작하면 비움).

## WebSocket

- 경로: `/ws/device/{device_id}`
- 우체통만 접속한다. 같은 ID로 새 연결이 오면 이전 연결을 끊는다.
- 접속할 때 `Authorization: Bearer {DEVICE_TOKEN}` 헤더를 낸다. 서버 `DEVICE_TOKEN_HASHES`가 있으면 sha256으로 비교해 틀리거나 없으면 accept 전에 `1008`로 닫는다(클라이언트에는 HTTP 403). 비어 있으면 검사하지 않는다 (SPEC F8).
- 메시지 형식은 양쪽 모두 같다.

```json
{ "event": "이벤트 이름", "data": { } }
```

### 이벤트 목록

| 이벤트 | 방향 | data | 설명 |
|---|---|---|---|
| `hello` | 우체통 → 서버 | `{ "version": "0.1.0", "printer_ok": true }` | 연결 직후 한 번. 서버는 `device_info`를 보내고 안 인쇄된 편지를 다시 보낸다 |
| `device_info` | 서버 → 우체통 | `{ "name": "할머니 우체통", "residents": [{ "id": 1, "name": "할머니" }, ...], "unread_letters": [{ "id", "type", "sender_name", "content", "created_at" }, ...] }` (`unread_letters`: 인쇄됐지만 안 읽은 편지 최근 10개, 오래된 순. 에이전트를 다시 켜도 답장 버튼이 동작하게 한다) | `hello`를 받으면 편지보다 먼저 보낸다. 우체통 화면 "누가 보내세요?"가 어르신 이름을 쓴다. 우체통 화면은 로그인이 없어서 REST 대신 이걸로 받는다 |
| `heartbeat` | 우체통 → 서버 | `{}` | 30초마다. 서버는 `last_seen`을 갱신한다 |
| `new_letter` | 서버 → 우체통 | `{ "id", "type", "sender_name", "recipient_title", "sender_title", "content", "created_at", "sender_voice_url"? }` (`sender_voice_url`은 보낸 사람 이름 안내음이 있을 때만) | 인쇄할 편지. 호칭이 있으면 위에 "할아버지께", 끝에 "손자 도윤 드림"으로 찍는다 |
| `printed` | 우체통 → 서버 | `{ "letter_id": 12 }` | 인쇄가 끝남. 서버는 `printed_at`을 기록한다 |
| `read` | 우체통 → 서버 | `{ "source": "sensor" }` | 종이를 꺼냄. `source`는 `sensor` 또는 `button` |
| `quick_reply` | 우체통 → 서버 | `{ "reply": "love", "resident_id": 2 }` | 버튼 답장. `thanks` / `love` / `miss`. `resident_id`(선택)는 "누가 보내세요?"에서 고른 어르신 |
| `printer_command` | 서버 → 우체통 | `{ "mode": "cups", "host": "192.168.0.12", "queue": "YXQ_HM_24_28_2" }` (`file`이면 `host`·`queue` 없음) | 관리자 프린터 설정. 우체통이 CUPS 큐 `mac_a4`를 `lpadmin`으로 다시 등록하고 프린터를 바꿔 끼운다. 설정은 파이 `device/data/printer.json`에 저장(.env보다 우선) |
| `print_layout_command` | 서버 → 우체통 | `{ "layout": "a4", "paper": "roll" }` (`paper` 없으면 그대로) | 관리자 인쇄 크기. 다음 편지부터 바뀐다. 파이 `device/data/print_layout.json`에 저장(.env `PRINT_LAYOUT`보다 우선). 결과는 `printer_status` |
| `printer_status` | 우체통 → 서버 | `{ "mode", "host", "queue", "layout": "a4", "paper": "roll", "ok": true, "reachable": true, "error": null, "updated_at": "…Z" }` | `printer_command`·`print_layout_command` 결과, `hello` 직후 한 번, 그리고 맥에 닿는지(`reachable`)가 바뀔 때(30초마다 확인). `reachable`은 맥 631 포트에 닿는지(맥 주소가 없으면 `null`). 실패하면 `ok: false`, 이전 프린터를 그대로 쓴다 |
| `self_test_command` | 서버 → 우체통 | `{ "test_id": "…" }` | 관리자 [테스트]. 편지가 온 것처럼 화면·깃발·LED·부저·안내음을 움직이고 테스트 종이를 한 장 인쇄한다. 편지는 저장하지 않는다 |
| `self_test_status` | 우체통 → 서버 | `{ "test_id", "running": true, "steps": [{ "name", "state", "detail" }] }` | 항목이 끝날 때마다. `name`: `screen`·`printer`·`sound`·`flag`·`led`·`buzzer`·`buttons`, `state`: `running`·`ok`·`failed`, `detail`: 실패 코드 |
| `letters_waiting` | 서버 → 우체통 | `{ "count": 2 }` | 공공장소 우체통(`PICKUP_DEVICES`)에만. 편지가 저장될 때, `hello` 때(`new_letter` 대신), `printed` 처리 뒤. 내용과 보낸 사람은 보내지 않는다 |
| `pickup_start` | 우체통 → 서버 | `{}` | 화면 [편지 받기]. 공공장소 우체통이 아니면 무시하고 로그 |
| `pickup_code` | 서버 → 우체통 | `{ "url": "https://jal.imjemin.co.kr/pickup/…", "expires_at": "…Z" }` | 화면에 QR로 띄운다. 코드 값은 로그에 남기지 않는다 |
| `pickup_ok` | 서버 → 우체통 | `{ "user_name": "제민" }` | 확인됨. 곧 `new_letter`가 이어진다. 화면의 QR을 지운다 |
| `error` | 우체통 → 서버 | `{ "code": "render_failed", "letter_id": 12, "attempts": 3, "gave_up": true, "detail": "FontNotFoundError: ..." }` | 인쇄 실패 등. `letter_id`, `detail`은 없을 수 있다. 3번째 실패에 `gave_up: true` |

### 서버 동작

- `hello`: 이 우체통 앞으로 온 편지 중 `printed_at`이 없는 것을 오래된 순서로 `new_letter`로 보낸다. 공공장소 우체통이면 대신 `letters_waiting`만 보낸다.
- `printed`: 해당 편지의 `printed_at`을 채운다.
- `read`: 이 우체통이 받은 편지 중 인쇄됐고 안 읽은 것을 모두 읽음(`read_at`)으로 바꾼다. 인쇄 전 편지와 이미 읽은 편지는 그대로 둔다. `source`는 로그에만 남기고 DB에는 저장하지 않는다. `source`가 `sensor`, `button`이 아니어도 읽음 처리는 한다.
- `quick_reply`: `quick` 편지를 만들어 저장하고 짝 우체통에 `new_letter`로 보낸다. 그리고 `read`와 같은 읽음 처리를 한다. `sender_name`에는 `resident_id`의 어르신 이름을 넣는다. `resident_id`가 없거나, 정수가 아니거나, 다른 우체통의 어르신이면 그 값만 버리고(로그) 우체통 이름을 넣는다. 어르신이 누른 답장이 사라지면 안 되기 때문이다. 짝 우체통이 꺼져 있으면 다음 `hello` 때 보내진다. `reply`가 `thanks`, `love`, `miss`가 아니거나 짝 우체통이 없으면 아무것도 하지 않고 로그만 남긴다.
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

- 장치 토큰은 `Authorization` 헤더와 `.env` 해시로 구현했다 (위 WebSocket). `devices.token_hash` 컬럼으로 옮기는 건 발표 뒤.
- `handwritten_letter` (우체통 → 서버) 추가: `{ "image": "<PNG base64>", "width": 600, "height": 1024, "resident": "할머니" }`. 최대 500KB. 넘거나 PNG가 아니면 저장하지 않고 로그만 남긴다 (이미지 내용은 로그에 넣지 않는다).
- `quick_reply`: 짝 우체통 대신 그 우체통에 등록한 가족 웹 편지함에 남긴다 (짝 우체통이 연결돼 있으면 거기서도 인쇄).

### 공유 프린터 맥 주소 바꾸기 (SPEC F10, 아직 구현 전)

집과 학교에서 맥 IP가 달라지므로, 파이에 다시 접속하지 않고 관리자 페이지에서 공유 프린터 주소만 바꾼다. 소리 테스트(`sound_command` → `sound_status`)와 같은 방식이고 DB는 바꾸지 않는다.

| 메서드 | 경로 | 설명 | 권한 |
|---|---|---|---|
| POST | `/api/admin/devices/{id}/printer` | 본문 `{ "host": "192.168.0.12" }`. 우체통에 `printer_config`를 보낸다. 연결 안 돼 있으면 `409` | 관리자 |
| GET | `/api/admin/devices/{id}/printer` | `{ "connected": true, "status": <마지막 printer_status 또는 null> }` | 관리자 |

- `host`: IPv4 또는 `.local`로 끝나는 이름만 받는다. 아니면 `422`
- 같은 맥을 쓰는 우체통이 여러 대면 우체통마다 보낸다.

| 이벤트 | 방향 | data | 설명 |
|---|---|---|---|
| `printer_config` | 서버 → 우체통 | `{ "host": "192.168.0.12" }` | 공유 프린터 맥 주소를 바꾼다 |
| `printer_status` | 우체통 → 서버 | `{ "host": "192.168.0.12", "reachable": true, "error": null }` | 바꾼 결과. `reachable`은 맥 631 포트에 닿는지. 서버는 우체통별 마지막 값만 메모리에 둔다 |

우체통 동작 (`PRINTER_CUPS_HOST`를 쓰는 우체통만. 아니면 `error: "not_shared_printer"`로 답한다):

1. `lpadmin -p {PRINTER_CUPS_NAME} -v ipp://{host}:631/printers/{맥 큐 이름}`로 큐 주소를 바꾼다. `setup_printer.sh`가 파이 계정을 `lpadmin` 그룹에 넣어서 sudo 없이 된다. 맥 큐 이름은 `.env`의 `PRINTER_CUPS_REMOTE_QUEUE`(setup 스크립트가 같이 쓴다)
2. `.env`의 `PRINTER_CUPS_HOST`를 바꿔서 재부팅해도 유지한다. 실행 중인 `CupsPrinter`의 host도 바로 바꾼다.
3. 맥 631 포트를 확인해 `printer_status`로 답한다. `lpadmin`이 실패하면 `error`에 이유를 넣고 `.env`는 안 바꾼다.

### 여러 어르신 (SPEC resident, F1·F3·F4·F6)

`residents` 테이블, `GET /api/devices/{device_id}`의 `residents`, `device_info`, `quick_reply`의 `resident_id`는 구현했다 (위 이벤트 목록). 아래 나머지는 아직 구현 전이다.

**Resident 객체**: `{ "id": 2, "name": "할아버지" }`

**REST**

| 메서드 | 경로 | 바뀌는 것 | 권한 |
|---|---|---|---|
| POST | `/api/devices/{id}/letters` | body에 `to_resident_id`(정수, 선택) 추가. 비우거나 `null`이면 "모두에게". 다른 우체통의 어르신이면 `422` | 그 우체통 가족 |
| GET | `/api/devices/{id}` | `residents[]`에 어르신별 `unread_count`, `last_read_at`, `last_reply`(`{content, at}` 또는 `null`) 추가 (안부 화면 "어르신별") | 그 우체통 가족 |
| GET | `/api/admin/devices/{id}/residents` | 어르신 목록 | 관리자 |
| POST | `/api/admin/devices/{id}/residents` | `{name}`으로 추가. 같은 이름이 있으면 `409` | 관리자 |
| PATCH | `/api/admin/residents/{resident_id}` | `{name?, sort_order?}` 고치기 | 관리자 |
| DELETE | `/api/admin/residents/{resident_id}` | 빼기. 그 어르신의 편지는 남고 이름 칸만 `null`이 된다 | 관리자 |

**Letter 객체**에 추가: `to_resident`(받는 분, `null`이면 모두에게), `from_resident`(답장·손글씨를 보낸 어르신, `null`이면 "우리 집"), `read_by_resident`(읽은 어르신, `null`이면 둘 다 또는 모름). 모두 Resident 객체다.

**WebSocket**

| 이벤트 | 방향 | 바뀌는 data | 설명 |
|---|---|---|---|
| `new_letter` | 서버 → 우체통 | `recipient_name` 추가 (`"할아버지"`, 모두에게면 `null`) | 인쇄 머리말과 화면에 "할아버지께"로 나온다 |
| `quick_reply` | 우체통 → 서버 | (구현함) 10초 안에 안 고르면 지금은 `resident_id` 없이 보낸다. `to_resident`가 생기면 마지막 편지의 받는 분을 넣는다 (모두에게였으면 비운다 → "우리 집") | |
| `handwritten_letter` | 우체통 → 서버 | `resident`(이름) 대신 `resident_id` | 이름이 바뀌어도 맞게 ID로 보낸다 |
| `read` | 우체통 → 서버 | `resident_id` 추가 (선택) | "누가 읽으셨어요?"에서 고른 어르신. "둘 다"면 비운다. 센서면 비우고 서버가 편지의 받는 분을 넣는다 |

- 다른 우체통의 `resident_id`가 오면 그 값만 버리고(로그) 나머지는 처리한다. 어르신이 버튼을 눌렀는데 답장이 사라지면 안 되기 때문이다.
- 답장·손글씨 편지의 `sender_name`은 어르신 이름(고르지 않았으면 우체통 이름)이다.
- 안부 알림 `unread`는 받는 분이 있으면 "할아버지가 2일째 편지를 안 읽으셨어요"처럼 그 사람 이름으로 낸다.

### 환경 변수 (server/.env)

`ADMIN_EMAILS`(쉼표로 구분). `GOOGLE_CLIENT_ID`, `SESSION_SECRET`, `SESSION_COOKIE_SECURE`, `SESSION_MAX_AGE_DAYS`는 구현했다 (`server/.env.example`). 의존성 `google-auth==2.60.0`, `requests==2.33.1`, `itsdangerous==2.2.0`을 추가했다.
보낸 사람 이름 안내음: `TTS_API_URL`, `TTS_API_KEY`, `TTS_VOICE`(비우면 TTS 서버 기본 목소리). 선택: `TTS_POLL_SECONDS`(5), `TTS_TIMEOUT_SECONDS`(600), `VOICES_DIR`(data/voices, compose `voices` 볼륨), `VOICE_LINK_MAX_AGE_DAYS`(30).
