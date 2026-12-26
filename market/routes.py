"""Server-rendered (Jinja) pages and the checkout JSON endpoints."""

from __future__ import annotations

import re
from typing import Any, TypeGuard
from urllib.parse import urljoin, urlparse

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.typing import ResponseReturnValue
from flask_login import current_user, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from market.auth import login_required
from market.checkout import CheckoutError, complete_checkout, start_checkout
from market.extensions import db
from market.forms import CSRFForm, LoginForm, PurchaseItemForm, RegisterForm, RelistItemForm, ReviewForm
from market.models import Cart, Item, Order, ProductImage, Review, User
from market.payments import MockGateway, get_gateway

bp = Blueprint("main", __name__)


# ── HELPERS ──────────────────────────────────────────


def _is_safe_redirect(target: str | None) -> TypeGuard[str]:
    """Return True if ``target`` is a relative or same-host http(s) URL."""
    if not target or target.startswith(("//", "\\")):
        return False
    host = urlparse(request.host_url)
    dest = urlparse(urljoin(request.host_url, target))
    return dest.scheme in ("http", "https") and dest.netloc == host.netloc


def _redirect_back(fallback_endpoint: str = "main.market_page") -> ResponseReturnValue:
    """Redirect to the Referer if it is same-site, else to ``fallback_endpoint``."""
    target = request.referrer
    return redirect(target if _is_safe_redirect(target) else url_for(fallback_endpoint))


def _has_purchased(user_id: int, item: Item) -> bool:
    """Return True if the user owns ``item`` or has an order for it."""
    if item.owner == user_id:
        return True
    return bool(db.session.query(Order.query.filter_by(user_id=user_id, item_id=item.id).exists()).scalar())


def _ensure_in_cart(item: Item) -> bool:
    """Add ``item`` to the current user's cart. Returns False if already there."""
    if Cart.query.filter_by(user_id=current_user.id, item_id=item.id).first():
        return False
    db.session.add(Cart(user_id=current_user.id, item_id=item.id))
    try:
        db.session.commit()
    except IntegrityError:  # concurrent double-submit hit the unique constraint
        db.session.rollback()
        return False
    return True


def _check_purchasable(item: Item) -> str | None:
    """Return an error message if the current user cannot buy ``item``."""
    if item.owner == current_user.id:
        return f'You already own "{item.name}".'
    if not item.is_available:
        return f'"{item.name}" is no longer available.'
    return None


# ── HOME ─────────────────────────────────────────────


@bp.route("/")
@bp.route("/home")
def home_page() -> ResponseReturnValue:
    """Landing page with headline stats and featured available items."""
    return render_template(
        "home.html",
        total_items=Item.query.count(),
        total_users=User.query.count(),
        featured_items=Item.query.filter_by(owner=None).limit(8).all(),
        categories=[],
    )


# ── MARKET ───────────────────────────────────────────


@bp.route("/market", methods=["GET", "POST"])
@login_required
def market_page() -> ResponseReturnValue:
    """List available and owned items. POST relists an owned item on the market."""
    relist_form = RelistItemForm()

    if request.method == "POST":
        item = db.session.get(Item, request.form.get("relist_item_id", type=int) or 0)
        if relist_form.validate_on_submit() and item and current_user.can_relist(item):
            # The wallet is display-only, so relisting does not credit it.
            item.owner = None
            db.session.commit()
            flash(f'"{item.name}" is back on the market.', "success")
        else:
            flash("Could not relist that item.", "danger")
        return redirect(url_for(".market_page"))

    return render_template(
        "market.html",
        items=Item.query.filter_by(owner=None).order_by(Item.name).all(),
        owned_items=Item.query.filter_by(owner=current_user.id).order_by(Item.name).all(),
        purchase_form=PurchaseItemForm(),
        relist_form=relist_form,
    )


# ── ITEM DETAIL ──────────────────────────────────────


