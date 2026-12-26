"""Server-rendered (Jinja) pages: auth, cart, reviews, relist, orders, and the seed CLI."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from flask import Flask
from flask.testing import FlaskClient

from market.cli import DEMO_USERNAME
from market.extensions import db
from market.models import Cart, Item, Order, Review, User

API = "/api/v1"
PASSWORD = "secret123"  # matches conftest's seeded users


def flashes(client: FlaskClient) -> list[str]:
    """Return (and clear) the flashed messages waiting in the client's session."""
    with client.session_transaction() as session:
        return [message for _category, message in session.pop("_flashes", [])]


def item_id(app: Flask, name: str) -> int:
    with app.app_context():
        return db.session.execute(db.select(Item.id).where(Item.name == name)).scalar_one()


def owner_of(app: Flask, iid: int) -> int | None:
    with app.app_context():
        return db.session.get(Item, iid).owner  # type: ignore[union-attr]


def user_id(app: Flask, username: str) -> int:
    with app.app_context():
        return db.session.execute(db.select(User.id).where(User.username == username)).scalar_one()


def buy(client: FlaskClient, iid: int) -> None:
    """Buy one item through the API in mock mode (the session cookie is shared with the web pages)."""
    client.post(f"{API}/cart", json={"item_id": iid})
    order = client.post(f"{API}/checkout/order").get_json()
    confirmation = {"razorpay_order_id": order["order_id"], **order["mock_payment"]}
    assert client.post(f"{API}/checkout/verify", json=confirmation).status_code == 200


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    return app.test_client()


@pytest.fixture
def alice(login: Callable[[str], FlaskClient]) -> FlaskClient:
    """Alice, signed in, with the "Welcome back" flash already cleared."""
    c = login("alice")
    flashes(c)
    return c


@pytest.fixture
def bob(login: Callable[[str], FlaskClient]) -> FlaskClient:
    c = login("bob")
    flashes(c)
    return c


# ── auth ─────────────────────────────────────────────


def register(client: FlaskClient, **overrides: str) -> object:
    data = {
        "username": "carol",
        "email_address": "carol@example.com",
        "password1": "hunter22",
        "password2": "hunter22",
    } | overrides
    return client.post("/register", data=data)


def test_register_page_renders(client: FlaskClient) -> None:
    assert client.get("/register").status_code == 200


def test_register_creates_account_and_signs_in(client: FlaskClient, app: Flask) -> None:
    resp = register(client, email_address="Carol@Example.COM")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/market")
    with app.app_context():
        user = User.query.filter_by(username="carol").one()
        assert user.email_address == "carol@example.com"
        assert user.password_hash != "hunter22"  # stored hashed
    assert client.get("/market").status_code == 200  # signed in


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"username": "alice"}, "Username already exists! Please try a different username"),
        ({"email_address": "ALICE@example.com"}, "Email Address already exists! Please try a different email address"),
        ({"password2": "different"}, "Field must be equal to password1."),
        ({"password1": "short", "password2": "short"}, "Field must be at least 6 characters long."),
        ({"username": "x"}, "Field must be between 2 and 30 characters long."),
    ],
)
def test_register_rejects_invalid(client: FlaskClient, app: Flask, overrides: dict[str, str], message: str) -> None:
    resp = register(client, **overrides)
    assert resp.status_code == 200  # form re-rendered with the error
    assert message in resp.get_data(as_text=True)
    with app.app_context():
        assert User.query.count() == 2


def test_login_wrong_password(client: FlaskClient) -> None:
    resp = client.post("/login", data={"username": "alice", "password": "wrong-password"})
    assert resp.status_code == 200
    assert "Username and password do not match." in resp.get_data(as_text=True)
    assert client.get("/market").status_code == 302  # still signed out


def test_login_unknown_user(client: FlaskClient) -> None:
    resp = client.post("/login", data={"username": "nobody", "password": PASSWORD})
    assert resp.status_code == 200
    assert "Username and password do not match." in resp.get_data(as_text=True)


def test_login_follows_safe_next(client: FlaskClient) -> None:
    resp = client.post("/login?next=/cart", data={"username": "alice", "password": PASSWORD})
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/cart"


@pytest.mark.parametrize(
    "target", ["//evil.example", "https://evil.example/x", "/\\evil.example", "javascript:alert(1)"]
)
def test_login_ignores_unsafe_next(client: FlaskClient, target: str) -> None:
    resp = client.post("/login", query_string={"next": target}, data={"username": "alice", "password": PASSWORD})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/market")


def test_protected_pages_redirect_to_login(client: FlaskClient) -> None:
    for path in ("/market", "/cart", "/profile"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]


def test_logout_requires_post(alice: FlaskClient) -> None:
    assert alice.get("/logout").status_code == 405
    assert alice.get("/market").status_code == 200  # still signed in


