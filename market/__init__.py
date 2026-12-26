"""AP Market Flask application package.

Use :func:`create_app` to build an app instance; there is no module-level
``app`` so that tests and CLI commands can choose their own configuration.
"""

from __future__ import annotations

import logging
from typing import Any

from dotenv import load_dotenv
from flask import Flask

from market.config import load_config
from market.extensions import bcrypt, csrf, db, login_manager, migrate

__version__ = "1.0.0"


def create_app(env_name: str | None = None, overrides: dict[str, Any] | None = None) -> Flask:
    """Create and configure the Flask application.

    Args:
        env_name: ``development``, ``testing`` or ``production``. Defaults to
            the ``APP_ENV`` environment variable (and to ``production`` if
            that is unset).
        overrides: Extra config values applied after validation (tests only).

    Raises:
        market.config.ConfigError: if required configuration is missing.

    """
    load_dotenv()

    app = Flask(__name__)
    app.config.from_mapping(load_config(env_name))
    if overrides:
        app.config.update(overrides)

    db.init_app(app)
    migrate.init_app(app, db)
    bcrypt.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    # Imported here so models register with SQLAlchemy and routes bind to
    # this app without import-time side effects.
    from market import models  # noqa: F401
    from market.api import bp as api_bp
    from market.cli import register_cli
    from market.errors import register_error_handlers
    from market.routes import bp as main_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp)
    register_error_handlers(app)
    register_cli(app)

    # Flask's default handler logs to stderr; show INFO and above outside tests.
    app.logger.setLevel(logging.DEBUG if app.debug else logging.INFO)

    return app
