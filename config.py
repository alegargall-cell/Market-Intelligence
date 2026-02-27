"""
Central configuration for the Competitive Analysis Tool.
"""
import os
import random


class Config:
    # --- API Keys ---
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")

    # --- Claude model ---
    CLAUDE_MODEL: str = "claude-opus-4-6"

    # --- Scraping settings ---
    REQUEST_DELAY: float = 2.0      # seconds between requests
    REQUEST_TIMEOUT: int = 30       # seconds per request
    MAX_RETRIES: int = 3

    # --- Volume limits ---
    NUM_COMPETITORS: int = 10
    REDDIT_MAX_POSTS: int = 25
    MAX_REVIEWS_PER_SOURCE: int = 15

    # --- User-agent pool ---
    USER_AGENTS: list[str] = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    ]

    @classmethod
    def random_ua(cls) -> str:
        return random.choice(cls.USER_AGENTS)

    @classmethod
    def base_headers(cls) -> dict:
        return {
            "User-Agent": cls.random_ua(),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate",
            "DNT": "1",
            "Connection": "keep-alive",
        }

    @classmethod
    def validate(cls) -> None:
        if not cls.ANTHROPIC_API_KEY:
            raise EnvironmentError(
                "ANTHROPIC_API_KEY is not set. "
                "Export it before running: export ANTHROPIC_API_KEY=sk-..."
            )
