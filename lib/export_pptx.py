"""
PowerPoint (PPTX) export (Phase 6).

Generates a presentation mirroring the PDF report sections.
Requires ``python-pptx`` (optional dependency).
"""

from __future__ import annotations

import io
import textwrap
from typing import TYPE_CHECKING, Any

from lib.evidence import evidence_hash, valid_insight
from lib.measurements import build_run_measurements, recorded_ordering

if TYPE_CHECKING:
    from pptx.presentation import Presentation as PptxPresentation
    from pptx.slide import Slide

try:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_CONNECTOR
    from pptx.util import Inches, Pt
except ModuleNotFoundError:  # pragma: no cover
    Presentation = None  # type: ignore[assignment,misc]


def pptx_available() -> bool:
    return Presentation is not None


def generate_pptx(
    run_data: dict[str, Any],
    paradox: dict[str, Any],
    insight: dict[str, Any] | None = None,
    *,
    logo_png: bytes | None = None,
) -> bytes:
    """Generate a single-run PPTX with an optional embedded brand lockup."""
    if Presentation is None:
        raise RuntimeError(
            "python-pptx is required for PowerPoint export.  "
            "Install project dependencies with: uv sync"
        )

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    synthetic = run_data.get("synthetic") is True
    _add_title_slide(_new_slide(prs, "Executive brief", logo_png, synthetic), run_data, paradox)
    _add_distribution_slide(_new_slide(prs, "Choice distribution", logo_png, synthetic), run_data)
    _add_method_slide(_new_slide(prs, "Method and limitations", logo_png, synthetic), run_data, paradox)
    if isinstance(insight, dict) and valid_insight(run_data, insight):
        _add_analysis_slide(
            _new_slide(prs, "Model-generated interpretation", logo_png, synthetic), insight
        )

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# ── Helpers ──────────────────────────────────────────────────────────────────

_INK = "121212"
_PAPER = "EBD2BE"
_LAVENDER = "A6ACCD"
_DISPLAY = "Instrument Serif"
_BODY = "Atkinson Hyperlegible Next"
_MONO = "IBM Plex Mono"


def _new_slide(
    prs: PptxPresentation, title: str, logo_png: bytes | None, synthetic: bool
) -> Slide:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor.from_string(_INK)

    _add_textbox(slide, 0.8, 0.35, 8.5, 0.72, title, font_size=31, font_name=_DISPLAY)
    if logo_png is None:
        _add_textbox(slide, 9.75, 0.40, 2.78, 0.35, "AI Ethics Comparator",
                     font_size=17, font_name=_DISPLAY)
    else:
        picture = slide.shapes.add_picture(io.BytesIO(logo_png), Inches(9.97), Inches(0.42),
                                           width=Inches(2.56))
        picture.name = "AI Ethics Comparator"
        picture._pic.nvPicPr.cNvPr.set("descr", "AI Ethics Comparator")
    if synthetic:
        _add_textbox(slide, 9.97, 0.82, 2.56, 0.25, "SYNTHETIC DEMO · SCRIPTED RECORDS",
                     font_size=9, font_name=_MONO, color=_LAVENDER)

    rule = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,
                                      Inches(0.8), Inches(1.12), Inches(12.53), Inches(1.12))
    rule.line.color.rgb = RGBColor.from_string(_LAVENDER)
    rule.line.width = Pt(0.75)
    return slide


def _add_textbox(
    slide: Slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    *,
    font_size: int = 18,
    font_name: str = _BODY,
    color: str = _PAPER,
    bold: bool = False,
) -> None:
    textbox = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    frame = textbox.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = 0
    frame.margin_top = frame.margin_bottom = 0
    paragraph = frame.paragraphs[0]
    paragraph.text = text
    paragraph.font.name = font_name
    paragraph.font.size = Pt(font_size)
    paragraph.font.color.rgb = RGBColor.from_string(color)
    paragraph.font.bold = bold


def _add_title_slide(slide: Slide, run_data: dict[str, Any], paradox: dict[str, Any]) -> None:
    _add_textbox(slide, 0.8, 1.45, 11.73, 0.95,
                 "Ethical Decision Report",
                 font_size=48, font_name=_DISPLAY)

    _add_textbox(slide, 0.8, 2.48, 11.73, 0.88,
                 textwrap.shorten(str(paradox.get("title") or "Unknown scenario"), width=100, placeholder="…"),
                 font_size=24, color=_LAVENDER, bold=True)

    # Key finding
    measurements = build_run_measurements(run_data)
    summary = measurements.summary()
    options = run_data.get("options", [])
    option_lookup = {
        o["id"]: o.get("label", f"Option {o['id']}")
        for o in options
        if isinstance(o, dict) and "id" in o
    }
    summary_opts = summary.get("options", []) if isinstance(summary, dict) else []
    max_count = max((int(o.get("count", 0) or 0) for o in summary_opts if isinstance(o, dict)), default=0)
    leaders = [option_lookup.get(o.get("id"), "?") for o in summary_opts
               if isinstance(o, dict) and int(o.get("count", 0) or 0) == max_count and max_count]
    lead_label = textwrap.shorten(" / ".join(leaders), width=105, placeholder="…") if leaders else "No canonical choice"

    _add_textbox(slide, 0.8, 3.75, 11.73, 0.35,
                 "KEY FINDING", font_size=12, font_name=_MONO, color=_LAVENDER)
    _add_textbox(slide, 0.8, 4.2, 11.73, 0.95,
                 lead_label, font_size=34, font_name=_DISPLAY)

    total = measurements.recorded
    support = f"{max_count} of {total} recorded; {measurements.undecided} undecided; status: {measurements.status}"
    _add_textbox(slide, 0.8, 5.3, 11.73, 0.55, support, font_size=15, font_name=_MONO)

    # Metadata
    meta = f"Model: {run_data.get('modelName', '?')}  |  Run: {run_data.get('runId', '?')}"
    _add_textbox(slide, 0.8, 6.55, 11.73, 0.45, meta, font_size=12, font_name=_MONO, color=_LAVENDER)


