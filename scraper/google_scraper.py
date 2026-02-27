"""
Google + G2 category scraper — discovers the top N competitors for a market.

Strategy (graceful-degradation):
  1. Search Google for several natural-language queries and extract organic
     result domains/titles.
  2. Search G2's listing page for the market to get software-specific results.
  3. Deduplicate, rank by frequency, and return the top N.
"""
import re
import time
import requests
from urllib.parse import urlparse, quote_plus
from bs4 import BeautifulSoup

from config import Config

# Domains that are aggregators / review sites / generic — not competitors
_SKIP_DOMAINS = {
    "google", "wikipedia", "youtube", "linkedin", "facebook", "twitter",
    "reddit", "g2", "capterra", "gartner", "trustpilot", "getapp",
    "softwareadvice", "getapp", "techradar", "pcmag", "cnet", "forbes",
    "techcrunch", "businessinsider", "shopify", "wordpress", "medium",
    "quora", "stackoverflow", "github",
}


def _get(url: str, *, json: bool = False) -> requests.Response | None:
    """GET with retry + delay, returns None on failure."""
    headers = Config.base_headers()
    if json:
        headers["Accept"] = "application/json"
    for attempt in range(Config.MAX_RETRIES):
        try:
            resp = requests.get(url, headers=headers, timeout=Config.REQUEST_TIMEOUT)
            if resp.status_code == 200:
                return resp
        except Exception:
            pass
        time.sleep(Config.REQUEST_DELAY * (attempt + 1))
    return None


def _domain_to_name(domain: str) -> str:
    """Convert 'asana.com' → 'Asana'."""
    name = domain.split(".")[0]
    name = re.sub(r"[^a-zA-Z0-9 ]", " ", name).strip()
    return name.title()


def _clean_title(title: str) -> str:
    """Strip ` | Home`, `- Official Site`, trailing descriptors, etc."""
    title = re.sub(r"\s*[\|:–—-]\s*.+$", "", title).strip()
    title = re.sub(
        r"\s*(official site|home|website|login|sign up|features|pricing).*$",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()
    return title if len(title) <= 60 else ""


def _is_skip_domain(domain: str) -> bool:
    return any(skip in domain for skip in _SKIP_DOMAINS)


def _parse_google(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    results: list[dict] = []

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not href.startswith("http"):
            continue
        parsed = urlparse(href)
        domain = parsed.netloc.replace("www.", "").lower()
        if not domain or _is_skip_domain(domain):
            continue

        # Try to get a clean name from the nearest h3
        h3 = a.find("h3")
        if h3:
            name = _clean_title(h3.get_text(strip=True))
        else:
            name = ""
        if not name:
            name = _domain_to_name(domain)

        results.append({"name": name, "domain": domain})

    return results


def _google_search(query: str) -> list[dict]:
    url = f"https://www.google.com/search?q={quote_plus(query)}&num=20&hl=en"
    resp = _get(url)
    if not resp:
        return []
    time.sleep(Config.REQUEST_DELAY)
    return _parse_google(resp.text)


def _g2_search(market: str) -> list[dict]:
    """Search G2's product listing for the market."""
    url = f"https://www.g2.com/search?query={quote_plus(market)}"
    resp = _get(url)
    if not resp:
        return []
    time.sleep(Config.REQUEST_DELAY)

    soup = BeautifulSoup(resp.text, "lxml")
    results: list[dict] = []

    for card in soup.select("[data-product-card], .product-card, [class*='product']"):
        name_el = card.select_one("h3, h2, [class*='name'], [class*='title']")
        if name_el:
            name = name_el.get_text(strip=True)
            if name and len(name) < 60:
                results.append({"name": name, "domain": ""})

    return results


def find_competitors(market: str, num: int = None) -> list[dict]:
    """
    Return up to `num` competitors for the given market.

    Each entry: {"name": str, "domain": str}
    """
    num = num or Config.NUM_COMPETITORS

    queries = [
        f"best {market} software 2024",
        f"top {market} tools comparison site:g2.com OR site:capterra.com",
        f"{market} software companies list",
    ]

    seen_names: set[str] = set()
    seen_domains: set[str] = set()
    ranked: list[dict] = []

    def add(entry: dict) -> None:
        n = entry["name"].strip()
        d = entry["domain"].strip().lower()
        key = d if d else n.lower()
        if not n or key in seen_names or (d and d in seen_domains):
            return
        if _is_skip_domain(d):
            return
        seen_names.add(key)
        if d:
            seen_domains.add(d)
        ranked.append({"name": n, "domain": d})

    # Google passes
    for q in queries:
        if len(ranked) >= num * 2:
            break
        for item in _google_search(q):
            add(item)

    # G2 pass
    for item in _g2_search(market):
        add(item)

    competitors = ranked[:num]

    # Fill in missing domains via best-guess
    for c in competitors:
        if not c["domain"]:
            slug = c["name"].lower().replace(" ", "")
            c["domain"] = f"{slug}.com"

    print(f"  Found {len(competitors)} competitors: {[c['name'] for c in competitors]}")
    return competitors
