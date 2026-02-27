"""
Claude analyzer — heart of the tool.

Three-stage analysis pipeline:
  1. KPI/KSF identification  — what defines success in this market?
  2. Competitor scoring      — score each competitor 1-10 on every dimension.
  3. Insight generation      — whitespace, narrative, recommendations.

All Claude calls use structured JSON output so downstream code gets
clean Python dicts without any parsing gymnastics.
"""
import json
import textwrap
import anthropic

from config import Config


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=Config.ANTHROPIC_API_KEY)


def _chat(client: anthropic.Anthropic, prompt: str, system: str = "") -> str:
    """Single-turn chat, returns the text of the first content block."""
    messages = [{"role": "user", "content": prompt}]
    kwargs: dict = {
        "model": Config.CLAUDE_MODEL,
        "max_tokens": 4096,
        "messages": messages,
    }
    if system:
        kwargs["system"] = system
    resp = client.messages.create(**kwargs)
    return resp.content[0].text.strip()


def _json_chat(client: anthropic.Anthropic, prompt: str, system: str = "") -> dict | list:
    """Chat that expects a JSON response; strips markdown fences."""
    raw = _chat(client, prompt, system)
    # Strip markdown code fences if present
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1]
        raw = raw.rsplit("```", 1)[0]
    return json.loads(raw.strip())


def _truncate(text: str, max_len: int = 1500) -> str:
    return text[:max_len] if text else ""


# ---------------------------------------------------------------------------
# Data summarizer — turns raw scraped dicts into compact prompt text
# ---------------------------------------------------------------------------

def _summarize_competitor(c: dict) -> str:
    """Compress one competitor's raw data into ~2000 chars for the prompt."""
    lines: list[str] = [f"## {c['name']} (domain: {c.get('domain', 'unknown')})"]

    reviews = c.get("reviews", {})

    # G2
    g2 = reviews.get("g2", {})
    if g2.get("overall_score"):
        lines.append(f"G2 score: {g2['overall_score']}/10 ({g2.get('num_reviews','?')} reviews)")
    if g2.get("pros"):
        lines.append("G2 pros: " + " | ".join(g2["pros"][:5]))
    if g2.get("cons"):
        lines.append("G2 cons: " + " | ".join(g2["cons"][:5]))

    # Capterra
    cap = reviews.get("capterra", {})
    if cap.get("overall_score"):
        lines.append(f"Capterra score: {cap['overall_score']}/10 ({cap.get('num_reviews','?')} reviews)")
    if cap.get("pros"):
        lines.append("Capterra pros: " + " | ".join(cap["pros"][:5]))
    if cap.get("cons"):
        lines.append("Capterra cons: " + " | ".join(cap["cons"][:5]))

    # Reddit
    reddit = c.get("reddit", {})
    if reddit.get("raw_text"):
        lines.append("Reddit mentions (sample):\n" + _truncate(reddit["raw_text"], 600))

    # Website
    web = c.get("website", {})
    hp = web.get("homepage", {})
    if hp.get("hero_headline"):
        lines.append(f"Homepage headline: {hp['hero_headline']}")
    if hp.get("key_messages"):
        lines.append("Key messages: " + " | ".join(hp["key_messages"][:5]))
    pr = web.get("pricing", {})
    if pr.get("price_points"):
        lines.append("Pricing: " + ", ".join(pr["price_points"][:5]))
    if pr.get("plans"):
        lines.append("Plans: " + ", ".join(pr["plans"][:4]))

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Stage 1 — KPI / KSF Framework
# ---------------------------------------------------------------------------

_KPI_SYSTEM = textwrap.dedent("""
    You are a top-tier strategy consultant (McKinsey/Bain caliber).
    You analyze competitive markets and identify what drives success.
    Always respond with valid JSON only — no markdown, no commentary.
""").strip()

