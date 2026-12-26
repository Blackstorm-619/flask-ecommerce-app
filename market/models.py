"""SQLAlchemy models (typed, SQLAlchemy 2.0 style).

Money model: every :class:`Item` is unique (one physical unit) and is either
available (``owner is None``) or owned by exactly one user. Purchases go
through checkout, which records one :class:`Order` per item. ``User.budget``
is a display-only wallet balance and is never debited or credited.
"""

from __future__ import annotations

import datetime as dt
from typing import ClassVar, TypedDict

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from market.extensions import BaseModel, bcrypt, db, login_manager

DEFAULT_WALLET_BALANCE = 100_000  # INR, display only


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def format_inr(amount: int) -> str:
    """Format an integer rupee amount with Indian digit grouping (₹12,34,567)."""
    sign = "-" if amount < 0 else ""
    digits = str(abs(amount))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups) + "," + tail
    return f"{sign}₹{digits}"


def load_user(user_id: str) -> User | None:
    """Flask-Login hook: return the user for a session id, or ``None``."""
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


# Registered with a call (not a decorator) because Flask-Login is untyped.
login_manager.user_loader(load_user)


class User(BaseModel):
    """A shopper. Owns items, has a cart, orders and reviews.

    Implements the Flask-Login user interface directly (instead of inheriting
    the untyped ``UserMixin``, which would hide these columns' types).
    """

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(30), unique=True)
    email_address: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(60))
    budget: Mapped[int] = mapped_column(Integer, default=DEFAULT_WALLET_BALANCE)

    items: Mapped[list[Item]] = relationship(back_populates="owned_user")
    reviews: Mapped[list[Review]] = relationship(back_populates="reviewer")
    orders: Mapped[list[Order]] = relationship(back_populates="buyer")
    cart_entries: Mapped[list[Cart]] = relationship(back_populates="user", cascade="all, delete-orphan")

    # ── Flask-Login user interface ──
    is_authenticated: ClassVar[bool] = True
    is_active: ClassVar[bool] = True
    is_anonymous: ClassVar[bool] = False

    def get_id(self) -> str:
        """Return the id Flask-Login stores in the session."""
        return str(self.id)

    @property
    def prettier_budget(self) -> str:
        """Wallet balance formatted for display, e.g. ``₹1,00,000``."""
        return format_inr(self.budget)

    @property
    def password(self) -> str:
        """Write-only: reading the plain-text password is not possible."""
        raise AttributeError("password is write-only; use check_password_correction()")

    @password.setter
    def password(self, plain_text_password: str) -> None:
        self.password_hash = bcrypt.generate_password_hash(plain_text_password).decode("utf-8")

    def check_password_correction(self, attempted_password: str) -> bool:
        """Return True if ``attempted_password`` matches the stored hash."""
        return bool(bcrypt.check_password_hash(self.password_hash, attempted_password))

    def can_relist(self, item_obj: Item) -> bool:
        """Return True if this user currently owns ``item_obj``."""
        return item_obj.owner == self.id


class Item(BaseModel):
    """A unique product. ``owner`` is the owning user's id, or None if for sale."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(30), unique=True)
    price: Mapped[int] = mapped_column(Integer)  # INR
    barcode: Mapped[str] = mapped_column(String(12), unique=True)
    description: Mapped[str] = mapped_column(String(1024))
    owner: Mapped[int | None] = mapped_column(Integer, ForeignKey("user.id"), index=True)

    owned_user: Mapped[User | None] = relationship(back_populates="items")
    images: Mapped[list[ProductImage]] = relationship(back_populates="item", cascade="all, delete-orphan")
    reviews: Mapped[list[Review]] = relationship(back_populates="item", cascade="all, delete-orphan")
    orders: Mapped[list[Order]] = relationship(back_populates="item")
    cart_entries: Mapped[list[Cart]] = relationship(back_populates="item", cascade="all, delete-orphan")

    @property
    def is_available(self) -> bool:
        """True while nobody owns the item."""
        return self.owner is None

    def __repr__(self) -> str:
        return f"<Item {self.name!r}>"


class ProductImage(BaseModel):
    """An image URL shown in an item's gallery."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(Integer, ForeignKey("item.id"))
    image_url: Mapped[str] = mapped_column(String(200))

    item: Mapped[Item] = relationship(back_populates="images")


class Review(BaseModel):
    """A 1-5 star review; one per (user, item), only for purchased items."""

    __table_args__ = (UniqueConstraint("user_id", "item_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("user.id"))
    item_id: Mapped[int] = mapped_column(Integer, ForeignKey("item.id"))
    rating: Mapped[int] = mapped_column(Integer)  # 1-5
    comment: Mapped[str] = mapped_column(String(500))
    date_posted: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), default=_utcnow)

    reviewer: Mapped[User] = relationship(back_populates="reviews")
    item: Mapped[Item] = relationship(back_populates="reviews")


class Order(BaseModel):
    """One purchased item. ``total_price`` is the price paid, in INR."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("user.id"), index=True)
    item_id: Mapped[int] = mapped_column(Integer, ForeignKey("item.id"))
    total_price: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="Pending")
    date_ordered: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), default=_utcnow)
    payment_intent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("payment_intent.id"), index=True)

    buyer: Mapped[User] = relationship(back_populates="orders")
    item: Mapped[Item] = relationship(back_populates="orders")
    payment_intent: Mapped[PaymentIntent | None] = relationship(back_populates="orders")


class SnapshotItem(TypedDict):
    """One line of a :attr:`PaymentIntent.items_snapshot` (price in INR)."""

    id: int
    name: str
    price: int


class PaymentIntent(BaseModel):
    """A checkout attempt, created before the customer pays.

    The amount and the exact items being paid for are fixed here, server-side,
    when the provider order is created. Verification only ever fulfils this
    snapshot, so changing the cart after paying cannot change what is bought.
    """

    STATUS_CREATED: ClassVar[str] = "created"
    STATUS_PAID: ClassVar[str] = "paid"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("user.id"), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    provider_order_id: Mapped[str] = mapped_column(String(64), unique=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    amount_paise: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    items_snapshot: Mapped[list[SnapshotItem]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default=STATUS_CREATED)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    paid_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))

    orders: Mapped[list[Order]] = relationship(back_populates="payment_intent")


class Cart(BaseModel):
    """An item a user intends to buy. Items are unique, so there is no quantity."""

    __table_args__ = (UniqueConstraint("user_id", "item_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("user.id"), index=True)
    item_id: Mapped[int] = mapped_column(Integer, ForeignKey("item.id"))

    user: Mapped[User] = relationship(back_populates="cart_entries")
    item: Mapped[Item] = relationship(back_populates="cart_entries")
