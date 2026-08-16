import json, unittest
class T(unittest.TestCase):
    def test_json(self):
        for p in ["schemas/financials.schema.json","schemas/estimates.schema.json","schemas/valuation-inputs.schema.json","schemas/aaqs-result.schema.json","schemas/valuation-result.schema.json"]:
            with open(p, encoding="utf-8") as f: json.load(f)
