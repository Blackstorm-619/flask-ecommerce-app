"""Checkout / payment verification security tests (mock gateway)."""

from __future__ import annotations

from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from market import create_app
from market.extensions import db
from market.models import Cart, Item, Order, PaymentIntent, User
from market.payments import MockGateway, RazorpayGateway, _sign

CREATE = "/cart/create-order"
VERIFY = "/cart/verify-payment"


def add(client: FlaskClient, *item_ids: int) -> None:
    for item_id in item_ids:
        client.post(f"/cart/add/{item_id}")


def create_order(client: FlaskClient) -> dict[str, Any]:
    resp = client.post(CREATE, headers={"Accept": "application/json"})
    assert resp.status_code == 200, resp.get_json()
    return resp.get_json()


def payment_payload(order: dict[str, Any]) -> dict[str, str]:
    return {"razorpay_order_id": order["order_id"], **order["mock_payment"]}


def user_id(name: str) -> int:
    return User.query.filter_by(username=name).one().id


def owner_of(app: Flask, item_id: int) -> int | None:
    with app.app_context():
        return db.session.get(Item, item_id).owner


def count(app: Flask, model: type, **filters: Any) -> int:
    with app.app_context():
        return model.query.filter_by(**filters).count()


# ── happy path ───────────────────────────────────────


def test_checkout_transfers_items_and_creates_orders(app: Flask, alice: FlaskClient) -> None:
    add(alice, 1, 2)
    order = create_order(alice)
    assert order["mode"] == "mock"
    assert order["amount"] == (2999 + 4499) * 100  # computed server-side, in paise

    resp = alice.post(VERIFY, json=payment_payload(order))
    body = resp.get_json()

    assert resp.status_code == 200
    assert body["success"] is True
    assert sorted(body["purchased"]) == ["Mechanical Keyboard", "Wireless Earbuds"]
    assert body["unavailable"] == []
    with app.app_context():
        uid = user_id("alice")
        assert {i.owner for i in db.session.query(Item).filter(Item.id.in_([1, 2]))} == {uid}
        assert Order.query.filter_by(user_id=uid).count() == 2
        assert Cart.query.filter_by(user_id=uid).count() == 0
        intent = PaymentIntent.query.one()
        assert intent.status == "paid"
        assert intent.provider_payment_id == order["mock_payment"]["razorpay_payment_id"]


def test_wallet_is_not_debited(app: Flask, alice: FlaskClient) -> None:
    add(alice, 1)
    alice.post(VERIFY, json=payment_payload(create_order(alice)))
    with app.app_context():
        assert db.session.get(User, user_id("alice")).budget == 100_000


# ── tampering ────────────────────────────────────────


def test_items_added_after_order_creation_are_not_granted(app: Flask, alice: FlaskClient) -> None:
    """Pay for a cheap cart, then add an expensive item before verifying."""
    add(alice, 14)  # Notebook A5, ₹299
    order = create_order(alice)
    add(alice, 2)  # Mechanical Keyboard, ₹4499 — not paid for

    body = alice.post(VERIFY, json=payment_payload(order)).get_json()

    assert body["purchased"] == ["Notebook A5"]
    assert owner_of(app, 2) is None
    with app.app_context():
        assert Cart.query.filter_by(user_id=user_id("alice"), item_id=2).count() == 1


def test_client_cannot_choose_amount(alice: FlaskClient) -> None:
    add(alice, 2)
    resp = alice.post(CREATE, json={"amount": 100}, headers={"Accept": "application/json"})
    assert resp.get_json()["amount"] == 4499 * 100


def test_invalid_signature_rejected(app: Flask, alice: FlaskClient) -> None:
    add(alice, 1)
    payload = payment_payload(create_order(alice))
    payload["razorpay_signature"] = "0" * 64

    resp = alice.post(VERIFY, json=payload)

    assert resp.status_code == 400
    assert owner_of(app, 1) is None
    assert count(app, Order) == 0


