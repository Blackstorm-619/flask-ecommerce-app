"""JSON API (``/api/v1``) consumed by the React SPA.

Authentication is the same Flask-Login session cookie the Jinja pages use;
the SPA is served same-origin (Vite dev proxy / reverse proxy), so no CORS.
Every state-changing request must send the token from ``GET /csrf`` in the
``X-CSRFToken`` header. All responses, including errors, are JSON.

Endpoints::

    GET    /health                 liveness + DB check (200 ok / 503 degraded)
    GET    /csrf                   {"csrf_token"}
    POST   /auth/register          {username, email, password} -> 201 {user}
    POST   /auth/login             {username, password}        -> {user}
    POST   /auth/logout                                         -> {success}
    GET    /auth/me                {user | null}
    GET    /items?q=&include_sold= available items (+ avg rating); sold ones too if asked
    GET    /items/<id>             item detail with reviews and images
    POST   /items/<id>/relist      put an item you own back on sale
    GET    /collection             items you own
    GET    /cart                   {items, total, count, removed}
    POST   /cart                   {item_id} -> 201 added / 200 already there
    DELETE /cart/<item_id>         remove an item from the cart
    POST   /checkout/order         start checkout; optional {item_ids} = "Buy now" (amount fixed server-side)
    POST   /checkout/verify        verify payment signature, fulfil the order
    GET    /orders                 order history, newest first
"""

from __future__ import annotations

from typing import Any

from flask import Blueprint, current_app, jsonify, request
from flask.typing import ResponseReturnValue
from flask_login import current_user, login_user, logout_user
from flask_wtf.csrf import generate_csrf
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import selectinload
from werkzeug.datastructures import MultiDict

from market import __version__, cart
from market.auth import login_required
from market.checkout import CheckoutError, checkout_client_payload, complete_checkout, parse_payment_confirmation
from market.checkout import start_checkout as begin_checkout
from market.extensions import db
from market.forms import LoginForm, RegisterForm
from market.models import Cart, Item, Order, Review, User

bp = Blueprint("api", __name__, url_prefix="/api/v1")

MAX_SEARCH_LENGTH = 50
MAX_ITEMS = 100


# ── helpers ──────────────────────────────────────────


def _error(message: str, status: int, **extra: Any) -> ResponseReturnValue:
    return jsonify({"error": message, **extra}), status


def _json_body() -> dict[str, Any]:
    """Return the request's JSON object, or an empty dict if absent/invalid."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _form_errors(errors: dict[str, list[str]], renames: dict[str, str] | None = None) -> dict[str, list[str]]:
    """Map WTForms field names to the API's field names."""
    renames = renames or {}
    return {renames.get(name, name): messages for name, messages in errors.items() if name != "csrf_token"}


def _user_json(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email_address,
        "wallet": user.budget,
        "wallet_display": user.prettier_budget,
        "cart_count": Cart.query.filter_by(user_id=user.id).count(),
    }


def _ratings(item_ids: list[int]) -> dict[int, tuple[float, int]]:
    """Return ``{item_id: (average_rating, review_count)}`` in one query."""
    if not item_ids:
        return {}
    rows = (
        db.session.query(Review.item_id, func.avg(Review.rating), func.count(Review.id))
        .filter(Review.item_id.in_(item_ids))
        .group_by(Review.item_id)
        .all()
    )
    return {item_id: (round(float(avg), 1), int(count)) for item_id, avg, count in rows}


def _item_json(item: Item, ratings: dict[int, tuple[float, int]]) -> dict[str, Any]:
    rating, review_count = ratings.get(item.id, (None, 0))
    return {
        "id": item.id,
        "name": item.name,
        "price": item.price,
        "barcode": item.barcode,
        "description": item.description,
        "available": item.is_available,
        "rating": rating,
        "review_count": review_count,
        "image_url": item.images[0].image_url if item.images else None,
    }


# ── health & csrf ────────────────────────────────────


@bp.get("/health")
def health() -> ResponseReturnValue:
    """Report liveness and database connectivity (no auth, no secrets)."""
    try:
        db.session.execute(text("SELECT 1"))
        database = "ok"
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Health check: database unreachable")
        database = "unavailable"
    healthy = database == "ok"
    body = {"status": "ok" if healthy else "degraded", "database": database, "version": __version__}
    return jsonify(body), 200 if healthy else 503


