# YT Edge Cookie Bridge

This initiative gives `yt-clip-extraction` automatic, authenticated access to
the YouTube session already open in Microsoft Edge. Edge stays open and no
cookie-export click is required during normal use.

## Architecture

```text
extract_with_edge.py
        |
        | current-user-only Windows named pipe
        v
.NET native messaging host <--> Edge extension <--> Edge cookie API
        |
        v
temporary Netscape jar --> yt-clip-extraction/extract_pictures.py
```

The extension can read only cookies applicable to HTTPS `youtube.com` URLs.
The native host rejects every other URL, its pipe uses the Windows
`CurrentUserOnly` restriction, and neither component logs cookie values. The
Python wrapper creates the yt-dlp cookie jar in the user's temporary directory,
overwrites it after yt-dlp exits, and deletes it. Cookie files, clipboard
exports, and browser-database decryption are not part of the routine workflow.

## One-time installation

Run:

```powershell
Set-Location "C:\Users\stevr\OneDrive\1 - Project\2026 AI-Learn\initiatives\yt-edge-cookie-bridge"
.\install.ps1
```

The installer builds and registers the native host under the current Windows
account, opens `edge://extensions`, and selects the copied extension folder.
In Edge, enable **Developer mode**, choose **Load unpacked**, and select the
shown extension folder. This is the only manual step; Edge deliberately does
not allow an unmanaged machine to silently install an arbitrary local
extension.

The fixed extension ID is `jnijhkknjlfjnkbcfbdakhmfafjcfgcl`. The native host
allows only that origin.

## Verify the live bridge

Keep Edge running and execute:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" .\probe_edge.py `
  "https://www.youtube.com/watch?v=VIDEO_ID"
```

The probe prints only the cookie count and cookie names, never values.

An isolated HQ transfer probe is also available. It uses the authenticated
`mweb` client, limits HTTP chunks to 10 MiB, writes outside the project cache,
and deletes its temporary media and cookie jar when it exits:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" .\probe_hq.py `
  "https://www.youtube.com/watch?v=VIDEO_ID"
```

## Run picture extraction

Arguments not owned by the bridge are forwarded to the existing extractor:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" .\extract_with_edge.py `
  "https://www.youtube.com/watch?v=VIDEO_ID" `
  --interval 2 `
  --force
```

The wrapper defaults authenticated downloads to the `mweb` player client and
10 MiB HTTP chunks—the settings verified by the HQ probe. They can be
overridden explicitly with `--youtube-player-client` and `--http-chunk-size`.
It runs with `yt-clip-extraction` as its working directory and uses the separate
ignored `work/edge-downloads` cache by default, so existing files in
`work/downloads` are neither reused nor modified.

Do not pass `--cookies-file` or `--cookies-from-browser`; the wrapper manages
authentication. Existing download and completion caches retain their normal
`yt-clip-extraction` behavior.

## Verification

```powershell
dotnet build .\native-host\YtEdgeCookieBridge.Host.csproj --configuration Release
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" -m unittest discover -s tests -v
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" -m py_compile `
  .\edge_cookie_bridge.py .\extract_with_edge.py .\probe_edge.py .\probe_hq.py
```

## Uninstall

Remove the extension in `edge://extensions`, then run:

```powershell
.\uninstall.ps1
```
