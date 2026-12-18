"""
config.py - Application configuration and settings (T3.2).
Loads environment variables using Pydantic Settings.
Never prints or logs database passwords in repr() or string conversions.
"""

from typing import Annotated, List, Union
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Database settings
    api_db_host: str = Field(default="localhost", alias="API_DB_HOST")
    api_db_port: int = Field(default=5432, alias="API_DB_PORT")
    api_db_name: str = Field(default="business_analytics_copilot", alias="API_DB_NAME")
    api_db_user: str = Field(default="api_reader", alias="API_DB_USER")
    api_db_password: SecretStr = Field(default=SecretStr(""), alias="API_DB_PASSWORD")

    # App environment & security
    app_env: str = Field(default="development", alias="APP_ENV")
    allowed_origins: Annotated[List[str], NoDecode] = Field(default_factory=lambda: ["*"], alias="ALLOWED_ORIGINS")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # LLM & Copilot settings
    ollama_url: str = Field(default="http://localhost:11434", alias="OLLAMA_URL")
    ollama_model: str = Field(default="mistral", alias="OLLAMA_MODEL")

    # Pagination limits
    page_size_default: int = 50
    page_size_max: int = 500

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            if v.strip() == "*":
                return ["*"]
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    @property
    def database_url(self) -> str:
        """Constructs postgresql+psycopg connection URL for SQLAlchemy."""
        pw = self.api_db_password.get_secret_value()
        if pw:
            return f"postgresql+psycopg://{self.api_db_user}:{pw}@{self.api_db_host}:{self.api_db_port}/{self.api_db_name}"
        return f"postgresql+psycopg://{self.api_db_user}@{self.api_db_host}:{self.api_db_port}/{self.api_db_name}"


settings = Settings()
