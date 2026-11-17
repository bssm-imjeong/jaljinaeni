from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "잘지내니"
    APP_ENV: str = "development"
    DEBUG: bool = False

    # docs/DB.md: 기본은 SQLite. 다른 DB를 쓰려면 SQLAlchemy URL만 바꾼다.
    DATABASE_URL: str = "sqlite:///./jaljinaeni.db"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # 마지막 heartbeat가 이 시간 안이면 online (docs/API.md)
    DEVICE_ONLINE_SECONDS: int = 90

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
