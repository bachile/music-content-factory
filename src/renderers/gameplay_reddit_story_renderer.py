from __future__ import annotations

import asyncio
import csv
import random
import re
import shutil
import subprocess
import textwrap
from pathlib import Path
from typing import Any
from datetime import timedelta

import edge_tts
import pandas as pd
import yaml

BASE = Path(__file__).resolve().parents[2]
CONFIG_PATH = BASE / "accounts" / "minecraft_reddit_storytime" / "account_01" / "account.yaml"
STORIES_CSV = BASE / "accounts" / "minecraft_reddit_storytime" / "account_01" / "reddit_stories.csv"
OUTPUT_DIR = BASE / "output" / "minecraft_reddit_storytime" / "account_01" / "drafts"
TEMP_DIR = BASE / "output" / "minecraft_reddit_storytime" / "account_01" / "temp"

AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".aac"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


def run(cmd: list[str]) -> None:
    print(" ".join(str(x) for x in cmd))
    subprocess.run(cmd, check=True)


def load_config() -> dict[str, Any]:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve(path_text: str) -> Path:
    return BASE / path_text


def safe_name(text: str, max_len: int = 60) -> str:
    text = re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip())
    text = re.sub(r"_+", "_", text)
    return text[:max_len].strip("_") or "story"


def pick_random_file(folder: Path, extensions: set[str]) -> Path:
    files = [
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in extensions
    ]

    if not files:
        raise FileNotFoundError(f"No matching files found in {folder}")

    return random.choice(files)


def pick_story() -> dict[str, Any]:
    if not STORIES_CSV.exists():
        raise FileNotFoundError("Missing reddit_stories.csv. Run reddit_story_collector.py first.")

    df = pd.read_csv(STORIES_CSV)
    available = df[df["status"] == "new"]

    if available.empty:
        raise RuntimeError("No new stories found.")

    row = available.sample(1).iloc[0].to_dict()
    return row


