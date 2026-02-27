"""
Review scraper — G2 and Capterra.

Both sites use JavaScript-heavy rendering and Cloudflare protection.
We do a best-effort HTML scrape with realistic headers + delays.
When a site blocks us, we return whatever partial data was gathered.

Returned structure per source:
{
    "source": "g2" | "capterra",
    "overall_score": float | None,
    "num_reviews": int | None,
    "pros": [str, ...],
    "cons": [str, ...],
    "themes": [str, ...],          # recurring topics extracted from review text
    "sample_reviews": [str, ...]   # short snippets
}
"""
import re
import time
import requests
from urllib.parse import quote_plus
from bs4 import BeautifulSoup

from config import Config


def _get(url: str) -> requests.Response | None:
    headers = Config.base_headers()
    headers["Referer"] = "https://www.google.com/"
    for attempt in range(Config.MAX_RETRIES):
        try:
            resp = requests.get(url, headers=headers, timeout=Config.REQUEST_TIMEOUT)
            if resp.status_code == 200:
                return resp
        except Exception:
            pass
        time.sleep(Config.REQUEST_DELAY * (attempt + 1))
    return None


def _extract_text_chunks(soup: BeautifulSoup, selectors: list[str], limit: int = 10) -> list[str]:
    chunks: list[str] = []
    for sel in selectors:
        for el in soup.select(sel):
            text = el.get_text(" ", strip=True)
            if text and len(text) > 20:
                chunks.append(text[:400])
            if len(chunks) >= limit:
                break
        if len(chunks) >= limit:
            break
    return chunks


def _extract_score(text: str) -> float | None:
    m = re.search(r"(\d+\.?\d*)\s*/\s*10", text)
    if m:
        return float(m.group(1))
    m = re.search(r"(\d+\.?\d*)\s*/\s*5", text)
    if m:
        return round(float(m.group(1)) * 2, 1)
    m = re.search(r"Rated\s+([\d.]+)\s+out\s+of\s+(\d+)", text, re.IGNORECASE)
    if m:
        score, base = float(m.group(1)), float(m.group(2))
        return round(score / base * 10, 1)
    return None


# ---------------------------------------------------------------------------
# G2
# ---------------------------------------------------------------------------

def scrape_g2(competitor_name: str) -> dict:
    result = {
        "source": "g2",
        "overall_score": None,
        "num_reviews": None,
        "pros": [],
        "cons": [],
        "themes": [],
        "sample_reviews": [],
    }

    try:
        # Step 1 — search page
        search_url = (
            f"https://www.g2.com/search?query={quote_plus(competitor_name)}"
        )
        resp = _get(search_url)
        if not resp:
            return result
        time.sleep(Config.REQUEST_DELAY)

        soup = BeautifulSoup(resp.text, "lxml")

        # Find first product link
        product_link = None
        for a in soup.select("a[href*='/products/']"):
            href = a.get("href", "")
            if "/reviews" in href or "/reviews" not in href:
                product_link = href if href.startswith("http") else f"https://www.g2.com{href}"
                break

        if not product_link:
            return result

        # Ensure we land on reviews page
        if "/reviews" not in product_link:
            product_link = product_link.rstrip("/") + "/reviews"

        # Step 2 — reviews page
        resp = _get(product_link)
        if not resp:
            return result
        time.sleep(Config.REQUEST_DELAY)

        soup = BeautifulSoup(resp.text, "lxml")

        # Score
        score_el = soup.select_one(
            "[itemprop='ratingValue'], .fw-semibold.l2, .product-rating__score, "
            "[class*='rating-value'], [class*='star-rating'] span"
        )
        if score_el:
            result["overall_score"] = _extract_score(score_el.get_text())

        # Review count
        count_el = soup.select_one("[class*='review-count'], [class*='reviews-count']")
        if count_el:
            m = re.search(r"([\d,]+)", count_el.get_text())
            if m:
                result["num_reviews"] = int(m.group(1).replace(",", ""))

        # Pros
        result["pros"] = _extract_text_chunks(
            soup,
            ["[class*='positive-review'], [class*='pros'], li.positive, "
             "[data-test='pros'] p, .review-pros"],
            limit=Config.MAX_REVIEWS_PER_SOURCE,
        )

        # Cons
        result["cons"] = _extract_text_chunks(
            soup,
            ["[class*='negative-review'], [class*='cons'], li.negative, "
             "[data-test='cons'] p, .review-cons"],
            limit=Config.MAX_REVIEWS_PER_SOURCE,
        )

        # Sample review text (full reviews)
        result["sample_reviews"] = _extract_text_chunks(
            soup,
            ["[class*='review-body'], [itemprop='reviewBody'], .review-text, p.formatted-text"],
            limit=8,
        )

    except Exception as e:
        print(f"    Warning: G2 scrape for '{competitor_name}' failed: {e}")

    return result


# ---------------------------------------------------------------------------
# Capterra
# ---------------------------------------------------------------------------

def scrape_capterra(competitor_name: str) -> dict:
    result = {
        "source": "capterra",
        "overall_score": None,
        "num_reviews": None,
        "pros": [],
        "cons": [],
        "themes": [],
        "sample_reviews": [],
    }

    try:
        search_url = (
            f"https://www.capterra.com/search/?query={quote_plus(competitor_name)}"
        )
        resp = _get(search_url)
        if not resp:
            return result
        time.sleep(Config.REQUEST_DELAY)

        soup = BeautifulSoup(resp.text, "lxml")

        # Find first product link in results
        product_link = None
        for a in soup.select("a[href*='/p/']"):
            href = a.get("href", "")
            product_link = href if href.startswith("http") else f"https://www.capterra.com{href}"
            break

        if not product_link:
            return result

        resp = _get(product_link)
        if not resp:
            return result
        time.sleep(Config.REQUEST_DELAY)

        soup = BeautifulSoup(resp.text, "lxml")

        # Score
        score_el = soup.select_one(
            "[class*='overall-rating'], [class*='rating-score'], "
            "span.score, [data-testid*='rating']"
        )
        if score_el:
            result["overall_score"] = _extract_score(score_el.get_text())

        # Review count
        for el in soup.select("[class*='review-count'], [class*='reviews']"):
            m = re.search(r"([\d,]+)\s*review", el.get_text(), re.IGNORECASE)
            if m:
                result["num_reviews"] = int(m.group(1).replace(",", ""))
                break

        # Pros
        result["pros"] = _extract_text_chunks(
            soup,
            ["[class*='pros-text'], [class*='pro-'], li.pros, p.pros"],
            limit=Config.MAX_REVIEWS_PER_SOURCE,
        )

        # Cons
        result["cons"] = _extract_text_chunks(
            soup,
            ["[class*='cons-text'], [class*='con-'], li.cons, p.cons"],
            limit=Config.MAX_REVIEWS_PER_SOURCE,
        )

        result["sample_reviews"] = _extract_text_chunks(
            soup,
            ["[class*='review-body'], [class*='review-text'], p.review-content"],
            limit=8,
        )

    except Exception as e:
        print(f"    Warning: Capterra scrape for '{competitor_name}' failed: {e}")

    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def scrape_reviews(competitor_name: str, domain: str = "") -> dict:
    """Return combined G2 + Capterra review data for one competitor."""
    g2 = scrape_g2(competitor_name)
    capterra = scrape_capterra(competitor_name)

    return {
        "g2": g2,
        "capterra": capterra,
    }
