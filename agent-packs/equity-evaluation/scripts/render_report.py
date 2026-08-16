import argparse,json

def read_json(path):
 with open(path, encoding='utf-8') as f: return json.load(f)

def origin_label(origin):
 return {'guidance':'Guidance','consensus':'Consensus','internal':'Internal estimate','mixed':'Mixed'}.get(origin, origin or 'Unknown')

def criterion_cards(aaqs):
 lines=['## Criterion details','']
 for number, criterion in enumerate(aaqs.get('criteria', []), 1):
  title=criterion.get('label', f'Criterion {number}')
  if number in (2, 4): title += f" ({origin_label(criterion.get('estimate_origin'))})"
  if criterion.get('status') == 'indeterminate' and number in (2, 4):
   result='Indeterminate — sourced-only policy'
  elif 'score' in criterion:
   result=f"Score: {criterion['score']}"
  else:
   result=criterion.get('status', 'unavailable')
  lines.append(f"- **{title}** — {result}")
 return '\n'.join(lines)

def divergence_section(divergence):
 if not divergence: return ''
 lines=['## Projection divergence','', '| Metric / year | Internal value | Sourced value | Relative difference | Flag |', '|---|---:|---:|---:|:---:|']
 for metric, years in divergence.items():
  if not isinstance(years, dict): continue
  for year, row in years.items():
   if not isinstance(row, dict): continue
   difference=row.get('relative_difference')
   difference='—' if difference is None else f"{difference:.2%}" if isinstance(difference, (int,float)) else str(difference)
   flag='**FLAG**' if row.get('flag') else '—'
   lines.append(f"| {metric} / {year} | {row.get('internal', '—')} | {row.get('sourced', '—')} | {difference} | {flag} |")
 return '\n'.join(lines) if len(lines) > 3 else ''

def main():
 p=argparse.ArgumentParser();p.add_argument('--metrics',required=True);p.add_argument('--aaqs',required=True);p.add_argument('--valuation',required=True);p.add_argument('--template',required=True);p.add_argument('--disclosure',required=True);p.add_argument('--out',required=True);a=p.parse_args()
 metrics,aaqs,valuation=read_json(a.metrics),read_json(a.aaqs),read_json(a.valuation)
 t=open(a.template,encoding='utf-8').read()
 affected=[c for i,c in enumerate(aaqs.get('criteria', []),1) if i in (2,4)]
 internal=[c for c in affected if c.get('estimate_origin') in ('internal','mixed')]
 warning=''
 if internal:
  policy=internal[0].get('estimate_policy','sourced-only')
  warning='> **Internal estimates used**\n>\n> Estimate policy: `'+policy+'`. Internal projections are analyst assumptions, not sourced consensus.\n\n'
 t=t.replace('## AAQS', warning+'## AAQS')
 vals={'identity':'Ticker: '+metrics['ticker'],'metrics':json.dumps(metrics,indent=2),'aaqs':json.dumps(aaqs,indent=2),'valuation':json.dumps(valuation,indent=2),'prose':'Analyst prose files were not supplied.','verdict':'See AAQS and valuation outputs.'}
 for k,v in vals.items(): t=t.replace('{{'+k+'}}',v)
 divergence=valuation.get('divergence') or aaqs.get('divergence')
 t += '\n\n'+criterion_cards(aaqs)
 t += '\n\n'+divergence_section(divergence)
 with open(a.out,'w',encoding='utf-8') as f: f.write(t+'\n\n'+open(a.disclosure,encoding='utf-8').read())
if __name__=='__main__':main()