def test_logout(alice: FlaskClient) -> None:
    resp = alice.post("/logout")
    assert resp.status_code == 302
    assert "You have been logged out." in flashes(alice)
    assert alice.get("/market").status_code == 302


# ── cart ─────────────────────────────────────────────


def cart_ids(app: Flask, username: str) -> list[int]:
    uid = user_id(app, username)
    with app.app_context():
        return [c.item_id for c in Cart.query.filter_by(user_id=uid).order_by(Cart.id)]


def test_add_to_cart_twice(alice: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Laptop Stand")
    assert alice.post(f"/cart/add/{iid}").status_code == 302
    assert flashes(alice) == ['"Laptop Stand" added to cart!']
    alice.post(f"/cart/add/{iid}")
    assert flashes(alice) == ['"Laptop Stand" is already in your cart.']
    assert cart_ids(app, "alice") == [iid]
    page = alice.get("/cart")
    assert page.status_code == 200
    assert b"Laptop Stand" in page.data


def test_add_unknown_item_404(alice: FlaskClient) -> None:
    assert alice.post("/cart/add/99999").status_code == 404


def test_cannot_add_own_item(alice: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Notebook A5")
    buy(alice, iid)
    alice.post(f"/cart/add/{iid}")
    assert flashes(alice)[-1] == 'You already own "Notebook A5".'
    assert cart_ids(app, "alice") == []


def test_cannot_add_sold_item(alice: FlaskClient, bob: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Notebook A5")
    buy(bob, iid)
    alice.post(f"/cart/add/{iid}")
    assert flashes(alice)[-1] == '"Notebook A5" is no longer available.'


def test_remove_own_cart_entry(alice: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Laptop Stand")
    alice.post(f"/cart/add/{iid}")
    with app.app_context():
        entry_id = Cart.query.filter_by(item_id=iid).one().id
    resp = alice.post(f"/cart/remove/{entry_id}")
    assert resp.status_code == 302
    assert cart_ids(app, "alice") == []


def test_cannot_remove_another_users_cart_entry(alice: FlaskClient, bob: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Laptop Stand")
    alice.post(f"/cart/add/{iid}")
    with app.app_context():
        entry_id = Cart.query.filter_by(item_id=iid).one().id
    assert bob.post(f"/cart/remove/{entry_id}").status_code == 404
    assert cart_ids(app, "alice") == [iid]


def test_cart_prunes_items_sold_to_someone_else(alice: FlaskClient, bob: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Laptop Stand")
    alice.post(f"/cart/add/{iid}")
    buy(bob, iid)
    page = alice.get("/cart")
    assert page.status_code == 200
    assert "1 item(s) in your cart were sold and have been removed." in page.get_data(as_text=True)
    assert cart_ids(app, "alice") == []


def test_buy_now_goes_to_cart(alice: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Laptop Stand")
    resp = alice.post(f"/item/{iid}/buy")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/cart")
    assert cart_ids(app, "alice") == [iid]


# ── reviews ──────────────────────────────────────────


def review(client: FlaskClient, iid: int, rating: str = "5", comment: str = "Sturdy and well made.") -> object:
    return client.post(f"/item/{iid}/review", data={"rating": rating, "comment": comment})


def review_count(app: Flask, iid: int) -> int:
    with app.app_context():
        return Review.query.filter_by(item_id=iid).count()


def test_review_requires_purchase(alice: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Webcam 1080p")
    assert review(alice, iid).status_code == 302
    assert "You need to purchase this item before leaving a review." in flashes(alice)
    assert review_count(app, iid) == 0


def test_review_requires_login(client: FlaskClient, app: Flask) -> None:
    resp = review(client, item_id(app, "Webcam 1080p"))
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_buyer_reviews_once(alice: FlaskClient, app: Flask, client: FlaskClient) -> None:
    iid = item_id(app, "Webcam 1080p")
    buy(alice, iid)
    flashes(alice)
    review(alice, iid, rating="4")
    assert flashes(alice) == ["Your review has been posted!"]
    review(alice, iid, rating="1", comment="Changed my mind.")
    assert flashes(alice) == ["You have already reviewed this item."]
    assert review_count(app, iid) == 1

    detail = client.get(f"{API}/items/{iid}").get_json()
    assert detail["review_count"] == 1
    assert detail["rating"] == 4
    assert detail["reviews"][0]["author"] == "alice"


def test_buyer_can_review_after_relisting(alice: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Webcam 1080p")
    buy(alice, iid)
    assert alice.post(f"{API}/items/{iid}/relist").status_code == 200
    assert owner_of(app, iid) is None  # the order, not ownership, allows the review
    flashes(alice)
    review(alice, iid)
    assert flashes(alice) == ["Your review has been posted!"]  # the order still counts


@pytest.mark.parametrize(
    ("rating", "comment"), [("0", "Fine enough."), ("6", "Fine enough."), ("5", "ok"), ("", "Fine.")]
)
def test_review_validation(alice: FlaskClient, app: Flask, rating: str, comment: str) -> None:
    iid = item_id(app, "Webcam 1080p")
    buy(alice, iid)
    flashes(alice)
    review(alice, iid, rating=rating, comment=comment)
    assert flashes(alice)  # an error was shown
    assert review_count(app, iid) == 0


# ── relist (web form) ────────────────────────────────


def test_owner_relists(alice: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Gaming Headset")
    buy(alice, iid)
    flashes(alice)
    resp = alice.post("/market", data={"relist_item_id": iid})
    assert resp.status_code == 302
    assert flashes(alice) == ['"Gaming Headset" is back on the market.']
    assert owner_of(app, iid) is None


def test_relist_twice_fails_the_second_time(alice: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Gaming Headset")
    buy(alice, iid)
    alice.post("/market", data={"relist_item_id": iid})
    flashes(alice)
    alice.post("/market", data={"relist_item_id": iid})
    assert flashes(alice) == ["Could not relist that item."]


def test_non_owner_cannot_relist(alice: FlaskClient, bob: FlaskClient, app: Flask) -> None:
    iid = item_id(app, "Gaming Headset")
    buy(alice, iid)
    bob.post("/market", data={"relist_item_id": iid})
    assert flashes(bob) == ["Could not relist that item."]
    assert owner_of(app, iid) == user_id(app, "alice")


def test_relist_unknown_item(alice: FlaskClient) -> None:
    alice.post("/market", data={"relist_item_id": "99999"})
    assert flashes(alice) == ["Could not relist that item."]


def test_anonymous_relist_redirects_to_login(client: FlaskClient, app: Flask) -> None:
    resp = client.post("/market", data={"relist_item_id": item_id(app, "Gaming Headset")})
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_relisting_never_credits_the_wallet(alice: FlaskClient, app: Flask) -> None:
    uid = user_id(app, "alice")
    with app.app_context():
        before = db.session.get(User, uid).budget  # type: ignore[union-attr]
    iid = item_id(app, "Gaming Headset")
    buy(alice, iid)
    alice.post("/market", data={"relist_item_id": iid})
    assert owner_of(app, iid) is None  # the relist really happened
    with app.app_context():
        assert db.session.get(User, uid).budget == before  # type: ignore[union-attr]


# ── orders and profile ───────────────────────────────


def alice_order_id(app: Flask) -> int:
    uid = user_id(app, "alice")
    with app.app_context():
        return Order.query.filter_by(user_id=uid).one().id


def test_profile_lists_orders(alice: FlaskClient, app: Flask) -> None:
    buy(alice, item_id(app, "Mouse Pad XL"))
    page = alice.get("/profile")
    assert page.status_code == 200
    assert b"Mouse Pad XL" in page.data


def test_order_detail_owner_only(alice: FlaskClient, bob: FlaskClient, app: Flask) -> None:
    buy(alice, item_id(app, "Mouse Pad XL"))
    oid = alice_order_id(app)
    assert alice.get(f"/orders/{oid}").status_code == 200
    assert bob.get(f"/orders/{oid}").status_code == 404
    assert alice.get("/orders/99999").status_code == 404


# ── public pages ─────────────────────────────────────


def test_public_pages(client: FlaskClient, app: Flask) -> None:
    assert client.get("/").status_code == 200
    assert client.get(f"/item/{item_id(app, 'Mouse Pad XL')}").status_code == 200
    assert client.get("/item/99999").status_code == 404


# ── seed CLI ─────────────────────────────────────────


def test_seed_is_idempotent(app: Flask) -> None:
    runner = app.test_cli_runner()
    result = runner.invoke(args=["seed"])
    assert result.exit_code == 0, result.output
    assert "0 items added" in result.output
    with app.app_context():
        assert Item.query.count() == 15


def test_seed_demo_creates_user_once(app: Flask) -> None:
    runner = app.test_cli_runner()
    first = runner.invoke(args=["seed", "--demo"])
    assert first.exit_code == 0, first.output
    second = runner.invoke(args=["seed", "--demo"])
    assert second.exit_code == 0, second.output
    with app.app_context():
        assert User.query.filter_by(username=DEMO_USERNAME).count() == 1


def test_seed_demo_refused_in_production(app: Flask, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(app.config, "ENV_NAME", "production")
    result = app.test_cli_runner().invoke(args=["seed", "--demo"])
    assert result.exit_code != 0
    assert "not allowed in production" in result.output
    with app.app_context():
        assert User.query.filter_by(username=DEMO_USERNAME).count() == 0


def test_login_factory_rejects_bad_credentials(login: Callable[[str], FlaskClient]) -> None:
    with pytest.raises(AssertionError):
        login("nobody")
