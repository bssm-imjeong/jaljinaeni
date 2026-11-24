# 💌 잘지내니 (Jaljinaeni)

> 디지털로 전하는 마음, 종이로 도착하는 편지.

**잘지내니**는 가족이 웹에서 편지를 작성하면 멀리 떨어진 가족의 집에 설치된 우체통 기계에서 종이 편지로 출력되는 가족 소통 서비스입니다.

스마트폰 메신저 사용이 익숙하지 않은 어르신들도 종이 편지를 통해 가족과 소통할 수 있도록 돕습니다.

---

## 1. 프로젝트 개요

| 항목 | 내용 |
|---|---|
| 프로젝트명 | 잘지내니 |
| 개발 기간 | 2026.11.09 ~ 2026.12.04 |
| 팀원 | 임제민, 정세윤 |
| 개발 형태 | 웹 + 백엔드 + IoT 하드웨어 |
| 우체통 구성 | 서로 연결된 우체통 기계 2대 |
| 예산 | 99,920원 (학교 예산) |

### 기획 배경

가족에게 카카오톡을 보내도 답장이 없거나 메시지를 읽었는지 알기 어려운 경우가 있습니다.

특히 스마트폰 사용이 익숙하지 않은 어르신들에게 기존 메신저는 작은 글씨와 복잡한 터치 입력 등으로 인해 불편할 수 있습니다.

또한 기숙사생이나 직장인처럼 가족과 떨어져 생활하는 사람들은 바쁜 일상 속에서 가족에게 연락하는 일이 줄어들기도 합니다.

잘지내니는 이러한 문제를 해결하기 위해 디지털 편지를 실제 종이 편지로 전달하고, 버튼 하나로 답장할 수 있는 새로운 가족 소통 방식을 제안합니다.

### 핵심 가치

- **간편함:** 웹에서 편지를 작성하고 어르신은 버튼만 눌러 답장
- **아날로그 감성:** 디지털 메시지를 실제 종이 편지로 전달
- **가족 연결:** 편지의 읽음 여부와 답장 기록을 통한 자연스러운 안부 확인
- **접근성:** 스마트폰 사용이 익숙하지 않아도 쉽게 이용할 수 있는 인터페이스

---

## 2. 주요 기능

| 기능 | 설명 |
|---|---|
| 편지 보내기 | 웹에서 편지를 작성하고 상대방 우체통으로 전송 |
| QR 코드 연결 | 우체통 QR 코드를 통해 수신자를 자동으로 지정 |
| 편지 출력 | 감열 프린터로 편지 내용 출력 |
| 도착 알림 | 우체통 깃발, LED, 음성으로 편지 도착 안내 |
| 빠른 답장 | '고마워', '사랑해', '보고싶어' 버튼으로 간편하게 답장 |
| 읽음 확인 | 센서 또는 버튼을 통해 편지 읽음 상태 처리 |
| 편지함 | 주고받은 편지를 웹에서 시간순으로 확인 |
| 우체통 상태 | 우체통 연결 상태 및 마지막 접속 시간 확인 |
| 안부 알림 | 일정 기간 반응이 없으면 가족에게 알림 |

### 추가 개발 목표

개발 기간 내 핵심 기능 구현을 우선으로 진행하고, 시간이 남으면 다음 기능을 추가합니다.

- 손편지 스캔 및 디지털 전송
- 사람 감지 기반 알림

---

## 3. 시스템 아키텍처

### 전체 시스템 구성

```mermaid
flowchart TB
    subgraph WEB["Web"]
        A["React + TypeScript"]
    end

    subgraph SERVER["Backend"]
        B["FastAPI"]
        C[("Database")]
    end

    subgraph DEVICE["IoT Devices"]
        D["우체통 A"]
        E["우체통 B"]
    end

    A <-->|REST API| B
    B <--> C
    B <-->|WebSocket| D
    B <-->|WebSocket| E
```

### 통신 방식

