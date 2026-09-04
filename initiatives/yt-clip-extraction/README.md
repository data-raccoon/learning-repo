# YouTube clip and picture extraction

This initiative owns the complete media-extraction workflow:

- `extract_clip.py` extracts manually selected time ranges.
- `extract_pictures.py` detects persistent visual changes, fetches live
  YouTube cookies from the installed Edge bridge, and publishes canonical
  pictures.
- `edge_cookie_client.py` is the consumer-side client for the bridge's
  current-user-only Windows named pipe.
- `run_random_video.py` processes one random queued YouTube ID.

The sibling `yt-edge-cookie-bridge` initiative is now only the installable Edge
extension and native host. Extraction code does not live there.

## Setup

Install the Python dependencies:

```powershell
Set-Location initiatives\yt-clip-extraction
pip install -r requirements.txt
```

For YouTube URLs, first complete the bridge's
[one-time installation](../yt-edge-cookie-bridge/README.md#one-time-installation).
Keep Edge running with the extension enabled.

## Picture extraction

YouTube uses the live Edge session by default and is the only authenticated
download path:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" .\extract_pictures.py `
  "https://www.youtube.com/watch?v=VIDEO_ID"
```

Local videos need no bridge:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" .\extract_pictures.py `
  ".\video.mp4"
```

The extractor requests cookies once per run, writes a temporary Netscape jar,
uses the authenticated `mweb` player with 10 MiB HTTP chunks, then overwrites
and removes the jar. Cookie values are not logged or stored in the repository.

## Artifact layout

```text
output/
  unique-pictures/       # durable canonical JPEGs only; created when needed
  completed-pictures.txt # completed YouTube picture IDs
input/
  pictures-todo.txt      # pending YouTube IDs for run_random_video.py
work/
  occurrences/           # replaceable per-scene JPEGs for the current run
  contact-sheet-occurrences.jpg # occurrence review sheet
  contact-sheet.jpg      # unique-picture review sheet
  scenes.json            # occurrence and boundary details
  unique_pictures.json   # canonical catalog and occurrence grouping
  edge-downloads/        # authenticated analysis/final media cache
  current-video.txt
```

`work/occurrences`, both contact sheets, and both JSON manifests are analysis
material, not published output. The unique catalog records repeated occurrences
under stable `picture_id` values and points to canonical images in
`output/unique-pictures`. That output directory contains only canonical JPEGs
and is created automatically when needed. Existing canonical JPEGs are retained
across successful runs; working artifacts describe the latest run.

The default output and work roots can be changed with `--output-dir` and
`--work-dir`. Authenticated downloads default to `work/edge-downloads` and can
be relocated with `--download-dir`.

After a full YouTube video succeeds, its ID is appended to
`output/completed-pictures.txt`. A later request for that ID exits before
requesting cookies or downloading unless `--force` is supplied. Override the
list with `--completed-list` when needed. The extractor refuses to abandon an
unfinished current video. Advancing to a new video clears the prior download
cache.

`run_random_video.py` reads pending IDs from `input/pictures-todo.txt` by
default and removes an ID only after its extraction succeeds. Override it with
`--list` when needed.

Analysis uses a height-capped proxy (360p by default); final JPEGs use the best
available stream unless `--final-height` is set. Use `--analysis-only` only when
proxy-quality pictures are acceptable. Each codec strategy has bounded retries,
a socket timeout, a configurable `--download-attempt-timeout`, and a durable
download log.

The detector is tuned for still pictures with a repeating ambient-lighting
animation: two-second sampling, twelve-second temporal windows, a 30-second
minimum scene duration, and descriptor-based duplicate grouping. By default,
each published picture is built from nine settled HQ frames sampled across a
six-second window, retaining the darkest RGB value at every pixel. This
suppresses bright animated lighting and glow overlays. Use
`--composite-frames N` or `--composite-window-seconds N` to adjust the
composite, or `--original-frame` to restore the previous single
representative-frame behavior. Useful tuning options include
`--sample-interval`, `--window-seconds`, `--threshold`, `--duplicate-threshold`,
and `--settle-seconds`.

Run tests with:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" `
  -m unittest discover -s . -p "test_*.py" -v
```

## Manual clip extraction

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" .\extract_clip.py `
  "https://www.youtube.com/watch?v=3VBIOskt_Kw" `
  --start 1680 `
  --end 1800 `
  --output-dir ".\output\clips"
```
