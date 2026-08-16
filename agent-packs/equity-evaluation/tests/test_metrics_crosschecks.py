import json, subprocess, sys, tempfile, unittest
from pathlib import Path
class T(unittest.TestCase):
    def test_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            o = Path(directory) / "metrics.json"
            subprocess.check_call([sys.executable,"scripts/compute_metrics.py","--in","tests/fixtures/sap-2024.financials.json","--out",str(o)])
            with o.open(encoding="utf-8") as f: m=json.load(f)
            self.assertGreater(m["revenue_cagr_10y"],5); self.assertEqual(m["has_negative_ebit_year"],False)
