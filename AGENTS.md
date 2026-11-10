# AGENTS.md

# 잘지내니 (Jaljinaeni)

## 1. 프로젝트 소개

**잘지내니**는 가족 간의 물리적 거리를 줄이고, 디지털 기기에 익숙하지 않은 어르신도 쉽게 편지를 주고받을 수 있도록 돕는 IoT 기반 편지 전달 서비스다.

가족이 웹사이트에서 편지를 작성하면 상대방 집에 설치된 우체통 장치에서 종이 편지로 출력된다. 편지가 도착하면 깃발, LED, 음성으로 알리고, 어르신은 버튼을 눌러 간단하게 답장할 수 있다.

### 프로젝트 정보

- 프로젝트명: 잘지내니 (Jaljinaeni)
- 개발 기간: 2026.11.09 ~ 2026.12.04
- 팀원: 임제민, 정세윤
- 주요 사용자: 가족, 조부모 등 디지털 기기 사용이 익숙하지 않은 사용자

## 2. 프로젝트 구조

```text
jaljinaeni/
├── AGENTS.md
├── README.md
├── web/                    # React 웹 클라이언트
├── server/                 # FastAPI 백엔드
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   └── services/
│   ├── tests/
│   ├── Dockerfile
│   ├── compose.yaml
│   ├── requirements.txt
│   └── .env
├── device/                 # Raspberry Pi 우체통 프로그램
├── hardware/               # 하드웨어 설계 및 3D 모델
└── docs/                   # API 명세, 회의록, 기술 문서
```

각 디렉터리의 세부 구조는 실제 구현에 따라 변경될 수 있다.

## 3. 기술 스택

### Web

- React
- TypeScript
- Vite
- Tailwind CSS
- React Router DOM
- Axios
- TanStack Query
- React Hook Form
- Zod
- Lucide React
- html5-qrcode

### Backend

- Python 3.12.12
- FastAPI 0.121.3
- Uvicorn 0.38.0
- SQLAlchemy 2.0.44
- Psycopg 3.2.12
- Pydantic 2.12.4
- Pydantic Settings 2.11.0
- Alembic 1.17.1
- PostgreSQL (외부 서버에서 별도 운영)

### Infrastructure

- Docker
- Docker Compose
- PostgreSQL
- Raspberry Pi
- WebSocket

## 4. 핵심 개발 원칙

### 4.1 기존 코드 우선

- 코드를 수정하기 전에 반드시 관련 파일과 디렉터리 구조를 확인한다.
- 기존 아키텍처와 코드 스타일을 최대한 유지한다.
- 요청받지 않은 파일이나 기능을 임의로 삭제하지 않는다.
- 기존 기능을 변경할 경우 관련 기능에 미치는 영향을 확인한다.
- 중복 구현을 피하고 기존 컴포넌트, 서비스, 유틸리티를 재사용한다.

### 4.2 코드 품질

- 변수와 함수는 역할을 명확하게 알 수 있는 이름을 사용한다.
- 의미 없는 축약어를 사용하지 않는다.
- 복잡한 로직에는 필요한 설명 주석을 작성한다.
- 사용하지 않는 import와 코드는 제거한다.
- 예외를 무시하거나 무조건 성공 처리하지 않는다.
- 오류가 발생하면 원인을 파악할 수 있도록 적절히 처리한다.
- 하나의 함수에 너무 많은 책임을 부여하지 않는다.

### 4.3 의존성 관리

- 새로운 라이브러리를 설치하기 전에 기존 의존성으로 해결할 수 있는지 확인한다.
- 패키지 버전은 명시적으로 관리한다.
- 임의로 주요 프레임워크 버전을 변경하지 않는다.
- 패키지를 추가하거나 제거했다면 관련 의존성 파일을 함께 수정한다.

### 4.4 작업 진행

- 요청한 범위에 집중한다.
- 작업 전 관련 파일을 확인한다.
- 기존 구현과 충돌하지 않는 방식으로 수정한다.
- 작업 후 변경 파일과 주요 내용을 요약한다.
- 실행 가능한 경우 빌드, 린트, 테스트를 수행한다.
- 테스트하지 않은 기능을 테스트 완료했다고 표현하지 않는다.

## 5. Web 개발 규칙

- React 함수형 컴포넌트를 사용한다.
- TypeScript를 사용하며 불필요한 `any` 사용을 지양한다.
- 컴포넌트는 역할에 따라 분리한다.
- 공통 UI는 재사용 가능한 컴포넌트로 구성한다.
- 서버 데이터 요청은 Axios와 TanStack Query를 활용한다.
- 폼 검증에는 React Hook Form과 Zod를 활용한다.
- API 주소는 환경변수로 관리한다.
- 환경변수는 `VITE_` 접두사를 사용한다.
- API 호출 로직을 UI 컴포넌트에 과도하게 작성하지 않는다.
- 로딩, 오류, 빈 데이터 상태를 고려한다.
- 반응형 디자인을 기본으로 고려한다.
- 접근성과 사용성을 함께 고려한다.

