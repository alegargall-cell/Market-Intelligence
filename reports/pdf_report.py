"""
PDF report generator — uses ReportLab Platypus for a professional layout.

Design language:
  - White pages, dark navy headings, red accent line under page headers
  - Tables with alternating light-grey rows
  - Section separators via horizontal rules
"""
from pathlib import Path
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    HRFlowable,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
)
from reportlab.platypus.flowables import BalancedColumns

# ---- Brand colours ----
NAVY = colors.HexColor("#1F3864")
RED = colors.HexColor("#C00000")
LIGHT_GREY = colors.HexColor("#F2F2F2")
MID_GREY = colors.HexColor("#D9D9D9")
DARK_GREY = colors.HexColor("#404040")
WHITE = colors.white
BLACK = colors.black


# ---- Page dimensions ----
PAGE_W, PAGE_H = A4
MARGIN = 2 * cm


# ---------------------------------------------------------------------------
# Styles
# ---------------------------------------------------------------------------

def _build_styles() -> dict:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "Title",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=26,
            textColor=NAVY,
            spaceAfter=6,
            alignment=TA_LEFT,
        ),
        "subtitle": ParagraphStyle(
            "Subtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=12,
            textColor=DARK_GREY,
            spaceAfter=2,
        ),
        "h1": ParagraphStyle(
            "H1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=16,
            textColor=NAVY,
            spaceBefore=14,
            spaceAfter=4,
        ),
        "h2": ParagraphStyle(
            "H2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            textColor=NAVY,
            spaceBefore=10,
            spaceAfter=3,
        ),
        "h3": ParagraphStyle(
            "H3",
            parent=base["Heading3"],
            fontName="Helvetica-BoldOblique",
            fontSize=11,
            textColor=DARK_GREY,
            spaceBefore=8,
            spaceAfter=2,
        ),
        "body": ParagraphStyle(
            "Body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            textColor=BLACK,
            spaceAfter=4,
            leading=14,
        ),
        "bullet": ParagraphStyle(
            "Bullet",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            textColor=BLACK,
            leftIndent=14,
            spaceAfter=2,
            bulletIndent=4,
        ),
        "caption": ParagraphStyle(
            "Caption",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8,
            textColor=DARK_GREY,
            alignment=TA_CENTER,
        ),
        "footer": ParagraphStyle(
            "Footer",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            textColor=DARK_GREY,
            alignment=TA_RIGHT,
        ),
    }


# ---------------------------------------------------------------------------
# Header / footer callbacks
# ---------------------------------------------------------------------------

def _header_footer(canvas, doc, market: str, page_count_ref: list):
    canvas.saveState()

    # Header line
    canvas.setStrokeColor(RED)
    canvas.setLineWidth(1.5)
    canvas.line(MARGIN, PAGE_H - MARGIN + 4 * mm, PAGE_W - MARGIN, PAGE_H - MARGIN + 4 * mm)

    # Market label top-left
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(DARK_GREY)
    canvas.drawString(MARGIN, PAGE_H - MARGIN + 6 * mm, f"Competitive Analysis — {market.title()}")

    # Date top-right
    now = datetime.now().strftime("%B %d, %Y")
    canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - MARGIN + 6 * mm, now)

    # Footer line
    canvas.setStrokeColor(MID_GREY)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, MARGIN - 4 * mm, PAGE_W - MARGIN, MARGIN - 4 * mm)

    # Page number
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(DARK_GREY)
    canvas.drawRightString(PAGE_W - MARGIN, MARGIN - 8 * mm, f"Page {doc.page}")

    canvas.restoreState()


# ---------------------------------------------------------------------------
# Table builders
# ---------------------------------------------------------------------------

