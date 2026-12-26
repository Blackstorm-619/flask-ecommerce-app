"""Environment-specific configuration.

The active config is chosen by the ``APP_ENV`` environment variable
(``development``, ``testing`` or ``production``; default ``production`` so a
misconfigured server never silently runs in debug mode). Each config class
reads its values from the environment in :meth:`BaseConfig.from_env` and
raises :class:`ConfigError` immediately if anything required is missing or
unsafe, instead of failing later on the first request.
"""

from __future__ import annotations

import os
from typing import Any, ClassVar

PAYMENT_MODES = ("razorpay", "mock")
# Placeholder values shipped in .env.example; never acceptable in production.
_PLACEHOLDER_SECRETS = {"", "change-me"}


class ConfigError(RuntimeError):
    """Raised at startup when required configuration is missing or invalid."""


def _env(name: str, default: str | None = None) -> str | None:
    """Return a stripped env var, treating empty strings as unset."""
    value = os.getenv(name, "").strip()
    return value or default


class BaseConfig:
    """Settings shared by every environment."""

    ENV_NAME: ClassVar[str] = "base"
    DEBUG: ClassVar[bool] = False
    TESTING: ClassVar[bool] = False
    # Payment modes this environment is allowed to run with.
    ALLOWED_PAYMENT_MODES: ClassVar[tuple[str, ...]] = ("razorpay",)
    DEFAULT_PAYMENT_MODE: ClassVar[str] = "razorpay"
    DEFAULT_DATABASE_URI: ClassVar[str | None] = None
    DEFAULT_SECRET_KEY: ClassVar[str | None] = None
    # Prefix for the env var names this config reads ("" -> SECRET_KEY, ...).
    ENV_PREFIX: ClassVar[str] = ""

    @classmethod
    def from_env(cls) -> dict[str, Any]:
        """Build a validated Flask config mapping from environment variables.

        Raises:
            ConfigError: if a required variable is missing or a value is not
                allowed in this environment.

        """
        p = cls.ENV_PREFIX
        secret_key = _env(f"{p}SECRET_KEY", cls.DEFAULT_SECRET_KEY)
        database_uri = _env(f"{p}DATABASE_URI", cls.DEFAULT_DATABASE_URI)
        payment_mode = (_env(f"{p}PAYMENT_MODE", cls.DEFAULT_PAYMENT_MODE) or "").lower()
        razorpay_key_id = _env(f"{p}RAZORPAY_KEY_ID")
        razorpay_key_secret = _env(f"{p}RAZORPAY_KEY_SECRET")

        missing: list[str] = []
        if secret_key is None:
            missing.append(f"{p}SECRET_KEY")
        if database_uri is None:
            missing.append(f"{p}DATABASE_URI")

        if payment_mode not in PAYMENT_MODES:
            raise ConfigError(f"PAYMENT_MODE must be one of {PAYMENT_MODES}, got {payment_mode!r}.")
        if payment_mode not in cls.ALLOWED_PAYMENT_MODES:
            raise ConfigError(f"PAYMENT_MODE={payment_mode!r} is not allowed when APP_ENV={cls.ENV_NAME!r}.")
        if payment_mode == "razorpay":
            if razorpay_key_id is None:
                missing.append(f"{p}RAZORPAY_KEY_ID")
            if razorpay_key_secret is None:
                missing.append(f"{p}RAZORPAY_KEY_SECRET")

        if missing:
            raise ConfigError(
                f"Missing required environment variable(s) for APP_ENV={cls.ENV_NAME!r}: "
                f"{', '.join(missing)}. See .env.example."
            )

        return {
            "ENV_NAME": cls.ENV_NAME,
            "DEBUG": cls.DEBUG,
            "TESTING": cls.TESTING,
            "SECRET_KEY": secret_key,
            "SQLALCHEMY_DATABASE_URI": database_uri,
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "WTF_CSRF_HEADERS": ["X-CSRFToken"],
            "PAYMENT_MODE": payment_mode,
            "RAZORPAY_KEY_ID": razorpay_key_id,
            "RAZORPAY_KEY_SECRET": razorpay_key_secret,
            "SESSION_COOKIE_HTTPONLY": True,
            "SESSION_COOKIE_SAMESITE": "Lax",
            "REMEMBER_COOKIE_HTTPONLY": True,
        }


class DevelopmentConfig(BaseConfig):
    """Local development: debug on, SQLite and mock payments allowed."""

    ENV_NAME = "development"
    DEBUG = True
    ALLOWED_PAYMENT_MODES = PAYMENT_MODES
    DEFAULT_DATABASE_URI = "sqlite:///market.db"


class TestingConfig(BaseConfig):
    """Automated tests: in-memory DB, mock payments, CSRF off.

    Reads only ``TEST_``-prefixed variables (``TEST_DATABASE_URI`` etc.) so a
    developer's ``.env`` can never point the test suite at a real database.
    """

    ENV_NAME = "testing"
    ENV_PREFIX = "TEST_"
    TESTING = True
    ALLOWED_PAYMENT_MODES = PAYMENT_MODES
    DEFAULT_PAYMENT_MODE = "mock"
    DEFAULT_DATABASE_URI = "sqlite://"
    DEFAULT_SECRET_KEY = "testing-only-secret-key"  # noqa: S105 - test config only, never production

    @classmethod
    def from_env(cls) -> dict[str, Any]:
        """Return the base config with CSRF disabled and the cheapest bcrypt cost (speed)."""
        config = super().from_env()
        config["WTF_CSRF_ENABLED"] = False
        config["BCRYPT_LOG_ROUNDS"] = 4
        return config


class ProductionConfig(BaseConfig):
    """Production: every secret required, real payments only, secure cookies."""

    ENV_NAME = "production"
    ALLOWED_PAYMENT_MODES = ("razorpay",)

    @classmethod
    def from_env(cls) -> dict[str, Any]:
        """Return the base config after a strong-secret check, with secure cookies."""
        config = super().from_env()
        if config["SECRET_KEY"] in _PLACEHOLDER_SECRETS or len(config["SECRET_KEY"]) < 32:
            raise ConfigError("SECRET_KEY must be a random value of at least 32 characters in production.")
        config["SESSION_COOKIE_SECURE"] = True
        config["REMEMBER_COOKIE_SECURE"] = True
        return config


CONFIGS: dict[str, type[BaseConfig]] = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def load_config(env_name: str | None = None) -> dict[str, Any]:
    """Return the validated config mapping for ``env_name`` (or ``$APP_ENV``)."""
    name = (env_name or _env("APP_ENV", "production") or "production").lower()
    try:
        config_cls = CONFIGS[name]
    except KeyError:
        raise ConfigError(f"APP_ENV must be one of {sorted(CONFIGS)}, got {name!r}.") from None
    return config_cls.from_env()
