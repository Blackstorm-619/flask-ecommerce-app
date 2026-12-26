"""Cart and ownership rules shared by the Jinja pages and the JSON API."""

from __future__ import annotations

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from market.extensions import db
from market.models import Cart, Item


class CartError(Exception):
    """The item cannot be added to the cart. ``status`` is an HTTP code."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def check_purchasable(user_id: int, item: Item) -> None:
    """Raise :class:`CartError` if ``user_id`` cannot buy ``item``."""
    if item.owner == user_id:
        raise CartError(f'You already own "{item.name}".')
    if not item.is_available:
        raise CartError(f'"{item.name}" is no longer available.')


def add_item(user_id: int, item: Item) -> bool:
    """Add ``item`` to the user's cart.

    Returns:
        True if added, False if it was already in the cart.

    Raises:
        CartError: if the item is owned by the user or already sold.

    """
    check_purchasable(user_id, item)
    if Cart.query.filter_by(user_id=user_id, item_id=item.id).first():
        return False
    db.session.add(Cart(user_id=user_id, item_id=item.id))
    try:
        db.session.commit()
    except IntegrityError:  # concurrent double-submit hit the unique constraint
        db.session.rollback()
        return False
    return True


def remove_item(user_id: int, item_id: int) -> bool:
    """Remove ``item_id`` from the user's cart. Returns False if it wasn't there."""
    removed = Cart.query.filter_by(user_id=user_id, item_id=item_id).delete()
    db.session.commit()
    return removed > 0


def active_entries(user_id: int) -> tuple[list[Cart], int]:
    """Return the user's purchasable cart entries, pruning sold items.

    Returns:
        ``(entries, removed_count)`` where ``removed_count`` is how many stale
        entries (items bought by someone else) were deleted.

    """
    entries = Cart.query.filter_by(user_id=user_id).order_by(Cart.id).all()
    stale = [e for e in entries if not e.item.is_available]
    for entry in stale:
        db.session.delete(entry)
    if stale:
        db.session.commit()
    return [e for e in entries if e not in stale], len(stale)


def relist_item(user_id: int, item_id: int) -> bool:
    """Put an item ``user_id`` owns back on sale. Returns False if they don't own it.

    A single conditional UPDATE, so a double submit or a race cannot relist an
    item the caller no longer owns. The wallet is display-only: no credit.
    """
    result = db.session.execute(update(Item).where(Item.id == item_id, Item.owner == user_id).values(owner=None))
    if getattr(result, "rowcount", 0) != 1:
        db.session.rollback()
        return False
    db.session.commit()
    return True