_KPI_PROMPT_TEMPLATE = textwrap.dedent("""
    Market: {market}

    Below is scraped data from the top competitors in this market
    (reviews, Reddit discussions, website positioning).

    ---
    {data_summary}
    ---

    Based on this data, identify:
    1. 5–7 KEY PERFORMANCE INDICATORS (KPIs) — measurable outcomes users evaluate
       (e.g., "Ease of Use", "Reporting Depth", "Integration Ecosystem").
    2. 5–7 KEY SUCCESS FACTORS (KSFs) — strategic capabilities a company must have
       to win in this market (e.g., "Enterprise-grade Security", "Customer Support Quality").

    For each KPI and KSF provide:
    - name (short, 3–5 words)
    - description (one sentence explaining why it matters)
    - weight (0.0–1.0, must sum to 1.0 across all KPIs; same for KSFs)

    Respond ONLY with this JSON structure:
    {{
      "kpis": [
        {{"name": "...", "description": "...", "weight": 0.0}}
      ],
      "ksfs": [
        {{"name": "...", "description": "...", "weight": 0.0}}
      ]
    }}
""").strip()


def _get_kpi_framework(client: anthropic.Anthropic, market: str, data_summary: str) -> dict:
    prompt = _KPI_PROMPT_TEMPLATE.format(market=market, data_summary=data_summary)
    result = _json_chat(client, prompt, system=_KPI_SYSTEM)
    # Normalise weights in case they don't sum to 1
    for key in ("kpis", "ksfs"):
        items = result.get(key, [])
        total = sum(i.get("weight", 0) for i in items) or 1
        for item in items:
            item["weight"] = round(item.get("weight", 0) / total, 3)
    return result


# ---------------------------------------------------------------------------
# Stage 2 — Competitor Scoring
# ---------------------------------------------------------------------------

_SCORE_SYSTEM = textwrap.dedent("""
    You are a strategy analyst scoring competitors in a market.
    Use evidence from the provided data to justify scores.
    Always respond with valid JSON only — no markdown, no commentary.
""").strip()

_SCORE_PROMPT_TEMPLATE = textwrap.dedent("""
    Market: {market}

    FRAMEWORK:
    KPIs: {kpis}
    KSFs: {ksfs}

    COMPETITOR DATA:
    {competitor_summary}

    Score this competitor on each KPI and KSF on a scale of 1–10
    (1 = very poor, 10 = best-in-class).
    Base scores on evidence from the data; use your expert judgment where data is thin.

    Also provide:
    - strengths: top 3 things this competitor does well (max 10 words each)
    - weaknesses: top 3 things they do poorly (max 10 words each)
    - positioning: one sentence describing how they position themselves
    - overall_score: weighted average across all KPIs and KSFs

    Respond ONLY with this JSON structure:
    {{
      "name": "...",
      "kpi_scores": {{"KPI Name": score, ...}},
      "ksf_scores": {{"KSF Name": score, ...}},
      "strengths": ["...", "...", "..."],
      "weaknesses": ["...", "...", "..."],
      "positioning": "...",
      "overall_score": 0.0
    }}
""").strip()


def _score_competitor(
    client: anthropic.Anthropic,
    market: str,
    competitor: dict,
    framework: dict,
) -> dict:
    kpi_names = [k["name"] for k in framework["kpis"]]
    ksf_names = [k["name"] for k in framework["ksfs"]]
    competitor_summary = _summarize_competitor(competitor)

    prompt = _SCORE_PROMPT_TEMPLATE.format(
        market=market,
        kpis=", ".join(kpi_names),
        ksfs=", ".join(ksf_names),
        competitor_summary=competitor_summary,
    )
    try:
        return _json_chat(client, prompt, system=_SCORE_SYSTEM)
    except Exception as e:
        print(f"    Warning: scoring failed for {competitor['name']}: {e}")
        # Return a minimal placeholder
        return {
            "name": competitor["name"],
            "kpi_scores": {k: 5 for k in kpi_names},
            "ksf_scores": {k: 5 for k in ksf_names},
            "strengths": [],
            "weaknesses": [],
            "positioning": "Data unavailable",
            "overall_score": 5.0,
        }


# ---------------------------------------------------------------------------
# Stage 3 — Insight Generation
# ---------------------------------------------------------------------------

_INSIGHT_SYSTEM = textwrap.dedent("""
    You are a senior strategy partner synthesising competitive analysis.
    Write like a McKinsey consultant: crisp, evidence-based, actionable.
    Always respond with valid JSON only — no markdown, no commentary.
""").strip()