### Web 환경변수

`.env.example`을 참고하여 로컬 환경에 맞게 `.env`를 구성한다.

```env
VITE_API_BASE_URL=http://localhost:8000
```

API 키, 비밀번호 등 민감한 정보를 `VITE_` 환경변수에 저장하지 않는다. 해당 변수는 브라우저에 노출될 수 있다.

## 6. Backend 개발 규칙

### 6.1 기본 구조

역할에 따라 코드를 분리한다.

- `api/`: API 라우터와 엔드포인트
- `core/`: 환경설정, 데이터베이스, 공통 설정
- `models/`: SQLAlchemy 데이터베이스 모델
- `schemas/`: Pydantic 요청 및 응답 스키마
- `services/`: 비즈니스 로직

라우터에 비즈니스 로직을 과도하게 작성하지 않는다.

### 6.2 API 규칙

- REST API 설계 원칙을 따른다.
- URL은 리소스 중심으로 작성한다.
- HTTP 메서드의 의미를 준수한다.
- 요청과 응답 스키마를 명확하게 정의한다.
- 적절한 HTTP 상태 코드를 사용한다.
- 예외 발생 시 일관된 오류 응답을 제공한다.
- API 변경 시 `docs/api.md`를 반드시 함께 수정한다.
- Swagger 문서에서 API를 확인할 수 있도록 작성한다.

### 6.3 Database 규칙

- PostgreSQL을 외부 서버에서 별도로 운영한다.
- Docker Compose에서는 PostgreSQL 컨테이너를 생성하지 않는다.
- SQLAlchemy 2.x ORM 스타일을 사용한다.
- DB 연결 정보는 `.env`에서 관리한다.
- DB 접속 정보를 코드에 직접 작성하지 않는다.
- 테이블 변경은 Alembic 마이그레이션으로 관리한다.
- 운영 데이터에 직접 영향을 주는 마이그레이션은 신중하게 작성한다.
- 필요한 경우 인덱스와 외래 키를 적절히 설정한다.

### 6.4 환경설정

- Python 버전은 3.12.12를 기준으로 한다.
- 의존성 버전은 `requirements.txt`에서 고정한다.
- Docker 이미지 버전을 임의로 변경하지 않는다.
- 개발 및 운영 환경 설정을 구분한다.
- `.env`는 Git에 커밋하지 않는다.
- `.env.example`은 최신 환경변수 구조를 반영한다.

## 7. Device 개발 규칙

- Raspberry Pi에서 실행되는 프로그램이다.
- 서버와의 통신은 WebSocket을 기본으로 사용한다.
- 장치가 서버에 먼저 연결하는 구조를 유지한다.
- 네트워크가 끊어져도 재연결을 시도할 수 있도록 구현한다.
- 서버 이벤트를 수신하고 장치 동작으로 연결한다.
- 프린터, LED, 버튼, 센서 등의 하드웨어 제어 코드를 역할별로 분리한다.
- 하드웨어가 연결되지 않은 개발 환경에서도 테스트할 수 있도록 인터페이스를 고려한다.
- 버튼 입력 중복이나 센서 노이즈를 방지한다.
- 장치 ID와 인증 정보를 안전하게 관리한다.

## 8. 시스템 아키텍처

```text
[React Web]
     |
     | REST API
     v
[FastAPI Server] <------> [PostgreSQL]
     |
     | WebSocket
     |
     +----------------------+
     |                      |
     v                      v
[우체통 A]              [우체통 B]
     |                      |
     v                      v
[프린터/LED/버튼]       [프린터/LED/버튼]
```

### 통신 원칙

- 웹 클라이언트와 백엔드는 REST API로 통신한다.
- 우체통 장치는 WebSocket으로 서버에 연결한다.
- 서버는 연결된 장치에 새 편지 이벤트를 전달한다.
- 장치는 출력 완료, 읽음, 빠른 답장 등의 이벤트를 서버로 전송한다.
- 장치 간 직접 통신은 사용하지 않는다.

## 9. 주요 데이터 모델

### devices

우체통 장치 정보

- id
- name
- pair_id
- alert_days
- last_seen

### letters

편지 정보

- id
- from_device
- to_device
- type
- sender_name
- content
- created_at
- printed_at
- read_at
- read_by

### alerts

안부 알림 정보

- id
- device_id
- type
- created_at
- resolved_at

실제 모델 설계 시 필요한 필드, 타입, 제약 조건을 추가할 수 있다.

