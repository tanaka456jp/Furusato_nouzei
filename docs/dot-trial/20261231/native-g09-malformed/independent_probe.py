import fitz,sys,csv,json,subprocess,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parent;S=ROOT.parent
cases=[
 ('missing',None,[],[]),('blank','',[],[]),('0','0',[],[]),('1','1',[],[]),('2','2',[],[]),('ascii','A',[],[]),('jp','不明',[],[]),('question','?',[],[]),('mixed','A 0',[],[]),('mixed1','1 A',[],[]),('adjacent blank','',[(220,0,'G13'),(275,0,'0')],[]),('adjacent malformed','A',[(220,0,'G13'),(275,0,'0')],[]),('next row','',[],[(130,15,'A')]),('prev row','',[],[(130,-15,'A')]),('adjacent unrecognised','',[(245,0,'X99'),(300,0,'0')],[]),('outspan','',[(460,0,'A')],[])]
def emit():
 with fitz.open() as d:
  for n,v,adj,oth in cases:
   p=d.new_page(width=612,height=840);p.insert_font(fontname='jp',fontbuffer=fitz.Font('cjk').buffer)
   def put(x,y,s):p.insert_text((x,y),str(s),fontsize=10,fontname='helv' if str(s).isascii() else 'jp')
   put(45,32,'令和８年分 給与所得の源泉徴収票')
   for i,(tag,val) in enumerate([('G04',3600000),('G05',2440000),('G06',1390000),('G08',53600),('G26',350000),('G46',1040000)]):
    put(45,55+i*29,tag);put(115,55+i*29,val)
   if v is not None:put(45,270,'G09');put(110,270,v)
   for x,y,z in adj+oth:put(x,270+y,z)
  d.save(ROOT/'native.pdf',garbage=4,deflate=True)
def run(inp):
 lane,t=inp;t=Path(t).resolve();d=ROOT/lane;d.mkdir(exist_ok=True)
 def read(p):
  with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
 def cli(a,b,*flags): 
  if b.exists():b.unlink()
  subprocess.run([sys.executable,'-B',str(t/'withholding_reader.py'),'--input',str(a),'--output',str(b),*flags],capture_output=True,check=True,timeout=35)
 out=d/'i.tsv';cli(ROOT/'native.pdf',out,'--batch-bridge','--batch-target-year','2026');rs=read(out)
 cols=json.loads(subprocess.check_output([sys.executable,'-B','-c','import json,batch_manual_edit as e;print(json.dumps(e.INPUT_COLUMNS))'],cwd=t,text=True))
 ed=d/'e.tsv'; eo=d/'r.tsv'
 with ed.open('w',encoding='ascii',newline='') as f:
  w=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore',delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rs)
 cli(ed,eo,'--batch-recalculate');outs=read(eo)
 assert len(rs)==len(outs)==len(cases)
 return lane,{'blob':subprocess.check_output(['git','hash-object',str(t/'withholding_reader.py')],text=True).strip(),'obs':{c[0]:[[r[k] for k in ('STATUS','REFERENCE_LIMIT','EDIT_SPOUSE_ELIGIBILITY_FLAG','EDIT_WARNINGS')],[e[k] for k in ('STATUS','REFERENCE_LIMIT','REASON')]] for c,r,e in zip(cases,rs,outs)}}
if __name__=='__main__':
 if not (ROOT/'native.pdf').exists():emit()
 specs=[tuple(s.split('=',1)) for s in sys.argv[1:]]
 with ThreadPoolExecutor(4) as e:r=dict(e.map(run,specs))
 for ln,v in r.items():print(ln,v['blob'],[(n,i[0][:2],i[1][:2]) for n,i in v['obs'].items()]);(ROOT/(ln+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2))