@bp.get("/csrf")
def csrf_token() -> ResponseReturnValue:
    """Return a CSRF token to send as ``X-CSRFToken`` on state-changing calls."""
    return jsonify({"csrf_token": generate_csrf()})


# ── auth ─────────────────────────────────────────────


@bp.post("/auth/register")
def register() -> ResponseReturnValue:
    """Create an account and start a session."""
    data = _json_body()
    password = data.get("password")
    form = RegisterForm(
        formdata=MultiDict(
            {
                "username": data.get("username") or "",
                "email_address": data.get("email") or "",
                "password1": password or "",
                "password2": password or "",
            }
        )
    )
    if not form.validate():
        fields = _form_errors(form.errors, {"email_address": "email", "password1": "password", "password2": "password"})
        return _error("Validation failed.", 422, fields=fields)

    user = User(
        username=(form.username.data or "").strip(),
        email_address=(form.email_address.data or "").strip().lower(),
        password=form.password1.data or "",
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return _error("That username or email address is already registered.", 409)
    login_user(user)
    current_app.logger.info("New user registered via API: id=%s", user.id)
    return jsonify({"user": _user_json(user)}), 201


@bp.post("/auth/login")
def login() -> ResponseReturnValue:
    """Log in with username and password."""
    data = _json_body()
    form = LoginForm(
        formdata=MultiDict({"username": data.get("username") or "", "password": data.get("password") or ""})
    )
    if not form.validate():
        return _error("Validation failed.", 422, fields=_form_errors(form.errors))

    user = User.query.filter_by(username=(form.username.data or "").strip()).first()
    if user is None or not user.check_password_correction(form.password.data or ""):
        current_app.logger.info("Failed API login for username=%r", form.username.data)
        return _error("Invalid username or password.", 401)
    login_user(user)
    return jsonify({"user": _user_json(user)})


@bp.post("/auth/logout")
def logout() -> ResponseReturnValue:
    """End the session (idempotent)."""
    logout_user()
    return jsonify({"success": True})


@bp.get("/auth/me")
def me() -> ResponseReturnValue:
    """Return the logged-in user, or ``{"user": null}`` for anonymous visitors."""
    if not current_user.is_authenticated:
        return jsonify({"user": None})
    return jsonify({"user": _user_json(current_user)})


# ── catalogue ────────────────────────────────────────


@bp.get("/items")
def list_items() -> ResponseReturnValue:
    """List items for sale, optionally filtered by ``?q=`` (name/description).

    ``?include_sold=1`` also returns owned items (``available: false``) so the
    shop floor can show them as collected. Owners are never exposed.
    """
    query = Item.query.options(selectinload(Item.images))
    if request.args.get("include_sold") != "1":
        query = query.filter(Item.owner.is_(None))
    search = request.args.get("q", "").strip()[:MAX_SEARCH_LENGTH]
    if search:
        pattern = f"%{search}%"
        query = query.filter(Item.name.ilike(pattern) | Item.description.ilike(pattern))
    # Items for sale first, so the cap never hides them behind collected ones.
    items = query.order_by(Item.owner.is_not(None), Item.name).limit(MAX_ITEMS).all()
    ratings = _ratings([i.id for i in items])
    return jsonify({"items": [_item_json(i, ratings) for i in items], "count": len(items)})


@bp.get("/items/<int:item_id>")
def get_item(item_id: int) -> ResponseReturnValue:
    """Return one item with its images, reviews and the caller's relationship to it."""
    item = db.get_or_404(Item, item_id)
    body = _item_json(item, _ratings([item.id]))
    reviews = Review.query.filter_by(item_id=item.id).order_by(Review.date_posted.desc()).all()
    body["images"] = [img.image_url for img in item.images]
    body["reviews"] = [
        {
            "id": r.id,
            "author": r.reviewer.username,
            "rating": r.rating,
            "comment": r.comment,
            "date": r.date_posted.isoformat() if r.date_posted else None,
        }
        for r in reviews
    ]
    if current_user.is_authenticated:
        body["owned_by_me"] = item.owner == current_user.id
        body["in_cart"] = Cart.query.filter_by(user_id=current_user.id, item_id=item.id).first() is not None
    return jsonify(body)


@bp.post("/items/<int:item_id>/relist")
@login_required
def relist_item(item_id: int) -> ResponseReturnValue:
    """Put an item the caller owns back on sale (atomically; no wallet credit)."""
    item = db.get_or_404(Item, item_id)
    if not cart.relist_item(current_user.id, item.id):
        return _error("You can only relist items you own.", 403)
    current_app.logger.info("Item %s relisted by user %s", item.id, current_user.id)
    db.session.refresh(item)
    return jsonify({"item": _item_json(item, _ratings([item.id]))})


@bp.get("/collection")
@login_required
def collection() -> ResponseReturnValue:
    """Return the items the caller owns."""
    items = Item.query.options(selectinload(Item.images)).filter_by(owner=current_user.id).order_by(Item.name).all()
    ratings = _ratings([i.id for i in items])
    return jsonify({"items": [_item_json(i, ratings) for i in items], "count": len(items)})


# ── cart ─────────────────────────────────────────────


@bp.get("/cart")
@login_required
def get_cart() -> ResponseReturnValue:
    """Return the cart's available items; sold items are pruned and counted."""
    entries, removed = cart.active_entries(current_user.id)
    items = [e.item for e in entries]
    ratings = _ratings([i.id for i in items])
    return jsonify(
        {
            "items": [_item_json(i, ratings) for i in items],
            "total": sum(i.price for i in items),
            "count": len(items),
            "removed": removed,
        }
    )


@bp.post("/cart")
@login_required
def add_to_cart() -> ResponseReturnValue:
    """Add ``{"item_id": int}`` to the cart."""
    item_id = _json_body().get("item_id")
    if not isinstance(item_id, int) or isinstance(item_id, bool):
        return _error("item_id must be an integer.", 400)
    item = db.get_or_404(Item, item_id)
    try:
        added = cart.add_item(current_user.id, item)
    except cart.CartError as exc:
        return _error(exc.message, exc.status)
    return jsonify({"added": added, "cart_count": Cart.query.filter_by(user_id=current_user.id).count()}), (
        201 if added else 200
    )


@bp.delete("/cart/<int:item_id>")
@login_required
def remove_from_cart(item_id: int) -> ResponseReturnValue:
    """Remove an item from the cart (404 if it wasn't there)."""
    if not cart.remove_item(current_user.id, item_id):
        return _error("Item is not in your cart.", 404)
    return jsonify({"removed": True, "cart_count": Cart.query.filter_by(user_id=current_user.id).count()})


# ── checkout & orders ────────────────────────────────


@bp.post("/checkout/order")
@login_required
def start_checkout() -> ResponseReturnValue:
    """Start checkout for the cart, or with ``{"item_ids": [...]}`` for just those cart items.

    The amount is always computed server-side.
    """
    body = request.get_json(silent=True)
    item_ids: list[int] | None = None
    if isinstance(body, dict) and "item_ids" in body:
        raw = body["item_ids"]
        if (
            not isinstance(raw, list)
            or not 0 < len(raw) <= MAX_ITEMS
            or not all(isinstance(i, int) and not isinstance(i, bool) for i in raw)
        ):
            return _error("item_ids must be a non-empty list of item ids.", 400)
        item_ids = raw
    try:
        intent = begin_checkout(current_user, item_ids)
    except CheckoutError as exc:
        return _error(exc.message, exc.status)
    return jsonify(checkout_client_payload(intent, current_user))


@bp.post("/checkout/verify")
@login_required
def verify_checkout() -> ResponseReturnValue:
    """Verify the payment signature and transfer the paid-for items."""
    confirmation = parse_payment_confirmation(request.get_json(silent=True))
    if confirmation is None:
        return _error("Invalid payment payload.", 400)
    try:
        result = complete_checkout(
            current_user,
            order_id=confirmation.order_id,
            payment_id=confirmation.payment_id,
            signature=confirmation.signature,
        )
    except CheckoutError as exc:
        return _error(exc.message, exc.status)
    return jsonify(result.to_json())


@bp.get("/orders")
@login_required
def list_orders() -> ResponseReturnValue:
    """Return the user's orders, newest first."""
    orders = (
        Order.query.options(selectinload(Order.item))
        .filter_by(user_id=current_user.id)
        .order_by(Order.date_ordered.desc(), Order.id.desc())
        .all()
    )
    return jsonify(
        {
            "orders": [
                {
                    "id": o.id,
                    "item_id": o.item_id,
                    "item_name": o.item.name,
                    "price": o.total_price,
                    "status": o.status,
                    "date": o.date_ordered.isoformat() if o.date_ordered else None,
                }
                for o in orders
            ],
            "total_spent": sum(o.total_price for o in orders),
        }
    )
