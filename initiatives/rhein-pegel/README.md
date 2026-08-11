# Rhine discharge chart

This chart shows Monday–Sunday mean discharge at the Rhine station Köln, plus a trailing 200-day average. The measurements come from the official [PEGELONLINE station page](https://www.pegelonline.wsv.de/gast/stammdaten?pegelnr=2730010); download the long-term discharge (`Abfluss`) data there as CSV.

Generate the ignored `weekly_data.json` from a downloaded CSV:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" .\generate_weekly_data.py --input .\pegelonline-kln-Q-20000101-20260811.csv
```

Then run `start-server.ps1` and open <http://localhost:8000/weekly_chart.html>.
