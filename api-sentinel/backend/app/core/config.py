"""Application configuration, loaded from environment variables.

A plain frozen dataclass is used (instead of a settings library) so the
configuration has no third-party dependencies and is trivial to test.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
from dataclasses import dataclass
from functools import lru_cache

logger = logging.getLogger(__name__)

_TRUE_VALUES = {"1", "true", "yes", "on"}
DEV_SECRET_KEY = "dev-only-insecure-secret-key-do-not-use-in-production"
_MIN_PRODUCTION_SECRET_LENGTH = 32


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in _TRUE_VALUES


def _env_int(name: str, default: int) -> int:
    value = _env(name)
    if not value:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be an integer, got {value!r}") from exc


def _env_list(name: str, default: list[str]) -> list[str]:
    items = [item.strip() for item in _env(name).split(",") if item.strip()]
    return items or default


@dataclass(frozen=True)
class Settings:
    # --- General -----------------------------------------------------------
    app_name: str
    app_env: str  # development | production | test
    log_level: str
    frontend_url: str
    cors_origins: list[str]

    # --- Infrastructure ----------------------------------------------------
    database_url: str
    redis_url: str

    # --- Security ----------------------------------------------------------
    secret_key: str
    encryption_key: str
    jwt_algorithm: str
    access_token_expire_minutes: int
    rate_limit_enabled: bool
    rate_limit_storage_url: str  # empty -> in-process memory
    rate_limit_login_per_minute: int
    rate_limit_register_per_minute: int
    rate_limit_manual_check_per_minute: int
    allow_private_targets: bool

    # --- Monitoring --------------------------------------------------------
    default_interval_seconds: int
    min_interval_seconds: int
    max_interval_seconds: int
    default_timeout_seconds: int
    min_timeout_seconds: int
    max_timeout_seconds: int
    default_failure_threshold: int
    max_redirects: int
    dispatch_interval_seconds: int
    dispatch_batch_size: int
    result_retention_days: int
    user_agent: str

    # --- SMTP --------------------------------------------------------------
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    smtp_from_email: str
    smtp_use_tls: bool
    smtp_use_ssl: bool
    smtp_timeout_seconds: int

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_test(self) -> bool:
        return self.app_env == "test"

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from_email)

    @classmethod
    def from_env(cls) -> Settings:
        app_env = _env("APP_ENV", "development").lower()
        if app_env not in {"development", "production", "test"}:
            raise RuntimeError("APP_ENV must be one of: development, production, test")

        secret_key = _env("SECRET_KEY")
        if not secret_key:
            if app_env == "production":
                raise RuntimeError("SECRET_KEY must be set when APP_ENV=production")
            secret_key = DEV_SECRET_KEY
            logger.warning("SECRET_KEY not set; using an insecure development key")
        if app_env == "production" and (
            len(secret_key) < _MIN_PRODUCTION_SECRET_LENGTH or secret_key == DEV_SECRET_KEY
        ):
            raise RuntimeError(
                f"SECRET_KEY must be at least {_MIN_PRODUCTION_SECRET_LENGTH} characters "
                "and must not be the development default in production"
            )

        settings = cls(
            app_name=_env("APP_NAME", "API Sentinel"),
            app_env=app_env,
            log_level=_env("LOG_LEVEL", "INFO").upper(),
            frontend_url=_env("FRONTEND_URL", "http://localhost:8081").rstrip("/"),
            cors_origins=_env_list("CORS_ORIGINS", ["http://localhost:5173", "http://localhost:8081"]),
            database_url=_env(
                "DATABASE_URL",
                "postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel",
            ),
            redis_url=_env("REDIS_URL", "redis://localhost:6379/0"),
            secret_key=secret_key,
            encryption_key=_env("ENCRYPTION_KEY"),
            jwt_algorithm="HS256",
            access_token_expire_minutes=_env_int("ACCESS_TOKEN_EXPIRE_MINUTES", 60),
            rate_limit_enabled=_env_bool("RATE_LIMIT_ENABLED", True),
            rate_limit_storage_url=_env("RATE_LIMIT_STORAGE_URL"),
            rate_limit_login_per_minute=_env_int("RATE_LIMIT_LOGIN_PER_MINUTE", 10),
            rate_limit_register_per_minute=_env_int("RATE_LIMIT_REGISTER_PER_MINUTE", 5),
            rate_limit_manual_check_per_minute=_env_int("RATE_LIMIT_MANUAL_CHECK_PER_MINUTE", 10),
            allow_private_targets=_env_bool("ALLOW_PRIVATE_TARGETS", False),
            default_interval_seconds=_env_int("DEFAULT_INTERVAL_SECONDS", 60),
            min_interval_seconds=_env_int("MIN_INTERVAL_SECONDS", 30),
            max_interval_seconds=_env_int("MAX_INTERVAL_SECONDS", 86_400),
            default_timeout_seconds=_env_int("DEFAULT_TIMEOUT_SECONDS", 10),
            min_timeout_seconds=_env_int("MIN_TIMEOUT_SECONDS", 1),
            max_timeout_seconds=_env_int("MAX_TIMEOUT_SECONDS", 60),
            default_failure_threshold=_env_int("DEFAULT_FAILURE_THRESHOLD", 3),
            max_redirects=_env_int("MAX_REDIRECTS", 5),
            dispatch_interval_seconds=_env_int("DISPATCH_INTERVAL_SECONDS", 10),
            dispatch_batch_size=_env_int("DISPATCH_BATCH_SIZE", 500),
            result_retention_days=_env_int("RESULT_RETENTION_DAYS", 30),
            user_agent=_env("MONITOR_USER_AGENT", "APISentinel/1.0 (+uptime-monitor)"),
            smtp_host=_env("SMTP_HOST"),
            smtp_port=_env_int("SMTP_PORT", 587),
            smtp_username=_env("SMTP_USERNAME"),
            smtp_password=os.environ.get("SMTP_PASSWORD", ""),
            smtp_from_email=_env("SMTP_FROM_EMAIL"),
            smtp_use_tls=_env_bool("SMTP_USE_TLS", True),
            smtp_use_ssl=_env_bool("SMTP_USE_SSL", False),
            smtp_timeout_seconds=_env_int("SMTP_TIMEOUT_SECONDS", 10),
        )
        settings._validate()
        return settings

    def _validate(self) -> None:
        if self.min_interval_seconds > self.default_interval_seconds:
            raise RuntimeError("MIN_INTERVAL_SECONDS must not exceed DEFAULT_INTERVAL_SECONDS")
        if self.default_interval_seconds > self.max_interval_seconds:
            raise RuntimeError("DEFAULT_INTERVAL_SECONDS must not exceed MAX_INTERVAL_SECONDS")
        if not self.min_timeout_seconds <= self.default_timeout_seconds <= self.max_timeout_seconds:
            raise RuntimeError("Timeout defaults must lie between the minimum and maximum")
        if self.default_timeout_seconds >= self.default_interval_seconds:
            raise RuntimeError("DEFAULT_TIMEOUT_SECONDS must be smaller than DEFAULT_INTERVAL_SECONDS")

    def encryption_secret(self) -> bytes:
        """Return a urlsafe-base64 32-byte key suitable for Fernet."""
        if self.encryption_key:
            return self.encryption_key.encode()
        digest = hashlib.sha256(f"sentinel-fernet:{self.secret_key}".encode()).digest()
        return base64.urlsafe_b64encode(digest)


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()
