import json, subprocess, sys, tempfile, unittest
from pathlib import Path
class T(unittest.TestCase):
    def test_aaqs(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory); metrics = directory / "metrics.json"; valuation = directory / "valuation.json"; aaqs = directory / "aaqs.json"
            subprocess.check_call([sys.executable,"scripts/compute_metrics.py","--in","tests/fixtures/sap-2024.financials.json","--out",str(metrics)])
            subprocess.check_call([sys.executable,"scripts/compute_valuation.py","--in","tests/fixtures/sap-2024.valuation-inputs.json","--metrics",str(metrics),"--estimates","tests/fixtures/sap-2024.estimates.json","--out",str(valuation)])
            subprocess.check_call([sys.executable,"scripts/compute_aaqs.py","--in",str(metrics),"--estimates","tests/fixtures/sap-2024.estimates.json","--criteria","resources/aaqs-criteria.json","--valuation",str(valuation),"--out",str(aaqs),"--self-check"])
            with aaqs.open(encoding="utf-8") as f: a=json.load(f)
            self.assertEqual(len(a["criteria"]),10); self.assertNotIn("indeterminate", [x["status"] for x in a["criteria"]])
