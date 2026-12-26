"""Checkout: turn a user's cart into a paid order, safely.

Flow::

    start_checkout(user)            -> PaymentIntent (amount + item snapshot fixed)
    <customer pays at the provider>
    complete_checkout(user, ...)    -> CheckoutResult (items transferred, Orders created)

Guarantees:
  * The amount charged is computed server-side from current prices and stored
    with the provider order; the client never supplies it.
  * Only items in the intent's snapshot are fulfilled; editing the cart after
    paying has no effect.
  * Completion is idempotent: replaying the same payment returns the original
    result and creates nothing new (atomic ``created -> paid`` transition).
  * Each item is claimed with a conditional UPDATE, so two buyers can never both
    receive the same unique item. Items lost to a race are reported and logged
    for a manual refund.
  * The display-only wallet (``User.budget``) is never debited.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any, cast

from flask import current_app
from sqlalchemy import CursorResult, Update, update

from market.extensions import db
from market.models import Cart, Item, Order, PaymentIntent, User
from market.payments import MockGateway, PaymentError, get_gateway


class CheckoutError(Exception):
    """A checkout request that cannot be completed. ``status`` is an HTTP code."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def _execute_update(statement: Update) -> int:
    """Execute an UPDATE in the current session and return the matched row count."""
    result = cast(CursorResult[Any], db.session.execute(statement))
    return result.rowcount


@dataclass
class CheckoutResult:
    """Outcome of :func:`complete_checkout` (item names and created order ids)."""

    purchased: list[str] = field(default_factory=list)
    unavailable: list[str] = field(default_factory=list)
    order_ids: list[int] = field(default_factory=list)
    already_processed: bool = False

    def to_json(self) -> dict[str, Any]:
        """Return the public JSON shape shared by the web and API endpoints."""
        return {
            "success": True,
            "purchased": self.purchased,
            "unavailable": self.unavailable,
            "order_ids": self.order_ids,
        }


@dataclass(frozen=True)
class PaymentConfirmation:
    """Validated fields returned by Razorpay Checkout (or the mock gateway)."""

    order_id: str
    payment_id: str
    signature: str


# Provider ids are short ASCII tokens (e.g. order_Nx1..., pay_Nx1..., hex sig).
_PAYMENT_FIELD_RE = re.compile(r"^[A-Za-z0-9_]{1,128}$")
_PAYMENT_FIELDS = ("razorpay_order_id", "razorpay_payment_id", "razorpay_signature")


def parse_payment_confirmation(data: object) -> PaymentConfirmation | None:
    """Validate a verify-payment JSON body; return None if it is malformed."""
    if not isinstance(data, dict):
        return None
    values = [data.get(name) for name in _PAYMENT_FIELDS]
    if not all(isinstance(v, str) and _PAYMENT_FIELD_RE.fullmatch(v) for v in values):
        return None
    order_id, payment_id, signature = cast(list[str], values)
    return PaymentConfirmation(order_id, payment_id, signature)


def checkout_client_payload(intent: PaymentIntent, user: User) -> dict[str, Any]:
    """Return what the browser needs to open the payment window for ``intent``."""
    gateway = get_gateway()
    payload: dict[str, Any] = {
        "mode": gateway.name,
        "order_id": intent.provider_order_id,
        "amount": intent.amount_paise,
        "currency": intent.currency,
        "key": gateway.public_key,
        "name": user.username,
        "email": user.email_address,
    }
    if isinstance(gateway, MockGateway):
        # Dev/test only (config refuses mock mode in production): hand back what
        # Razorpay Checkout would return after a successful payment.
        payment_id, signature = gateway.simulate_payment(intent.provider_order_id)
        payload["mock_payment"] = {"razorpay_payment_id": payment_id, "razorpay_signature": signature}
    return payload


