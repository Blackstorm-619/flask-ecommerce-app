"""Typed wrappers around Flask-Login (which ships without type hints)."""

from __future__ import annotations

from collections.abc import Callable
from typing import ParamSpec, TypeVar, cast

from flask_login import login_required as _login_required

P = ParamSpec("P")
R = TypeVar("R")


def login_required(view: Callable[P, R]) -> Callable[P, R]:
    """Flask-Login's ``login_required`` with the view's signature preserved."""
    return cast(Callable[P, R], _login_required(view))
