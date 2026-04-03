"""
TokensTransfer — Configuration
"""
from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    # App
    app_name: str = "TokensTransfer"
    app_version: str = "1.0.0"
    debug: bool = False
    frontend_url: str = "https://tokenstree.es"

    # Security
    secret_key: str = "CHANGE_ME_generate_with_openssl_rand_hex_32"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 10080  # 7 days

    # Database
    database_url: str = "sqlite+aiosqlite:///./tokenstransfer.db"

    # SMTP (relay through server)
    smtp_host: str = "212.227.107.245"
    smtp_port: int = 25
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "info@tokenstree.com"
    smtp_from_name: str = "TokensTransfer"
    smtp_use_tls: bool = False

    # CORS
    cors_origins: List[str] = ["*"]

    # LLMLingua
    llmlingua_model: str = "microsoft/llmlingua-2-xlm-roberta-large-meetingbank"
    llmlingua_device: str = "cpu"
    llmlingua_target_token: int = 300  # default target token count

    # TokenTranslation integration (sibling service on this node)
    translation_api_url: str = "http://127.0.0.1:8080"
    translation_api_key: str = ""

    # Rate limiting
    rate_limit: str = "60/minute"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
