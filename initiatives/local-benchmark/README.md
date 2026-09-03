# Combined local benchmark report

`report.py` builds a Markdown scorecard from the outputs of the separate speed
and ability benchmark initiatives. It does not run either benchmark.

From the repository root:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\local-benchmark\report.py
```

The default output is [`report.md`](report.md). The script reads
`local-benchmark-speed/results/runs/all-runs.report.json` and ability
`results_*.json` files from `local-benchmark-ability/results`. It aggregates
every ability result report with `sum(correct) / sum(samples)` per model and
benchmark. Use `--speed-input`,
`--ability-input`, and `--output` to override those paths. Use `--strict` to
fail when either source has no usable measurements.
