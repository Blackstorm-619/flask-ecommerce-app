"""Tests for the JSON API at /api/v1."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from market import create_app
from market.extensions import db
from market.models import Cart, Item, Order, PaymentIntent, User

API = "/api/v1"
PASSWORD = "secret123"  # matches conftest's seeded users


def api_login(client: FlaskClient, username: str, password: str = PASSWORD) -> Any:
    return client.post(f"{API}/auth/login", json={"username": username, "password": password})


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    return app.test_client()


@pytest.fixture
def alice_api(app: Flask) -> FlaskClient:
    c = app.test_client()
    assert api_login(c, "alice").status_code == 200
    return c


def first_item_id(app: Flask) -> int:
    with app.app_context():
        return db.session.execute(db.select(Item.id).order_by(Item.id)).scalars().first() or 0


# ── health, csrf, errors ─────────────────────────────


def test_health_ok(client: FlaskClient) -> None:
    resp = client.get(f"{API}/health")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["version"]
    assert "payment" not in str(body).lower()


def test_unknown_api_route_is_json_404(client: FlaskClient) -> None:
    resp = client.get(f"{API}/nope")
    assert resp.status_code == 404
    assert resp.is_json


def test_csrf_endpoint_returns_token(client: FlaskClient) -> None:
    assert client.get(f"{API}/csrf").get_json()["csrf_token"]


@pytest.fixture
def csrf_app() -> Iterator[Flask]:
    app = create_app("testing", {"WTF_CSRF_ENABLED": True})
    with app.app_context():
        db.create_all()
        db.session.add(User(username="carol", email_address="carol@example.com", password=PASSWORD))
        db.session.commit()
    yield app
    with app.app_context():
        db.drop_all()


def test_csrf_required_for_state_changes(csrf_app: Flask) -> None:
    c = csrf_app.test_client()
    resp = api_login(c, "carol")
    assert resp.status_code == 400
    assert resp.is_json

    token = c.get(f"{API}/csrf").get_json()["csrf_token"]
    resp = c.post(f"{API}/auth/login", json={"username": "carol", "password": PASSWORD}, headers={"X-CSRFToken": token})
    assert resp.status_code == 200


# ── auth ─────────────────────────────────────────────


def test_me_anonymous(client: FlaskClient) -> None:
    assert client.get(f"{API}/auth/me").get_json() == {"user": None}


def test_login_logout_roundtrip(client: FlaskClient) -> None:
    resp = api_login(client, "alice")
    assert resp.status_code == 200
    user = resp.get_json()["user"]
    assert user["username"] == "alice"
    assert "password" not in str(user)
    assert client.get(f"{API}/auth/me").get_json()["user"]["username"] == "alice"

    assert client.post(f"{API}/auth/logout").status_code == 200
    assert client.get(f"{API}/auth/me").get_json() == {"user": None}


@pytest.mark.parametrize(
    ("username", "password"),
    [("alice", "wrong-password"), ("nobody", PASSWORD)],
)
def test_login_rejects_bad_credentials(client: FlaskClient, username: str, password: str) -> None:
    resp = api_login(client, username, password)
    assert resp.status_code == 401
    assert resp.get_json()["error"] == "Invalid username or password."


def test_login_validation_error(client: FlaskClient) -> None:
    resp = client.post(f"{API}/auth/login", json={})
    assert resp.status_code == 422
    assert set(resp.get_json()["fields"]) == {"username", "password"}


def test_register_creates_user_and_session(client: FlaskClient, app: Flask) -> None:
    resp = client.post(
        f"{API}/auth/register", json={"username": "dave", "email": "Dave@Example.com", "password": "hunter22"}
    )
    assert resp.status_code == 201
    assert resp.get_json()["user"]["email"] == "dave@example.com"
    assert client.get(f"{API}/auth/me").get_json()["user"]["username"] == "dave"


def test_register_validation_errors(client: FlaskClient) -> None:
    resp = client.post(f"{API}/auth/register", json={"username": "alice", "email": "bad", "password": "x"})
    assert resp.status_code == 422
    fields = resp.get_json()["fields"]
    assert {"username", "email", "password"} <= set(fields)


def test_protected_endpoint_requires_login(client: FlaskClient) -> None:
    resp = client.get(f"{API}/cart")
    assert resp.status_code == 401
    assert resp.is_json


# ── catalogue ────────────────────────────────────────


def test_list_items(client: FlaskClient) -> None:
    body = client.get(f"{API}/items").get_json()
    assert body["count"] == len(body["items"]) == 15
    assert {"id", "name", "price", "rating", "review_count", "image_url"} <= set(body["items"][0])


def test_list_items_search(client: FlaskClient) -> None:
    items = client.get(f"{API}/items?q=zzz-no-match").get_json()["items"]
    assert items == []
    name = client.get(f"{API}/items").get_json()["items"][0]["name"]
    found = client.get(f"{API}/items", query_string={"q": name}).get_json()["items"]
    assert any(i["name"] == name for i in found)


def test_item_detail(client: FlaskClient, alice_api: FlaskClient, app: Flask) -> None:
    item_id = first_item_id(app)
    body = client.get(f"{API}/items/{item_id}").get_json()
    assert body["id"] == item_id
    assert body["reviews"] == []
    assert "in_cart" not in body

    mine = alice_api.get(f"{API}/items/{item_id}").get_json()
    assert mine["in_cart"] is False
    assert mine["owned_by_me"] is False


def test_item_detail_404(client: FlaskClient) -> None:
    resp = client.get(f"{API}/items/99999")
    assert resp.status_code == 404
    assert resp.is_json


# ── cart ─────────────────────────────────────────────


def test_cart_add_get_remove(alice_api: FlaskClient, app: Flask) -> None:
    item_id = first_item_id(app)
    resp = alice_api.post(f"{API}/cart", json={"item_id": item_id})
    assert resp.status_code == 201
    assert resp.get_json()["cart_count"] == 1

    again = alice_api.post(f"{API}/cart", json={"item_id": item_id})
    assert again.status_code == 200
    assert again.get_json()["added"] is False

    cart = alice_api.get(f"{API}/cart").get_json()
    assert cart["count"] == 1
    assert cart["items"][0]["id"] == item_id
    assert cart["total"] == cart["items"][0]["price"]

    assert alice_api.delete(f"{API}/cart/{item_id}").status_code == 200
    assert alice_api.delete(f"{API}/cart/{item_id}").status_code == 404
    assert alice_api.get(f"{API}/cart").get_json()["count"] == 0


@pytest.mark.parametrize("payload", [{}, {"item_id": "1"}, {"item_id": True}, {"item_id": None}])
def test_cart_add_rejects_bad_payload(alice_api: FlaskClient, payload: dict[str, Any]) -> None:
    assert alice_api.post(f"{API}/cart", json=payload).status_code == 400


def test_cart_add_unknown_item(alice_api: FlaskClient) -> None:
    assert alice_api.post(f"{API}/cart", json={"item_id": 99999}).status_code == 404


def test_cart_add_owned_item_conflicts(alice_api: FlaskClient, app: Flask) -> None:
    item_id = first_item_id(app)
    with app.app_context():
        item = db.session.get(Item, item_id)
        bob = User.query.filter_by(username="bob").one()
        assert item is not None
        item.owner = bob.id
        db.session.commit()
    resp = alice_api.post(f"{API}/cart", json={"item_id": item_id})
    assert resp.status_code == 409
    assert resp.get_json()["error"]


# ── checkout & orders ────────────────────────────────


def test_checkout_empty_cart(alice_api: FlaskClient) -> None:
    resp = alice_api.post(f"{API}/checkout/order")
    assert resp.status_code >= 400
    assert resp.get_json()["error"]


def test_full_mock_checkout_flow(alice_api: FlaskClient, app: Flask) -> None:
    item_id = first_item_id(app)
    alice_api.post(f"{API}/cart", json={"item_id": item_id})

    order = alice_api.post(f"{API}/checkout/order").get_json()
    assert order["mode"] == "mock"
    price = alice_api.get(f"{API}/items/{item_id}").get_json()["price"]
    assert order["amount"] == price * 100

    confirmation = {"razorpay_order_id": order["order_id"], **order["mock_payment"]}
    result = alice_api.post(f"{API}/checkout/verify", json=confirmation)
    assert result.status_code == 200
    body = result.get_json()
    assert body["success"] is True
    assert len(body["order_ids"]) == 1

    # Replaying the same confirmation is idempotent.
    assert alice_api.post(f"{API}/checkout/verify", json=confirmation).status_code == 200

    orders = alice_api.get(f"{API}/orders").get_json()
    assert [o["item_id"] for o in orders["orders"]] == [item_id]
    assert orders["total_spent"] == price
    assert alice_api.get(f"{API}/cart").get_json()["count"] == 0
    assert alice_api.get(f"{API}/items/{item_id}").get_json()["owned_by_me"] is True
    assert all(i["id"] != item_id for i in alice_api.get(f"{API}/items").get_json()["items"])

    with app.app_context():
        assert db.session.query(Order).count() == 1
        assert db.session.query(Cart).count() == 0


def test_buy_now_charges_only_the_chosen_item(alice_api: FlaskClient, app: Flask) -> None:
    with app.app_context():
        first, second = db.session.execute(db.select(Item.id).order_by(Item.id).limit(2)).scalars().all()
    alice_api.post(f"{API}/cart", json={"item_id": first})
    alice_api.post(f"{API}/cart", json={"item_id": second})
    price = alice_api.get(f"{API}/items/{second}").get_json()["price"]

    order = alice_api.post(f"{API}/checkout/order", json={"item_ids": [second]}).get_json()
    assert order["amount"] == price * 100
    confirmation = {"razorpay_order_id": order["order_id"], **order["mock_payment"]}
    assert alice_api.post(f"{API}/checkout/verify", json=confirmation).status_code == 200

    # The other cart item is untouched and still for sale.
    cart = alice_api.get(f"{API}/cart").get_json()
    assert [i["id"] for i in cart["items"]] == [first]
    assert [i["id"] for i in alice_api.get(f"{API}/collection").get_json()["items"]] == [second]


def test_buy_now_requires_the_item_in_the_cart(alice_api: FlaskClient, app: Flask) -> None:
    resp = alice_api.post(f"{API}/checkout/order", json={"item_ids": [first_item_id(app)]})
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "That item isn't in your cart."


def test_buy_now_rejects_ids_partly_outside_the_cart(alice_api: FlaskClient, app: Flask) -> None:
    with app.app_context():
        first, second = db.session.execute(db.select(Item.id).order_by(Item.id).limit(2)).scalars().all()
    alice_api.post(f"{API}/cart", json={"item_id": first})
    resp = alice_api.post(f"{API}/checkout/order", json={"item_ids": [first, second]})
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "That item isn't in your cart."
    with app.app_context():
        assert db.session.query(PaymentIntent).count() == 0


@pytest.mark.parametrize("item_ids", [[], "1", [True], ["1"], [1.5], list(range(101))])
def test_buy_now_rejects_bad_item_ids(alice_api: FlaskClient, item_ids: object) -> None:
    resp = alice_api.post(f"{API}/checkout/order", json={"item_ids": item_ids})
    assert resp.status_code == 400
    assert "item_ids" in resp.get_json()["error"]


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {},
        {"razorpay_order_id": "x", "razorpay_payment_id": "y"},
        {"razorpay_order_id": "x y", "razorpay_payment_id": "y", "razorpay_signature": "z"},
    ],
)
def test_verify_rejects_malformed_payload(alice_api: FlaskClient, payload: object) -> None:
    resp = alice_api.post(f"{API}/checkout/verify", json=payload)
    assert resp.status_code == 400


def test_verify_rejects_bad_signature(alice_api: FlaskClient, app: Flask) -> None:
    alice_api.post(f"{API}/cart", json={"item_id": first_item_id(app)})
    order = alice_api.post(f"{API}/checkout/order").get_json()
    confirmation = {
        "razorpay_order_id": order["order_id"],
        "razorpay_payment_id": order["mock_payment"]["razorpay_payment_id"],
        "razorpay_signature": "0" * 64,
    }
    assert alice_api.post(f"{API}/checkout/verify", json=confirmation).status_code == 400
    assert alice_api.get(f"{API}/orders").get_json()["orders"] == []


# ── collection & relist ──────────────────────────────


def buy(client: FlaskClient, item_id: int) -> None:
    client.post(f"{API}/cart", json={"item_id": item_id})
    order = client.post(f"{API}/checkout/order").get_json()
    confirmation = {"razorpay_order_id": order["order_id"], **order["mock_payment"]}
    assert client.post(f"{API}/checkout/verify", json=confirmation).status_code == 200


def test_collection_and_relist(alice_api: FlaskClient, app: Flask) -> None:
    item_id = first_item_id(app)
    assert alice_api.get(f"{API}/collection").get_json()["count"] == 0
    buy(alice_api, item_id)
    assert [i["id"] for i in alice_api.get(f"{API}/collection").get_json()["items"]] == [item_id]

    resp = alice_api.post(f"{API}/items/{item_id}/relist")
    assert resp.status_code == 200
    assert resp.get_json()["item"]["available"] is True
    assert alice_api.get(f"{API}/collection").get_json()["count"] == 0
    assert any(i["id"] == item_id for i in alice_api.get(f"{API}/items").get_json()["items"])
    # A second relist is refused: the item is no longer hers.
    assert alice_api.post(f"{API}/items/{item_id}/relist").status_code == 403


def test_relist_requires_ownership(alice_api: FlaskClient, app: Flask) -> None:
    item_id = first_item_id(app)
    other = app.test_client()
    api_login(other, "bob")
    buy(other, item_id)
    assert alice_api.post(f"{API}/items/{item_id}/relist").status_code == 403
    assert alice_api.post(f"{API}/items/99999/relist").status_code == 404
    assert app.test_client().post(f"{API}/items/{item_id}/relist").status_code == 401


def test_list_items_include_sold(alice_api: FlaskClient, app: Flask) -> None:
    item_id = first_item_id(app)
    buy(alice_api, item_id)
    anon = app.test_client()
    assert all(i["id"] != item_id for i in anon.get(f"{API}/items").get_json()["items"])
    everything = anon.get(f"{API}/items?include_sold=1").get_json()["items"]
    assert len(everything) == 15
    sold = next(i for i in everything if i["id"] == item_id)
    assert sold["available"] is False
    assert "owner" not in sold
