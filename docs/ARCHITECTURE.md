# ARCHITECTURE — 시스템 구조

## 1. 전체 구조

```
[폰 브라우저]                [서버]                      [우체통 A] [우체통 B]
 React 웹  <── REST ──>  FastAPI + PostgreSQL  <── WebSocket ──>  파이 에이전트
                           스케줄러                            프린터, 버튼, 센서,
                                                              깃발, LED, 부저, 스피커
```

- 서버는 한 대다. 편지 저장, 짝 관리, 읽음 상태, 안부 알림을 맡는다.
- 우체통(파이)이 서버에 먼저 WebSocket으로 붙는다. 그래서 어르신 댁 공유기에서 포트포워딩을 할 필요가 없다.
- 웹은 REST만 쓴다. 읽음 상태는 5초마다 다시 불러와서 갱신한다.
- 서버는 밖에서 접속할 수 있어야 한다 (QR로 여는 웹, 파이의 WebSocket). 기존 서버나 Cloudflare Tunnel을 쓴다.

## 2. 폴더별 구성

아직 코드가 없는 상태에서 잡은 구성이다. 만들면서 달라지면 이 문서를 고친다.

### server/

```
server/
├── app/
│   ├── main.py          앱 생성, 라우터 등록, CORS, 스케줄러 시작
│   ├── config.py        환경 변수
│   ├── db.py            엔진, 세션
│   ├── models.py        Device, Letter, Alert
│   ├── schemas.py       요청/응답 모델 (Pydantic)
│   ├── routers/
│   │   ├── letters.py   /api/letters
│   │   ├── devices.py   /api/devices
│   │   └── ws.py        /ws/device/{device_id}
│   ├── services/
│   │   ├── letters.py   편지 생성, 읽음 처리, 미인쇄 편지 조회
│   │   └── alerts.py    안부 알림 판단
│   ├── ws_manager.py    연결된 우체통 관리, 이벤트 전송
│   └── scheduler.py     주기적으로 알림 검사
├── seed.py              우체통 2대와 짝 정보 넣기
├── tests/
└── requirements.txt
```

### web/

```
web/
├── src/
│   ├── pages/
│   │   ├── WritePage.jsx     /write/:deviceId
│   │   ├── LetterPage.jsx    /letters/:id  (전송 후 상태)
│   │   ├── InboxPage.jsx     /inbox/:deviceId
│   │   └── StatusPage.jsx    /status/:deviceId
│   ├── components/           버튼, 편지 카드, 상태 배지 등
│   ├── api/                  서버 호출 함수
│   ├── styles/tokens.css     색, 서체 변수 (DESIGN.md)
│   └── main.jsx
└── package.json
```

### device/

```
device/
├── agent/
│   ├── __main__.py      시작점
│   ├── config.py        .env 읽기
│   ├── ws_client.py     서버 연결, 재연결, 이벤트 송수신
│   ├── controller.py    상태 관리 (대기 / 편지 있음)
│   ├── render.py        편지를 이미지로 만들기 (Pillow)
│   ├── printer.py       프린터 출력
│   ├── gpio.py          버튼, 센서, 서보, LED, 부저
│   └── audio.py         음성 재생
├── assets/
│   ├── fonts/           인쇄용 한글 폰트
│   └── sounds/          letter_arrived.mp3
├── scripts/
│   ├── test_print.py    프린터 단독 테스트
│   └── test_gpio.py     버튼, 센서, 서보 단독 테스트
├── systemd/jaljinaeni.service
├── .env.example
└── requirements.txt
```

### hardware/

```
hardware/
├── case/        부품별 STEP, STL (01_몸통 ~ 06_케이블고정대)
├── drawings/    도면 PDF, PNG
├── fusion/      기준 스케치 스크립트 (mailbox_base)
└── wiring/      배선도, 핀 맵
```

## 3. 이벤트 흐름

### 편지 보내기 → 받기 → 읽음

```
웹                    서버                       우체통 A (받는 쪽)
 │ POST /api/letters   │                           │
 │────────────────────>│ DB 저장                    │
 │<──── 201 ───────────│ new_letter ──────────────>│ 이미지 생성 → 인쇄
 │                     │                           │ 깃발 올림, LED, 부저, 음성
 │                     │<──────────── printed ─────│
 │ GET /api/letters/1  │ printed_at 기록            │
 │────────────────────>│                           │ (종이를 꺼냄)
 │<── status: printed ─│<──────────── read ────────│ 깃발 내림, LED 끔
 │ (5초마다 다시 조회)   │ read_at 기록               │
 │<── status: read ────│                           │
```

### 빠른 답장

```
우체통 A              서버                       우체통 B
 │ quick_reply        │                           │
 │───────────────────>│ quick 편지 저장             │
 │                    │ A가 받은 편지 읽음 처리      │
 │                    │ new_letter ──────────────>│ 인쇄, 깃발, 소리
 │                    │<──────────── printed ─────│
```

### 재연결

우체통이 연결되면 `hello`를 보낸다. 서버는 그 우체통 앞으로 온 편지 중 `printed_at`이 없는 것을 오래된 순서로 `new_letter`로 다시 보낸다.

## 4. 정한 것과 이유

| 결정 | 이유 |
|---|---|
| 파이가 서버에 접속하는 방식 | 어르신 댁 네트워크 설정을 건드리지 않아도 된다 |
| 웹은 REST + 5초 폴링 | 웹까지 WebSocket을 붙이면 일이 늘어난다. 읽음 표시는 5초 늦어도 괜찮다 |
| PostgreSQL (외부 서버) | 이미 운영 중인 DB 서버를 쓴다. 서버 컨테이너를 다시 만들어도 데이터가 남는다 |
| 편지를 이미지로 만들어 인쇄 | 프린터 내장 한글 폰트에 기대지 않고 큰 글씨와 장식을 넣을 수 있다 |
| 읽음을 우체통 단위로 처리 | 종이가 여러 장 쌓여 있어도 센서는 "꺼냈다"만 알 수 있다 |
| ~~로그인 없음~~ → 구글 로그인 (2026-11-25) | 공개 주소라 ID만 알면 누구나 편지를 보낼 수 있었다. 회원가입 화면을 따로 만들지 않으려고 구글만 쓴다 |
| QR에 우체통 ID 대신 등록 코드 | 스티커가 유출돼도 코드만 재발급하면 된다 |
| 우체통에서 보내는 건 에이전트를 거침 | 우체통 화면은 공개 웹이라 흉내 낼 수 있다. 서버는 장치 토큰을 가진 WebSocket만 믿는다 |
| 손글씨는 PNG 이미지로 전송 | 어르신이 쓴 모양 그대로 가족에게 보여주려고. 한글 인식은 하지 않는다 |

## 5. 배포

| 대상 | 방법 |
|---|---|
| server | 기존 서버에서 uvicorn 실행. HTTPS와 WSS는 Cloudflare Tunnel이나 리버스 프록시로 처리 |
| web | 빌드한 정적 파일을 서버에서 같이 서빙하거나 정적 호스팅에 올림 |
| device | 파이에서 `git pull` 후 systemd 서비스 재시작 |

QR에는 `https://jal.imjemin.co.kr/join/{등록코드}`를 넣는다 (SPEC F0). 등록 코드는 관리자 페이지에서 재발급하고 QR을 다시 출력한다.
