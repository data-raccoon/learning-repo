import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent)); from lib.finance import *
def v(y,k): return y.get(k,{}).get("value")
def main():
 p=argparse.ArgumentParser();p.add_argument('--in',dest='inp',required=True);p.add_argument('--out',required=True);a=p.parse_args(); x=json.load(open(a.inp)); ys=x['annual']; warnings=[]
 def series(k): return [v(y,k) for y in ys]
 rev,eb,ni,eq,debt,cash,cap,fcf,eps,shares=[series(k) for k in ['revenue','ebit','net_income','equity','total_debt','cash','capital_employed','fcf','dividend_per_share','shares_outstanding']]
 if any(d is not None and c is not None and d<c for d,c in zip(debt,cash)): warnings.append('cash exceeds debt in at least one year')
 for i,y in enumerate(ys):
  if v(y,'capital_employed') is None and v(y,'equity') is not None and v(y,'total_debt') is not None: y['capital_employed']={'value':v(y,'equity')+v(y,'total_debt')- (v(y,'cash') or 0),'source':'derived from balance sheet','confidence':'derived','note':'equity + debt - cash'}
 out={'ticker':x['ticker'],'years':[y['fiscal_year'] for y in ys],'revenue_cagr_10y':cagr(rev[0],rev[-1],len(ys)-1)*100 if rev[0] and rev[-1] else None,'ebit_cagr_10y':cagr(eb[0],eb[-1],len(ys)-1)*100 if eb[0] and eb[-1] else None,'net_debt_to_ebit':net_debt_to_ebit(net_debt(debt[-1],cash[-1]),eb[-1]),'has_negative_ebit_year':has_negative_ebit_year(eb),'max_ebit_drawdown':max_ebit_drawdown(eb),'roe':roe(ni[-1],eq[-1])*100 if roe(ni[-1],eq[-1]) is not None else None,'roce':roce(eb[-1],cap[-1])*100 if roce(eb[-1],cap[-1]) is not None else None,'fcf_latest':fcf[-1],'eps_latest':eps[-1],'shares_latest':shares[-1],'warnings':warnings}
 json.dump(out,open(a.out,'w'),indent=2)
if __name__=='__main__': main()
