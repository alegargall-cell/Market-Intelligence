#!/usr/bin/env python3
"""
Competitive Analysis Tool
=========================
Scrapes top competitors for a given market, collects reviews (G2, Capterra),
Reddit sentiment, and website positioning — then uses Claude AI to produce:
  • A strategic competitive analysis
  • A Markdown report
  • A PDF report
  • A McKinsey-style PowerPoint deck

Usage:
    python main.py "project management software"
    python main.py --output-dir ./results "CRM software"
    python main.py --no-scrape --load-cache cache.json "CRM software"
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

# Validate API key early
from config import Config

try:
    Config.validate()
except EnvironmentError as e:
    print(f"\n[ERROR] {e}\n")
    sys.exit(1)

from scraper.google_scraper import find_competitors
from scraper.review_scraper import scrape_reviews
from scraper.reddit_scraper import scrape_reddit
from scraper.website_scraper import scrape_website
from analysis.claude_analyzer import analyze_market
from reports.markdown_report import generate_markdown
from reports.pdf_report import generate_pdf
from presentation.pptx_generator import generate_pptx


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Competitive Analysis Tool — powered by Claude AI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "market",
        nargs="?",
        help='Market/sector to analyse (e.g. "project management software")',
    )
    parser.add_argument(
        "--output-dir", "-o",
        default="output",
        metavar="DIR",
        help="Directory for output files (default: ./output)",
    )
    parser.add_argument(
        "--save-cache",
        metavar="FILE",
        help="Save raw scraped data to a JSON file for re-use",
    )
    parser.add_argument(
        "--load-cache",
        metavar="FILE",
        help="Skip scraping and load raw data from a previously saved JSON file",
    )
    parser.add_argument(
        "--num-competitors", "-n",
        type=int,
        default=Config.NUM_COMPETITORS,
        help=f"Number of competitors to find (default: {Config.NUM_COMPETITORS})",
    )
    return parser


# ---------------------------------------------------------------------------
# Scraping pipeline
# ---------------------------------------------------------------------------

def _collect_data(market: str, num_competitors: int) -> list[dict]:
    """Run the full scraping pipeline and return raw competitor data."""
    print(f"\n{'='*60}")
    print(f" STEP 1 — Discovering top {num_competitors} competitors")
    print(f"{'='*60}")
    competitors = find_competitors(market, num=num_competitors)

    all_data: list[dict] = []
    total = len(competitors)

    print(f"\n{'='*60}")
    print(f" STEP 2 — Collecting data for each competitor")
    print(f"{'='*60}")

    for i, comp in enumerate(competitors, 1):
        name   = comp["name"]
        domain = comp.get("domain", "")
        print(f"\n  [{i}/{total}] {name}  ({domain})")

        print(f"    → G2 & Capterra reviews...")
        reviews = scrape_reviews(name, domain)

        print(f"    → Reddit mentions...")
        reddit = scrape_reddit(name)

        print(f"    → Website positioning...")
        website = scrape_website(domain)

        all_data.append(
            {
                "name":    name,
                "domain":  domain,
                "reviews": reviews,
                "reddit":  reddit,
                "website": website,
            }
        )

    return all_data


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = _build_parser()
    args   = parser.parse_args()

    # Prompt for market if not given
    market = args.market
    if not market:
        market = input("Enter the market/sector to analyse: ").strip()
    if not market:
        print("[ERROR] Market cannot be empty.")
        sys.exit(1)

    # Output directory
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # ---------- Collect raw data ----------
    if args.load_cache:
        cache_path = Path(args.load_cache)
        print(f"\nLoading cached data from {cache_path}...")
        with cache_path.open("r", encoding="utf-8") as f:
            all_data = json.load(f)
        print(f"  Loaded {len(all_data)} competitors from cache.")
    else:
        all_data = _collect_data(market, args.num_competitors)

    # Optionally save raw data
    if args.save_cache:
        cache_path = Path(args.save_cache)
        with cache_path.open("w", encoding="utf-8") as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2)
        print(f"\n  Raw data saved to {cache_path}")

    # ---------- Claude analysis ----------
    print(f"\n{'='*60}")
    print(f" STEP 3 — Claude AI analysis")
    print(f"{'='*60}")
    t0 = time.time()
    analysis = analyze_market(market, all_data)
    elapsed  = time.time() - t0
    print(f"  Analysis complete in {elapsed:.1f}s")

    # ---------- Generate outputs ----------
    timestamp   = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_market = market.replace(" ", "_").lower()[:40]
    stem        = f"{safe_market}_{timestamp}"

    print(f"\n{'='*60}")
    print(f" STEP 4 — Generating output files → {output_dir}/")
    print(f"{'='*60}")

    md_path   = output_dir / f"{stem}.md"
    pdf_path  = output_dir / f"{stem}.pdf"
    pptx_path = output_dir / f"{stem}.pptx"

    generate_markdown(analysis, md_path)
    generate_pdf(analysis, pdf_path)
    generate_pptx(analysis, pptx_path)

    print(f"\n{'='*60}")
    print(f" DONE")
    print(f"{'='*60}")
    print(f"  Markdown  →  {md_path}")
    print(f"  PDF       →  {pdf_path}")
    print(f"  PowerPoint→  {pptx_path}")
    print()


if __name__ == "__main__":
    main()
