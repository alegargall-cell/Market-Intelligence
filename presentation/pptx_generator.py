"""
McKinsey-style PowerPoint generator using python-pptx + matplotlib.

Design language:
  - White background, dark navy text, red accent line
  - Every slide: strategic "so what" headline (not a descriptive title)
  - Minimal text — bullets max 8 words, charts speak louder
  - Slides: Executive Summary → Market Overview → KPIs & KSFs →
            Competitive Matrix → Who Wins Where → Whitespace → Conclusions

Charts are generated with matplotlib, saved to in-memory BytesIO, and
embedded directly into slides (no temp files).
"""
from __future__ import annotations

import io
import textwrap
from pathlib import Path
from datetime import datetime
from typing import Any

import matplotlib
matplotlib.use("Agg")  # non-interactive backend
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor

# ---------------------------------------------------------------------------
# Brand colours
# ---------------------------------------------------------------------------
NAVY = RGBColor(0x1F, 0x38, 0x64)
RED = RGBColor(0xC0, 0x00, 0x00)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LIGHT_GREY = RGBColor(0xF2, 0xF2, 0xF2)
MID_GREY = RGBColor(0xBF, 0xBF, 0xBF)
DARK_GREY = RGBColor(0x40, 0x40, 0x40)

# Matplotlib hex equivalents
_NAVY_HEX = "#1F3864"
_RED_HEX = "#C00000"
_LGREY_HEX = "#F2F2F2"
_MGREY_HEX = "#BFBFBF"

# Heatmap score colour scale
_SCORE_COLORS = {
    (8, 11): "#1A5276",   # dark navy — excellent
    (6, 8):  "#2E75B6",   # blue — good
    (4, 6):  "#AED6F1",   # light blue — average
    (0, 4):  "#FADBD8",   # light red — weak
}

def _score_color(score: float) -> str:
    for (lo, hi), color in _SCORE_COLORS.items():
        if lo <= score < hi:
            return color
    return "#FFFFFF"

def _text_color_for_bg(score: float) -> str:
    return "white" if score >= 6 else "black"


# ---------------------------------------------------------------------------
# Slide dimensions  (10" × 7.5")
# ---------------------------------------------------------------------------
SLIDE_W = Inches(10)
SLIDE_H = Inches(7.5)

# Layout zones (in inches → converted inside add_* helpers)
_HEADER_Y   = 0.0
_HEADER_H   = 0.45      # thin top stripe for branding
_HEADLINE_Y = 0.45
_HEADLINE_H = 0.75
_DIVIDER_Y  = 1.20      # thin red accent line
_BODY_Y     = 1.32
_BODY_H     = 5.78
_FOOTER_Y   = 7.10
_FOOTER_H   = 0.40
_LM         = 0.40      # left margin
_RM         = 0.40      # right margin
_CONTENT_W  = 10 - _LM - _RM   # 9.2 inches


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------

def _rgb(color: RGBColor):
    """Return a (r,g,b) tuple 0–255 from RGBColor."""
    return (color[0], color[1], color[2])


def _add_shape(slide, x, y, w, h, fill: RGBColor | None = None, line: bool = False):
    from pptx.util import Inches
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    shape = slide.shapes.add_shape(
        1,  # MSO_SHAPE_TYPE.RECTANGLE
        Inches(x), Inches(y), Inches(w), Inches(h)
    )
    shape.line.fill.background()  # no line by default
    if fill:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
    else:
        shape.fill.background()
    if not line:
        shape.line.fill.background()
    return shape


def _add_text(slide, text: str, x, y, w, h,
              font_name="Calibri", font_size=12, bold=False, italic=False,
              color: RGBColor = NAVY, align=PP_ALIGN.LEFT, wrap=True) -> Any:
    from pptx.util import Inches, Pt
    tf = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf.word_wrap = wrap
    frame = tf.text_frame
    frame.word_wrap = wrap
    p = frame.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = font_name
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return tf