| 구간 | 통신 방식 | 설명 |
|---|---|---|
| 웹 ↔ 서버 | REST API | 편지 전송, 편지함 조회, 상태 확인 |
| 서버 ↔ 우체통 A | WebSocket | 실시간 편지 전달 및 기기 이벤트 수신 |
| 서버 ↔ 우체통 B | WebSocket | 실시간 편지 전달 및 기기 이벤트 수신 |

우체통 기기가 서버에 먼저 WebSocket으로 연결하는 구조를 사용합니다.

따라서 어르신 집의 공유기 포트포워딩이나 별도의 네트워크 설정 없이 서버와 통신할 수 있습니다.

---

## 서버 배포 (Docker)

루트 `compose.yaml`이 `web`(nginx, 80 포트)과 `api`(FastAPI, 컨테이너 안 8000)를 같이 띄운다.
API는 nginx를 거쳐서만 열린다. DB는 외부 PostgreSQL이라 compose에 DB 컨테이너가 없다 (`docs/DB.md`).

### 1. `server/.env` 준비 (처음 한 번)

```bash
cp server/.env.example server/.env
```

| 키 | 설명 |
|---|---|
| `DATABASE_URL` | **필수.** `postgresql+psycopg://USER:PASSWORD@HOST:5432/DB_NAME`. 컨테이너 안에서 접속되는 주소여야 한다 |
| `APP_ENV` | 운영은 `production` |
| `DEBUG` | 운영은 `false` |
| `CORS_ORIGINS` | 웹 주소 (쉼표로 여러 개) |
| `DEVICE_ONLINE_SECONDS` | 마지막 heartbeat가 이 시간(초) 안이면 online. 기본 90 |

`server/.env`는 Git에 올리지 않는다.

DB를 도커를 띄우는 컴퓨터(예: 라즈베리파이)에 직접 설치했다면 `DATABASE_URL`의 호스트를 `localhost`가 아니라 `host.docker.internal`로 쓴다.
컨테이너 안의 `localhost`는 컨테이너 자신이다. PostgreSQL은 도커 네트워크에서 오는 접속을 받도록 설정한다.

```bash
# postgresql.conf
listen_addresses = '*'
# pg_hba.conf (도커 네트워크 대역만 허용)
host jaljinaeni jaljinaeni 172.16.0.0/12 scram-sha-256
```

처음 한 번은 우체통 데이터를 넣는다: `docker compose exec api python seed.py`

### 2. 배포 / 업데이트

```bash
git pull origin main && docker compose up -d --build
```

### 외부 공개 (Cloudflare Tunnel)

공유기 포트포워딩 없이 `https://도메인`으로 연다. 터널도 compose 안의 `tunnel` 컨테이너로 띄운다.

1. Cloudflare 대시보드 → Zero Trust → Networks → Tunnels → Create a tunnel (Cloudflared)
2. 설치 화면의 명령에서 `eyJ...` 토큰만 복사해 루트 `.env`에 넣는다

   ```bash
   cp .env.example .env
   # CLOUDFLARE_TUNNEL_TOKEN=eyJ...
   ```

3. 터널의 Public Hostname 추가: Service `HTTP`, URL `web:80` (컨테이너 이름이라 `localhost`가 아니다)
4. 실행: `docker compose --profile tunnel up -d`

라즈베리파이 배포에서는 루트 `.env`에 `WEB_PORT=127.0.0.1:18080`을 둔다 (80은 다른 서비스가 쓰고 있다).
이때 파이 안에서의 확인은 `curl localhost:18080/health`, 키오스크는 `KIOSK_WEB_URL=http://localhost:18080`,
에이전트는 `SERVER_WS_URL=ws://localhost:18080/ws/device`로 맞춘다.

`--profile tunnel` 없이 `docker compose up -d`를 하면 터널 없이 web, api만 뜬다.
업데이트할 때도 `docker compose --profile tunnel up -d --build`로 띄운다.

### 3. 확인

```bash
curl localhost/health          # nginx → api, {"status":"healthy", ...}
docker compose ps
docker compose logs -f api
```

`api`가 `Restarting`이면 `docker compose logs api`를 본다. 대부분 `DATABASE_URL`의 DB 주소에 접속하지 못한 경우다.
종료는 `docker compose down`.