def test_signature_for_other_order_rejected(alice: FlaskClient) -> None:
    add(alice, 1)
    first = create_order(alice)
    second = create_order(alice)
    payload = {"razorpay_order_id": second["order_id"], **first["mock_payment"]}
    assert alice.post(VERIFY, json=payload).status_code == 400


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"razorpay_order_id": "x", "razorpay_payment_id": "y"},  # missing signature
        {"razorpay_order_id": 1, "razorpay_payment_id": "y", "razorpay_signature": "z"},  # wrong type
        {"razorpay_order_id": "x" * 500, "razorpay_payment_id": "y", "razorpay_signature": "z"},  # too long
        {"razorpay_order_id": "x", "razorpay_payment_id": "y", "razorpay_signature": "é"},  # non-ASCII
    ],
)
def test_malformed_payload_rejected(alice: FlaskClient, payload: Any) -> None:
    if payload is None:
        resp = alice.post(VERIFY, data="not json", content_type="text/plain")
    else:
        resp = alice.post(VERIFY, json=payload)
    assert resp.status_code == 400
    assert resp.get_json() == {"error": "Invalid payment payload."}


def test_cannot_verify_another_users_order(app: Flask, alice: FlaskClient, bob: FlaskClient) -> None:
    add(alice, 1)
    order = create_order(alice)
    resp = bob.post(VERIFY, json=payment_payload(order))
    assert resp.status_code == 404
    assert owner_of(app, 1) is None


# ── idempotency & races ──────────────────────────────


def test_replayed_payment_is_idempotent(app: Flask, alice: FlaskClient) -> None:
    add(alice, 1)
    payload = payment_payload(create_order(alice))

    first = alice.post(VERIFY, json=payload).get_json()
    second = alice.post(VERIFY, json=payload).get_json()

    assert second["purchased"] == first["purchased"] == ["Wireless Earbuds"]
    assert second["order_ids"] == first["order_ids"]
    assert count(app, Order) == 1


def test_second_payment_for_paid_order_conflicts(app: Flask, alice: FlaskClient) -> None:
    add(alice, 1)
    order = create_order(alice)
    alice.post(VERIFY, json=payment_payload(order))

    gateway = MockGateway(app.config["SECRET_KEY"])
    payment_id, signature = gateway.simulate_payment(order["order_id"])
    resp = alice.post(
        VERIFY,
        json={
            "razorpay_order_id": order["order_id"],
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature,
        },
    )
    assert resp.status_code == 409
    assert count(app, Order) == 1


def test_item_sold_elsewhere_before_verify_is_reported(app: Flask, alice: FlaskClient, bob: FlaskClient) -> None:
    add(alice, 1, 2)
    alice_order = create_order(alice)
    add(bob, 2)
    bob.post(VERIFY, json=payment_payload(create_order(bob)))  # bob wins item 2

    body = alice.post(VERIFY, json=payment_payload(alice_order)).get_json()

    assert body["purchased"] == ["Wireless Earbuds"]
    assert body["unavailable"] == ["Mechanical Keyboard"]
    with app.app_context():
        assert owner_of(app, 2) == user_id("bob")
    assert count(app, Order, item_id=2) == 1


# ── create-order edge cases ──────────────────────────


def test_empty_cart_rejected(app: Flask, alice: FlaskClient) -> None:
    resp = alice.post(CREATE, headers={"Accept": "application/json"})
    assert resp.status_code == 400
    assert count(app, PaymentIntent) == 0


def test_anonymous_json_request_gets_401(app: Flask) -> None:
    resp = app.test_client().post(CREATE, headers={"Accept": "application/json"})
    assert resp.status_code == 401
    assert resp.get_json() == {"error": "Authentication required."}


def test_csrf_enforced_on_checkout_endpoints() -> None:
    app = create_app("testing", {"WTF_CSRF_ENABLED": True})
    with app.app_context():
        db.create_all()
    client = app.test_client()
    for url in (CREATE, VERIFY):
        resp = client.post(url, json={}, headers={"Accept": "application/json"})
        assert resp.status_code == 400
        assert "session expired" in resp.get_json()["error"].lower()


# ── gateway unit tests ───────────────────────────────


def test_razorpay_signature_verification_matches_razorpay_scheme() -> None:
    gateway = RazorpayGateway("rzp_test_key", "topsecret")
    good = _sign("topsecret", "order_ABC", "pay_XYZ")
    assert gateway.verify_signature("order_ABC", "pay_XYZ", good)
    assert not gateway.verify_signature("order_ABC", "pay_XYZ", good[:-1] + "0")
    assert not gateway.verify_signature("order_ABC", "pay_OTHER", good)
    assert not gateway.verify_signature("order_ABC", "pay_XYZ", "é")
