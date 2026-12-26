"""Shared pytest fixtures: an isolated app + in-memory DB per test."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from flask import Flask
from flask.testing import FlaskClient

from market import create_app
from market.cli import seed_items
from market.extensions import db
from market.models import User

PASSWORD = "secret123"


@pytest.fixture
def app() -> Iterator[Flask]:
    """A fresh app with a seeded in-memory DB.

    No app context is left pushed while the test runs: Flask reuses an active
    context for test-client requests, which would share ``flask.g`` (and the
    cached Flask-Login user) between different clients. Tests that touch the DB
    directly open ``with app.app_context():`` around those checks.
    """
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        seed_items()
        for name in ("alice", "bob"):
            db.session.add(User(username=name, email_address=f"{name}@example.com", password=PASSWORD))
        db.session.commit()
    yield app
    with app.app_context():
        db.drop_all()


@pytest.fixture
def login(app: Flask) -> Callable[[str], FlaskClient]:
    """Return a factory producing a test client logged in as ``username``."""

    def _login(username: str) -> FlaskClient:
        client = app.test_client()
        resp = client.post("/login", data={"username": username, "password": PASSWORD})
        assert resp.status_code == 302, "login failed"
        return client

    return _login


@pytest.fixture
def alice(login: Callable[[str], FlaskClient]) -> FlaskClient:
    return login("alice")


@pytest.fixture
def bob(login: Callable[[str], FlaskClient]) -> FlaskClient:
    return login("bob")