---

## 4. 기술 스택

### Frontend

| 기술 | 용도 |
|---|---|
| React | 웹 애플리케이션 |
| TypeScript | 정적 타입 관리 |
| Vite | 개발 및 빌드 |
| Tailwind CSS | 스타일링 |
| React Router | 페이지 라우팅 |
| Axios | HTTP 통신 |
| TanStack Query | 서버 상태 관리 |
| React Hook Form | 폼 관리 |
| Zod | 데이터 검증 |
| Lucide React | 아이콘 |

### Backend

| 기술 | 용도 |
|---|---|
| Python | 개발 언어 |
| FastAPI | REST API 서버 |
| WebSocket | 실시간 기기 통신 |
| Database | 편지 및 우체통 데이터 관리 |

### IoT / Hardware

| 기술 및 부품 | 용도 |
|---|---|
| Raspberry Pi 4 | 우체통 제어 |
| Ubuntu | 운영체제 |
| 감열 프린터 | 편지 출력 |
| Bluetooth | 프린터 통신 |
| 버튼 3개 | 빠른 답장 |
| 적외선 센서 | 편지 읽음 감지 |
| 서보모터 | 우체통 깃발 제어 |
| 스피커 | 음성 알림 |
| 3D Printer | 우체통 외관 제작 |

---

## 5. 프로젝트 디렉토리 구조

```text
jaljinaeni/
│
├── server/                 # FastAPI 백엔드
│   ├── app/
│   │   ├── api/            # REST API
│   │   ├── models/         # 데이터베이스 모델
│   │   ├── schemas/        # 요청 및 응답 스키마
│   │   ├── services/       # 비즈니스 로직
│   │   ├── websocket/      # WebSocket 관리
│   │   └── main.py
│   └── requirements.txt
│
├── web/                    # React 웹 프론트엔드
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── layouts/
│   │   ├── hooks/
│   │   ├── services/
│   │   ├── types/
│   │   ├── constants/
│   │   └── utils/
│   ├── package.json
│   └── vite.config.ts
│
├── device/                 # Raspberry Pi 프로그램
│   ├── printer/
│   ├── buttons/
│   ├── sensors/
│   ├── motor/
│   ├── audio/
│   └── main.py
│
├── hardware/               # 하드웨어 설계
│   ├── 3d-models/
│   ├── drawings/
│   └── assembly/
│
├── docs/                   # 프로젝트 문서
│   ├── api.md
│   ├── database.md
│   ├── architecture.md
│   └── meeting-notes/
│
└── README.md
```

※ 각 디렉토리 내부의 세부 구조는 실제 구현 과정에서 조정합니다.

---

## 6. API 명세

### REST API

| Method | Endpoint | 설명 |
|---|---|---|
| GET | `/api/devices/{device_id}` | 우체통 정보 및 짝 우체통 조회 |
| POST | `/api/devices/{device_id}/letters` | 편지 전송 |
| GET | `/api/devices/{device_id}/letters` | 편지함 목록 조회 |
| GET | `/api/letters/{letter_id}` | 편지 상세 및 읽음 여부 조회 |
| GET | `/api/devices/{device_id}/status` | 우체통 연결 및 상태 조회 |

### WebSocket

연결 주소:

```text
/ws/device/{device_id}
```

| 이벤트 | 방향 | 설명 |
|---|---|---|
| `new_letter` | 서버 → 우체통 | 출력할 편지 전달 |
| `printed` | 우체통 → 서버 | 편지 출력 완료 |
| `read` | 우체통 → 서버 | 편지 읽음 처리 |
| `quick_reply` | 우체통 → 서버 | 빠른 답장 버튼 입력 |

---

## 7. 데이터베이스 설계

### devices

우체통 정보를 관리합니다.

| 컬럼 | 설명 |
|---|---|
| id | 우체통 ID (PK) |
| name | 우체통 이름 |
| pair_id | 짝 우체통 ID (FK) |
| alert_days | 안부 알림 기준 일수 |
| last_seen | 마지막 접속 시간 |

### letters

