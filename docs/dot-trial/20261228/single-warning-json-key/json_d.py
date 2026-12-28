# Test actual synthetic JSON input decoding at extractor and CLI boundaries, independently.
import sys,importlib.util,json,csv,subprocess,tempfile,collections
from pathlib import Path
newp=Path('furu-28-1428-json-b/tools/withholding_reader.py').resolve(); oldp=Path('furu-28-1335-root/combined/withholding_reader.py').resolve()
sys.path.insert(0,str(newp.parent))
def load(p):
 spec=importlib.util.spec_from_file_location(p.parent.name+'r',p); m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
O,N=map(load,(oldp,newp))
base=dict(salary_gross=8800000,salary_reference=6850000,deductions_reference=2871190,social_insurance=2183340,income_tax_withheld=375800,basic_reference=580000)
def enc(f,**extra):return dict(schema='furusato-withholding/v1',year=2025,fields=f,**extra)
counts=collections.Counter()
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'s.json'
 def put(d):
  wire=json.dumps(d,ensure_ascii=True,separators=(',',':')).encode(); p.write_bytes(wire); return wire
 def score(m):
  try:return ('OK',m.extract(p))
  except ValueError as e:return ('ERR',str(e))
 for ns,names in [('body',sorted(N.STRUCTURED_FIELDS|N.G47_FAMILY_FIELDS)),('top',['schema','year','fields'])]:
  for k in names:
   damage=['\u3000'+k+'\u3000','\u00a0'+k,k+'\n','"'+k+'"',k[:2]+'\x1e'+k[2:],k+'\x1f\x1c',k[:1]+'"\x1d'+k[1:]]
   for existing in (True,False):
    for alias in damage:
     d=enc(base.copy());obj=d if ns=='top' else d['fields']
     if existing:obj.setdefault(k,2)
     else:obj.pop(k,None)
     obj[alias]=32
     wire=put(d); observed=score(N); assert observed[0]=='ERR' and observed[1] in ('Malformed structured field name','Unsupported JSON schema'), (k,alias,observed)
     assert p.read_bytes()==wire
     counts['scoped_alias_rejected']+=1
 controls=[
  enc(base.copy(),metadata={'year ':'private','fields':{'life_old\x1f':12},'unknown_nested':['secret',{'schema"':3}]}),
  enc(base | {'unknown.source':{'mortgage_credit ':930},'customer_label': 'PRIVATE'}),
  enc(base | {'unknown"metadata':'PRIVATE','nested':[{'income_adjustment\x1d':12}]}),
 ]
 for adjust in [None,0,50000,False,'50000',-1,1.5]:
  for family in [0,1,None,False,'2',-1,1.5]:
   f=base | {'dependent_general_count':family}
   if adjust is not None:f['income_adjustment']=adjust
   controls.append(enc(f))
 for c in controls:
  wire=put(c);assert score(N)==score(O);assert p.read_bytes()==wire;counts['controls_output_identical']+=1
 for k in ('under23_life_eligible_flag','earthquake_deduction_reference','dependent_special_count','mortgage_occupancy_year'):
  for broken in ('\u3000'+k+'\u3000',k[:2]+'"\x1e'+k[2:]):
   d=enc(base|{broken:1}, metadata={'fields"':'MUST_NOT_ECHO'});wire=put(d)
   for existing in (False,True):
    o=p.with_name('result.json');b=p.with_name('bridge.tsv')
    for path in [o,b]:
     if existing:path.write_bytes(b'UNCHANGED')
     else:path.unlink(missing_ok=True)
    proc=subprocess.run([sys.executable,str(newp),'--input',str(p),'--output',str(o),'--bridge',str(b),'--auto-reference-year','2025'],capture_output=True)
    assert proc.returncode==2 and proc.stderr==b'READ_ERROR_ValueError\n' and not proc.stdout
    assert p.read_bytes()==wire and all((q.read_bytes()==b'UNCHANGED') if existing else not q.exists() for q in (o,b))
    counts['CLI_nonleak_nonmutation']+=1
 # Deliberately beyond named alias class (not blanket typo protection)
 for k in ('life_old\x00','life\u200b_old','mortgage_credit\u200b','life_olD','life_\told'):
  put(enc(base|{k:16900}));r=score(N);from automatic_slip_reference import make_automatic_reference
  rr=make_automatic_reference(r[1],2025);assert rr['status']=='AUTO_REFERENCE';counts['unhandled_other_spellings']+=1
print(dict(counts),'fields',len(N.STRUCTURED_FIELDS|N.G47_FAMILY_FIELDS))
