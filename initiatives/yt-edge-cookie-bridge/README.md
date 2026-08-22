# YT Edge Cookie Bridge

This initiative contains only the installable browser credential transport:

```text
Edge extension <--> .NET native-messaging host <--> current-user named pipe
```

The extension reads cookies applicable only to HTTPS `youtube.com` URLs. The
native host rejects other URLs, restricts its pipe to the current Windows user,
and never logs cookie values. The consuming Python client and extraction
workflow live in the sibling `yt-clip-extraction` initiative.

## One-time installation

Run:

```powershell
Set-Location "C:\Users\stevr\OneDrive\1 - Project\2026 AI-Learn\initiatives\yt-edge-cookie-bridge"
.\install.ps1
```

The installer builds and registers the native host under the current Windows
account, copies the extension to the per-user installation directory, and opens
`edge://extensions`. In Edge, enable **Developer mode**, choose **Load unpacked**,
and select the extension folder shown by the installer.

The fixed extension ID is `jnijhkknjlfjnkbcfbdakhmfafjcfgcl`; the native host
allows only that extension origin.

Normal use is through:

```powershell
Set-Location ..\yt-clip-extraction
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" .\extract_pictures.py `
  "https://www.youtube.com/watch?v=VIDEO_ID"
```

## Verification

Build the native host:

```powershell
dotnet build .\native-host\YtEdgeCookieBridge.Host.csproj --configuration Release
```

Then run a short extraction from `yt-clip-extraction` with `--max-duration 120`.
That verifies the complete extension, native-host, pipe, cookie, and download
path without keeping a completion marker.

## Uninstall

Remove the extension in `edge://extensions`, then run:

```powershell
.\uninstall.ps1
```