편지 정보를 관리합니다.

| 컬럼 | 설명 |
|---|---|
| id | 편지 ID (PK) |
| from_device | 발신 우체통 ID |
| to_device | 수신 우체통 ID |
| type | 일반 편지 / 빠른 답장 |
| sender_name | 보낸 사람 |
| content | 편지 내용 |
| created_at | 편지 작성 시간 |
| printed_at | 출력 완료 시간 |
| read_at | 읽음 처리 시간 |
| read_by | 읽음 처리 방법 |

### alerts

안부 알림 정보를 관리합니다.

| 컬럼 | 설명 |
|---|---|
| id | 알림 ID (PK) |
| device_id | 대상 우체통 ID |
| type | 안 읽음 / 답장 없음 / 연결 끊김 |
| created_at | 알림 발생 시간 |
| resolved_at | 알림 해결 시간 |

---

## 8. 개발 일정

| 기간 | 하드웨어 | 소프트웨어 |
|---|---|---|
| 1주차 (11/9 ~ 11/13) | 부품 주문, 버튼 구멍 시험 출력 | 서버 기본 API, DB, 편지 작성 화면 |
| 2주차 (11/16 ~ 11/20) | 부품 수령, 프린터 테스트, 케이스 치수 수정 | WebSocket 연결, Raspberry Pi 프로그램 |
| 3주차 (11/23 ~ 11/27) | 케이스 출력, 버튼·센서·서보 배선 | 빠른 답장, 읽음 확인, 편지함 |
| 4주차 (11/30 ~ 12/4) | 조립 및 우체통 2대 연결 테스트 | 안부 알림, 편지 디자인, 오류 수정 |

### 이후 일정

| 날짜 | 일정 |
|---|---|
| 12/7 | 1차 평가 |
| 12/8 ~ 12/11 | 과제 전시 |
| 12/14 | 결과 시상 |

---

## 9. 역할 분담

2인 팀으로 구성되어 모든 파트를 함께 개발합니다.

| 파트 | 담당 |
|---|---|
| 백엔드 (FastAPI, DB, WebSocket) | 임제민, 정세윤 |
| 프론트엔드 (React) | 임제민, 정세윤 |
| Raspberry Pi 프로그램 | 임제민, 정세윤 |
| 하드웨어 설계 및 조립 | 임제민, 정세윤 |
| 발표 및 문서 작성 | 임제민, 정세윤 |

작업별 담당자는 노션에서 별도로 지정합니다.

---

## 10. 협업 규칙

### Git Branch

| 브랜치 | 용도 |
|---|---|
| `main` | 안정화 및 최종 버전 |
| `develop` | 개발 통합 브랜치 |
| `feat/기능명` | 신규 기능 개발 |
| `fix/기능명` | 버그 수정 |

### Commit Convention

| 태그 | 설명 |
|---|---|
| `feat` | 기능 추가 |
| `fix` | 버그 수정 |
| `docs` | 문서 수정 |
| `style` | 코드 스타일 수정 |
| `refactor` | 코드 리팩토링 |
| `test` | 테스트 추가 및 수정 |
| `chore` | 설정 및 환경 변경 |

### 협업 원칙

1. 개발 일정과 할 일은 노션에 기록합니다.
2. 작업을 시작하면 담당 작업의 상태를 변경합니다.
3. 기능별 브랜치를 생성해 개발합니다.
4. PR은 다른 팀원의 검토 후 `develop`에 병합합니다.
5. API 변경 시 `docs/api.md`를 먼저 수정하고 공유합니다.
6. 수업 시작 시 약 5분간 진행 상황을 공유합니다.

---

## 11. 프로젝트 목표

잘지내니의 최종 목표는 단순히 메시지를 전달하는 것이 아닙니다.

멀리 떨어져 생활하는 가족이 서로의 일상을 자연스럽게 나누고, 어르신들도 어렵지 않게 마음을 전할 수 있는 소통 환경을 만드는 것입니다.

**오늘도 잘 지내고 계신가요?**

작은 편지 한 장으로 가족의 거리를 좁힙니다. 💌