# Competitive Analysis Tool

An AI-powered competitive intelligence tool that researches a market, scores the top competitors, and produces a full analysis package — including a **McKinsey-style PowerPoint deck**.

---

## What It Does

1. **Discovers** the top 10 competitors for any market (Google + G2 scraping)
2. **Collects** for each competitor:
   - G2 and Capterra reviews — scores, pros, cons
   - Reddit discussions — sentiment, pain points
   - Website positioning — homepage headline, pricing tiers
3. **Analyses** everything with **Claude AI** (Anthropic) to:
   - Infer the KPIs and KSFs that define success in the sector
   - Score each competitor 1–10 on every dimension
   - Identify **whitespace** — dimensions where no one scores above 7
4. **Exports three files**:
   - `*.md` — Full markdown report
   - `*.pdf` — Professional PDF with tables and score bars
   - `*.pptx` — McKinsey-style PowerPoint (7 slides, charts, heatmap)

---

## Project Structure

```
.
├── main.py                     # Entry point
├── config.py                   # Settings and API key config
├── requirements.txt
├── scraper/
│   ├── google_scraper.py       # Finds top competitors via Google + G2
│   ├── review_scraper.py       # Scrapes G2 and Capterra reviews
│   ├── reddit_scraper.py       # Searches Reddit for mentions/sentiment
│   └── website_scraper.py      # Scrapes homepage and pricing pages
├── analysis/
│   └── claude_analyzer.py      # Three-stage Claude AI analysis pipeline
├── reports/
│   ├── markdown_report.py      # Markdown report generator
│   └── pdf_report.py           # PDF report generator (ReportLab)
├── presentation/
│   └── pptx_generator.py       # PowerPoint generator (python-pptx + matplotlib)
└── output/                     # Generated files land here
```

---

## Setup

### 1. Clone and install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set your Anthropic API key

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

Get a key at [console.anthropic.com](https://console.anthropic.com).

---

## Running the Tool

### Basic usage

```bash
python main.py "project management software"
```

### Custom output directory

```bash
python main.py --output-dir ./results "CRM software"
```

### Control number of competitors

```bash
python main.py -n 5 "email marketing platforms"
```

### Save raw scraped data (to avoid re-scraping)

```bash
python main.py --save-cache data.json "cybersecurity software"
```

### Re-run analysis from saved cache (skips scraping)

```bash
python main.py --load-cache data.json "cybersecurity software"
```

This is useful when iterating on the analysis or testing without hitting rate limits.

---

## Output Files

All three files are saved to `./output/` (or your `--output-dir`) with a timestamped filename:

```
output/
  project_management_software_20240315_143022.md
  project_management_software_20240315_143022.pdf
  project_management_software_20240315_143022.pptx
```

### PowerPoint Slide Structure

| # | Slide | Content |
|---|-------|---------|
| 1 | Executive Summary | Strategic "so what" + overall ranking bar chart |
| 2 | Market Overview | Competitor list with overall scores |
| 3 | KPIs & KSFs | Two-column framework overview |
| 4 | Competitive Matrix | Full heatmap: competitors × all dimensions |
| 5 | Who Wins Where | Radar chart + leadership bullets |
| 6 | Strategic Whitespace | Bar chart of uncontested dimensions + opportunity descriptions |
| 7 | Conclusions | Prioritised next steps with numbered action items |

**Design language:** White background · Dark navy (`#1F3864`) headings · Red (`#C00000`) accent · Calibri Light · No decorative elements · Data-first.

---

## Scraping Notes

| Source | Method | Reliability |
|--------|--------|-------------|
| Google | HTML scraping (requests + BS4) | Good, may get rate-limited |
| G2 | HTML scraping with realistic headers | Partial (Cloudflare protection) |
| Capterra | HTML scraping | Partial (JS-heavy pages) |
| Reddit | Public JSON API (no auth needed) | Very reliable |
| Competitor websites | HTML scraping | Generally reliable |

**Tip:** G2 and Capterra actively protect against scrapers. Even with partial data, Claude AI will fill gaps with expert judgment and clearly note where data was thin.

For production use, consider replacing the Google/G2/Capterra scrapers with:
- [SerpAPI](https://serpapi.com) for Google
- [Apify](https://apify.com) G2/Capterra actors for review data

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `ANTHROPIC_API_KEY` | Yes | Your Anthropic API key |

---

## Requirements

- Python 3.11+
- See `requirements.txt` for all package dependencies

---

## Troubleshooting

**"ANTHROPIC_API_KEY is not set"**
→ Run `export ANTHROPIC_API_KEY=sk-ant-...` before running the tool.

**Few competitors found**
→ Google may have rate-limited the scraper. Try again after a few minutes, or use `--load-cache` with manually added data.

**PDF/PPTX generation errors**
→ Ensure all packages are installed: `pip install -r requirements.txt`

**Empty review data**
→ G2/Capterra blocked the scraper — expected. Claude will still produce analysis using Reddit + website data and general knowledge.
