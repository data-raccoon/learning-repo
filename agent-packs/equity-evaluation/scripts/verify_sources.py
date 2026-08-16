#!/usr/bin/env python3
import argparse, json, hashlib, os, sys, datetime

# Reserved synthetic provenance identifiers are not manifest documents.
RESERVED_INTERNAL_SOURCE_PREFIX = 'internal-'

# Reserved synthetic provenance identifiers are not manifest documents.
RESERVED_INTERNAL_SOURCE_PREFIX = 'internal-'

# Reserved synthetic provenance identifiers are not manifest documents.
RESERVED_INTERNAL_SOURCE_PREFIX = 'internal-'

def main():
 p=argparse.ArgumentParser(description='Verify source manifest, coverage, cache freshness, and references.')
 p.add_argument('--sources',required=True); p.add_argument('--financials'); p.add_argument('--estimates'); p.add_argument('--required-years',required=True,help='Comma-separated fiscal years'); p.add_argument('--out')
 a=p.parse_args(); m=json.load(open(a.sources)); errors=[]; warnings=[]; now=datetime.datetime.now(datetime.timezone.utc)
 sources=m.get('sources',[]); ids={s['source_id'] for s in sources}
 for s in sources:
  path=s.get('local_path') or os.path.join(os.path.dirname(a.sources),'downloads',s['source_id'])
  if os.path.isfile(path):
   got=hashlib.sha256(open(path,'rb').read()).hexdigest()
   if got.lower()!=s['sha256'].lower(): errors.append(f"HASH_MISMATCH {s['source_id']}: expected {s['sha256']}, got {got}")
  elif s.get('local_path'): errors.append(f"FILE_MISSING {s['source_id']}: {path}")
  if not s['cache'].get('immutable') and s['cache'].get('ttl_days') is not None:
   try:
    age=(now-datetime.datetime.fromisoformat(s['retrieved_at'].replace('Z','+00:00'))).total_seconds()/86400
    if age>s['cache']['ttl_days']: errors.append(f"STALE {s['source_id']}: age {age:.1f}d > TTL {s['cache']['ttl_days']}d")
   except Exception: errors.append(f"BAD_TIMESTAMP {s['source_id']}")
 years=set(s['fiscal_year'] for s in sources if s['doc_type']=='annual_report')
 req={int(x.strip()) for x in a.required_years.split(',') if x.strip()}; missing=sorted(req-years)
 if missing: errors.append('COVERAGE_MISSING annual_report fiscal years: '+', '.join(map(str,missing)))
 for label,path in [('financials',a.financials),('estimates',a.estimates)]:
  if path:
   data=json.load(open(path))
   def walk(x):
    if isinstance(x,dict):
     if 'source_id' in x:
      source_id=x['source_id']; reserved=source_id.startswith(RESERVED_INTERNAL_SOURCE_PREFIX)
      origin=x.get('origin')
      if reserved and origin != 'internal':
       errors.append(f"ORIGIN_PROVENANCE_MISMATCH {label}: {source_id} requires origin=internal, got {origin!r}")
      elif origin == 'internal' and not reserved:
       errors.append(f"ORIGIN_PROVENANCE_MISMATCH {label}: origin=internal requires source_id prefix {RESERVED_INTERNAL_SOURCE_PREFIX!r}, got {source_id}")
      elif not reserved and source_id not in ids:
       errors.append(f"BROKEN_REFERENCE {label}: {source_id}")
     for v in x.values(): walk(v)
    elif isinstance(x,list):
     for v in x: walk(v)
   walk(data)
 report={'status':'FAIL' if errors else 'PASS','errors':errors,'warnings':warnings,'source_count':len(sources),'annual_report_years':sorted(years)}
 text='❌ verify_sources FAILED\n' if errors else '✅ verify_sources PASSED\n'
 text+=f"Sources checked: {len(sources)}\nAnnual report years: {', '.join(map(str,sorted(years)))}\n"+''.join(' - '+e+'\n' for e in errors)
 print(text,end='');
 if a.out: json.dump(report,open(a.out,'w'),indent=2); open(a.out+'.txt','w').write(text)
 return 1 if errors else 0
if __name__=='__main__': sys.exit(main())