def _matrix_table(analysis: dict, styles: dict) -> Table:
    """Heatmap-style score matrix: competitors × KPIs+KSFs."""
    kpi_names = [k["name"] for k in analysis["kpis"]]
    ksf_names = [k["name"] for k in analysis["ksfs"]]
    all_dims = kpi_names + ksf_names

    # Header row
    header = ["Competitor"] + all_dims
    data = [header]

    for s in analysis["scores"]:
        row: list = [Paragraph(f"<b>{s['name']}</b>", styles["body"])]
        for dim in kpi_names:
            score = s.get("kpi_scores", {}).get(dim, "–")
            row.append(_score_cell(score))
        for dim in ksf_names:
            score = s.get("ksf_scores", {}).get(dim, "–")
            row.append(_score_cell(score))
        data.append(row)

    col_w = [3.5 * cm] + [(PAGE_W - 2 * MARGIN - 3.5 * cm) / len(all_dims)] * len(all_dims)

    # Build style commands
    ts = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_GREY]),
        ("GRID", (0, 0), (-1, -1), 0.25, MID_GREY),
        ("LEFTPADDING", (0, 0), (0, -1), 6),
    ]
    # Colour cells by score value
    for ri, s in enumerate(analysis["scores"], 1):
        all_scores = (
            list(s.get("kpi_scores", {}).values()) +
            list(s.get("ksf_scores", {}).values())
        )
        for ci, score in enumerate(all_scores, 1):
            try:
                score_f = float(score)
                if score_f >= 8:
                    bg = colors.HexColor("#1A5276")   # dark blue — high
                elif score_f >= 6:
                    bg = colors.HexColor("#2E75B6")   # mid blue
                elif score_f >= 4:
                    bg = colors.HexColor("#AED6F1")   # light blue
                else:
                    bg = colors.HexColor("#FADBD8")   # light red — low
                ts.append(("BACKGROUND", (ci, ri), (ci, ri), bg))
                ts.append(("TEXTCOLOR", (ci, ri), (ci, ri),
                           WHITE if score_f >= 6 else BLACK))
            except (ValueError, TypeError):
                pass

    tbl = Table(data, colWidths=col_w, repeatRows=1)
    tbl.setStyle(TableStyle(ts))
    return tbl


def _score_cell(value) -> str:
    try:
        return str(round(float(value), 1))
    except (TypeError, ValueError):
        return "–"


def _kpi_table(items: list[dict], styles: dict, label: str) -> Table:
    header = [label, "Description", "Weight"]
    data = [header]
    for item in items:
        data.append([
            Paragraph(f"<b>{item['name']}</b>", styles["body"]),
            Paragraph(item.get("description", ""), styles["body"]),
            f"{item.get('weight', 0):.0%}",
        ])
    col_w = [3.5 * cm, PAGE_W - 2 * MARGIN - 5 * cm, 1.5 * cm]
    ts = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_GREY]),
        ("GRID", (0, 0), (-1, -1), 0.25, MID_GREY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (2, 0), (2, -1), "CENTER"),
    ]
    tbl = Table(data, colWidths=col_w, repeatRows=1)
    tbl.setStyle(TableStyle(ts))
    return tbl


def _who_wins_table(who_wins: list[dict], styles: dict) -> Table:
    header = ["Competitor", "Dimension", "Score", "Reason"]
    data = [header]
    for w in who_wins:
        data.append([
            Paragraph(f"<b>{w.get('competitor','')}</b>", styles["body"]),
            w.get("dimension", ""),
            str(w.get("score", "")),
            Paragraph(w.get("reason", ""), styles["body"]),
        ])
    available = PAGE_W - 2 * MARGIN
    col_w = [available * 0.18, available * 0.20, available * 0.08, available * 0.54]
    ts = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_GREY]),
        ("GRID", (0, 0), (-1, -1), 0.25, MID_GREY),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]
    tbl = Table(data, colWidths=col_w, repeatRows=1)
    tbl.setStyle(TableStyle(ts))
    return tbl


def _whitespace_table(whitespace: list[dict], styles: dict) -> Table:
    header = ["Dimension", "Best Score", "Opportunity"]
    data = [header]
    for w in whitespace:
        data.append([
            Paragraph(f"<b>{w.get('dimension','')}</b>", styles["body"]),
            str(w.get("max_score", "")),
            Paragraph(w.get("opportunity", ""), styles["body"]),
        ])
    available = PAGE_W - 2 * MARGIN
    col_w = [available * 0.25, available * 0.12, available * 0.63]
    ts = [
        ("BACKGROUND", (0, 0), (-1, 0), RED),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_GREY]),
        ("GRID", (0, 0), (-1, -1), 0.25, MID_GREY),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]
    tbl = Table(data, colWidths=col_w, repeatRows=1)
    tbl.setStyle(TableStyle(ts))
    return tbl


# ---------------------------------------------------------------------------
# Document builder
# ---------------------------------------------------------------------------

def _hr(styles: dict) -> HRFlowable:
    return HRFlowable(width="100%", thickness=0.5, color=MID_GREY, spaceAfter=6)


