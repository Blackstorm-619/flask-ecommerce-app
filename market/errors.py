"""Application-wide error handlers.

API routes (``/api/...``) and JSON clients (``Accept: application/json`` or a
JSON request body) get a ``{"error": ...}`` body; browsers get the themed
``error.html`` page. Stack traces are logged, never shown to users.
"""

from __future__ import annotations

from flask import Flask, flash, jsonify, redirect, render_template, request
from flask.typing import ResponseReturnValue
from flask_login.utils import login_url
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

from market.extensions import db, login_manager


def _wants_json() -> bool:
    """Return True for API routes and for clients that ask for JSON."""
    if request.path.startswith("/api/"):
        return True
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return request.is_json or best == "application/json"


def _render(status: int, title: str, message: str, code: str | None = None) -> ResponseReturnValue:
    if _wants_json():
        body = {"error": message} if code is None else {"error": message, "code": code}
        return jsonify(body), status
    return render_template("error.html", status=status, title=title, message=message), status


def register_error_handlers(app: Flask) -> None:
    """Attach error handlers to ``app``."""

    def handle_unauthorized() -> ResponseReturnValue:
        # fetch() callers need a 401 they can act on, not a redirect to HTML.
        if _wants_json():
            return jsonify({"error": "Authentication required."}), 401
        flash(login_manager.login_message, login_manager.login_message_category)
        return redirect(login_url(login_manager.login_view, next_url=request.url))

    # Registered with a call (not a decorator) because Flask-Login is untyped.
    login_manager.unauthorized_handler(handle_unauthorized)

    @app.errorhandler(CSRFError)
    def handle_csrf_error(exc: CSRFError) -> ResponseReturnValue:
        app.logger.warning("CSRF validation failed on %s: %s", request.path, exc.description)
        return _render(
            400, "Session expired", "Your session expired or the form was invalid. Please try again.", code="csrf"
        )

    @app.errorhandler(HTTPException)
    def handle_http_error(exc: HTTPException) -> ResponseReturnValue:
        status = exc.code or 500
        return _render(status, exc.name, exc.description or exc.name)

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception) -> ResponseReturnValue:
        # Undo any half-finished transaction so the session is usable again.
        db.session.rollback()
        app.logger.exception("Unhandled error on %s %s", request.method, request.path)
        if app.debug or app.testing:
            raise exc
        return _render(500, "Internal Server Error", "Something went wrong on our side. Please try again.")
