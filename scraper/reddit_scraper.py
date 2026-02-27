"""
Reddit scraper — uses the public JSON search API (no auth needed).

For each competitor we:
  1. Search Reddit for relevant posts.
  2. Fetch the top posts' comment threads to capture user sentiment.
  3. Return a structured summary ready for Claude analysis.

Returned structure:
{
    "posts": [
        {
            "title": str,
            "subreddit": str,
            "score": int,
            "url": str,
            "text": str,          # post body (selftext)
            "top_comments": [str, ...]
        },
        ...
    ],
    "raw_text": str   # flattened for easy prompt inclusion
}
"""
import time
import requests
from urllib.parse import quote_plus

from config import Config


def _get_json(url: str) -> dict | list | None:
    headers = Config.base_headers()
    headers["Accept"] = "application/json"
    # Reddit requires a descriptive User-Agent for the JSON API
    headers["User-Agent"] = "CompetitiveAnalysisTool/1.0 (research bot)"

    for attempt in range(Config.MAX_RETRIES):
        try:
            resp = requests.get(url, headers=headers, timeout=Config.REQUEST_TIMEOUT)
            if resp.status_code == 200:
                return resp.json()
        except Exception:
            pass
        time.sleep(Config.REQUEST_DELAY * (attempt + 1))
    return None


def _fetch_post_comments(post_url: str, limit: int = 5) -> list[str]:
    """Fetch top-level comments for a single post."""
    json_url = post_url.rstrip("/") + ".json?limit=10&sort=top&depth=1"
    data = _get_json(json_url)
    if not data or not isinstance(data, list) or len(data) < 2:
        return []

    comments: list[str] = []
    try:
        for child in data[1]["data"]["children"]:
            body = child.get("data", {}).get("body", "").strip()
            if body and body != "[deleted]" and body != "[removed]":
                comments.append(body[:500])
            if len(comments) >= limit:
                break
    except (KeyError, TypeError):
        pass

    return comments


def scrape_reddit(competitor_name: str) -> dict:
    """
    Search Reddit for mentions of `competitor_name` and return structured data.
    """
    queries = [
        f"{competitor_name} review",
        f"{competitor_name} problems",
        f"{competitor_name} alternatives",
    ]

    posts: list[dict] = []
    seen_urls: set[str] = set()

    for query in queries:
        if len(posts) >= Config.REDDIT_MAX_POSTS:
            break

        url = (
            f"https://www.reddit.com/search.json"
            f"?q={quote_plus(query)}&sort=relevance&t=year"
            f"&limit=10&type=link"
        )
        data = _get_json(url)
        time.sleep(Config.REQUEST_DELAY)

        if not data:
            continue

        try:
            children = data["data"]["children"]
        except (KeyError, TypeError):
            continue

        for child in children:
            d = child.get("data", {})
            post_url = d.get("url", "")
            permalink = d.get("permalink", "")

            if not permalink or post_url in seen_urls:
                continue
            seen_urls.add(post_url)

            full_permalink = f"https://www.reddit.com{permalink}"

            # Fetch comments (with a small delay to be polite)
            comments = _fetch_post_comments(full_permalink, limit=5)
            time.sleep(Config.REQUEST_DELAY)

            posts.append(
                {
                    "title": d.get("title", "")[:200],
                    "subreddit": d.get("subreddit", ""),
                    "score": d.get("score", 0),
                    "url": full_permalink,
                    "text": (d.get("selftext", "") or "")[:800],
                    "top_comments": comments,
                }
            )

            if len(posts) >= Config.REDDIT_MAX_POSTS:
                break

    # Flatten into raw text for prompt inclusion
    lines: list[str] = []
    for p in posts:
        lines.append(f"[r/{p['subreddit']}] {p['title']}")
        if p["text"]:
            lines.append(f"  Post: {p['text'][:300]}")
        for c in p["top_comments"][:3]:
            lines.append(f"  Comment: {c[:300]}")

    return {
        "posts": posts,
        "raw_text": "\n".join(lines),
    }