@bp.route("/item/<int:item_id>")
def item_detail(item_id: int) -> ResponseReturnValue:
    """Product page with gallery, reviews and buy/cart actions."""
    item = db.get_or_404(Item, item_id)

    has_purchased = False
    in_cart = False
    if current_user.is_authenticated:
        has_purchased = _has_purchased(current_user.id, item)
        in_cart = Cart.query.filter_by(user_id=current_user.id, item_id=item_id).first() is not None

    return render_template(
        "item_detail.html",
        item=item,
        images=ProductImage.query.filter_by(item_id=item_id).all(),
        reviews=Review.query.filter_by(item_id=item_id).order_by(Review.date_posted.desc()).all(),
        purchase_form=PurchaseItemForm(),
        review_form=ReviewForm(),
        has_purchased=has_purchased,
        in_cart=in_cart,
        csrf_form=CSRFForm(),
    )


@bp.route("/item/<int:item_id>/buy", methods=["POST"])
@login_required
def buy_now(item_id: int) -> ResponseReturnValue:
    """Put the item in the cart and go straight to checkout."""
    item = db.get_or_404(Item, item_id)
    error = _check_purchasable(item)
    if error:
        flash(error, "danger")
        return _redirect_back()
    _ensure_in_cart(item)
    return redirect(url_for(".cart_page"))


# ── REVIEWS ──────────────────────────────────────────


@bp.route("/item/<int:item_id>/review", methods=["POST"])
@login_required
def add_review(item_id: int) -> ResponseReturnValue:
    """Post a review; only buyers may review, once per item."""
    item = db.get_or_404(Item, item_id)
    back = redirect(url_for(".item_detail", item_id=item_id))

    if not _has_purchased(current_user.id, item):
        flash("You need to purchase this item before leaving a review.", "danger")
        return back

    form = ReviewForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for err in errors:
                flash(err, "danger")
        return back

    db.session.add(
        Review(
            user_id=current_user.id,
            item_id=item_id,
            rating=form.rating.data,
            comment=(form.comment.data or "").strip(),
        )
    )
    try:
        db.session.commit()
    except IntegrityError:  # unique (user_id, item_id)
        db.session.rollback()
        flash("You have already reviewed this item.", "warning")
        return back

    flash("Your review has been posted!", "success")
    return back


# ── AUTH ─────────────────────────────────────────────


@bp.route("/register", methods=["GET", "POST"])
def register_page() -> ResponseReturnValue:
    """Create an account and log the new user in."""
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(
            username=(form.username.data or "").strip(),
            email_address=(form.email_address.data or "").strip().lower(),
            password=form.password1.data,
        )
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:  # lost a race with another sign-up
            db.session.rollback()
            flash("That username or email address is already registered.", "danger")
            return render_template("register.html", form=form)
        login_user(user)
        current_app.logger.info("New user registered: id=%s", user.id)
        flash(f"Account created! Welcome, {user.username}", "success")
        return redirect(url_for(".market_page"))

    for errors in form.errors.values():
        for err in errors:
            flash(err, "danger")

    return render_template("register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login_page() -> ResponseReturnValue:
    """Log in, then go to a same-site ``?next=`` URL or the market."""
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=(form.username.data or "").strip()).first()
        if user and user.check_password_correction(form.password.data):
            login_user(user)
            flash(f"Welcome back, {user.username}!", "success")
            next_url = request.args.get("next")
            return redirect(next_url if _is_safe_redirect(next_url) else url_for(".market_page"))
        current_app.logger.info("Failed login for username=%r", form.username.data)
        flash("Username and password do not match.", "danger")
    return render_template("login.html", form=form)


@bp.route("/logout", methods=["POST"])
def logout_page() -> ResponseReturnValue:
    """Log out (POST only, CSRF-protected)."""
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for(".home_page"))


# ── CART ─────────────────────────────────────────────


@bp.route("/cart")
@login_required
def cart_page() -> ResponseReturnValue:
    """Show the cart, pruning items that were bought by someone else."""
    entries = Cart.query.filter_by(user_id=current_user.id).all()

    # Drop entries for items that have since been bought by someone else.
    stale = [e for e in entries if not e.item.is_available]
    for entry in stale:
        db.session.delete(entry)
    if stale:
        db.session.commit()
        flash(f"{len(stale)} item(s) in your cart were sold and have been removed.", "warning")

    cart_items = [{"cart_id": e.id, "item": e.item, "subtotal": e.item.price} for e in entries if e not in stale]
    return render_template(
        "cart.html",
        cart_items=cart_items,
        total=sum(row["subtotal"] for row in cart_items),
    )


