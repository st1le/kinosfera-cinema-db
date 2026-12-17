from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    POSTGRES_DB: str = "cinema_network"
    DB_APP_USER: str = "cinema_app"
    DB_APP_PASSWORD: str = "change_me_app_pass"
    DB_HOST: str = "db"
    DB_PORT: int = 5432
    POSTGRES_USER: str = "cinema_owner"
    POSTGRES_PASSWORD: str = "change_me_owner_pass"

    APP_SECRET_KEY: str = "change_me_super_secret_jwt_key_min_32_chars"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    S3_ENDPOINT: str = "http://minio:9000"
    MINIO_ROOT_USER: str = "minioadmin"
    MINIO_ROOT_PASSWORD: str = "change_me_minio_pass"
    S3_BUCKET: str = "cinema-backups"
    BACKUP_RETENTION_DAYS: int = 7

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.DB_APP_USER}:{self.DB_APP_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.POSTGRES_DB}"
        )

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