_INSIGHT_PROMPT_TEMPLATE = textwrap.dedent("""
    Market: {market}

    COMPETITOR SCORES:
    {scores_summary}

    FRAMEWORK:
    KPIs: {kpis}
    KSFs: {ksfs}

    Based on the above, provide:

    1. executive_summary — 3–5 sentences capturing the most important findings.

    2. who_wins_where — list of objects identifying which competitor leads on
       each KPI/KSF and why (evidence-based). Max 12 entries covering the
       most interesting competitive dynamics.

    3. whitespace — KPIs or KSFs where NO competitor scores above 7.
       For each, describe the opportunity. If none exist, return [].

    4. recommendations — 5 strategic next steps for a new entrant or
       challenger brand, ordered by impact. Each max 20 words.

    5. slide_headlines — for each of the 7 PowerPoint slides, write the
       "so what" strategic headline (max 12 words):
       [executive_summary, market_overview, kpis_ksfs, competitive_matrix,
        who_wins_where, whitespace, conclusions]

    Respond ONLY with this JSON structure:
    {{
      "executive_summary": "...",
      "who_wins_where": [
        {{"competitor": "...", "dimension": "...", "score": 0, "reason": "..."}}
      ],
      "whitespace": [
        {{"dimension": "...", "max_score": 0, "opportunity": "..."}}
      ],
      "recommendations": ["...", "...", "...", "...", "..."],
      "slide_headlines": {{
        "executive_summary": "...",
        "market_overview": "...",
        "kpis_ksfs": "...",
        "competitive_matrix": "...",
        "who_wins_where": "...",
        "whitespace": "...",
        "conclusions": "..."
      }}
    }}
""").strip()


def _generate_insights(
    client: anthropic.Anthropic,
    market: str,
    framework: dict,
    scores: list[dict],
) -> dict:
    # Build a compact scores summary
    score_lines: list[str] = []
    for s in scores:
        kpi_str = ", ".join(f"{k}:{v}" for k, v in s.get("kpi_scores", {}).items())
        ksf_str = ", ".join(f"{k}:{v}" for k, v in s.get("ksf_scores", {}).items())
        score_lines.append(
            f"{s['name']} (overall {s.get('overall_score','?')}): KPIs={kpi_str} | KSFs={ksf_str}"
        )

    prompt = _INSIGHT_PROMPT_TEMPLATE.format(
        market=market,
        scores_summary="\n".join(score_lines),
        kpis=", ".join(k["name"] for k in framework["kpis"]),
        ksfs=", ".join(k["name"] for k in framework["ksfs"]),
    )
    return _json_chat(client, prompt, system=_INSIGHT_SYSTEM)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def analyze_market(market: str, competitors_data: list[dict]) -> dict:
    """
    Run the full three-stage analysis pipeline.

    Args:
        market:           The market/sector string (e.g. "project management software").
        competitors_data: List of dicts, one per competitor, with keys:
                          name, domain, reviews, reddit, website.

    Returns:
        A rich analysis dict consumed by reports and presentation generators.
    """
    Config.validate()
    client = _client()

    # Build a combined data summary for KPI identification
    data_summary = "\n\n".join(_summarize_competitor(c) for c in competitors_data)

    # Stage 1
    print("  [1/3] Identifying KPIs and KSFs...")
    framework = _get_kpi_framework(client, market, data_summary)
    print(f"        {len(framework['kpis'])} KPIs, {len(framework['ksfs'])} KSFs identified.")

    # Stage 2 — score each competitor
    print("  [2/3] Scoring competitors...")
    scores: list[dict] = []
    for i, comp in enumerate(competitors_data, 1):
        print(f"        ({i}/{len(competitors_data)}) {comp['name']}...")
        scored = _score_competitor(client, market, comp, framework)
        scores.append(scored)

    # Stage 3
    print("  [3/3] Generating insights and slide headlines...")
    insights = _generate_insights(client, market, framework, scores)

    return {
        "market": market,
        "competitors": [c["name"] for c in competitors_data],
        "kpis": framework["kpis"],
        "ksfs": framework["ksfs"],
        "scores": scores,
        "whitespace": insights.get("whitespace", []),
        "executive_summary": insights.get("executive_summary", ""),
        "who_wins_where": insights.get("who_wins_where", []),
        "recommendations": insights.get("recommendations", []),
        "slide_headlines": insights.get("slide_headlines", {}),
        "raw_competitor_data": competitors_data,
    }
