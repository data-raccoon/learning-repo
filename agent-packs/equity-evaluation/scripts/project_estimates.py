#!/usr/bin/env python3
import argparse,json,sys

def main():
 p=argparse.ArgumentParser(description='Compute FY+1..FY+3 internal estimates from assumptions.')
 p.add_argument('--actuals',required=True); p.add_argument('--assumptions',required=True); p.add_argument('--sourced-estimates'); p.add_argument('--growth-band',type=float,default=.40); p.add_argument('--margin-headroom-bp',type=float,default=300); p.add_argument('--divergence-threshold',type=float,default=.15); p.add_argument('--out',required=True); a=p.parse_args()
 actual=json.load(open(a.actuals)); asm=json.load(open(a.assumptions)); base=asm['base_fiscal_year']; years=['fy+1','fy+2','fy+3']; segs=actual.get('segments',{})
 for seg in asm['segments']:
  for y in years:
   g=seg['growth_rate'][y]
   if abs(g)>a.growth_band: raise SystemExit(f'ERROR growth bound: {seg["segment"]} {y}={g:.2%} exceeds ±{a.growth_band:.2%}')
 margins=asm['consolidated_margin_trajectory'].get('ebit_margin')
 if margins is None: raise SystemExit('ERROR: fixture requires explicit ebit_margin trajectory')
 best=actual.get('best_historical_ebit_margin',actual.get('historical_ebit_margin',0)); override=asm.get('override_sanity_bounds')
 if max(margins.values())>best+a.margin_headroom_bp/10000 and not override: raise SystemExit(f'ERROR margin bound: trajectory exceeds best historical margin {best:.2%} by > {a.margin_headroom_bp:.0f}bp')
 revenue={}; total_base=0
 for seg in asm['segments']:
  b=segs.get(seg['segment'],{}).get('revenue',0); total_base+=b
  for y in years: revenue[y]=revenue.get(y,0)+b*(1+seg['growth_rate'][y])
 ebit={y:revenue[y]*margins[y] for y in years}; out={'base_fiscal_year':base,'revenue':{},'ebit':{},'estimate_origin':'internal'}
 for metric,vals in [('revenue',revenue),('ebit',ebit)]:
  for y,v in vals.items(): out[metric][y]={'value':round(v,6),'origin':'internal','source_id':'internal-project-estimates','as_of':str(base)+'-12-31'}
 if a.sourced_estimates:
  src=json.load(open(a.sourced_estimates)); div={}
  for metric in ['revenue','ebit']:
   div[metric]={}
   for y in years:
    sv=src[metric][y]['value']; iv=out[metric][y]['value']; pct=abs(iv-sv)/abs(sv) if sv else None
    div[metric][y]={'internal':iv,'sourced':sv,'relative_difference':pct,'flag':pct is not None and pct>a.divergence_threshold}
  out['divergence']=div
 json.dump(out,open(a.out,'w'),indent=2); print('✅ project_estimates wrote '+a.out); return 0
if __name__=='__main__': sys.exit(main())
