from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec
from itertools import product
import json
r=Path(__file__).resolve().parents[1]/'root'
def load(path):
 s=spec_from_file_location('m',path);m=module_from_spec(s);s.loader.exec_module(m);return m
old,v1,new=[load(r/x).recipient_municipality_hint for x in ('base/tools/municipality_hint.py','MUNICIPALITY_V1.py','final/tools/municipality_hint.py')]
places=[('東京都','港区'),('京都府','京都市'),('大阪府','大阪市'),('愛知県','名古屋市'),('三重県','四日市市'),('広島県','廿日市市')]
counts={}
def add(k,n=1):counts[k]=counts.get(k,0)+n
def words(first,second,rev=False,gap=4,label=True,anchor=True,street=False):
 groups=(second,first) if rev else (first,second)
 out=[(35,121,64,127,'住所又は居所')]*label+[(66,121,83,127,'E01')]*anchor
 for st,group in zip((94,218),groups):
  x=st
  for token in group:
   out.append((x,121,x+16,127,token));x+=16+gap
  if street:out.append((x,121,x+16,127,'架空町八番地'))
 return out
fail=[]
for aa,bb,rev,gap,label,anchor,street in product(places,places,(0,1),(0,4,5,6),(0,1),(0,1),(0,1)):
 full=''.join(aa);p,c=bb
 for parts in ((p,c),(p[0],p[1:],c),(p,c[:-1],c[-1]),(p,c,'架空町'),(p,c[0],c[1:]),()):
  w=words((full,),parts,rev,gap,label,anchor,street)
  o,a,n=[f(w) for f in (old,v1,new)]
  assert not n or o==n,(aa,bb,parts,o,n)  # independent invariant over all cases
  if n: assert set(n)=={'name','class'} and n['name'] in [aa[1],bb[1]]
  if not (label and anchor): assert n is None
  add('enumerated')
  if o and n is None:add('withheld_vs_old')
  if a!=n:add('different_from_v1')
  if label and anchor and not street and len(parts)==2:
   expected=o if aa==bb or gap>5 else None
   if n!=expected:fail.append([aa,bb,parts,rev,gap,o,n,expected])
for p,c in (places[-2:]):
 for rev in (False,True):
  w=words((p+c,),(p,c[:-1],c[-1]),rev)
  o,a,n=[f(w) for f in (old,v1,new)]
  assert a is None and n==o=={'name':c,'class':'STANDARD'}
  add('v1_regressions_recovered')
assert not fail,fail[:2]
print(json.dumps(counts,sort_keys=True))
