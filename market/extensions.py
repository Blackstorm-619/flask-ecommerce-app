"""Flask extension instances, created unbound and initialised in ``create_app``.

Keeping them here (rather than in ``market/__init__.py``) lets models, forms
and routes import them without circular imports.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from flask_bcrypt import Bcrypt
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Deterministic constraint names so Alembic can alter/drop them later
# (required for SQLite batch migrations).
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Typed SQLAlchemy 2.0 declarative base shared by all models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


db = SQLAlchemy(model_class=Base)

# ``db.Model`` is created dynamically, so type checkers can't see it. Give them
# an equivalent static base (declarative Base + Flask-SQLAlchemy's ``query``).
if TYPE_CHECKING:
    from flask_sqlalchemy.model import Model as _FlaskModel

    class BaseModel(Base, _FlaskModel):
        """Static stand-in for ``db.Model`` used only during type checking."""

else:
    BaseModel = db.Model

migrate = Migrate(render_as_batch=True)
bcrypt = Bcrypt()
csrf = CSRFProtect()
login_manager = LoginManager()
login_manager.login_view = "main.login_page"
login_manager.login_message_category = "info"
