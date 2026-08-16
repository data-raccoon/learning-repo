import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from lib.finance import dcf_enterprise_value, fmv_fair_value, expected_annual_return, convergence

def load(path):
    with open(path, encoding="utf-8") as f: return json.load(f)
def main():
    p=argparse.ArgumentParser(); p.add_argument("--in",dest="inp",required=True); p.add_argument("--metrics",required=True); p.add_argument("--estimates",required=True); p.add_argument("--out",required=True); a=p.parse_args()
    i,m=load(a.inp),load(a.metrics); eps=m.get("eps_latest")
    vals=[fmv_fair_value(eps,i["terminal_pe"]),fmv_fair_value(eps,i["peer_pe"]),fmv_fair_value(eps,i["historical_pe"])]
    vals=[v for v in vals if v is not None]; dcf=None
    if i.get("forecast_fcf"):
        dcf=dcf_enterprise_value(i["forecast_fcf"],i["discount_rate"],i.get("terminal_growth",0.03))
    all_vals=([dcf] if dcf is not None else [])+vals; mid=sum(all_vals)/len(all_vals) if all_vals else None
    result={"ticker":m.get("ticker"),"dcf_fair_value":dcf,"fmv_fair_value":vals[0] if vals else None,"multiple_fair_values":vals[1:],"fair_value_range":{"low":min(all_vals) if all_vals else None,"high":max(all_vals) if all_vals else None},"expected_annual_return":expected_annual_return(mid,i["entry_price"],3),"convergence":convergence(all_vals,0.2),"convergence_tolerance":0.2}
    with open(a.out,"w",encoding="utf-8") as f: json.dump(result,f,indent=2)
if __name__=="__main__": main()