def _add_image(slide, img_bytes: io.BytesIO, x, y, w, h):
    from pptx.util import Inches
    img_bytes.seek(0)
    slide.shapes.add_picture(img_bytes, Inches(x), Inches(y), Inches(w), Inches(h))


def _fig_to_bytes(fig) -> io.BytesIO:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight",
                facecolor="white", edgecolor="none")
    buf.seek(0)
    plt.close(fig)
    return buf


# ---------------------------------------------------------------------------
# Per-slide chrome  (header stripe + headline + divider + footer)
# ---------------------------------------------------------------------------

def _apply_chrome(slide, headline: str, page_num: int, total: int, market: str):
    # Top navy stripe
    _add_shape(slide, 0, _HEADER_Y, 10, _HEADER_H, fill=NAVY)
    # Market label in stripe
    _add_text(slide, f"Competitive Analysis — {market.title()}", _LM, _HEADER_Y + 0.05,
              7, 0.35, font_size=8, color=WHITE)
    # Date top-right
    _add_text(slide, datetime.now().strftime("%b %Y"),
              10 - 1.5, _HEADER_Y + 0.05, 1.1, 0.35,
              font_size=8, color=WHITE, align=PP_ALIGN.RIGHT)

    # Headline — the "so what"
    _add_text(slide, headline,
              _LM, _HEADLINE_Y, _CONTENT_W, _HEADLINE_H,
              font_name="Calibri Light", font_size=22, bold=False, color=NAVY,
              align=PP_ALIGN.LEFT, wrap=True)

    # Red accent divider
    _add_shape(slide, _LM, _DIVIDER_Y, _CONTENT_W, 0.04, fill=RED)

    # Footer
    _add_shape(slide, 0, _FOOTER_Y, 10, _FOOTER_H, fill=LIGHT_GREY)
    _add_text(slide, f"Slide {page_num} of {total}", 9 - 0.8, _FOOTER_Y + 0.08, 1.2, 0.25,
              font_size=8, color=DARK_GREY, align=PP_ALIGN.RIGHT)


# ---------------------------------------------------------------------------
# Chart generators
# ---------------------------------------------------------------------------

