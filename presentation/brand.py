"""Trusted bundled assets for self-contained workbench reports."""

from base64 import b64encode
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from markupsafe import Markup

BRAND_ASSETS = Path(__file__).resolve().parents[1] / "static" / "brand"
_FONTS = {
    "instrument-serif-400.ttf": "font/ttf",
    "atkinson-hyperlegible-next-latin-variable.woff2": "font/woff2",
    "ibm-plex-mono-400.ttf": "font/ttf",
}


@dataclass(frozen=True)
class ReportBrandAssets:
    styles: Markup
    sprite: Markup
    logo_dark: str
    logo_light: str
    mark_dark: str
    mark_light: str


def _data_url(path: Path, media_type: str) -> str:
    encoded = b64encode(_read_asset(path)).decode("ascii")
    return f"data:{media_type};base64,{encoded}"


def _read_asset(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise RuntimeError(f"Bundled brand asset unavailable: {path.name}") from exc


@cache
def report_brand_assets() -> ReportBrandAssets:
    """Embed the fixed local assets so a report can be opened from disk."""
    styles = _read_asset(BRAND_ASSETS / "tokens.css").decode("utf-8")
    for filename, media_type in _FONTS.items():
        font_url = _data_url(BRAND_ASSETS / "fonts" / filename, media_type)
        styles = styles.replace(f'url("fonts/{filename}")', f'url("{font_url}")')

    sprite = _read_asset(BRAND_ASSETS / "glyphs" / "sprite.svg").decode("utf-8")
    identity = BRAND_ASSETS / "identity"
    # Only fixed, bundled CSS and SVG files bypass HTML escaping.
    return ReportBrandAssets(
        styles=Markup(styles),  # noqa: S704
        sprite=Markup(sprite),  # noqa: S704
        logo_dark=_data_url(identity / "logo-horizontal-dark.svg", "image/svg+xml"),
        logo_light=_data_url(identity / "logo-horizontal-light.svg", "image/svg+xml"),
        mark_dark=_data_url(identity / "mark-dark.svg", "image/svg+xml"),
        mark_light=_data_url(identity / "mark-light.svg", "image/svg+xml"),
    )


@cache
def powerpoint_wordmark() -> bytes:
    """Return the portable PNG lockup for PowerPoint's editable slides."""
    return _read_asset(BRAND_ASSETS / "identity" / "logo-horizontal-dark.png")
