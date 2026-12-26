"""Custom ``flask`` CLI commands.

Usage::

    flask db upgrade   # create / migrate the schema
    flask seed         # insert demo catalogue (idempotent)
"""

from __future__ import annotations

import click
from flask import Flask

from market.extensions import db
from market.models import Item

# (name, price in INR, 12-digit barcode, description)
SEED_ITEMS: tuple[tuple[str, int, str, str], ...] = (
    # Electronics
    (
        "Wireless Earbuds",
        2999,
        "100000000001",
        "Compact wireless earbuds with active noise cancellation, 24hr battery life, and IPX5 water "
        "resistance. Perfect for workouts and commutes.",
    ),
    (
        "Mechanical Keyboard",
        4499,
        "100000000002",
        "TKL mechanical keyboard with Cherry MX Brown switches, RGB backlight, and a durable aluminium "
        "frame. Tactile and satisfying to type on.",
    ),
    (
        "USB-C Hub",
        1299,
        "100000000003",
        "7-in-1 USB-C hub with 4K HDMI, 100W PD charging, 2x USB-A 3.0, SD card reader, and microSD slot."
        " Compatible with all USB-C laptops.",
    ),
    (
        "Webcam 1080p",
        3199,
        "100000000004",
        "Full HD 1080p webcam with built-in stereo microphone, auto light correction, and plug-and-play "
        "USB. Great for video calls and streaming.",
    ),
    (
        "Portable Charger",
        1899,
        "100000000005",
        "20,000mAh power bank with 65W fast charging, dual USB-A + USB-C output, and an LED power "
        "indicator. Charges laptops, phones, and tablets.",
    ),
    # Accessories
    (
        "Laptop Stand",
        999,
        "100000000006",
        "Adjustable aluminium laptop stand with six height settings, foldable design, and non-slip pads. "
        "Reduces neck strain during long work sessions.",
    ),
    (
        "Mouse Pad XL",
        599,
        "100000000007",
        "Extended gaming mouse pad (90x40cm) with a smooth micro-woven surface, anti-slip rubber base, "
        "and stitched edges that resist fraying.",
    ),
    (
        "Cable Organiser",
        349,
        "100000000008",
        "Set of 10 reusable silicone cable ties and a cable management box for keeping your desk tidy. "
        "Works with all cable thicknesses.",
    ),
    (
        "Monitor Light Bar",
        2199,
        "100000000009",
        "USB-powered LED monitor light bar with touch controls, adjustable colour temperature "
        "(2700K–6500K), and zero screen glare design.",
    ),
    (
        "Ergonomic Mouse",
        2599,
        "100000000010",
        "Vertical ergonomic mouse that keeps your wrist in a natural handshake position. 6 programmable "
        "buttons, 1600 DPI, wireless 2.4GHz receiver.",
    ),
    # Gaming
    (
        "Controller Stand",
        699,
        "100000000011",
        "Dual controller charging stand compatible with PS5 and Xbox controllers. LED indicator, 4hr full"
        " charge, and a compact footprint for your desk.",
    ),
    (
        "Gaming Headset",
        3799,
        "100000000012",
        "Surround sound gaming headset with 50mm drivers, retractable noise-cancelling mic, memory foam "
        "ear cups, and compatibility with PC, PS, and Xbox.",
    ),
    # Stationery / Desk
    (
        "Desk Lamp LED",
        1499,
        "100000000013",
        "Architect-style LED desk lamp with 5 brightness levels, 3 colour modes, USB charging port on the"
        " base, and a sturdy clamp mount.",
    ),
    (
        "Notebook A5",
        299,
        "100000000014",
        "A5 hardcover dotted notebook with 200 pages of 100gsm ivory paper. Lay-flat binding, ribbon "
        "bookmark, and an elastic closure band.",
    ),
    (
        "Pen Set 12pc",
        449,
        "100000000015",
        "Set of 12 gel pens in assorted colours with 0.5mm tips. Smooth ink flow, quick-dry formula, and "
        "comfortable rubber grip for long writing sessions.",
    ),
)


def seed_items() -> tuple[int, int]:
    """Insert any missing demo items. Returns ``(added, skipped)``.

    Idempotent: items whose name already exists are skipped.
    """
    existing = {name for (name,) in db.session.query(Item.name)}
    added = 0
    for name, price, barcode, description in SEED_ITEMS:
        if name in existing:
            continue
        db.session.add(Item(name=name, price=price, barcode=barcode, description=description))
        added += 1
    db.session.commit()
    return added, len(SEED_ITEMS) - added


def register_cli(app: Flask) -> None:
    """Attach custom CLI commands to ``app``."""

    @app.cli.command("seed")
    def seed_command() -> None:
        """Populate the database with the demo product catalogue."""
        added, skipped = seed_items()
        click.echo(f"Seed complete: {added} items added, {skipped} already existed.")
