# YouTube clip and picture extraction

This initiative contains two workflows:

- `extract_clip.py` is for manually known time ranges.
- `extract_pictures.py` detects persistent visual-picture changes and saves
  one representative image per scene.

The picture detector is designed for videos where the displayed picture stays
visible for roughly 60–200 seconds while an ambient lighting animation repeats
every 5–6 seconds. It samples every two seconds and compares temporal median
descriptors over twelve-second windows, so the animation is treated as noise.

## Picture extraction

Install the dependencies:

```powershell
cd initiatives/yt-clip-extraction
pip install -r requirements.txt
```

Run it against a local video:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" extract_pictures.py `
  ".\video.mp4" `
  --output-dir ".\output\pictures"
```

Or provide a YouTube URL. The tool downloads a 360p proxy for analysis, then
downloads the best available video stream for the final images:

```powershell
python extract_pictures.py `
  "https://www.youtube.com/watch?v=VIDEO_ID" `
  --output-dir ".\output\pictures"
```

Generated files:

```text
output/pictures/
  occurrences/
    scene_001.jpg
    scene_002.jpg
  unique/
    picture_001.jpg
  contact-sheet.jpg
  contact-sheet-unique.jpg
  scenes.json
  unique_pictures.json
```

`scenes.json` retains every detected scene occurrence, including repeated
pictures, timestamps, representative images, and duplicate distances.
`unique_pictures.json` groups those occurrences under stable `picture_id`
values and points to one canonical image. Nothing is deleted during
deduplication. The two contact sheets show all occurrences and unique pictures
respectively.

Results are assembled in a staging directory and published as one complete
replacement. A failed run leaves the previous output intact. Successful images
already in `output/pictures/unique/` are carried into every later successful
publication and are never deleted; occurrences, manifests, and contact sheets
describe the most recently completed video.

After a full YouTube video finishes successfully, its video ID is appended to
`work/completed-videos.txt`. A later request for the same ID stops immediately,
before downloading or analysis. The file is plain text with one video ID per
line. Use `--force` when you intentionally want to process an ID again.

Videos are processed sequentially. When a new YouTube ID starts after any
successful completion, `work/downloads/` is cleared before the new download;
`.gitkeep` is retained. A forced rerun of an already completed ID keeps its
compatible cache. `work/current-video.txt` tracks unfinished work, so retrying
the same video preserves its cache and starting a different video is refused
until the current one completes.

Generated names include the source origin. For example, this video produces
`YT-LKxhBAAAa-M_001.jpg` in both the occurrence and unique folders. Local files
use a sanitized `FILE-...` prefix instead.

### Image quality

For a YouTube URL, analysis and final extraction are deliberately separated:

- `work/downloads/YT-VIDEO_ID_analysis-h360-CODEC.*` is the small proxy used for
  detection.
- `work/downloads/YT-VIDEO_ID_full-best-CODEC.*` is the best available video stream
  used for the final JPEGs.

The quality and codec strategy are part of the download cache key, so changing
quality cannot silently reuse an incompatible file. Height-capped analysis
downloads try H.264 first, then combined video/audio, VP9, and any available
codec. Uncapped final downloads prefer H.264, VP9, and any video-only stream
before a usually lower-resolution combined stream. Each attempt has bounded
retries, a socket timeout, a configurable overall timeout, and a durable
`*.download.log`. Partial files are never accepted as cached media.
All compatible strategy caches are validated before any network request, so an
available fallback cannot trigger a redundant preferred-format download.

Use `--download-attempt-timeout SECONDS` to change the default 1800-second limit
for each strategy.

The final stream is not limited by `--download-height` unless you provide
`--final-height`. YouTube Premium access does not itself create a higher
resolution stream, but a signed-in browser session can be supplied if yt-dlp
needs it:

```powershell
python extract_pictures.py `
  "https://www.youtube.com/watch?v=VIDEO_ID" `
  --cookies-from-browser edge
```

Use `--analysis-only` only when small proxy images are acceptable.

Authenticated integrations can select a compatible player client and bounded
HTTP chunks explicitly. The separate `yt-edge-cookie-bridge` initiative uses
these options automatically with the live Edge session:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" extract_pictures.py `
  "https://www.youtube.com/watch?v=VIDEO_ID" `
  --cookies-file ".\work\cookies.txt" `
  --youtube-player-client mweb `
  --http-chunk-size 10M
```

The extractor also accepts a JSON cookie export with `--cookies-file`. For
minimal exports containing only cookie names and values, missing domains are
treated as `.youtube.com` and the converted jar exists only temporarily:

```powershell
python extract_pictures.py `
  "https://www.youtube.com/watch?v=VIDEO_ID" `
  --cookies-file ".\work\cookies.json"
```

The downloader automatically detects Deno at `%USERPROFILE%\.deno\bin\deno.exe`
as well as Deno on `PATH`.

Run the regression suite with:

```powershell
python -m unittest discover -s . -p "test_*.py" -v
```

## Folder layout

```text
input/                  # optional local source videos; ignored by Git
output/pictures/        # extracted pictures, manifest, contact sheet
output/clips/           # manually extracted video clips
work/downloads/         # downloaded YouTube proxies; ignored by Git
work/frames/            # optional intermediate/debug frames; ignored by Git
work/completed-videos.txt # completed YouTube IDs; ignored by Git
```

Each working folder contains a `.gitkeep` so the structure exists in a fresh
checkout. Ignore rules are consolidated in the initiative-root `.gitignore`;
generated media remains ignored because it can be large or reproducible.

Useful tuning options:

```powershell
# Quick smoke test on the first two minutes
python extract_pictures.py ".\video.mp4" --max-duration 120

# More precise boundary sampling for difficult transitions
python extract_pictures.py ".\video.mp4" --sample-interval 1

# Manually lower the threshold if genuine picture changes are being missed
python extract_pictures.py ".\video.mp4" --threshold 0.10
```

Default parameters are intentionally matched to this use case:

| Parameter | Default | Purpose |
| --- | ---: | --- |
| `--sample-interval` | `2s` | Avoids excessive decoding and flicker phase-locking |
| `--window-seconds` | `12s` | Gives each side of a boundary more than two animation cycles |
| `--min-scene-duration` | `30s` | Rejects transient false scenes |
| `--persist-samples` | `2` | Requires a change to remain visible |
| `--settle-seconds` | `6s` | Selects the picture after the transition |
| `--duplicate-threshold` | `0.08` | Descriptor distance below which pictures are grouped |
| `--final-height` | best available | Optional cap for the final image source |

## Manual clip extraction

```powershell
python extract_clip.py `
  "https://www.youtube.com/watch?v=3VBIOskt_Kw" `
  --start 1680 `
  --end 1800 `
  --output-dir ".\output\clips"
```
