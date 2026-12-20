from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "잘지내니"
    APP_ENV: str = "development"
    DEBUG: bool = False

    # docs/DB.md: 외부 서버의 PostgreSQL. 예) postgresql+psycopg://user:pw@host:5432/jaljinaeni
    # 접속 정보가 코드에 남지 않게 기본값을 두지 않는다. 없으면 시작할 때 바로 에러가 난다.
    DATABASE_URL: str

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # 마지막 heartbeat가 이 시간 안이면 online (docs/API.md)
    DEVICE_ONLINE_SECONDS: int = 90

    # 안부 알림 (docs/SPEC.md F6). 시연 때는 분 단위로 줄여서 쓴다.
    # 인쇄된 편지를 이 시간(분) 동안 안 읽으면 알림. 기본 2일
    ALERT_UNREAD_MINUTES: int = 2 * 24 * 60
    # 우체통이 이 시간(분) 넘게 연결되지 않으면 알림
    ALERT_OFFLINE_MINUTES: int = 10
    # 알림 검사 주기(초). 0이면 검사하지 않는다 (테스트용)
    ALERT_CHECK_SECONDS: int = 60
    # 우체통 프린터(맥)가 이 시간(분) 넘게 안 되면 관리자 오류 목록에 남긴다
    PRINTER_ALERT_MINUTES: int = 5

    # 관리자 페이지(/admin)와 관리자 API에 쓰는 토큰. 비워 두면 관리자 API를 막는다.
    ADMIN_TOKEN: str = ""
    # 관리자 화면에서 바꾼 토큰의 해시를 저장하는 파일. 있으면 ADMIN_TOKEN보다 우선한다.
    ADMIN_TOKEN_FILE: str = "data/admin/admin_token.json"
    # 구글 로그인만으로 관리자 API를 쓸 수 있는 이메일 (쉼표 구분). 토큰은 비상용으로 남는다
    ADMIN_EMAILS: str = ""

    # 구글 로그인 (docs/SPEC.md F0). 구글 클라우드 콘솔에서 발급한 OAuth 클라이언트 ID
    GOOGLE_CLIENT_ID: str = ""
    # 세션 쿠키 서명 키. 비워 두면 로그인을 막는다. 예) python -c "import secrets; print(secrets.token_urlsafe(32))"
    SESSION_SECRET: str = ""
    # 운영(https)은 true. http://localhost로 개발할 때만 false로 둔다.
    SESSION_COOKIE_SECURE: bool = True
    SESSION_MAX_AGE_DAYS: int = 30

    # 보낸 사람 이름 안내음 (docs/API.md sender_voice_url). TTS_API_KEY가 비면 기능을 끈다.
    TTS_API_URL: str = ""
    TTS_API_KEY: str = ""
    TTS_VOICE: str = "jemin_TTS"
    # TTS 작업 상태를 묻는 간격(초)과 최대 대기 시간(초)
    TTS_POLL_SECONDS: float = 5.0
    TTS_TIMEOUT_SECONDS: float = 600.0
    # 만든 안내음 wav를 두는 폴더 (compose.yaml voices 볼륨)
    VOICES_DIR: str = "data/voices"
    # 우체통이 안내음을 받는 서명 링크의 유효 기간(일)
    VOICE_LINK_MAX_AGE_DAYS: int = 30

    # 공공장소 우체통 (docs/SPEC.md F11). 쉼표로 구분한 우체통 ID. 여기 있는 우체통은 본인 확인 뒤에 인쇄한다.
    PICKUP_DEVICES: str = ""
    # 받기 QR(1회용 코드) 유효 시간(초)
    PICKUP_CODE_SECONDS: int = 120
    # 받기 QR에 넣는 웹 주소 (끝에 / 없이)
    PUBLIC_WEB_URL: str = "https://jal.imjemin.co.kr"

    # 시연 모드 (docs/SPEC.md F1). true면 편지를 짝이 아니라 QR을 찍은 그 우체통에서 인쇄한다.
    PRINT_AT_SCANNED_MAILBOX: bool = False
    # 관리자 화면에서 켜고 끈 시연 모드. 파일이 있으면 PRINT_AT_SCANNED_MAILBOX보다 우선한다
    DEMO_MODE_FILE: str = "data/admin/demo_mode.json"

    # 장치 토큰 (docs/SPEC.md F8). "mailbox-a:<sha256 hex>,mailbox-b:<sha256 hex>"
    # 비워 두면 검사하지 않는다 (개발용). 토큰 원문은 서버에 두지 않는다.
    DEVICE_TOKEN_HASHES: str = ""

    # 맥 공유 프린터 주소 자동 맞추기 (PUT /api/print-host). 맥 스크립트 토큰의 sha256 hex. 비우면 끈다
    PRINT_HOST_TOKEN_HASH: str = ""
    # 맥이 알려 준 주소로 맞출 우체통 (쉼표 구분)
    PRINT_HOST_DEVICES: str = "mailbox-a,mailbox-b"

    @property
    def admin_emails(self) -> set[str]:
        return {email.strip().lower() for email in self.ADMIN_EMAILS.split(",") if email.strip()}

    @property
    def print_host_device_ids(self) -> set[str]:
        return {device_id.strip() for device_id in self.PRINT_HOST_DEVICES.split(",") if device_id.strip()}

    @property
    def pickup_device_ids(self) -> set[str]:
        return {device_id.strip() for device_id in self.PICKUP_DEVICES.split(",") if device_id.strip()}

    @property
    def device_token_hash_map(self) -> dict[str, str]:
        """{우체통 ID: 토큰 sha256 hex(소문자)}. 형식이 틀린 항목은 건너뛴다."""
        hashes: dict[str, str] = {}
        for item in self.DEVICE_TOKEN_HASHES.split(","):
            device_id, separator, token_hash = item.strip().partition(":")
            if separator and device_id.strip() and token_hash.strip():
                hashes[device_id.strip()] = token_hash.strip().lower()
        return hashes

    @property
    def tts_enabled(self) -> bool:
        return bool(self.TTS_API_URL and self.TTS_API_KEY)

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
