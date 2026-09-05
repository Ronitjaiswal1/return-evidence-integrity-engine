"""
Demo/development product catalog for the SKU-consistency signal.

*** THIS IS NOT REAL MERCHANT CATALOG DATA. *** It is a small, fixed set of
generic, non-branded, programmatically DRAWN placeholder products, used only
so this phase has something concrete to compare evidence against. Every
"reference image" below is generated at seed time by simple deterministic
PIL drawing code -- nothing is downloaded, scraped, or copied from any real
product photography, which avoids both a copyright concern and any
implication that this represents a real merchant's inventory.

Each fixture is a (sku, name, category, description, image_generator)
tuple. `image_generator` is a zero-argument callable returning a fresh PIL
Image each time it's called -- used both by the seeding code (to create the
catalog's reference image) and directly by tests (to build "evidence that
should match/mismatch this SKU" without duplicating the drawing logic).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PIL import Image, ImageDraw

CatalogImageGenerator = Callable[[], Image.Image]

_CANVAS_SIZE = (640, 480)


def _canvas(background: tuple[int, int, int]) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", _CANVAS_SIZE, color=background)
    return image, ImageDraw.Draw(image)


def _generate_smartphone() -> Image.Image:
    image, draw = _canvas((235, 235, 240))
    w, h = _CANVAS_SIZE
    # A dark, rounded slate -- a generic smartphone silhouette.
    draw.rounded_rectangle([w * 0.38, h * 0.12, w * 0.62, h * 0.88], radius=18, fill=(25, 25, 30))
    draw.rectangle([w * 0.40, h * 0.16, w * 0.60, h * 0.80], fill=(60, 90, 150))
    return image


def _generate_backpack() -> Image.Image:
    image, draw = _canvas((245, 245, 245))
    w, h = _CANVAS_SIZE
    # A black rounded body with two straps -- a generic backpack silhouette.
    draw.rounded_rectangle([w * 0.28, h * 0.22, w * 0.72, h * 0.85], radius=40, fill=(15, 15, 15))
    draw.rectangle([w * 0.35, h * 0.10, w * 0.42, h * 0.30], fill=(20, 20, 20))
    draw.rectangle([w * 0.58, h * 0.10, w * 0.65, h * 0.30], fill=(20, 20, 20))
    return image


def _generate_running_shoe() -> Image.Image:
    image, draw = _canvas((250, 250, 245))
    w, h = _CANVAS_SIZE
    # An elongated sole + upper -- a generic running-shoe silhouette.
    draw.ellipse([w * 0.12, h * 0.55, w * 0.85, h * 0.80], fill=(230, 230, 230))
    draw.polygon(
        [(w * 0.15, h * 0.60), (w * 0.30, h * 0.30), (w * 0.70, h * 0.35), (w * 0.80, h * 0.62)],
        fill=(40, 110, 200),
    )
    return image


def _generate_headphones() -> Image.Image:
    image, draw = _canvas((240, 240, 240))
    w, h = _CANVAS_SIZE
    # Two ear cups joined by a headband arc -- a generic headphones silhouette.
    draw.arc([w * 0.25, h * 0.10, w * 0.75, h * 0.65], start=180, end=360, width=14, fill=(30, 30, 30))
    draw.ellipse([w * 0.18, h * 0.45, w * 0.38, h * 0.75], fill=(30, 30, 30))
    draw.ellipse([w * 0.62, h * 0.45, w * 0.82, h * 0.75], fill=(30, 30, 30))
    return image


def _generate_coffee_machine() -> Image.Image:
    image, draw = _canvas((235, 230, 225))
    w, h = _CANVAS_SIZE
    # A boxy body with a carafe -- a generic coffee-machine silhouette.
    draw.rectangle([w * 0.30, h * 0.15, w * 0.70, h * 0.55], fill=(70, 70, 75))
    draw.rectangle([w * 0.35, h * 0.55, w * 0.65, h * 0.62], fill=(40, 40, 45))
    draw.ellipse([w * 0.38, h * 0.62, w * 0.62, h * 0.88], fill=(120, 70, 40))
    return image


@dataclass(frozen=True)
class CatalogFixture:
    sku: str
    name: str
    category: str
    description: str
    image_generator: CatalogImageGenerator


CATALOG_FIXTURES: tuple[CatalogFixture, ...] = (
    CatalogFixture(
        sku="DEMO-PHONE-001",
        name="Generic Smartphone",
        category="Electronics",
        description="A generic slate-style smartphone. Demo/development catalog entry only.",
        image_generator=_generate_smartphone,
    ),
    CatalogFixture(
        sku="DEMO-BACKPACK-001",
        name="Black Backpack",
        category="Bags",
        description="A generic black backpack. Demo/development catalog entry only.",
        image_generator=_generate_backpack,
    ),
    CatalogFixture(
        sku="DEMO-SHOE-001",
        name="Running Shoe",
        category="Footwear",
        description="A generic running shoe. Demo/development catalog entry only.",
        image_generator=_generate_running_shoe,
    ),
    CatalogFixture(
        sku="DEMO-HEADPHONES-001",
        name="Wireless Headphones",
        category="Electronics",
        description="Generic over-ear wireless headphones. Demo/development catalog entry only.",
        image_generator=_generate_headphones,
    ),
    CatalogFixture(
        sku="DEMO-COFFEEMAKER-001",
        name="Coffee Machine",
        category="Appliances",
        description="A generic coffee machine. Demo/development catalog entry only.",
        image_generator=_generate_coffee_machine,
    ),
)
