"""Payment gateways.

``RazorpayGateway`` talks to Razorpay. ``MockGateway`` is an offline stand-in
for local demos and tests; config validation (see ``market.config``) makes
sure it can never be enabled in production.

Both gateways sign ``"<order_id>|<payment_id>"`` with HMAC-SHA256, which is
exactly how Razorpay signs a successful Checkout payment.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from typing import Protocol

import razorpay
from flask import current_app

CURRENCY = "INR"


class PaymentError(RuntimeError):
    """The payment provider could not be reached or rejected the request."""


@dataclass(frozen=True)
class GatewayOrder:
    """An order created at the payment provider."""

    id: str
    amount_paise: int
    currency: str = CURRENCY


class PaymentGateway(Protocol):
    """Interface every payment provider implements."""

    name: str
    public_key: str | None

    def create_order(self, amount_paise: int, receipt: str) -> GatewayOrder:
        """Create a provider-side order for ``amount_paise`` (amount fixed server-side)."""
        ...

    def verify_signature(self, order_id: str, payment_id: str, signature: str) -> bool:
        """Return True if ``signature`` proves ``payment_id`` paid ``order_id``."""
        ...


def _sign(secret: str, order_id: str, payment_id: str) -> str:
    message = f"{order_id}|{payment_id}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def _signature_matches(secret: str, order_id: str, payment_id: str, signature: object) -> bool:
    if not isinstance(signature, str):
        return False
    # Constant-time comparison so the signature can't be guessed byte by byte.
    # Compare bytes: compare_digest raises TypeError on non-ASCII str input.
    expected = _sign(secret, order_id, payment_id).encode()
    return hmac.compare_digest(expected, signature.encode("utf-8", "surrogatepass"))


class RazorpayGateway:
    """Real payments via Razorpay Orders + Checkout."""

    name = "razorpay"

    def __init__(self, key_id: str, key_secret: str) -> None:
        self.public_key: str | None = key_id
        self._secret = key_secret
        self._client = razorpay.Client(auth=(key_id, key_secret))

    def create_order(self, amount_paise: int, receipt: str) -> GatewayOrder:
        """Create a Razorpay order; raise :class:`PaymentError` on any provider failure."""
        try:
            order = self._client.order.create(
                {"amount": amount_paise, "currency": CURRENCY, "receipt": receipt, "payment_capture": 1}
            )
        except Exception as exc:  # SDK raises several unrelated exception types
            raise PaymentError("Could not create Razorpay order") from exc
        if order.get("amount") != amount_paise:
            raise PaymentError("Razorpay order amount does not match the requested amount")
        return GatewayOrder(id=order["id"], amount_paise=amount_paise, currency=order.get("currency", CURRENCY))

    def verify_signature(self, order_id: str, payment_id: str, signature: str) -> bool:
        """Check Razorpay's HMAC-SHA256 checkout signature."""
        return _signature_matches(self._secret, order_id, payment_id, signature)


class MockGateway:
    """Offline gateway for development and tests. Never used in production."""

    name = "mock"
    public_key: str | None = None

    def __init__(self, secret: str) -> None:
        self._secret = secret

    def create_order(self, amount_paise: int, receipt: str) -> GatewayOrder:
        """Return a fake order id; nothing leaves the process."""
        return GatewayOrder(id=f"mock_order_{secrets.token_hex(8)}", amount_paise=amount_paise)

    def verify_signature(self, order_id: str, payment_id: str, signature: str) -> bool:
        """Check a signature produced by :meth:`simulate_payment`."""
        return _signature_matches(self._secret, order_id, payment_id, signature)

    def simulate_payment(self, order_id: str) -> tuple[str, str]:
        """Return ``(payment_id, signature)`` as Razorpay Checkout would after a payment."""
        payment_id = f"mock_pay_{secrets.token_hex(8)}"
        return payment_id, _sign(self._secret, order_id, payment_id)


def get_gateway() -> RazorpayGateway | MockGateway:
    """Return the gateway selected by the current app's ``PAYMENT_MODE``."""
    config = current_app.config
    if config["PAYMENT_MODE"] == "mock":
        return MockGateway(secret=config["SECRET_KEY"])
    return RazorpayGateway(config["RAZORPAY_KEY_ID"], config["RAZORPAY_KEY_SECRET"])
