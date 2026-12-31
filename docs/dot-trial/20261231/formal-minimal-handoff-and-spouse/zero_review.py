import csv,hashlib,io,json,subprocess,sys,tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import fitz
C=Path(__file__).resolve().parent;B=C.parent/'furu-31-1235-relief-b';P=C/'zero43.pdf'
# Distinct synthetic salary, spouse-income value, glyphs, geometry and source combinations from B.
cases=[
 ('absent',None,None,None),('empty','',None,None),('zero-absent','0',None,None),('zero-g09empty','0','',None),('zero-g09zero','0','0',None),
 ('zero-ded-empty','0','0',''),('zero-ded-zero','0',None,'0'),('zero-both-zero','0','0','0'),('zero-positiveflag','0','1',None),
 ('g43-absent-g13zero',None,None,'0'),('g43-absent-g09positive',None,'1',None),('positive','1',None,None),
 ('positive-g13zero','1',None,'0'),('fullwidth-zero','０',None,None),('foolish-damage','?',None,None),
 ('missing-g43-positive-ded',None,None,'380000'),('valid-ordinary-spouse','0','1','380000'),('residual-no-eligibility','0',None,None),
 ('explicit-zero-with-tax-missing','0',None,None)]
def emit(p):
 with fitz.open() as d:
  font=fitz.Font('cjk').buffer
  for nm,inc,elig,ded in cases:
   social=310000;tot=1040000+social+(380000 if nm in ('valid-ordinary-spouse','residual-no-eligibility') else 0)
   tax=(2440000-tot)//1000*1000*5*1021//100000//100*100
   if nm=='explicit-zero-with-tax-missing':tax='?'
   fields=[('G04',3600000),('G05',2440000),('G06',tot),('G08',tax),('G26',social),('G46',1040000),('G09',elig),('G13',ded),('G43',inc)]
   pg=d.new_page(width=612,height=848);pg.insert_font(fontname='JP',fontbuffer=font)
   def t(x,y,s):pg.insert_text((x,y),str(s),fontsize=10,fontname='helv' if str(s).isascii() else 'JP')
   t(42,30,'令和８年分 給与所得の源泉徴収票')
   for i,(k,v) in enumerate(fields):
    if v is None:continue
    t(46,51+27*i,k)
    if v!='':t(114,51+27*i,v)
  d.save(str(p),garbage=4,deflate=True)
def rd(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
def run(lane):
 T=(B/lane/'tools').resolve();tmp=tempfile.TemporaryDirectory(dir=C);root=Path(tmp.name)
 def native(inp,out,*flags):
  subprocess.run([sys.executable,'-B',str(T/'withholding_reader.py'),'--input',str(inp),'--output',str(out),*flags],capture_output=True,check=True,timeout=65)
 first=root/'i';native(P,first,'--batch-bridge','--batch-target-year','2026');a=rd(first)
 cols=json.loads(subprocess.check_output([sys.executable,'-B','-c','import batch_manual_edit as e,json; print(json.dumps(e.INPUT_COLUMNS))'],cwd=T,text=True))
 inp=root/'x.tsv';out=root/'r.tsv'
 with inp.open('x',encoding='ascii',newline='') as s:
  w=csv.DictWriter(s,fieldnames=cols,extrasaction='ignore',delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(a)
 native(inp,out,'--batch-recalculate');b=rd(out);assert len(a)==len(b)==len(cases)
 def brief(r):return [r['STATUS'],r['REFERENCE_LIMIT'],r['REASON'],r['EDIT_WARNINGS'],r.get('EDIT_SPOUSE_INCOME'),r.get('EDIT_SPOUSE_DEDUCTION')]
 return lane,{k[0]:[brief(v),brief(w)] for k,v,w in zip(cases,a,b)}
if not P.exists():emit(P)
orig=hashlib.sha256(P.read_bytes()).hexdigest();lanes=('dedicated','formal','zero-stage/dedicated','zero-stage/formal')
with ThreadPoolExecutor(4) as ex:obs=dict(ex.map(run,lanes))
assert orig==hashlib.sha256(P.read_bytes()).hexdigest()
stats={}
for lane in ('dedicated','formal'):
 old=obs[lane];new=obs['zero-stage/'+lane]
 diff=[k for k in old if new[k][0]!=old[k][0]]
 released=[k for k in old if old[k][0][0]=='HOLD' and new[k][0][0]!='HOLD']
 replay=sum(old[k][1]==new[k][1] for k in old)
 print(lane,'changed',[(k,old[k][0][:3],new[k][0][:3]) for k in diff],'released',released,'unchanged replay',replay,'new import/recalc divergence',[(k,v[0][:2],v[1][:2]) for k,v in new.items() if v[0][:2]!=v[1][:2]])
 stats[lane]=dict(changed=diff,released=released,replay_unchanged=replay,new_mismatch={k:[v[0][:2],v[1][:2]] for k,v in new.items() if v[0][:2]!=v[1][:2]},total=len(old))
(C/'G43_INDEPENDENT.json').write_text(json.dumps(dict(source_sha256=orig,stats=stats,observations=obs),ensure_ascii=False,indent=2))
