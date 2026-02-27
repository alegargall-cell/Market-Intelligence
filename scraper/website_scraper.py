"""
Website scraper — extracts positioning signals from a competitor's homepage
and pricing page.

Returned structure:
{
    "homepage": {
        "hero_headline": str,
        "hero_subheadline": str,
        "key_messages": [str, ...],   # main value props / feature bullets
        "cta_text": [str, ...],       # call-to-action button labels
        "raw_text": str               # cleaned page text (first 3000 chars)
    },
    "pricing": {
        "plans": [str, ...],          # plan names / tier labels
        "price_points": [str, ...],   # price strings found
        "key_features": [str, ...],   # feature highlights on pricing page
        "raw_text": str
    }
}
"""
import re
import time
import requests
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import html2text

from config import Config


_H2T = html2text.HTML2Text()
_H2T.ignore_links = True
_H2T.ignore_images = True
_H2T.body_width = 0


def _get(url: str) -> requests.Response | None:
    headers = Config.base_headers()
    headers["Referer"] = "https://www.google.com/"
    for attempt in range(Config.MAX_RETRIES):
        try:
            resp = requests.get(url, headers=headers, timeout=Config.REQUEST_TIMEOUT, allow_redirects=True)
            if resp.status_code == 200:
                return resp
        except Exception:
            pass
        time.sleep(Config.REQUEST_DELAY * (attempt + 1))
    return None


def _clean(text: str, max_len: int = 3000) -> str:
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()[:max_len]


def _extract_homepage(url: str) -> dict:
    result = {
        "hero_headline": "",
        "hero_subheadline": "",
        "key_messages": [],
        "cta_text": [],
        "raw_text": "",
    }

    resp = _get(url)
    if not resp:
        return result
    time.sleep(Config.REQUEST_DELAY)

    soup = BeautifulSoup(resp.text, "lxml")

    # Hero headline — usually the first h1 or a large hero text
    h1 = soup.find("h1")
    if h1:
        result["hero_headline"] = h1.get_text(strip=True)[:200]

    # Hero sub-headline — first p or h2 near the hero
    for tag in ["h2", "h3"]:
        el = soup.find(tag)
        if el:
            text = el.get_text(strip=True)
            if text:
                result["hero_subheadline"] = text[:300]
                break

    # Key messages — h2/h3 headings across the page
    result["key_messages"] = [
        el.get_text(strip=True)[:150]
        for el in soup.select("h2, h3")
        if el.get_text(strip=True)
    ][:10]

    # CTA buttons
    result["cta_text"] = list(
        dict.fromkeys(  # preserve order, deduplicate
            el.get_text(strip=True)[:80]
            for el in soup.select("a.btn, button, a[class*='cta'], a[class*='button']")
            if el.get_text(strip=True)
        )
    )[:8]

    # Raw text
    result["raw_text"] = _clean(_H2T.handle(resp.text))

    return result


def _extract_pricing(url: str) -> dict:
    result = {
        "plans": [],
        "price_points": [],
        "key_features": [],
        "raw_text": "",
    }

    resp = _get(url)
    if not resp:
        return result
    time.sleep(Config.REQUEST_DELAY)

    soup = BeautifulSoup(resp.text, "lxml")
    text = soup.get_text(" ", strip=True)

    # Price points — look for common price patterns
    prices = re.findall(
        r"\$[\d,]+(?:\.\d{2})?(?:\s*/?(?:mo|month|yr|year|user|seat|month/user))?",
        text,
        re.IGNORECASE,
    )
    result["price_points"] = list(dict.fromkeys(prices))[:10]

    # Plan names — h2/h3 headings on pricing page
    result["plans"] = [
        el.get_text(strip=True)[:80]
        for el in soup.select("h2, h3, [class*='plan'], [class*='tier'], [class*='pricing-card'] h2")
        if el.get_text(strip=True)
    ][:8]

    # Key features on pricing page
    result["key_features"] = [
        el.get_text(strip=True)[:150]
        for el in soup.select("li, [class*='feature']")
        if el.get_text(strip=True) and len(el.get_text(strip=True)) > 15
    ][:15]

    result["raw_text"] = _clean(_H2T.handle(resp.text))

    return result


def _guess_pricing_url(domain: str, homepage_soup: BeautifulSoup | None) -> str:
    """Find the pricing page URL from the homepage nav or default to /pricing."""
    if homepage_soup:
        for a in homepage_soup.select("a[href]"):
            href = a.get("href", "").lower()
            text = a.get_text(strip=True).lower()
            if "pricing" in href or "pricing" in text or "plans" in href:
                full = a["href"]
                if full.startswith("http"):
                    return full
                return f"https://{domain}{full if full.startswith('/') else '/' + full}"
    return f"https://{domain}/pricing"


def scrape_website(domain: str) -> dict:
    """
    Scrape homepage and pricing page for `domain`.
    If domain is empty, returns empty structure.
    """
    empty = {
        "homepage": {
            "hero_headline": "",
            "hero_subheadline": "",
            "key_messages": [],
            "cta_text": [],
            "raw_text": "",
        },
        "pricing": {
            "plans": [],
            "price_points": [],
            "key_features": [],
            "raw_text": "",
        },
    }

    if not domain:
        return empty

    base_url = f"https://{domain}"

    # Homepage
    homepage_data = _extract_homepage(base_url)

    # Get homepage soup to find pricing link
    resp = _get(base_url)
    homepage_soup = BeautifulSoup(resp.text, "lxml") if resp else None

    pricing_url = _guess_pricing_url(domain, homepage_soup)
    pricing_data = _extract_pricing(pricing_url)

    return {
        "homepage": homepage_data,
        "pricing": pricing_data,
    }
