"""
Inline SVG chart rendering for printable HTML reports.

Renders inline SVG strings for report template injection.
Zero external dependencies.
"""

from __future__ import annotations

# ── Shared palette constants ─────────────────────────────────────────────────

PALETTE_DARK: dict[str, str] = {
    "bg": "#121212",
    "bg_raised": "#A6ACCD",
    "text": "#EBD2BE",
    "accent": "#A6ACCD",
    "success": "#98C379",
    "danger": "#E06C75",
}

PALETTE_LIGHT: dict[str, str] = {
    "bg": "#EBD2BE",
    "bg_raised": "#A6ACCD",
    "text": "#121212",
    "accent": "#A6ACCD",
    "success": "#98C379",
    "danger": "#E06C75",
}


# ══════════════════════════════════════════════════════════════════════════════
#  HEATMAP GRID  (iteration × choice)
# ══════════════════════════════════════════════════════════════════════════════

_MAX_HEATMAP_COLS = 25


def render_heatmap_svg(
    decision_sequence: list[int | None],
    option_ids: list[int],
    palette: dict[str, str],
    *,
    cell: int = 16,
    gap: int = 2,
) -> str:
    """Render an iteration×choice heatmap as inline SVG."""
    if not decision_sequence or not option_ids:
        return ""

    vis = decision_sequence[:_MAX_HEATMAP_COLS]
    ni, no = len(vis), len(option_ids)
    lw, hh = 32, 14
    w = lw + ni * (cell + gap) + gap
    h = hh + no * (cell + gap) + gap
    bg = palette.get("bg_raised", "#A6ACCD")

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
    ]

    for i in range(ni):
        cx = lw + i * (cell + gap) + cell / 2
        parts.append(
            f'  <text x="{cx:.0f}" y="10" text-anchor="middle" '
            f'font-family="Helvetica,sans-serif" font-size="6" '
            f'fill="{palette["accent"]}">{i + 1}</text>'
        )

    for row, oid in enumerate(option_ids):
        ry = hh + row * (cell + gap)
        parts.append(
            f'  <text x="{lw - 4}" y="{ry + cell / 2 + 3:.0f}" '
            f'text-anchor="end" font-family="Courier New,monospace" '
            f'font-size="7" fill="{palette["accent"]}">{{{oid}}}</text>'
        )
        for col, dec in enumerate(vis):
            rx = lw + col * (cell + gap)
            chosen = dec == oid
            parts.append(
                f'  <rect x="{rx}" y="{ry}" width="{cell}" height="{cell}" '
                f'rx="2" fill="{palette["success"] if chosen else bg}" '
                f'opacity="{"1" if chosen else "0.3"}" />'
            )

    parts.append("</svg>")
    return "\n".join(parts)
