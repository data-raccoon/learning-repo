# yt-clip-extraction

Extract a specific time range from a YouTube video.

## Usage

```bash
python extract_clip.py \
  "https://www.youtube.com/watch?v=3VBIOskt_Kw" \
  --start 1680 --end 1800
```

This downloads only the segment from **28:00 → 30:00** (1680s–1800s) directly.

## How it works

yt-dlp supports `--start` / `--end` flags, which tell YouTube's streaming API to deliver only that time window — no full download needed.
```

### Run it

```bash
cd initiatives/yt-clip-extraction
pip install -r requirements.txt
python extract_clip.py \
  "https://www.youtube.com/watch?v=3VBIOskt_Kw" \
  --start 1680 --end 1800