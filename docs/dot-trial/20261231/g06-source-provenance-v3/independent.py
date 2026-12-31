from pathlib import Path
import json,sys
B=Path(__file__).resolve().parent;pref=sys.argv[1];receipt={}
for L in ('formal','minimal'):
 for M in ('standalone','plus'):
  key=f'{pref}-{L}-{M}'; e=B/key
  q=json.loads((B/('q-'+key)/'observations.json').read_text());a=json.loads((B/('a-'+key)/'observations.json').read_text());old=json.loads((B/('oldcum' if L=='formal' else 'oldmin')/'observations.json').read_text())
  report={}
  report['source_and_edit_false']=[(k,m,v[m]) for k,v in q.items() if k in ('None-None-None','None-None-0','0-None-0','0-None-None') for m in ('import','unchanged','zero_ded','delete_inc','both') if v[m][:2]!=['HOLD','']]
  report['control_failures']=[(k,m,v[m]) for k,v in a.items() for m in (('genuine',) if k=='known' else ('unchanged','genuine')) if k in ('known','confirmed','ordinary') and v[m][:2]!=old[k][m][:2]]
  report['asymmetric']= [(k,m,q[k][m]) for k in ('0-1-None','1-1-None') for m in ('import','delete_inc')]
  report['boundary']={k:a[k]['genuine'][:2] for k in ('residual-plus','residual-minus')}
  report['pins']=(e/'pins.txt').read_text().splitlines()
  receipt[key]=report
  print(key,'wrong',len(report['source_and_edit_false']),'controlfail',report['control_failures'],'asym',report['asymmetric'],'boundary',report['boundary'],flush=True)
(B/(pref+'-review.json')).write_text(json.dumps(receipt,indent=2))
