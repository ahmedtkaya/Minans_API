"""Uygulama ayarları (.env üzerinden yüklenir)."""
from __future__ import annotations

import re

from pydantic_settings import BaseSettings, SettingsConfigDict


def parse_duration(value: str, default_seconds: int) -> int:
    """`15m`, `30d`, `1h`, `3600s` gibi süreleri saniyeye çevirir."""
    if value is None:
        return default_seconds
    value = str(value).strip().lower()
    if value.isdigit():
        return int(value)
    m = re.fullmatch(r"(\d+)\s*([smhd])", value)
    if not m:
        return default_seconds
    amount, unit = int(m.group(1)), m.group(2)
    return amount * {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # postgres://... verilse bile asyncpg sürücüsüne normalize edilir.
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/minans"

    jwt_access_secret: str = "dev-access-secret-change-me"
    jwt_refresh_secret: str = "dev-refresh-secret-change-me"
    jwt_access_ttl: str = "15m"
    jwt_refresh_ttl: str = "30d"
    # jwt_refresh_ttl: str = "30d"

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    onesignal_app_id: str = ""
    onesignal_rest_api_key: str = ""

    default_timezone: str = "Europe/Istanbul"

    cors_origins: str = "*"

    @property
    def normalized_database_url(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://"):]
        return url

    @property
    def access_ttl_seconds(self) -> int:
        return parse_duration(self.jwt_access_ttl, 15 * 60)

    @property
    def refresh_ttl_seconds(self) -> int:
        return parse_duration(self.jwt_refresh_ttl, 30 * 86400)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
