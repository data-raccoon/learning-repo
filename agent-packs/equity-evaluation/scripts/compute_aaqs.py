import argparse, json

def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--in", dest="inp", required=True); p.add_argument("--estimates", required=True)
    p.add_argument("--criteria", required=True); p.add_argument("--out", required=True)
    p.add_argument("--valuation", default=None); p.add_argument("--timestamp", default=None); p.add_argument("--self-check", action="store_true")
    p.add_argument("--estimate-policy", choices=("sourced-only", "allow-internal"), default="sourced-only")
    a = p.parse_args(); m = load(a.inp); e = load(a.estimates); cs = load(a.criteria)["criteria"]
    estimates = e.get("estimates", [])
    allowed_origins = {"guidance", "consensus", "internal"}

    def figures_for(key):
        if estimates:
            return [x.get(key) for x in estimates]
        series = e.get(key, {})
        return list(series.values()) if isinstance(series, dict) else []

    def forecast_cagr(key):
        figures = figures_for(key)
        vals = [x.get("value") if isinstance(x, dict) else x for x in figures]
        origins = []
        for figure in figures:
            if not isinstance(figure, dict) or not figure.get("origin"):
                raise ValueError(f"estimate figure {key!r} is missing required origin")
            origin = figure["origin"]
            if origin not in allowed_origins:
                raise ValueError(f"estimate figure {key!r} has invalid origin {origin!r}")
            origins.append(origin)
        origin = ("mixed" if len(set(origins)) > 1 else origins[0]) if origins else None
        if len(vals) < 2 or any(v is None or v <= 0 for v in vals): return None, origin
        return ((vals[-1] / vals[0]) ** (1 / (len(vals)-1)) - 1) * 100, origin

    revenue_cagr, revenue_origin = forecast_cagr("revenue")
    ebit_cagr, ebit_origin = forecast_cagr("ebit")
    derived = {"revenue_cagr_next_3y": revenue_cagr, "ebit_cagr_next_3y": ebit_cagr}
    estimate_origins = {"revenue_cagr_next_3y": revenue_origin, "ebit_cagr_next_3y": ebit_origin}
    if a.valuation:
        derived["expected_annual_return"] = load(a.valuation).get("expected_annual_return")
    out = []
    for number, c in enumerate(cs, 1):
        key, val, threshold = c["metric_key"], derived.get(c["metric_key"], m.get(c["metric_key"])), c["threshold"]
        affected = number in (2, 4)
        origin = estimate_origins.get(key) if affected else None
        uses_internal = affected and origin in {"internal", "mixed"}
        flagged = uses_internal and a.estimate_policy == "allow-internal"
        estimate_blocked = uses_internal and a.estimate_policy == "sourced-only"
        if val is None or estimate_blocked:
            status = "indeterminate"
        else:
            actual = {"gt": val > threshold, "lt": val < threshold, "eq": val == threshold}.get(c["operator"], False)
            status = "pass" if actual else "fail"
        item = {"id":c["id"],"label":c["label"],"status":status,"actual_value":None if estimate_blocked else val,"threshold":threshold,"inputs_used":[key],"confidence_floor":"estimated" if key in derived and val is not None else ("derived" if val is not None else "unavailable")}
        if affected:
            item.update({"score": None if status == "indeterminate" else int(status == "pass"), "estimate_origin": origin, "estimate_policy": a.estimate_policy, "flagged": flagged})
            if status != "indeterminate": item["status"] = "scored"
        out.append(item)
    if a.self_check and len(out) != 10: raise SystemExit(2)
    result={"schema_version":1,"ticker":m.get("ticker"),"criteria":out,"score":sum(x.get("score", int(x["status"]=="pass")) == 1 for x in out),"timestamp":a.timestamp}
    with open(a.out,"w",encoding="utf-8") as f: json.dump(result,f,indent=2)
if __name__ == "__main__": main()
