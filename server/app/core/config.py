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

    # 관리자 페이지(/admin)와 관리자 API에 쓰는 토큰. 비워 두면 관리자 API를 막는다.
    ADMIN_TOKEN: str = ""

    # 구글 로그인 (docs/SPEC.md F0). 구글 클라우드 콘솔에서 발급한 OAuth 클라이언트 ID
    GOOGLE_CLIENT_ID: str = ""
    # 세션 쿠키 서명 키. 비워 두면 로그인을 막는다. 예) python -c "import secrets; print(secrets.token_urlsafe(32))"
    SESSION_SECRET: str = ""
    # 운영(https)은 true. http://localhost로 개발할 때만 false로 둔다.
    SESSION_COOKIE_SECURE: bool = True
    SESSION_MAX_AGE_DAYS: int = 30

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
