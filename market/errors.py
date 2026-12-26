"""Application-wide error handlers.

JSON clients (``Accept: application/json`` or a JSON request body) get a
``{"error": ...}`` body; browsers get the themed ``error.html`` page. Stack
traces are logged, never shown to users.
"""

from __future__ import annotations

from flask import Flask, jsonify, render_template, request
from flask.typing import ResponseReturnValue
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException, InternalServerError

from market.extensions import db


def _wants_json() -> bool:
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return request.is_json or best == "application/json"


def _render(status: int, title: str, message: str) -> ResponseReturnValue:
    if _wants_json():
        return jsonify({"error": message}), status
    return render_template("error.html", status=status, title=title, message=message), status


def register_error_handlers(app: Flask) -> None:
    """Attach error handlers to ``app``."""

    @app.errorhandler(CSRFError)
    def handle_csrf_error(exc: CSRFError) -> ResponseReturnValue:
        app.logger.warning("CSRF validation failed on %s: %s", request.path, exc.description)
        return _render(400, "Session expired", "Your session expired or the form was invalid. Please try again.")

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
        return _render(500, InternalServerError.name, "Something went wrong on our side. Please try again.")