def start_checkout(user: User, item_ids: Collection[int] | None = None) -> PaymentIntent:
    """Create a provider order for the user's available cart items.

    With ``item_ids`` ("Buy now"), only those cart entries are charged; the rest
    of the cart is left alone. Stale cart entries (items bought by someone
    else) are removed.

    Raises:
        CheckoutError: if the cart has nothing purchasable or the provider fails.

    """
    query = Cart.query.filter_by(user_id=user.id)
    if item_ids is not None:
        query = query.filter(Cart.item_id.in_(list(item_ids)))
    entries = query.all()
    if item_ids is not None and {e.item_id for e in entries} != set(item_ids):
        raise CheckoutError("That item isn't in your cart.")
    if not entries:
        raise CheckoutError("Your cart is empty.")

    available = [e.item for e in entries if e.item.is_available]
    for entry in entries:
        if not entry.item.is_available:
            db.session.delete(entry)
    if not available:
        db.session.commit()
        raise CheckoutError(
            "None of the items in your cart are available any more."
            if item_ids is None
            else "Someone else has just collected that item."
        )

    snapshot = [{"id": i.id, "name": i.name, "price": i.price} for i in sorted(available, key=lambda i: i.id)]
    amount_paise = sum(i["price"] for i in snapshot) * 100

    gateway = get_gateway()
    try:
        provider_order = gateway.create_order(amount_paise, receipt=f"user-{user.id}")
    except PaymentError as exc:
        db.session.rollback()
        current_app.logger.exception("Payment provider error creating order for user %s", user.id)
        raise CheckoutError("Payment provider is unavailable. Please try again.", status=502) from exc

    intent = PaymentIntent(
        user_id=user.id,
        provider=gateway.name,
        provider_order_id=provider_order.id,
        amount_paise=provider_order.amount_paise,
        currency=provider_order.currency,
        items_snapshot=snapshot,
    )
    db.session.add(intent)
    db.session.commit()
    current_app.logger.info(
        "Checkout started: intent=%s user=%s amount_paise=%s items=%s",
        intent.id,
        user.id,
        amount_paise,
        [i["id"] for i in snapshot],
    )
    return intent


def _result_from_intent(intent: PaymentIntent) -> CheckoutResult:
    fulfilled_ids = {o.item_id for o in intent.orders}
    return CheckoutResult(
        purchased=[i["name"] for i in intent.items_snapshot if i["id"] in fulfilled_ids],
        unavailable=[i["name"] for i in intent.items_snapshot if i["id"] not in fulfilled_ids],
        order_ids=sorted(o.id for o in intent.orders),
        already_processed=True,
    )


def complete_checkout(user: User, order_id: str, payment_id: str, signature: str) -> CheckoutResult:
    """Verify a provider payment and transfer the snapshot items to ``user``.

    Raises:
        CheckoutError: 404 unknown order, 400 bad signature, 409 if the order was
            already paid with a different payment.

    """
    intent = PaymentIntent.query.filter_by(provider_order_id=order_id, user_id=user.id).first()
    if intent is None:
        raise CheckoutError("Unknown order.", status=404)

    if not get_gateway().verify_signature(order_id, payment_id, signature):
        current_app.logger.warning("Invalid payment signature: intent=%s user=%s", intent.id, user.id)
        raise CheckoutError("Payment signature is invalid.")

    if intent.status == PaymentIntent.STATUS_PAID:
        if intent.provider_payment_id != payment_id:
            raise CheckoutError("This order has already been paid.", status=409)
        return _result_from_intent(intent)

    try:
        # Atomic created -> paid transition: exactly one request wins.
        claimed = _execute_update(
            update(PaymentIntent)
            .where(PaymentIntent.id == intent.id, PaymentIntent.status == PaymentIntent.STATUS_CREATED)
            .values(
                status=PaymentIntent.STATUS_PAID,
                provider_payment_id=payment_id,
                paid_at=dt.datetime.now(dt.UTC),
            )
        )
        if claimed != 1:
            db.session.rollback()
            db.session.refresh(intent)
            if intent.provider_payment_id != payment_id:
                raise CheckoutError("This order has already been paid.", status=409)
            return _result_from_intent(intent)

        result = CheckoutResult()
        new_orders: list[Order] = []
        snapshot_ids = [i["id"] for i in intent.items_snapshot]
        for snap in intent.items_snapshot:
            transferred = _execute_update(
                update(Item).where(Item.id == snap["id"], Item.owner.is_(None)).values(owner=user.id)
            )
            if transferred == 1:
                order = Order(
                    user_id=user.id,
                    item_id=snap["id"],
                    total_price=snap["price"],
                    status="Completed",
                    payment_intent_id=intent.id,
                )
                db.session.add(order)
                new_orders.append(order)
                result.purchased.append(snap["name"])
            else:
                result.unavailable.append(snap["name"])

        Cart.query.filter(Cart.user_id == user.id, Cart.item_id.in_(snapshot_ids)).delete(synchronize_session=False)
        db.session.flush()
        result.order_ids = [o.id for o in new_orders]
        db.session.commit()
    except CheckoutError:
        raise
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Checkout fulfilment failed: intent=%s", intent.id)
        raise

    current_app.logger.info(
        "Checkout completed: intent=%s payment=%s purchased=%s", intent.id, payment_id, result.purchased
    )
    if result.unavailable:
        current_app.logger.warning(
            "REFUND NEEDED: intent=%s payment=%s paid for unavailable items %s",
            intent.id,
            payment_id,
            result.unavailable,
        )
    return result