def generate_pdf(analysis: dict, output_path: Path | str) -> None:
    output_path = Path(output_path)
    market = analysis["market"]
    styles = _build_styles()

    # --- Document setup ---
    doc = BaseDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN + 6 * mm,
        bottomMargin=MARGIN + 4 * mm,
    )

    frame = Frame(
        doc.leftMargin,
        doc.bottomMargin,
        doc.width,
        doc.height,
        id="normal",
    )
    template = PageTemplate(
        id="main",
        frames=[frame],
        onPage=lambda c, d: _header_footer(c, d, market, []),
    )
    doc.addPageTemplates([template])

    # --- Content story ---
    story: list = []
    S = styles

    # Cover
    story += [
        Spacer(1, 2 * cm),
        Paragraph(f"Competitive Analysis", S["title"]),
        Paragraph(f"{market.title()}", S["title"]),
        Spacer(1, 0.3 * cm),
        HRFlowable(width="100%", thickness=3, color=RED),
        Spacer(1, 0.3 * cm),
        Paragraph(f"Generated {datetime.now().strftime('%B %d, %Y')}", S["subtitle"]),
        Paragraph(
            f"{len(analysis['competitors'])} competitors analysed · "
            f"{len(analysis['kpis'])} KPIs · {len(analysis['ksfs'])} KSFs",
            S["subtitle"],
        ),
        PageBreak(),
    ]

    # Executive Summary
    story += [
        Paragraph("Executive Summary", S["h1"]),
        _hr(S),
        Paragraph(analysis.get("executive_summary", ""), S["body"]),
        Spacer(1, 0.4 * cm),
    ]

    # Key competitors list
    story += [
        Paragraph("Competitors Analysed", S["h2"]),
        Paragraph(", ".join(f"<b>{c}</b>" for c in analysis["competitors"]), S["body"]),
        PageBreak(),
    ]

    # KPIs
    story += [
        Paragraph("Key Performance Indicators (KPIs)", S["h1"]),
        _hr(S),
        Spacer(1, 0.2 * cm),
        _kpi_table(analysis["kpis"], S, "KPI"),
        Spacer(1, 0.6 * cm),
        Paragraph("Key Success Factors (KSFs)", S["h1"]),
        _hr(S),
        Spacer(1, 0.2 * cm),
        _kpi_table(analysis["ksfs"], S, "KSF"),
        PageBreak(),
    ]

    # Competitive matrix (landscape page would be ideal; we use full-width table)
    story += [
        Paragraph("Competitive Matrix", S["h1"]),
        _hr(S),
        Paragraph(
            "Scores 1–10. Dark blue = 8+ (best-in-class). Light blue = 6–7. "
            "Light red = below 4.",
            S["caption"],
        ),
        Spacer(1, 0.2 * cm),
        _matrix_table(analysis, S),
        PageBreak(),
    ]

    # Competitor profiles
    story += [Paragraph("Competitor Profiles", S["h1"]), _hr(S)]
    for s in analysis["scores"]:
        block = [
            Paragraph(s["name"], S["h2"]),
            Paragraph(
                f"Overall score: <b>{s.get('overall_score', '?')}/10</b> — "
                f"{s.get('positioning', '')}",
                S["body"],
            ),
        ]
        if s.get("strengths"):
            block.append(Paragraph("<b>Strengths:</b>", S["body"]))
            for st in s["strengths"]:
                block.append(Paragraph(f"• {st}", S["bullet"]))
        if s.get("weaknesses"):
            block.append(Paragraph("<b>Weaknesses:</b>", S["body"]))
            for wk in s["weaknesses"]:
                block.append(Paragraph(f"• {wk}", S["bullet"]))
        block.append(Spacer(1, 0.3 * cm))
        story.append(KeepTogether(block))
    story.append(PageBreak())

    # Who wins where
    story += [
        Paragraph("Who Wins Where", S["h1"]),
        _hr(S),
        Spacer(1, 0.2 * cm),
    ]
    who_wins = analysis.get("who_wins_where", [])
    if who_wins:
        story.append(_who_wins_table(who_wins, S))
    else:
        story.append(Paragraph("No data available.", S["body"]))
    story.append(PageBreak())

    # Whitespace
    story += [
        Paragraph("Strategic Whitespace & Opportunities", S["h1"]),
        _hr(S),
        Spacer(1, 0.2 * cm),
    ]
    whitespace = analysis.get("whitespace", [])
    if whitespace:
        story.append(_whitespace_table(whitespace, S))
    else:
        story.append(Paragraph("No clear whitespace identified.", S["body"]))
    story.append(PageBreak())

    # Recommendations
    story += [
        Paragraph("Recommended Next Steps", S["h1"]),
        _hr(S),
    ]
    for i, rec in enumerate(analysis.get("recommendations", []), 1):
        story.append(Paragraph(f"{i}. {rec}", S["body"]))

    story += [
        Spacer(1, 1 * cm),
        HRFlowable(width="100%", thickness=0.5, color=MID_GREY),
        Paragraph(
            f"Competitive Analysis Tool · {datetime.now().strftime('%B %Y')}",
            S["caption"],
        ),
    ]

    doc.build(story)
    print(f"  PDF saved → {output_path}")
