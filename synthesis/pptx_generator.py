"""
PPTX Generator — builds a 5–7 slide monthly presentation using python-pptx.

Output: outputs/monthly_presentation.pptx

Slide layout:
    1. Title slide
    2. Portfolio RAG summary table
    3. Trend analysis
    4. Emerging risks
    5. Budget & schedule aggregate
    6. Executive recommendations
    7. Appendix — score breakdown (optional)

Theme: dark navy title bar, white body, RAG colours for status cells.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent.parent / "outputs"
OUTPUT_PATH = OUTPUT_DIR / "monthly_presentation.pptx"

# ---------------------------------------------------------------------------
# Colour palette (RGB tuples)
# ---------------------------------------------------------------------------
NAVY = (13, 27, 64)          # dark navy — title bar background
WHITE = (255, 255, 255)
LIGHT_GREY = (245, 246, 248)
MID_GREY = (180, 184, 196)
DARK_TEXT = (30, 35, 50)
ACCENT_BLUE = (59, 130, 246)

RAG_FILL = {
    "GREEN": (34, 197, 94),    # vivid green
    "AMBER": (251, 191, 36),   # vivid amber
    "RED": (239, 68, 68),      # vivid red
}
RAG_TEXT_COLOR = {
    "GREEN": WHITE,
    "AMBER": DARK_TEXT,
    "RED": WHITE,
}
TREND_COLOR = {
    "improving": (34, 197, 94),
    "stable": (148, 163, 184),
    "degrading": (239, 68, 68),
}


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def _pt(points: float):
    """Convert points to EMU (English Metric Units) — 1pt = 12700 EMU."""
    from pptx.util import Pt
    return Pt(points)


def _inches(val: float):
    from pptx.util import Inches
    return Inches(val)


def _rgb(r: int, g: int, b: int):
    from pptx.dml.color import RGBColor
    return RGBColor(r, g, b)


def _set_cell_bg(cell, rgb_tuple: tuple[int, int, int]) -> None:
    """Fill a table cell with a solid colour."""
    from pptx.oxml.ns import qn
    from lxml import etree

    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    # Remove existing solidFill if any
    for existing in tcPr.findall(qn("a:solidFill")):
        tcPr.remove(existing)

    solidFill = etree.SubElement(tcPr, qn("a:solidFill"))
    srgbClr = etree.SubElement(solidFill, qn("a:srgbClr"))
    srgbClr.set("val", "{:02X}{:02X}{:02X}".format(*rgb_tuple))


def _set_cell_text(cell, text: str, bold: bool = False, font_size: float = 11,
                   color: tuple = WHITE, align=None) -> None:
    """Set cell text with formatting."""
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN

    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    if align is not None:
        p.alignment = align
    run = p.runs[0] if p.runs else p.add_run()
    run.text = text
    run.font.bold = bold
    run.font.size = Pt(font_size)
    run.font.color.rgb = RGBColor(*color)


def _add_title_bar(slide, prs_width, title_text: str, subtitle_text: str = "") -> None:
    """Add a full-width navy title bar at the top of the slide."""
    from pptx.util import Emu
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN

    bar_height = _inches(1.1)
    bar = slide.shapes.add_shape(
        1,  # MSO_SHAPE_TYPE.RECTANGLE = 1
        0, 0, prs_width, bar_height
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = _rgb(*NAVY)
    bar.line.fill.background()

    tf = bar.text_frame
    tf.word_wrap = False
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT

    run = p.add_run()
    run.text = title_text
    run.font.bold = True
    run.font.size = _pt(22)
    run.font.color.rgb = _rgb(*WHITE)

    if subtitle_text:
        from pptx.util import Pt
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.LEFT
        r2 = p2.add_run()
        r2.text = subtitle_text
        r2.font.size = Pt(11)
        r2.font.color.rgb = _rgb(*MID_GREY)
        r2.font.bold = False


def _add_body_background(slide, prs_width, prs_height) -> None:
    """Add a white body background below the title bar."""
    from pptx.util import Inches

    top = _inches(1.1)
    body = slide.shapes.add_shape(
        1, 0, top, prs_width, prs_height - top
    )
    body.fill.solid()
    body.fill.fore_color.rgb = _rgb(*WHITE)
    body.line.fill.background()
    # Send to back
    body.shape_id  # force evaluation
    sp = body._element
    sp.getparent().remove(sp)
    slide.shapes._spTree.insert(2, sp)


# ---------------------------------------------------------------------------
# Slide builders
# ---------------------------------------------------------------------------


def _slide1_title(prs, synthesis: dict[str, Any]) -> None:
    """Slide 1: Title."""
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN

    slide_layout = prs.slide_layouts[6]  # blank
    slide = prs.slides.add_slide(slide_layout)
    W, H = prs.slide_width, prs.slide_height

    # Full-slide navy background
    bg = slide.shapes.add_shape(1, 0, 0, W, H)
    bg.fill.solid()
    bg.fill.fore_color.rgb = _rgb(*NAVY)
    bg.line.fill.background()

    # Accent stripe
    stripe = slide.shapes.add_shape(1, 0, H - _inches(0.5), W, _inches(0.5))
    stripe.fill.solid()
    stripe.fill.fore_color.rgb = _rgb(*ACCENT_BLUE)
    stripe.line.fill.background()

    # Main title
    period = synthesis.get("period", date.today().strftime("%B %Y"))
    tb = slide.shapes.add_textbox(_inches(0.8), _inches(2.5), _inches(8), _inches(1.5))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    run = p.add_run()
    run.text = "Project Health Monthly Review"
    run.font.bold = True
    run.font.size = Pt(36)
    run.font.color.rgb = _rgb(*WHITE)

    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.LEFT
    r2 = p2.add_run()
    r2.text = period
    r2.font.size = Pt(28)
    r2.font.color.rgb = _rgb(*ACCENT_BLUE)
    r2.font.bold = True

    # Subtitle
    tb2 = slide.shapes.add_textbox(_inches(0.8), _inches(4.3), _inches(7), _inches(0.8))
    tf2 = tb2.text_frame
    p3 = tf2.paragraphs[0]
    r3 = p3.add_run()
    dist = synthesis.get("rag_distribution", {})
    r3.text = (
        f"Portfolio: {synthesis.get('project_count', 0)} projects   |   "
        f"Green: {dist.get('GREEN', 0)}   Amber: {dist.get('AMBER', 0)}   Red: {dist.get('RED', 0)}"
    )
    r3.font.size = Pt(14)
    r3.font.color.rgb = _rgb(*MID_GREY)


def _slide2_portfolio_table(prs, synthesis: dict[str, Any]) -> None:
    """Slide 2: Portfolio RAG table."""
    from pptx.util import Inches, Pt
    from pptx.enum.text import PP_ALIGN

    slide = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _add_body_background(slide, W, H)
    _add_title_bar(slide, W, "Portfolio RAG Status", synthesis.get("period", ""))

    summaries = synthesis.get("project_summaries", [])
    rows = len(summaries) + 1  # +1 header
    cols = 5

    table_top = _inches(1.3)
    table = slide.shapes.add_table(
        rows, cols,
        _inches(0.4), table_top,
        _inches(9.2), _inches(0.45) * rows
    ).table

    # Column headers
    headers = ["Project", "Status", "Score", "Trend", "Top Flag / Action"]
    col_widths = [_inches(2.8), _inches(1.0), _inches(0.8), _inches(0.7), _inches(3.9)]
    for i, (h, w) in enumerate(zip(headers, col_widths)):
        table.columns[i].width = w
        cell = table.cell(0, i)
        _set_cell_bg(cell, NAVY)
        _set_cell_text(cell, h, bold=True, font_size=10, color=WHITE, align=PP_ALIGN.CENTER)

    # Data rows
    for row_idx, ps in enumerate(summaries, start=1):
        status = ps.get("current_status", "AMBER")
        score = ps.get("current_score", 0.5)
        trend = ps.get("trend", "stable")
        symbol = ps.get("trend_symbol", "→")
        top_action = ps.get("recommended_action", ps.get("all_flags", ["—"])[0] if ps.get("all_flags") else "—")

        # Alternate row background
        row_bg = LIGHT_GREY if row_idx % 2 == 0 else WHITE

        # Project name
        c0 = table.cell(row_idx, 0)
        _set_cell_bg(c0, row_bg)
        _set_cell_text(c0, ps.get("project_name", ps.get("project_id")), bold=False,
                       font_size=10, color=DARK_TEXT)

        # Status badge
        c1 = table.cell(row_idx, 1)
        _set_cell_bg(c1, RAG_FILL[status])
        _set_cell_text(c1, status, bold=True, font_size=10,
                       color=RAG_TEXT_COLOR[status], align=PP_ALIGN.CENTER)

        # Score
        c2 = table.cell(row_idx, 2)
        _set_cell_bg(c2, row_bg)
        _set_cell_text(c2, f"{score:.3f}", font_size=10, color=DARK_TEXT, align=PP_ALIGN.CENTER)

        # Trend
        c3 = table.cell(row_idx, 3)
        _set_cell_bg(c3, row_bg)
        trend_rgb = TREND_COLOR.get(trend, MID_GREY)
        _set_cell_text(c3, symbol, bold=True, font_size=14, color=trend_rgb, align=PP_ALIGN.CENTER)

        # Top action
        c4 = table.cell(row_idx, 4)
        _set_cell_bg(c4, row_bg)
        _set_cell_text(c4, top_action[:100], font_size=9, color=DARK_TEXT)


def _slide3_trend_analysis(prs, synthesis: dict[str, Any]) -> None:
    """Slide 3: Trend analysis."""
    from pptx.util import Inches, Pt
    from pptx.enum.text import PP_ALIGN

    slide = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _add_body_background(slide, W, H)
    _add_title_bar(slide, W, "Trend Analysis", "What improved, degraded, or stayed the same")

    summaries = synthesis.get("project_summaries", [])
    improving = [s for s in summaries if s.get("trend") == "improving"]
    degrading = [s for s in summaries if s.get("trend") == "degrading"]
    stable = [s for s in summaries if s.get("trend") == "stable"]

    y = _inches(1.35)
    x_left = _inches(0.5)
    col_w = _inches(2.9)

    for label, projects, color in [
        ("↑ Improving", improving, (34, 197, 94)),
        ("→ Stable", stable, (148, 163, 184)),
        ("↓ Degrading", degrading, (239, 68, 68)),
    ]:
        x_offset = x_left + {"↑ Improving": 0, "→ Stable": _inches(3.3), "↓ Degrading": _inches(6.6)}.get(label, 0)

        # Section header box
        hdr = slide.shapes.add_shape(1, x_offset, y, col_w, _inches(0.35))
        hdr.fill.solid()
        hdr.fill.fore_color.rgb = _rgb(*color)
        hdr.line.fill.background()
        tf_h = hdr.text_frame
        ph = tf_h.paragraphs[0]
        ph.alignment = PP_ALIGN.CENTER
        rh = ph.add_run()
        rh.text = label
        rh.font.bold = True
        rh.font.size = Pt(12)
        rh.font.color.rgb = _rgb(*WHITE)

        # Project bullets
        bullet_top = y + _inches(0.45)
        for ps in projects:
            tb = slide.shapes.add_textbox(x_offset + _inches(0.1), bullet_top, col_w - _inches(0.2), _inches(0.8))
            tf = tb.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            r = p.add_run()
            r.text = f"• {ps.get('project_name', ps.get('project_id'))}"
            r.font.size = Pt(11)
            r.font.bold = True
            r.font.color.rgb = _rgb(*DARK_TEXT)

            p2 = tf.add_paragraph()
            r2 = p2.add_run()
            summary = ps.get("executive_summary", "")
            r2.text = summary[:120] + "…" if len(summary) > 120 else summary
            r2.font.size = Pt(9)
            r2.font.color.rgb = _rgb(100, 105, 120)

            bullet_top += _inches(1.1)


def _slide4_emerging_risks(prs, synthesis: dict[str, Any]) -> None:
    """Slide 4: Emerging risks."""
    from pptx.util import Inches, Pt

    slide = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _add_body_background(slide, W, H)
    _add_title_bar(slide, W, "Emerging Risks", "Cross-project risks requiring attention")

    summaries = synthesis.get("project_summaries", [])

    # Collect top flags from Amber/Red projects
    risks: list[dict] = []
    for ps in summaries:
        if ps.get("current_status") in ("AMBER", "RED"):
            for flag in ps.get("all_flags", [])[:3]:
                risks.append({
                    "project": ps.get("project_name", ps.get("project_id")),
                    "status": ps.get("current_status"),
                    "risk": flag,
                })
        if len(risks) >= 5:
            break

    y_start = _inches(1.35)
    for i, risk in enumerate(risks[:5]):
        status = risk["status"]
        risk_color = RAG_FILL[status]

        # Risk number badge
        badge = slide.shapes.add_shape(
            1,
            _inches(0.4), y_start + i * _inches(0.85),
            _inches(0.35), _inches(0.35)
        )
        badge.fill.solid()
        badge.fill.fore_color.rgb = _rgb(*risk_color)
        badge.line.fill.background()
        tf_b = badge.text_frame
        from pptx.enum.text import PP_ALIGN
        tf_b.paragraphs[0].alignment = PP_ALIGN.CENTER
        rb = tf_b.paragraphs[0].add_run()
        rb.text = str(i + 1)
        rb.font.bold = True
        rb.font.size = _pt(11)
        rb.font.color.rgb = _rgb(*WHITE)

        # Risk text box
        tb = slide.shapes.add_textbox(
            _inches(0.95), y_start + i * _inches(0.85) - _inches(0.05),
            _inches(8.7), _inches(0.8)
        )
        tf = tb.text_frame
        tf.word_wrap = True

        p1 = tf.paragraphs[0]
        r1 = p1.add_run()
        r1.text = risk["risk"]
        r1.font.bold = True
        r1.font.size = _pt(12)
        r1.font.color.rgb = _rgb(*DARK_TEXT)

        p2 = tf.add_paragraph()
        r2 = p2.add_run()
        r2.text = f"Project: {risk['project']}"
        r2.font.size = _pt(9)
        r2.font.color.rgb = _rgb(120, 125, 140)


def _slide5_budget_schedule(prs, synthesis: dict[str, Any]) -> None:
    """Slide 5: Budget & schedule aggregate summary."""
    from pptx.util import Inches, Pt
    from pptx.enum.text import PP_ALIGN

    slide = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _add_body_background(slide, W, H)
    _add_title_bar(slide, W, "Budget & Schedule Summary", "Portfolio-level financials and milestone status")

    stats = synthesis.get("aggregate_stats", {})
    summaries = synthesis.get("project_summaries", [])

    planned = stats.get("total_budget_planned", 0)
    actual = stats.get("total_budget_actual", 0)
    variance_pct = stats.get("budget_variance_pct")
    total_ms = stats.get("total_milestones", 0)

    # 2-column layout: left = budget, right = milestone table
    # Budget card
    card_x, card_y, card_w, card_h = _inches(0.5), _inches(1.4), _inches(4.2), _inches(2.5)
    card = slide.shapes.add_shape(1, card_x, card_y, card_w, card_h)
    card.fill.solid()
    card.fill.fore_color.rgb = _rgb(*LIGHT_GREY)
    card.line.color.rgb = _rgb(*MID_GREY)

    tb = slide.shapes.add_textbox(card_x + _inches(0.2), card_y + _inches(0.15), card_w - _inches(0.4), card_h - _inches(0.3))
    tf = tb.text_frame
    tf.word_wrap = True

    items = [
        ("Portfolio Budget (Planned)", f"${planned:,.0f}"),
        ("Portfolio Budget (Actual)", f"${actual:,.0f}"),
        ("Budget Variance", f"{variance_pct:+.1f}%" if variance_pct is not None else "N/A"),
        ("Total Milestones", str(total_ms)),
    ]
    for label, value in items:
        p = tf.add_paragraph() if tf.paragraphs[0].runs else tf.paragraphs[0]
        r = p.add_run()
        r.text = f"{label}:"
        r.font.size = _pt(10)
        r.font.color.rgb = _rgb(100, 105, 120)

        pv = tf.add_paragraph()
        rv = pv.add_run()
        rv.text = value
        rv.font.size = _pt(18)
        rv.font.bold = True
        rv.font.color.rgb = _rgb(*DARK_TEXT)

        tf.add_paragraph()  # spacer

    # Per-project dimension table (right side)
    rows = len(summaries) + 1
    table = slide.shapes.add_table(
        rows, 4,
        _inches(5.0), _inches(1.4),
        _inches(4.8), _inches(0.38) * rows
    ).table

    hdrs = ["Project", "Budget Score", "Schedule Score", "Milestone Score"]
    for i, h in enumerate(hdrs):
        c = table.cell(0, i)
        _set_cell_bg(c, NAVY)
        _set_cell_text(c, h, bold=True, font_size=9, color=WHITE, align=PP_ALIGN.CENTER)

    for ri, ps in enumerate(summaries, 1):
        dim = ps.get("dimension_scores", {})
        vals = [
            ps.get("project_name", ps.get("project_id"))[:22],
            f"{dim.get('budget', 0):.3f}",
            f"{dim.get('schedule', 0):.3f}",
            f"{dim.get('milestones', 0):.3f}",
        ]
        row_bg = LIGHT_GREY if ri % 2 == 0 else WHITE
        for ci, val in enumerate(vals):
            c = table.cell(ri, ci)
            # Colour score cells by threshold
            if ci > 0:
                score = float(val)
                if score < 0.40:
                    cell_bg = (220, 252, 231)
                elif score < 0.70:
                    cell_bg = (254, 249, 195)
                else:
                    cell_bg = (254, 226, 226)
                _set_cell_bg(c, cell_bg)
            else:
                _set_cell_bg(c, row_bg)
            _set_cell_text(c, val, font_size=9, color=DARK_TEXT,
                           align=PP_ALIGN.CENTER if ci > 0 else PP_ALIGN.LEFT)


def _slide6_recommendations(prs, synthesis: dict[str, Any]) -> None:
    """Slide 6: Executive recommendations."""
    from pptx.util import Inches, Pt

    slide = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _add_body_background(slide, W, H)
    _add_title_bar(slide, W, "Executive Recommendations", "Actions for the steering committee")

    bullets = synthesis.get("insight_bullets", [])
    if not bullets:
        bullets = ["No synthesis insights available — review individual project reports."]

    y = _inches(1.4)
    for i, bullet in enumerate(bullets[:5]):
        # Number badge
        badge = slide.shapes.add_shape(1, _inches(0.5), y, _inches(0.4), _inches(0.4))
        badge.fill.solid()
        badge.fill.fore_color.rgb = _rgb(*ACCENT_BLUE)
        badge.line.fill.background()
        from pptx.enum.text import PP_ALIGN
        tf_b = badge.text_frame
        tf_b.paragraphs[0].alignment = PP_ALIGN.CENTER
        rb = tf_b.paragraphs[0].add_run()
        rb.text = str(i + 1)
        rb.font.bold = True
        rb.font.size = _pt(11)
        rb.font.color.rgb = _rgb(*WHITE)

        # Bullet text
        tb = slide.shapes.add_textbox(_inches(1.1), y - _inches(0.05), _inches(8.5), _inches(0.85))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        r = p.add_run()
        r.text = bullet
        r.font.size = _pt(12)
        r.font.color.rgb = _rgb(*DARK_TEXT)

        y += _inches(0.95)


def _slide7_appendix(prs, synthesis: dict[str, Any]) -> None:
    """Slide 7: Appendix — score breakdown per project."""
    from pptx.util import Inches, Pt
    from pptx.enum.text import PP_ALIGN

    slide = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _add_body_background(slide, W, H)
    _add_title_bar(slide, W, "Appendix — Score Breakdown", "Per-project dimension scores")

    summaries = synthesis.get("project_summaries", [])
    dims = ["schedule", "budget", "milestones", "blockers", "sentiment"]
    rows = len(summaries) + 1
    cols = len(dims) + 2  # project name + status + 5 dims

    table = slide.shapes.add_table(
        rows, cols,
        _inches(0.3), _inches(1.4),
        _inches(9.4), _inches(0.38) * rows
    ).table

    hdrs = ["Project", "Status"] + [d.capitalize() for d in dims]
    col_widths = [_inches(2.5), _inches(0.9)] + [_inches(1.2)] * len(dims)
    for i, (h, w) in enumerate(zip(hdrs, col_widths)):
        table.columns[i].width = w
        c = table.cell(0, i)
        _set_cell_bg(c, NAVY)
        _set_cell_text(c, h, bold=True, font_size=9, color=WHITE, align=PP_ALIGN.CENTER)

    for ri, ps in enumerate(summaries, 1):
        status = ps.get("current_status", "AMBER")
        dim_scores = ps.get("dimension_scores", {})
        row_bg = LIGHT_GREY if ri % 2 == 0 else WHITE

        c0 = table.cell(ri, 0)
        _set_cell_bg(c0, row_bg)
        _set_cell_text(c0, ps.get("project_name", ps.get("project_id"))[:28], font_size=9, color=DARK_TEXT)

        c1 = table.cell(ri, 1)
        _set_cell_bg(c1, RAG_FILL[status])
        _set_cell_text(c1, status, bold=True, font_size=9,
                       color=RAG_TEXT_COLOR[status], align=PP_ALIGN.CENTER)

        for di, dim in enumerate(dims):
            score = dim_scores.get(dim, 0.0)
            ci = di + 2
            if score < 0.40:
                cell_bg = (220, 252, 231)
            elif score < 0.70:
                cell_bg = (254, 249, 195)
            else:
                cell_bg = (254, 226, 226)
            c = table.cell(ri, ci)
            _set_cell_bg(c, cell_bg)
            _set_cell_text(c, f"{score:.3f}", font_size=9, color=DARK_TEXT, align=PP_ALIGN.CENTER)


# ---------------------------------------------------------------------------
# Main builder
# ---------------------------------------------------------------------------


def build_presentation(synthesis: dict[str, Any], output_path: Path | None = None) -> Path:
    """
    Build the monthly presentation PPTX from synthesis data.

    Args:
        synthesis:    Output from monthly_synthesis.run_synthesis().
        output_path:  Optional override for output file path.

    Returns:
        Path to the saved PPTX file.
    """
    try:
        from pptx import Presentation
        from pptx.util import Inches
    except ImportError as exc:
        raise RuntimeError("python-pptx not installed. Run: pip install python-pptx") from exc

    prs = Presentation()
    prs.slide_width = Inches(10)
    prs.slide_height = Inches(5.625)  # 16:9

    _slide1_title(prs, synthesis)
    _slide2_portfolio_table(prs, synthesis)
    _slide3_trend_analysis(prs, synthesis)
    _slide4_emerging_risks(prs, synthesis)
    _slide5_budget_schedule(prs, synthesis)
    _slide6_recommendations(prs, synthesis)
    _slide7_appendix(prs, synthesis)

    dest = Path(output_path) if output_path else OUTPUT_PATH
    dest.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(dest))
    logger.info("Presentation saved: %s", dest)
    print(f"✔  Presentation saved: {dest}")
    return dest
