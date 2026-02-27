"""
Markdown report generator.

Takes the analysis dict from claude_analyzer and writes a comprehensive
.md file with all findings, tables, and narrative.
"""
from pathlib import Path
from datetime import datetime


def _score_bar(score: float, width: int = 10) -> str:
    """Return a simple text bar: ████░░░░░░ 7.2/10"""
    filled = round(score)
    bar = "█" * filled + "░" * (width - filled)
    return f"{bar} {score:.1f}/10"


def _kpi_table(kpis: list[dict], ksfs: list[dict], scores: list[dict]) -> str:
    """Build a markdown table: rows=competitors, cols=KPIs+KSFs."""
    all_dims = [(k["name"], "KPI") for k in kpis] + [(k["name"], "KSF") for k in ksfs]
    headers = ["Competitor"] + [name for name, _ in all_dims]

    rows: list[list[str]] = [headers]
    sep = ["-" * max(len(h), 6) for h in headers]
    rows.append(sep)

    for s in scores:
        row = [s["name"]]
        for dim_name, dim_type in all_dims:
            src = s.get("kpi_scores", {}) if dim_type == "KPI" else s.get("ksf_scores", {})
            val = src.get(dim_name, "–")
            row.append(str(val) if val != "–" else "–")
        rows.append(row)

    return "\n".join("| " + " | ".join(r) + " |" for r in rows)


def generate_markdown(analysis: dict, output_path: Path | str) -> None:
    """Write the full markdown report to `output_path`."""
    output_path = Path(output_path)
    market = analysis["market"]
    now = datetime.now().strftime("%B %d, %Y")

    lines: list[str] = []

    # ---- Header ----
    lines += [
        f"# Competitive Analysis: {market.title()}",
        f"_Generated on {now}_",
        "",
        "---",
        "",
    ]

    # ---- Executive Summary ----
    lines += [
        "## Executive Summary",
        "",
        analysis.get("executive_summary", "_No summary generated._"),
        "",
        "---",
        "",
    ]

    # ---- Market Overview ----
    lines += [
        "## Market Overview",
        "",
        f"**Market:** {market.title()}  ",
        f"**Competitors analysed:** {len(analysis['competitors'])}  ",
        f"**Competitors:** {', '.join(analysis['competitors'])}",
        "",
        "---",
        "",
    ]

    # ---- KPIs ----
    lines += [
        "## Key Performance Indicators (KPIs)",
        "",
        "| # | KPI | Description | Weight |",
        "|---|-----|-------------|--------|",
    ]
    for i, kpi in enumerate(analysis["kpis"], 1):
        lines.append(f"| {i} | **{kpi['name']}** | {kpi['description']} | {kpi['weight']:.2f} |")

    lines += ["", "## Key Success Factors (KSFs)", "",
              "| # | KSF | Description | Weight |",
              "|---|-----|-------------|--------|"]
    for i, ksf in enumerate(analysis["ksfs"], 1):
        lines.append(f"| {i} | **{ksf['name']}** | {ksf['description']} | {ksf['weight']:.2f} |")

    lines += ["", "---", ""]

    # ---- Competitive Matrix ----
    lines += [
        "## Competitive Matrix",
        "",
        "_Scores 1–10. Higher is better._",
        "",
        _kpi_table(analysis["kpis"], analysis["ksfs"], analysis["scores"]),
        "",
        "---",
        "",
    ]

    # ---- Individual Competitor Profiles ----
    lines += ["## Competitor Profiles", ""]
    for s in analysis["scores"]:
        lines += [
            f"### {s['name']}",
            f"**Overall Score:** {_score_bar(float(s.get('overall_score', 5)))}",
            "",
            f"**Positioning:** {s.get('positioning', '—')}",
            "",
        ]
        if s.get("strengths"):
            lines.append("**Strengths:**")
            for st in s["strengths"]:
                lines.append(f"- {st}")
        if s.get("weaknesses"):
            lines.append("")
            lines.append("**Weaknesses:**")
            for wk in s["weaknesses"]:
                lines.append(f"- {wk}")
        lines += ["", "**KPI Scores:**"]
        for kpi_name, kpi_score in s.get("kpi_scores", {}).items():
            lines.append(f"- {kpi_name}: {_score_bar(float(kpi_score))}")
        lines += ["", "**KSF Scores:**"]
        for ksf_name, ksf_score in s.get("ksf_scores", {}).items():
            lines.append(f"- {ksf_name}: {_score_bar(float(ksf_score))}")
        lines += ["", "---", ""]

    # ---- Who Wins Where ----
    lines += ["## Who Wins Where", ""]
    who_wins = analysis.get("who_wins_where", [])
    if who_wins:
        lines += [
            "| Competitor | Dimension | Score | Reason |",
            "|------------|-----------|-------|--------|",
        ]
        for w in who_wins:
            lines.append(
                f"| **{w.get('competitor','')}** | {w.get('dimension','')} "
                f"| {w.get('score','')} | {w.get('reason','')} |"
            )
    else:
        lines.append("_No data available._")
    lines += ["", "---", ""]

    # ---- Whitespace Opportunities ----
    lines += ["## Strategic Whitespace & Opportunities", ""]
    whitespace = analysis.get("whitespace", [])
    if whitespace:
        lines += [
            "| Dimension | Best Competitor Score | Opportunity |",
            "|-----------|----------------------|-------------|",
        ]
        for w in whitespace:
            lines.append(
                f"| **{w.get('dimension','')}** | {w.get('max_score','')} "
                f"| {w.get('opportunity','')} |"
            )
    else:
        lines.append("_No whitespace identified — market is well-covered._")
    lines += ["", "---", ""]

    # ---- Recommendations ----
    lines += ["## Recommended Next Steps", ""]
    for i, rec in enumerate(analysis.get("recommendations", []), 1):
        lines.append(f"{i}. {rec}")
    lines += ["", "---", ""]

    lines.append(f"_Report generated by the Competitive Analysis Tool — {now}_")

    output_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"  Markdown saved → {output_path}")
