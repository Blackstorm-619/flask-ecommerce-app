"""Startup configuration validation."""

from __future__ import annotations

import pytest

from market.config import ConfigError, load_config

STRONG_SECRET = "x" * 40
PROD_ENV = {
    "SECRET_KEY": STRONG_SECRET,
    "DATABASE_URI": "sqlite://",
    "RAZORPAY_KEY_ID": "rzp_live_key",
    "RAZORPAY_KEY_SECRET": "live_secret",
}


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("APP_ENV", "SECRET_KEY", "DATABASE_URI", "PAYMENT_MODE", "RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"):
        monkeypatch.delenv(name, raising=False)


def set_env(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_defaults_to_production_and_lists_missing_vars() -> None:
    with pytest.raises(ConfigError, match="SECRET_KEY, DATABASE_URI, RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET"):
        load_config()


def test_production_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch, **PROD_ENV)
    config = load_config("production")
    assert config["PAYMENT_MODE"] == "razorpay"
    assert config["SESSION_COOKIE_SECURE"] is True
    assert config["DEBUG"] is False


def test_production_rejects_mock_payments(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch, **PROD_ENV, PAYMENT_MODE="mock")
    with pytest.raises(ConfigError, match="PAYMENT_MODE='mock' is not allowed"):
        load_config("production")


@pytest.mark.parametrize("secret", ["change-me", "short"])
def test_production_rejects_weak_secret(monkeypatch: pytest.MonkeyPatch, secret: str) -> None:
    set_env(monkeypatch, **{**PROD_ENV, "SECRET_KEY": secret})
    with pytest.raises(ConfigError, match="at least 32 characters"):
        load_config("production")


def test_development_allows_mock_without_razorpay_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch, SECRET_KEY="dev", PAYMENT_MODE="mock")
    config = load_config("development")
    assert config["DEBUG"] is True
    assert config["SQLALCHEMY_DATABASE_URI"] == "sqlite:///market.db"


def test_razorpay_mode_requires_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch, SECRET_KEY="dev")
    with pytest.raises(ConfigError, match="RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET"):
        load_config("development")


@pytest.mark.parametrize("env_name", ["staging", "prod"])
def test_unknown_app_env_rejected(env_name: str) -> None:
    with pytest.raises(ConfigError, match="APP_ENV must be one of"):
        load_config(env_name)
