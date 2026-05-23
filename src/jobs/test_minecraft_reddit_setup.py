from pathlib import Path
import pandas as pd
import yaml

BASE = Path(__file__).resolve().parents[2]
CONFIG_PATH = BASE / "accounts" / "minecraft_reddit_storytime" / "account_01" / "account.yaml"
STORIES_CSV = BASE / "accounts" / "minecraft_reddit_storytime" / "account_01" / "reddit_stories.csv"

AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".aac"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


def resolve(path_text: str) -> Path:
    return BASE / path_text


def main():
    print("Project root:", BASE)

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    footage_folder = resolve(config["media"]["footage_folder"])
    music_folder = resolve(config["media"]["music_folder"])

    print("Account:", config["account_id"])
    print("Footage folder:", footage_folder)
    print("Music folder:", music_folder)

    footage = [
        p for p in footage_folder.iterdir()
        if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
    ]

    songs = [
        p for p in music_folder.iterdir()
        if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
    ]

    print("Gameplay clips found:", len(footage))
    print("Songs found:", len(songs))

    if not footage:
        raise FileNotFoundError("No gameplay clips found.")

    if not songs:
        raise FileNotFoundError("No songs found.")

    if not STORIES_CSV.exists():
        raise FileNotFoundError("No reddit_stories.csv found. Run reddit_story_collector.py first.")

    stories = pd.read_csv(STORIES_CSV)
    available = stories[stories["status"] == "new"]

    print("Total stories:", len(stories))
    print("New stories:", len(available))

    if available.empty:
        raise RuntimeError("No new stories available.")

    print("Setup looks ready for rendering.")


if __name__ == "__main__":
    main()
