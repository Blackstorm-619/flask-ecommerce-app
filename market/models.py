"""SQLAlchemy models.

Money model: every :class:`Item` is unique (one physical unit) and is either
available (``owner is None``) or owned by exactly one user. Purchases go
through checkout, which records one :class:`Order` per item. ``User.budget``
is a display-only wallet balance and is never debited by checkout.
"""

from __future__ import annotations

import datetime as dt

from flask_login import UserMixin

from market.extensions import bcrypt, db, login_manager

DEFAULT_WALLET_BALANCE = 100_000  # INR, display only


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def format_inr(amount: int) -> str:
    """Format an integer rupee amount with Indian digit grouping (₹12,34,567)."""
    sign = "-" if amount < 0 else ""
    digits = str(abs(amount))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups) + "," + tail
    return f"{sign}₹{digits}"


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    """Flask-Login hook: return the user for a session id, or ``None``."""
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


class User(db.Model, UserMixin):
    id = db.Column(db.Integer(), primary_key=True)
    username = db.Column(db.String(length=30), nullable=False, unique=True)
    email_address = db.Column(db.String(length=50), nullable=False, unique=True)
    password_hash = db.Column(db.String(length=60), nullable=False)
    budget = db.Column(db.Integer(), nullable=False, default=DEFAULT_WALLET_BALANCE)

    items = db.relationship("Item", backref="owned_user", lazy=True)
    reviews = db.relationship("Review", backref="reviewer", lazy=True)
    orders = db.relationship("Order", backref="buyer", lazy=True)
    cart_entries = db.relationship(
        "Cart", backref="user", lazy=True, cascade="all, delete-orphan"
    )

    @property
    def prettier_budget(self) -> str:
        """Wallet balance formatted for display, e.g. ``₹1,00,000``."""
        return format_inr(self.budget)

    @property
    def password(self) -> str:
        raise AttributeError("password is write-only; use check_password_correction()")

    @password.setter
    def password(self, plain_text_password: str) -> None:
        self.password_hash = bcrypt.generate_password_hash(plain_text_password).decode("utf-8")

    def check_password_correction(self, attempted_password: str) -> bool:
        """Return True if ``attempted_password`` matches the stored hash."""
        return bcrypt.check_password_hash(self.password_hash, attempted_password)

    def can_relist(self, item_obj: Item) -> bool:
        """Return True if this user currently owns ``item_obj``."""
        return item_obj.owner == self.id


class Item(db.Model):
    id = db.Column(db.Integer(), primary_key=True)
    name = db.Column(db.String(length=30), nullable=False, unique=True)
    price = db.Column(db.Integer(), nullable=False)  # INR
    barcode = db.Column(db.String(length=12), nullable=False, unique=True)
    description = db.Column(db.String(length=1024), nullable=False)
    owner = db.Column(db.Integer(), db.ForeignKey("user.id"), index=True)

    images = db.relationship("ProductImage", backref="item", lazy=True, cascade="all, delete-orphan")
    reviews = db.relationship("Review", backref="item", lazy=True, cascade="all, delete-orphan")
    orders = db.relationship("Order", backref="item", lazy=True)
    cart_entries = db.relationship("Cart", backref="item", lazy=True, cascade="all, delete-orphan")

    @property
    def is_available(self) -> bool:
        return self.owner is None

    def __repr__(self) -> str:
        return f"<Item {self.name!r}>"


class ProductImage(db.Model):
    id = db.Column(db.Integer(), primary_key=True)
    item_id = db.Column(db.Integer(), db.ForeignKey("item.id"), nullable=False)
    image_url = db.Column(db.String(length=200), nullable=False)


class Review(db.Model):
    __table_args__ = (db.UniqueConstraint("user_id", "item_id"),)

    id = db.Column(db.Integer(), primary_key=True)
    user_id = db.Column(db.Integer(), db.ForeignKey("user.id"), nullable=False)
    item_id = db.Column(db.Integer(), db.ForeignKey("item.id"), nullable=False)
    rating = db.Column(db.Integer(), nullable=False)  # 1-5
    comment = db.Column(db.String(length=500), nullable=False)
    date_posted = db.Column(db.DateTime(timezone=True), default=_utcnow)


class Order(db.Model):
    """One purchased item. ``total_price`` is the price paid, in INR."""

    id = db.Column(db.Integer(), primary_key=True)
    user_id = db.Column(db.Integer(), db.ForeignKey("user.id"), nullable=False, index=True)
    item_id = db.Column(db.Integer(), db.ForeignKey("item.id"), nullable=False)
    total_price = db.Column(db.Integer(), nullable=False, default=0)
    status = db.Column(db.String(length=20), nullable=False, default="Pending")
    date_ordered = db.Column(db.DateTime(timezone=True), default=_utcnow)
    payment_intent_id = db.Column(db.Integer(), db.ForeignKey("payment_intent.id"), index=True)


class PaymentIntent(db.Model):
    """A checkout attempt, created before the customer pays.

    The amount and the exact items being paid for are fixed here, server-side,
    when the provider order is created. Verification only ever fulfils this
    snapshot, so changing the cart after paying cannot change what is bought.
    """

    STATUS_CREATED = "created"
    STATUS_PAID = "paid"

    id = db.Column(db.Integer(), primary_key=True)
    user_id = db.Column(db.Integer(), db.ForeignKey("user.id"), nullable=False, index=True)
    provider = db.Column(db.String(length=20), nullable=False)
    provider_order_id = db.Column(db.String(length=64), nullable=False, unique=True)
    provider_payment_id = db.Column(db.String(length=64), unique=True)
    amount_paise = db.Column(db.Integer(), nullable=False)
    currency = db.Column(db.String(length=3), nullable=False, default="INR")
    # [{"id": int, "name": str, "price": int}, ...] — prices in INR at checkout time
    items_snapshot = db.Column(db.JSON(), nullable=False)
    status = db.Column(db.String(length=20), nullable=False, default=STATUS_CREATED)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    paid_at = db.Column(db.DateTime(timezone=True))

    orders = db.relationship("Order", backref="payment_intent", lazy=True)


class Cart(db.Model):
    """An item a user intends to buy. Items are unique, so there is no quantity."""

    __table_args__ = (db.UniqueConstraint("user_id", "item_id"),)

    id = db.Column(db.Integer(), primary_key=True)
    user_id = db.Column(db.Integer(), db.ForeignKey("user.id"), nullable=False, index=True)
    item_id = db.Column(db.Integer(), db.ForeignKey("item.id"), nullable=False)
