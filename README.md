# Music Content Factory

A local, read-only content research and media-rendering pipeline for generating short-form gameplay storytime video drafts.

## Current Status

This project currently supports a gameplay Reddit-style storytime workflow:

- Reads story candidates from a local CSV
- Selects random gameplay footage
- Selects a random song from a local music folder
- Starts music at 0:00
- Loops music to match the voiceover/video duration
- Generates text-to-speech voiceover
- Uses Whisper to generate captions
- Renders vertical 1080x1920 video drafts with FFmpeg
- Requires manual review before posting anywhere

## Reddit API Use

The planned Reddit API component is read-only.

It will collect candidate public text posts and metadata for manual review, including:

- title
- subreddit
- permalink/source URL
- post body/selftext
- score
- number of comments
- created timestamp
- NSFW flag

The app will not vote, comment, submit posts, send messages, moderate communities, follow users, automate engagement, or interact with Redditors.

## Local Workflow

1. Collect or manually add story candidates.
2. Review candidates locally.
3. Generate video drafts.
4. Manually approve or reject rendered drafts.
5. Post manually or through approved platform tools.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
