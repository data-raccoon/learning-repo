import math
def safe_div(a,b): return None if a is None or b in (None,0) else a/b
def cagr(a,b,years): return None if a is None or b is None or a<=0 or b<=0 or years<=0 else (b/a)**(1/years)-1
def roe(ni,equity): return safe_div(ni,equity)
def roce(ebit,capital): return safe_div(ebit,capital)
def net_debt(debt,cash): return None if debt is None or cash is None else debt-cash
def net_debt_to_ebit(nd,ebit): return safe_div(nd,ebit)
def max_ebit_drawdown(vals):
 peak=None; worst=0
 for v in vals:
  if v is None: continue
  peak=v if peak is None else max(peak,v)
  if peak and v is not None: worst=max(worst,(peak-v)/peak*100)
 return worst
def has_negative_ebit_year(vals): return any(v is not None and v<0 for v in vals)
def dcf_enterprise_value(fcfs,rate,terminal_growth):
 return sum(v/(1+rate)**(i+1) for i,v in enumerate(fcfs))+fcfs[-1]*(1+terminal_growth)/(rate-terminal_growth)/(1+rate)**len(fcfs)
def fmv_fair_value(eps,pe): return None if eps is None or pe is None else eps*pe
def multiple_fair_value(metric,multiple): return None if metric is None or multiple is None else metric*multiple
def expected_annual_return(fair,price,years=3): return None if fair is None or price in (None,0) else ((fair/price)**(1/years)-1)*100
def convergence(values,tolerance=0.2):
 vals=[v for v in values if v is not None]
 return bool(vals) and (max(vals)-min(vals))/max(vals)<=tolerance