def _heatmap_chart(analysis: dict) -> io.BytesIO:
    """Full competitive matrix heatmap."""
    kpi_names = [k["name"] for k in analysis["kpis"]]
    ksf_names = [k["name"] for k in analysis["ksfs"]]
    all_dims  = kpi_names + ksf_names
    competitors = [s["name"] for s in analysis["scores"]]

    matrix = []
    for s in analysis["scores"]:
        row = []
        for dim in kpi_names:
            row.append(float(s.get("kpi_scores", {}).get(dim, 5)))
        for dim in ksf_names:
            row.append(float(s.get("ksf_scores", {}).get(dim, 5)))
        matrix.append(row)

    n_comp = len(competitors)
    n_dims = len(all_dims)

    fig_w = max(9, n_dims * 0.9)
    fig_h = max(4, n_comp * 0.55 + 1.2)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    fig.patch.set_facecolor("white")

    for ri, row in enumerate(matrix):
        for ci, score in enumerate(row):
            color = _score_color(score)
            ax.add_patch(plt.Rectangle((ci, ri), 1, 1, facecolor=color, edgecolor="white", lw=1.5))
            tc = "white" if score >= 6 else "black"
            ax.text(ci + 0.5, ri + 0.5, f"{score:.0f}", ha="center", va="center",
                    fontsize=9, fontweight="bold", color=tc)

    ax.set_xlim(0, n_dims)
    ax.set_ylim(0, n_comp)
    ax.set_xticks([i + 0.5 for i in range(n_dims)])
    ax.set_xticklabels(
        [textwrap.fill(d, 12) for d in all_dims],
        fontsize=8, rotation=35, ha="right"
    )
    ax.set_yticks([i + 0.5 for i in range(n_comp)])
    ax.set_yticklabels(competitors, fontsize=9)
    ax.tick_params(length=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_visible(False)

    # KPI / KSF column group separators
    n_kpi = len(kpi_names)
    ax.axvline(x=n_kpi, color=_NAVY_HEX, lw=1.5, ls="--", alpha=0.5)
    ax.text(n_kpi / 2, n_comp + 0.1, "KPIs", ha="center", va="bottom",
            fontsize=8, color=_NAVY_HEX, fontweight="bold")
    ax.text(n_kpi + len(ksf_names) / 2, n_comp + 0.1, "KSFs", ha="center", va="bottom",
            fontsize=8, color=_NAVY_HEX, fontweight="bold")

    # Legend
    legend_items = [
        mpatches.Patch(color="#1A5276", label="8–10 Excellent"),
        mpatches.Patch(color="#2E75B6", label="6–7 Good"),
        mpatches.Patch(color="#AED6F1", label="4–5 Average"),
        mpatches.Patch(color="#FADBD8", label="1–3 Weak"),
    ]
    ax.legend(handles=legend_items, loc="lower right", fontsize=7,
              framealpha=0.9, bbox_to_anchor=(1, -0.22))

    ax.set_title("Competitive Scoring Matrix", fontsize=11, fontweight="bold",
                 color=_NAVY_HEX, pad=12)
    fig.tight_layout()
    return _fig_to_bytes(fig)


def _bar_chart_overall(scores: list[dict]) -> io.BytesIO:
    """Horizontal bar chart of overall scores."""
    names  = [s["name"] for s in scores]
    values = [float(s.get("overall_score", 5)) for s in scores]
    sorted_pairs = sorted(zip(values, names), reverse=True)
    values, names = zip(*sorted_pairs) if sorted_pairs else ([], [])

    fig, ax = plt.subplots(figsize=(7, max(3, len(names) * 0.5)))
    fig.patch.set_facecolor("white")

    colors_list = [_score_color(v) for v in values]
    bars = ax.barh(names, values, color=colors_list, edgecolor="white", height=0.6)

    for bar, val in zip(bars, values):
        ax.text(val + 0.15, bar.get_y() + bar.get_height() / 2,
                f"{val:.1f}", va="center", fontsize=9, fontweight="bold", color=_NAVY_HEX)

    ax.set_xlim(0, 11)
    ax.set_xlabel("Overall Score (1–10)", fontsize=9, color=_NAVY_HEX)
    ax.tick_params(axis="y", labelsize=9)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.axvline(x=7, color=_RED_HEX, lw=1, ls="--", alpha=0.7, label="Threshold (7)")
    ax.legend(fontsize=8)
    ax.set_title("Overall Competitor Rankings", fontsize=10, fontweight="bold", color=_NAVY_HEX)
    fig.tight_layout()
    return _fig_to_bytes(fig)


def _radar_chart(top_scores: list[dict], framework: dict) -> io.BytesIO:
    """Radar chart for top 4 competitors across KPIs."""
    all_dims = [k["name"] for k in framework["kpis"]]
    if not all_dims:
        return _blank_fig()

    n = len(all_dims)
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
    angles += angles[:1]  # close the polygon

    fig, ax = plt.subplots(figsize=(5.5, 5), subplot_kw=dict(polar=True))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    palette = [_NAVY_HEX, _RED_HEX, "#27AE60", "#8E44AD"]

    for i, s in enumerate(top_scores[:4]):
        vals = [float(s.get("kpi_scores", {}).get(d, 5)) for d in all_dims]
        vals += vals[:1]
        color = palette[i % len(palette)]
        ax.plot(angles, vals, "-o", color=color, lw=1.8, markersize=4, label=s["name"])
        ax.fill(angles, vals, alpha=0.08, color=color)

    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(
        [textwrap.fill(d, 12) for d in all_dims],
        fontsize=8
    )
    ax.set_yticks([2, 4, 6, 8, 10])
    ax.set_yticklabels(["2", "4", "6", "8", "10"], fontsize=7, color="grey")
    ax.set_ylim(0, 10)
    ax.legend(loc="upper right", bbox_to_anchor=(1.35, 1.1), fontsize=8)
    ax.set_title("KPI Radar — Top Competitors", fontsize=10,
                 fontweight="bold", color=_NAVY_HEX, pad=15)
    fig.tight_layout()
    return _fig_to_bytes(fig)


def _whitespace_bar(whitespace: list[dict]) -> io.BytesIO:
    """Bar chart showing max scores in whitespace dimensions."""
    if not whitespace:
        return _blank_fig("No whitespace identified")

    dims   = [w["dimension"] for w in whitespace]
    scores = [float(w.get("max_score", 5)) for w in whitespace]

    fig, ax = plt.subplots(figsize=(7, max(2.5, len(dims) * 0.55)))
    fig.patch.set_facecolor("white")

    bars = ax.barh(dims, scores, color=_RED_HEX, edgecolor="white", height=0.5, alpha=0.85)
    ax.axvline(x=7, color=_NAVY_HEX, lw=1.5, ls="--", label="Opportunity threshold (7)")

    for bar, val in zip(bars, scores):
        ax.text(val + 0.15, bar.get_y() + bar.get_height() / 2,
                f"{val:.1f}", va="center", fontsize=9, fontweight="bold")

    ax.set_xlim(0, 10.5)
    ax.set_xlabel("Best Competitor Score", fontsize=9)
    ax.set_title("Whitespace Areas — No Competitor Scores Above 7", fontsize=10,
                 fontweight="bold", color=_NAVY_HEX)
    ax.legend(fontsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    return _fig_to_bytes(fig)


def _blank_fig(message: str = "") -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(5, 2))
    fig.patch.set_facecolor("white")
    ax.axis("off")
    if message:
        ax.text(0.5, 0.5, message, ha="center", va="center", fontsize=11, color="grey")
    return _fig_to_bytes(fig)


# ---------------------------------------------------------------------------
# Slide constructors
# ---------------------------------------------------------------------------

def _slide_executive_summary(prs: Presentation, analysis: dict, headlines: dict):
    layout = prs.slide_layouts[6]   # blank
    slide = prs.slides.add_slide(layout)
    total = 7
    headline = headlines.get("executive_summary",
        f"{analysis['market'].title()}: Key Findings at a Glance")
    _apply_chrome(slide, headline, 1, total, analysis["market"])

    # Summary text (left half)
    summary = analysis.get("executive_summary", "")
    _add_text(slide, summary, _LM, _BODY_Y, 4.4, 4.5,
              font_size=11, color=DARK_GREY, wrap=True)

    # Overall rankings bar chart (right half)
    fig_bytes = _bar_chart_overall(analysis["scores"])
    _add_image(slide, fig_bytes, 4.9, _BODY_Y, 4.7, 4.8)


def _slide_market_overview(prs: Presentation, analysis: dict, headlines: dict):
    layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(layout)
    total = 7
    n = len(analysis["competitors"])
    headline = headlines.get("market_overview",
        f"{n} Players Compete in {analysis['market'].title()}")
    _apply_chrome(slide, headline, 2, total, analysis["market"])

    # Two-column competitor grid
    competitors = analysis["competitors"]
    half = (len(competitors) + 1) // 2
    left_col  = competitors[:half]
    right_col = competitors[half:]

    y_start = _BODY_Y + 0.1
    for i, name in enumerate(left_col):
        score = next(
            (s.get("overall_score", "?") for s in analysis["scores"] if s["name"] == name),
            "?",
        )
        _add_text(slide, f"• {name}  ({score}/10)",
                  _LM, y_start + i * 0.42, 4.4, 0.38, font_size=11, color=NAVY)

    for i, name in enumerate(right_col):
        score = next(
            (s.get("overall_score", "?") for s in analysis["scores"] if s["name"] == name),
            "?",
        )
        _add_text(slide, f"• {name}  ({score}/10)",
                  5.0, y_start + i * 0.42, 4.4, 0.38, font_size=11, color=NAVY)

    # Small note at the bottom
    _add_text(slide,
              f"Overall scores generated by Claude AI from review platforms, "
              f"Reddit discussions, and website positioning.",
              _LM, _FOOTER_Y - 0.45, _CONTENT_W, 0.35,
              font_size=8, color=MID_GREY, italic=True)


def _slide_kpis_ksfs(prs: Presentation, analysis: dict, headlines: dict):
    layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(layout)
    total = 7
    headline = headlines.get("kpis_ksfs",
        f"Six dimensions define competitive success in this market")
    _apply_chrome(slide, headline, 3, total, analysis["market"])

    # KPIs (left column)
    _add_text(slide, "KEY PERFORMANCE INDICATORS", _LM, _BODY_Y, 4.4, 0.3,
              font_size=8, bold=True, color=RED)
    for i, kpi in enumerate(analysis["kpis"]):
        label = textwrap.shorten(kpi["name"], width=35, placeholder="…")
        desc  = textwrap.shorten(kpi.get("description",""), width=70, placeholder="…")
        _add_text(slide, f"{i+1}. {label}", _LM, _BODY_Y + 0.32 + i * 0.65, 4.4, 0.25,
                  font_size=10, bold=True, color=NAVY)
        _add_text(slide, desc, _LM + 0.25, _BODY_Y + 0.55 + i * 0.65, 4.15, 0.35,
                  font_size=9, color=DARK_GREY, italic=True, wrap=True)

    # KSFs (right column)
    _add_text(slide, "KEY SUCCESS FACTORS", 5.0, _BODY_Y, 4.4, 0.3,
              font_size=8, bold=True, color=NAVY)
    for i, ksf in enumerate(analysis["ksfs"]):
        label = textwrap.shorten(ksf["name"], width=35, placeholder="…")
        desc  = textwrap.shorten(ksf.get("description",""), width=70, placeholder="…")
        _add_text(slide, f"{i+1}. {label}", 5.0, _BODY_Y + 0.32 + i * 0.65, 4.4, 0.25,
                  font_size=10, bold=True, color=NAVY)
        _add_text(slide, desc, 5.25, _BODY_Y + 0.55 + i * 0.65, 4.15, 0.35,
                  font_size=9, color=DARK_GREY, italic=True, wrap=True)


def _slide_competitive_matrix(prs: Presentation, analysis: dict, headlines: dict):
    layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(layout)
    total = 7
    headline = headlines.get("competitive_matrix",
        "No single player dominates across all dimensions")
    _apply_chrome(slide, headline, 4, total, analysis["market"])

    fig_bytes = _heatmap_chart(analysis)
    _add_image(slide, fig_bytes, _LM, _BODY_Y, _CONTENT_W, _BODY_H - 0.3)


def _slide_who_wins(prs: Presentation, analysis: dict, headlines: dict):
    layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(layout)
    total = 7
    headline = headlines.get("who_wins_where",
        "Leaders are narrowly specialised — no all-round champion exists")
    _apply_chrome(slide, headline, 5, total, analysis["market"])

    who_wins = analysis.get("who_wins_where", [])[:8]

    # Left: radar chart
    top_scores = sorted(
        analysis["scores"], key=lambda s: float(s.get("overall_score", 0)), reverse=True
    )[:4]
    fig_bytes = _radar_chart(top_scores, analysis)
    _add_image(slide, fig_bytes, _LM, _BODY_Y, 4.5, 5.0)

    # Right: bullet list of who wins where
    _add_text(slide, "Competitive leaders by dimension:", 5.1, _BODY_Y, 4.5, 0.3,
              font_size=9, bold=True, color=NAVY)
    for i, w in enumerate(who_wins):
        bullet = (
            f"• {w.get('competitor','')} leads on "
            f"{w.get('dimension','')} ({w.get('score','')})"
        )
        bullet = textwrap.shorten(bullet, width=60, placeholder="…")
        _add_text(slide, bullet, 5.1, _BODY_Y + 0.4 + i * 0.55, 4.5, 0.5,
                  font_size=9, color=DARK_GREY, wrap=True)


def _slide_whitespace(prs: Presentation, analysis: dict, headlines: dict):
    layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(layout)
    total = 7
    headline = headlines.get("whitespace",
        "Three uncontested spaces offer clear differentiation opportunities")
    _apply_chrome(slide, headline, 6, total, analysis["market"])

    whitespace = analysis.get("whitespace", [])

    # Chart
    fig_bytes = _whitespace_bar(whitespace)
    _add_image(slide, fig_bytes, _LM, _BODY_Y, 5.0, 4.5)

    # Opportunity descriptions
    _add_text(slide, "Opportunity areas:", 5.6, _BODY_Y, 4.0, 0.3,
              font_size=9, bold=True, color=RED)
    for i, w in enumerate(whitespace[:5]):
        opp = textwrap.shorten(w.get("opportunity",""), width=80, placeholder="…")
        _add_text(slide, f"• {opp}", 5.6, _BODY_Y + 0.38 + i * 0.85, 4.0, 0.8,
                  font_size=9, color=DARK_GREY, wrap=True)


def _slide_conclusions(prs: Presentation, analysis: dict, headlines: dict):
    layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(layout)
    total = 7
    headline = headlines.get("conclusions",
        "Act now: three high-impact moves available before the window closes")
    _apply_chrome(slide, headline, 7, total, analysis["market"])

    recs = analysis.get("recommendations", [])

    # Priority table-style layout
    _add_text(slide, "RECOMMENDED NEXT STEPS", _LM, _BODY_Y, _CONTENT_W, 0.3,
              font_size=9, bold=True, color=RED)

    for i, rec in enumerate(recs[:5]):
        # Number badge
        badge = _add_shape(slide, _LM, _BODY_Y + 0.38 + i * 1.0, 0.35, 0.35, fill=NAVY)
        _add_text(slide, str(i + 1),
                  _LM + 0.05, _BODY_Y + 0.40 + i * 1.0, 0.28, 0.32,
                  font_size=11, bold=True, color=WHITE, align=PP_ALIGN.CENTER)

        rec_short = textwrap.shorten(rec, width=110, placeholder="…")
        _add_text(slide, rec_short,
                  _LM + 0.5, _BODY_Y + 0.38 + i * 1.0, _CONTENT_W - 0.55, 0.38,
                  font_size=10, color=NAVY, wrap=True)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def generate_pptx(analysis: dict, output_path: Path | str) -> None:
    """
    Generate a McKinsey-style .pptx from the analysis dict.

    Slides:
      1. Executive Summary
      2. Market Overview
      3. KPIs & KSFs
      4. Competitive Matrix (heatmap)
      5. Who Wins Where (radar + bullets)
      6. Strategic Whitespace
      7. Conclusions & Next Steps
    """
    output_path = Path(output_path)

    prs = Presentation()
    prs.slide_width  = SLIDE_W
    prs.slide_height = SLIDE_H

    headlines = analysis.get("slide_headlines", {})

    # Ensure we have at least blank layout at index 6
    # python-pptx ships with 11 default layouts (0-10); index 6 = blank
    if len(prs.slide_layouts) < 7:
        raise RuntimeError("python-pptx default layout missing blank layout")

    _slide_executive_summary(prs, analysis, headlines)
    _slide_market_overview(prs, analysis, headlines)
    _slide_kpis_ksfs(prs, analysis, headlines)
    _slide_competitive_matrix(prs, analysis, headlines)
    _slide_who_wins(prs, analysis, headlines)
    _slide_whitespace(prs, analysis, headlines)
    _slide_conclusions(prs, analysis, headlines)

    prs.save(str(output_path))
    print(f"  PPTX saved → {output_path}")
