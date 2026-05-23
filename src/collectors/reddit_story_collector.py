from __future__ import annotations

import csv
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import praw
import yaml
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parents[2]
CONFIG_PATH = BASE / "accounts" / "minecraft_reddit_storytime" / "account_01" / "account.yaml"
OUT_CSV = BASE / "accounts" / "minecraft_reddit_storytime" / "account_01" / "reddit_stories.csv"


def load_config() -> dict[str, Any]:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def clean_text(text: str) -> str:
    text = re.sub(r"http\S+", "", text)
    text = re.sub(r"\[removed\]|\[deleted\]", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text))


def make_reddit_client() -> praw.Reddit:
    load_dotenv(BASE / ".env")

    client_id = os.getenv("REDDIT_CLIENT_ID")
    client_secret = os.getenv("REDDIT_CLIENT_SECRET")
    user_agent = os.getenv("REDDIT_USER_AGENT")

    if not client_id or not client_secret or not user_agent:
        raise RuntimeError("Missing REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, or REDDIT_USER_AGENT in .env")

    username = os.getenv("REDDIT_USERNAME")
    password = os.getenv("REDDIT_PASSWORD")

    kwargs = {
        "client_id": client_id,
        "client_secret": client_secret,
        "user_agent": user_agent,
    }

    if username and password:
        kwargs["username"] = username
        kwargs["password"] = password

    return praw.Reddit(**kwargs)


def load_existing_urls() -> set[str]:
    if not OUT_CSV.exists():
        return set()

    with open(OUT_CSV, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return {row["url"] for row in reader if row.get("url")}


def append_rows(rows: list[dict[str, Any]]) -> None:
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "id",
        "created_at",
        "subreddit",
        "reddit_id",
        "titl",
        "story",
        "url",
        "score",
        "num_comments",
        "word_count",
        "status",
    ]

    file_exists = OUT_CSV.exists()

    with open(OUT_CSV, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)

        if not file_exists:
            writer.writeheader()

        for row in rows:
            writer.writerow(row)


def collect() -> None:
    config = load_config()
    reddit_cfg = config["reddit"]

    reddit = make_reddit_client()
    existing_urls = load_existing_urls()

    min_words = int(reddit_cfg.get("min_words", 180))
    max_words = int(reddit_cfg.get("max_words", 650))
    limit = int(reddit_cfg.get("limit_per_subreddit", 10))
    sort = reddit_cfg.get("sort", "hot")
    allow_nsfw = bool(reddit_cfg.get("allow_nsfw", False))

    rows: list[dict[str, Any]] = []

    for subreddit_name in reddit_cfg["subreddits"]:
        print(f"Checking r/{subreddit_name}...")

       subreddit = reddt.subreddit(subreddit_name)

        if sort == "top":
            posts = subreddit.top(time_filter="week", limit=limit)
        elif sort == "new":
            posts = subreddit.new(limit=limit)
        else:
            posts = subreddit.hot(limit=limit)

        for post in posts:
            if getattr(post, "stickied", False):
                continue

            if getattr(post, "over_18", False) and not allow_nsfw:
                continue

            title = clean_text(getattr(post, "title", ""))
            body = clean_text(getattr(post, "selftext", ""))

            if not body:
                continue

            if body.lower() in {"[removed]", "[deleted]"}:
                continue

            wc = word_count(body)

            if wc < min_words or wc > max_words:
                continue

            url = f"https://www.reddit.com{post.permalink}"

            if url in existing_urls:
                continue

            story_id = f"{subreddit_name}_{post.id}"

            rows.append(
                {
                    "id": story_id,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "subreddit": subreddit_name,
                    "reddit_id": post.id,
                    "title": title,
                    "story": body,
                    "url": url,
                    "score": int(getattr(post, "score", 0)),
                    "num_comments": int(getattr(post, "num_comments", 0)),
                    "word_count": wc,
                    "status": "new",
                }
            )

            existing_urls.add(url)

    append_rows(rows)
    print(f"Added {len(rows)} new candidate stories.")
    print(f"Saved to: {OUT_CSV}")


if __name__ == "__main__":
    collect()