## 10. 주요 API 명세

| Method | Endpoint | 설명 |
|---|---|---|
| GET | `/api/devices/{device_id}` | 우체통 정보 |
| POST | `/api/devices/{device_id}/letters` | 편지 전송 |
| GET | `/api/devices/{device_id}/letters` | 편지함 조회 |
| GET | `/api/letters/{letter_id}` | 편지 상세 조회 |
| GET | `/api/devices/{device_id}/status` | 우체통 상태 조회 |
| WS | `/ws/device/{device_id}` | 우체통 WebSocket |

### WebSocket 이벤트

Server → Device

- `new_letter`

Device → Server

- `printed`
- `read`
- `quick_reply`

이벤트 구조 변경 시 API 문서와 장치 프로그램을 함께 확인한다.

## 11. 보안 규칙

- 비밀번호와 API 키를 소스 코드에 작성하지 않는다.
- `.env`를 Git에 커밋하지 않는다.
- 입력 데이터는 서버에서 검증한다.
- SQL Injection을 방지하기 위해 ORM 및 파라미터 바인딩을 사용한다.
- CORS 허용 출처를 필요한 도메인으로 제한한다.
- WebSocket 연결 시 장치 인증을 고려한다.
- 개인정보를 불필요하게 수집하거나 로그에 노출하지 않는다.
- 운영 환경에서 디버그 모드를 비활성화한다.
- 외부 DB 접속은 필요한 서버와 계정으로 제한한다.

## 12. Git 협업 규칙

### 브랜치

- `main`: 안정적인 배포 버전
- `develop`: 개발 통합 브랜치
- `feat/기능명`: 기능 개발
- `fix/기능명`: 버그 수정
- `docs/문서명`: 문서 수정
- `refactor/기능명`: 코드 리팩토링

### 커밋 메시지

다음 형식을 사용한다.

```text
태그: 작업 내용
```

사용할 태그:

- `feat`: 새로운 기능
- `fix`: 버그 수정
- `docs`: 문서 수정
- `style`: 코드 포맷 및 스타일
- `refactor`: 코드 구조 개선
- `test`: 테스트 추가 및 수정
- `chore`: 환경설정 및 기타 작업

예시:

```text
feat: implement letter sending API
fix: handle disconnected mailbox devices
docs: update API specification
chore: configure Docker-based backend
```

### 협업 방식

- 기능 브랜치에서 작업한다.
- 작업이 끝나면 Pull Request를 생성한다.
- 다른 팀원의 코드 리뷰 후 `develop`에 병합한다.
- `main`에는 검증된 코드만 반영한다.
- 충돌이 발생하면 임의로 상대방 코드를 삭제하지 않는다.

## 13. 문서 관리

`docs/` 디렉터리에 다음 문서를 관리한다.

- `api.md`: API 명세
- `architecture.md`: 시스템 아키텍처
- `database.md`: 데이터베이스 설계
- `meeting-notes/`: 회의록
- `hardware.md`: 하드웨어 구성 및 연결
- `deployment.md`: 배포 및 실행 방법

코드 변경으로 문서 내용이 달라지면 문서도 함께 업데이트한다.

## 14. AI Agent 작업 지침

AI Agent는 다음 원칙을 반드시 따른다.

1. 작업 전에 관련 파일과 기존 코드를 확인한다.
2. 프로젝트에서 사용 중인 기술 스택과 버전을 준수한다.
3. 기존 코드의 구조와 스타일을 최대한 유지한다.
4. 요청하지 않은 기능을 임의로 추가하지 않는다.
5. 요청하지 않은 파일을 삭제하거나 대규모로 수정하지 않는다.
6. 코드 변경 시 관련 기능과 다른 모듈의 영향을 확인한다.
7. 실제 존재하지 않는 API, 라이브러리, 파일을 가정하지 않는다.
8. 의존성 추가가 필요하면 이유와 버전을 명시한다.
9. 실행 가능한 경우 빌드, 린트, 테스트를 수행한다.
10. 작업 완료 후 변경 사항과 실행 및 테스트 결과를 요약한다.

### 응답 방식

- 기본적으로 한국어로 설명한다.
- 코드 요청 시 실제 프로젝트에 적용할 수 있는 완성된 코드를 제공한다.
- 파일 수정 시 파일 경로를 명시한다.
- 실행 명령어를 함께 제공한다.
- 불확실한 사항은 사실처럼 단정하지 않는다.
- 사용자가 지정한 구현 방식과 기술 스택을 우선한다.

---

**가장 중요한 원칙: 잘지내니는 실제 어르신이 사용하는 서비스다. 화려한 기능보다 안정성, 단순함, 접근성, 신뢰성을 우선한다.**