def mark_story_used(story_id: str) -> None:
    rows = []
    with open(STORIES_CSV, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        for row in reader:
            if row["id"] == story_id:
                row["status"] = "rendered"
            rows.append(row)

    with open(STORIES_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


async def make_voiceover_async(text: str, out_path: Path) -> None:
    communicate = edge_tts.Communicate(text, "en-US-GuyNeural")
    await communicate.save(str(out_path))


def make_voiceover(text: str, out_path: Path) -> None:
    asyncio.run(make_voiceover_async(text, out_path))


def get_media_duration_seconds(path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nk=1:nw=1",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(result.stdout.strip())

def pick_random_start_time(media_path: Pth, needed_duration: float) -> float:
    media_duration = get_media_duration_seconds(media_path)

    # If the gameplay clip is shorter than the final video, start at 0 and let FFmpeg loop it.
    if media_duration <= needed_duration + 1:
        return 0.0

    max_start = media_duration - needed_duration - 1
    return random.uniform(0, max_start)

def center_align_srt(srt_path: Path) -> None:
    lines = srt_path.read_text(encoding="utf-8").splitlines()
    fixed_lines = []

    for line in lines:
        stripped = line.strip()

        # Leave subtitle numbers, timestamps, and blank lines alone.
        if (
            not stripped
            or stripped.isdigit()
            or "-->" in stripped
            or stripped.startswith("{\\q2}")
        ):
            fixed_lines.append(line)
        else:
            fixed_lines.append("{\\q2}" + line)

    srt_path.write_text("\n".join(fixed_lines) + "\n", encoding="utf-8")

def srt_time_to_ass_time(srt_time: str) -> str:
    # SRT: 00:00:07,080
    # ASS: 0:00:07.08
    hms, ms = srt_time.split(",")
    hours, minutes, seconds = hms.split(":")
    centiseconds = ms[:2]
    return f"{int(hours)}:{minutes}:{seconds}.{centiseconds}"

def srt_time_to_seconds(srt_time: str) -> float:
    # Example: 00:00:07,080
    hms, ms = srt_time.split(",")
    hours, minutes, seconds = hms.split(":")
    return (
        int(hours) * 3600
        + int(minutes) * 60
        + int(seconds)
        + int(ms) / 1000
    )


def seconds_to_ass_time(seconds_float: float) -> str:
    # ASS format: 0:00:07.08
    hours = int(seconds_float // 3600)
    minutes = int((seconds_float % 3600) // 60)
    seconds = int(seconds_float % 60)
    centiseconds = int((seconds_float - int(seconds_float)) * 100)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{centiseconds:02d}"


def ass_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("{", "\\{")
        .replace("}", "\\}")
    )



def convert_srt_to_centered_ass(
    srt_path: Path,
    ass_path: Path,
    caption_cutoff_seconds: float,
    width: int = 1080,
    height: int = 1920,
) -> Path:
    raw = srt_path.read_text(encoding="utf-8").strip()
    blocks = raw.split("\n\n")

    events = []

    for block in blocks:
        lines = block.strip().splitlines()

        if len(lines) < 3:
            continue

        timing_line = lines[1]

        if "-->" not in timing_line:
            continue

        start_srt, end_srt = [part.strip() for part in timing_line.split("-->")]

        start_seconds = srt_time_to_seconds(start_srt)
        end_seconds = srt_time_to_seconds(end_srt)

        # Kill all captions during the outro.
        if start_seconds >= caption_cutoff_seconds:
            continue

        # If a caption overlaps the outro, shorten it so it ends before the thank-you message.
        if end_seconds > caption_cutoff_seconds:
            end_seconds = caption_cutoff_seconds

        text = " ".join(lines[2:]).strip()
        text = text.replace("{\\q2}", "").strip()

        wrapped = textwrap.wrap(text, width=32)
        text = r"\N".join(ass_escape(line) for line in wrapped)

        start_ass = seconds_to_ass_time(start_seconds)
        end_ass = seconds_to_ass_time(end_seconds)

        events.append(f"Dialogue: 0,{start_ass},{end_ass},Default,,0,0,0,,{text}")

    ass_content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,1,5,140,140,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(events) + "\n"

    ass_path.write_text(ass_content, encoding="utf-8")
    return ass_path



def transcribe_with_whisper(audio_path: Path, model: str, out_dir: Path) -> Path:
    run([
        "whisper",
        str(audio_path),
        "--model", model,
        "--output_format", "srt",
        "--output_dir", str(out_dir),
    ])

    srt_path = out_dir / f"{audio_path.stem}.srt"

    if not srt_path.exists():
        raise FileNotFoundError(f"Expected SRT not found: {srt_path}")

    return srt_path


def escape_drawtext(text: str) -> str:
    text = text.replace("\\", "\\\\")
    text = text.replace(":", "\\:")
    text = text.replace("'", "\\'")
    text = text.replace(",", "\\,")
    return text


def make_title_card_text(title: str) -> str:
    return "\\n".join(textwrap.wrap(title, width=24))

def render_video(
    gameplay_path: Path,
    song_path: Path,
    voice_path: Path,
    srt_path: Path,
    story_title: str,
    out_path: Path,
    config: dict[str, Any],
) -> None:
    video_cfg = config["video"]
    music_cfg = config["music"]
    audio_cfg = config["audio"]
    style_cfg = config.get("style", {})

    width = int(video_cfg["width"])
    height = int(video_cfg["height"])
    fps = int(video_cfg["fps"])

    voice_duration = get_media_duration_seconds(voice_path)
    max_duration = int(video_cfg.get("max_duration_seconds", 180))
    outro_seconds = int(video_cfg.get("outro_seconds", 3))

    duration = min(max_duration, voice_duration + outro_seconds)
    outro_start = max(0, duration - outro_seconds)

    gameplay_start = pick_random_start_time(gameplay_path, duration)
    print(f"Gameplay random start: {gameplay_start:.2f} seconds")

    ass_path = srt_path.with_suffix(".ass")

    caption_cutoff_seconds = max(0, duration - outro_seconds)

    convert_srt_to_centered_ass(
        srt_path=srt_path,
        ass_path=ass_path,
        caption_cutoff_seconds=caption_cutoff_seconds,
        width=width,
        height=height,
    )

    title_text = escape_drawtext(make_title_card_text(story_title))
    outro_message = "Thank you for watching!\\nFollow for more!"

    music_volume = float(music_cfg.get("volume", 0.14))
    voice_volume = float(audio_cfg.get("voice_volume", 1.0))

    subtitles_filter = f"ass='{ass_path}'"

    filter_complex = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps},"
        f"drawtext=text='{title_text}':fontcolor=white:fontsize=56:"
        f"box=1:boxcolor=black@0.55:boxborderw=20:"
        f"x=(w-text_w)/2:y=120,"
        f"{subtitles_filter},"

        f"drawtext=text='Thank you for watching!':fontcolor=white:fontsize=44:"
        f"box=1:boxcolor=black@0.65:boxborderw=20:"
	f"x=(w-text_w)/2:y=(h/2)-70:"
	f"enable='between(t,{outro_start},{duration})',"
	f"drawtext=text='Follow for more!':fontcolor=white:fontsize=44:"
	f"box=1:boxcolor=black@0.65:boxborderw=20:"
	f"x=(w-text_w)/2:y=(h/2)+10:"
	f"enable='between(t,{outro_start},{duration})'"

        f"[v];"
        f"[1:a]volume={voice_volume}[voice];"
        f"[2:a]volume={music_volume}[music];"
        f"[voice][music]amix=inputs=2:duration=longest:dropout_transition=0[a]"
    )

    run([
        "ffmpeg", "-y",
        "-ss", str(gameplay_start),
        "-stream_loop", "-1", "-i", str(gameplay_path),
        "-i", str(voice_path),
        "-stream_loop", "-1", "-i", str(song_path),
        "-filter_complex", filter_complex,
        "-map", "[v]",
        "-map", "[a]",
        "-t", str(duration),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        str(out_path),
    ])


def main() -> None:
    config = load_config()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    footage_folder = resolve(config["media"]["footage_folder"])
    music_folder = resolve(config["media"]["music_folder"])

    story = pick_story()
    story_id = str(story["id"])
    title = str(story["title"])
    body = str(story["story"])

    gameplay_path = pick_random_file(footage_folder, VIDEO_EXTENSIONS)
    song_path = pick_random_file(music_folder, AUDIO_EXTENSIONS)

    print(f"Selected story: {title}")
    print(f"Selected gameplay: {gameplay_path.name}")
    print(f"Selected song: {song_path.name}")

    safe = safe_name(f"{story_id}_{title}")
    voice_path = TEMP_DIR / f"{safe}_voice.mp3"
    out_path = OUTPUT_DIR / f"{safe}.mp4"

    narration = f"{title}. {body}"

    make_voiceover(narration, voice_path)

    whisper_model = config["media"].get("whisper_model", "tiny.en")
    srt_path = transcribe_with_whisper(voice_path, whisper_model, TEMP_DIR)

    render_video(
        gameplay_path=gameplay_path,
        song_path=song_path,
        voice_path=voice_path,
        srt_path=srt_path,
        story_title=title,
        out_path=out_path,
        config=config,
    )

    mark_story_used(story_id)

    print(f"Rendered draft: {out_path}")

    # Optional cleanup: keep temp files for debugging during early testing.
    # shutil.rmtree(TEMP_DIR)


if __name__ == "__main__":
    main()