@bp.route("/cart/add/<int:item_id>", methods=["POST"])
@login_required
def add_to_cart(item_id: int) -> ResponseReturnValue:
    """Add an available item to the cart and return to the previous page."""
    item = db.get_or_404(Item, item_id)
    error = _check_purchasable(item)
    if error:
        flash(error, "danger")
    elif _ensure_in_cart(item):
        flash(f'"{item.name}" added to cart!', "success")
    else:
        flash(f'"{item.name}" is already in your cart.', "info")
    return _redirect_back()


@bp.route("/cart/remove/<int:cart_id>", methods=["POST"])
@login_required
def remove_from_cart(cart_id: int) -> ResponseReturnValue:
    """Remove one of the current user's cart entries."""
    entry = db.get_or_404(Cart, cart_id)
    if entry.user_id != current_user.id:
        abort(404)
    db.session.delete(entry)
    db.session.commit()
    flash("Item removed from cart.", "info")
    return redirect(url_for(".cart_page"))


# ── PROFILE & ORDER HISTORY ──────────────────────────


@bp.route("/profile")
@login_required
def profile_page() -> ResponseReturnValue:
    """Wallet, stats and order history for the current user."""
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.date_ordered.desc()).all()
    return render_template(
        "profile.html",
        orders=orders,
        total_spent=sum(o.total_price for o in orders),
        total_orders=len(orders),
        owned_count=Item.query.filter_by(owner=current_user.id).count(),
    )


@bp.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id: int) -> ResponseReturnValue:
    """Single order; 404 for orders belonging to other users."""
    order = db.get_or_404(Order, order_id)
    if order.user_id != current_user.id:
        abort(404)  # don't reveal that the order exists
    return render_template("order_detail.html", order=order)


# ── CHECKOUT (JSON) ──────────────────────────────────
# Both endpoints are CSRF-protected: cart.html sends the token in X-CSRFToken.

# Provider ids are short ASCII tokens (e.g. order_Nx1..., pay_Nx1..., hex sig).
_PAYMENT_FIELD_RE = re.compile(r"^[A-Za-z0-9_]{1,128}$")
_PAYMENT_FIELDS = ("razorpay_order_id", "razorpay_payment_id", "razorpay_signature")


@bp.route("/cart/create-order", methods=["POST"])
@login_required
def create_razorpay_order() -> ResponseReturnValue:
    """Start checkout for the cart. Amount and items are fixed server-side."""
    try:
        intent = start_checkout(current_user)
    except CheckoutError as exc:
        return jsonify({"error": exc.message}), exc.status

    gateway = get_gateway()
    payload: dict[str, Any] = {
        "mode": gateway.name,
        "order_id": intent.provider_order_id,
        "amount": intent.amount_paise,
        "currency": intent.currency,
        "key": gateway.public_key,
        "name": current_user.username,
        "email": current_user.email_address,
    }
    if isinstance(gateway, MockGateway):
        # Dev/test only (config refuses mock mode in production): hand back what
        # Razorpay Checkout would return after a successful payment.
        payment_id, signature = gateway.simulate_payment(intent.provider_order_id)
        payload["mock_payment"] = {"razorpay_payment_id": payment_id, "razorpay_signature": signature}
    return jsonify(payload)


@bp.route("/cart/verify-payment", methods=["POST"])
@login_required
def verify_payment() -> ResponseReturnValue:
    """Verify the provider signature and fulfil the order's item snapshot."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not all(
        isinstance(data.get(f), str) and _PAYMENT_FIELD_RE.fullmatch(data[f]) for f in _PAYMENT_FIELDS
    ):
        return jsonify({"error": "Invalid payment payload."}), 400

    try:
        result = complete_checkout(
            current_user,
            order_id=data["razorpay_order_id"],
            payment_id=data["razorpay_payment_id"],
            signature=data["razorpay_signature"],
        )
    except CheckoutError as exc:
        return jsonify({"error": exc.message}), exc.status

    if not result.already_processed:
        if result.purchased:
            flash(f"Payment successful! You now own: {', '.join(result.purchased)}.", "success")
        if result.unavailable:
            flash(
                f"Sorry, {', '.join(result.unavailable)} sold out before your payment completed. "
                "You will be refunded for those items.",
                "warning",
            )
    return jsonify(
        {
            "success": True,
            "purchased": result.purchased,
            "unavailable": result.unavailable,
            "order_ids": result.order_ids,
        }
    )