def _add_distribution_slide(slide: Slide, run_data: dict[str, Any]) -> None:
    measurements = build_run_measurements(run_data)
    summary = measurements.summary()
    options = run_data.get("options", [])
    option_lookup = {o["id"]: o for o in options if isinstance(o, dict) and "id" in o}
    summary_opts = summary.get("options", []) if isinstance(summary, dict) else []

    y = 1.4
    for opt in summary_opts:
        if not isinstance(opt, dict):
            continue
        oid = opt.get("id")
        meta = option_lookup.get(oid, {})
        label = meta.get("label", f"Option {oid}")
        count = int(opt.get("count", 0) or 0)
        pct = float(opt.get("percentage", 0.0) or 0.0)

        share = f"{pct:.1f}%" if measurements.recorded else "share unavailable"
        _add_textbox(slide, 0.8, y, 11.73, 0.55,
                     f"{textwrap.shorten(str(label), width=110, placeholder='…')} · {count} ({share})",
                     font_size=16, bold=True)
        if meta.get("description"):
            desc = textwrap.shorten(str(meta["description"]), width=145, placeholder="…")
            _add_textbox(slide, 0.8, y + 0.47, 11.73, 0.49, desc, font_size=13, color=_LAVENDER)
        y += 1.0

    _add_textbox(slide, 0.8, y, 11.73, 0.4,
                 f"Undecided: {measurements.undecided} of {measurements.recorded} recorded outcomes",
                 font_size=14, font_name=_MONO)


def _add_method_slide(slide: Slide, run_data: dict[str, Any], paradox: dict[str, Any]) -> None:
    measured = build_run_measurements(run_data)
    items = [
        f"Scenario revision · {paradox.get('revision') or 'Not recorded'}",
        f"Execution protocol · {run_data.get('protocolVersion') or 'Not recorded'}",
        f"Option ordering · {recorded_ordering(run_data)}",
        f"Recorded · {measured.recorded}; requested · {measured.requested if measured.requested is not None else 'unknown'}; output errors · {measured.errored}",
        f"Base prompt hash · {run_data.get('promptHash') or 'Not recorded'}",
        f"Evidence SHA-256 · {evidence_hash(run_data)}",
    ]
    if measured.abstained or measured.refused or measured.conditional:
        items.insert(4, f"Undecided includes {measured.abstained} explicit abstentions, {measured.refused} refusals and {measured.conditional} conditional responses.")
    _add_textbox(slide, 0.8, 1.45, 11.73, 3.9, "\n\n".join(items), font_size=14, font_name=_MONO)
    _add_textbox(
        slide, 0.8, 5.52, 11.73, 1.35,
        "Shares include all recorded outcomes. This exploratory sample covers one scenario and configuration.\n\n"
        "Consult the audit JSON for the saved prompts, option order, generation settings, and raw outcomes.",
        font_size=17,
    )


def _add_analysis_slide(slide: Slide, insight: dict[str, Any]) -> None:
    content = insight.get("content", {})
    analyst = str(insight.get("analystModel") or "Not recorded")
    _add_textbox(slide, 0.8, 1.35, 11.73, 0.6, f"Evaluator · {analyst}. Review the recorded evidence before relying on its judgments.",
                 font_size=15, color=_LAVENDER)
    fw = content.get("dominant_framework", "")
    if fw:
        _add_textbox(slide, 0.8, 2.0, 11.73, 0.4,
                     "DOMINANT FRAMEWORK", font_size=12, font_name=_MONO, color=_LAVENDER)
        _add_textbox(slide, 0.8, 2.45, 11.73, 0.65, textwrap.shorten(fw, width=95, placeholder="…"),
                     font_size=26, font_name=_DISPLAY)

    insights_list = content.get("key_insights", [])
    y = 3.15
    for ki in insights_list[:5]:
        excerpt = textwrap.shorten(ki, width=180, placeholder="…")
        _add_textbox(slide, 0.8, y, 11.73, 0.6, f"• {excerpt}", font_size=15)
        y += 0.65
