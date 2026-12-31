"""Independently authored synthetic PDF, named outcomes, actual PR9 argv, no source/CLI mocks."""
import csv,hashlib,json,subprocess,sys,time
from pathlib import Path
import fitz
C=Path(__file__).resolve().parent
p=C/'fixtures.pdf'
FIELDS=(('G04','3200000'),('G05','2160000'),('G06','1350000'),('G08','41300'),('G26','310000'),('G46','1040000'))
cases=[]
def case(label,tag,atoms,goal):
 cases.append((label,tag,atoms,goal))
case('no-tag','',[],'P')
for tag,u in [('G72','人'),('G73','人'),('G74','円')]:
 for name,atoms,exp in [
  ('blank',[],'P'),('explicit0',[(100,'0','n')],'P'),('suffix0',[(100,'０'+u,'n')],'P'),('unit-only',[(100,u,'n')],'P'),
  ('positive',[(100,'2','n')],'H'),('unparsed',[(100,'?','n')],'H'),('trailing',[(100,'0','n'),(129,'?','n')],'H'),
  ('negative-zero',[(100,'-0','n')],'H'),('prior-visible-neighbor',[(78,'G61','n'),(130,'6','n')],'P'),
  ('duplicate',[(100,'0','n'),(253,tag,'n'),(301,'0','n')],'H')]:
  # Tag G72/G74 and G73 have different existing duplicate handling, decide from evidence not spec inference
  case(tag+'-'+name,tag,atoms,exp)
for style in ['invisible','white','covered']:
 for marker in ['G61','G99']:
  case('G73-'+style+'-'+marker,'G73',[(80,marker,style),(132,'?','n')],'H')
for marker in ['G61','G99','E05','L24','N01']:
 # Reference uses E03/E05/N01/L01, not L24, as an attested non-G fence.
 # Recorded initial working expectation 'P' for L24 was rejected after inspecting
 # actual product's trigger and fixed regression; absence of provenance means HOLD.
 case('G73-visible-'+marker,'G73',[(81,marker,'n'),(132,'?','n')],'H' if marker=='L24' else 'P')
case('invalid-withholding','G73',[(100,'?','n')],'H')
def emit():
 d=fitz.open();font=fitz.Font('cjk').buffer
 for n,tag,atoms,target in cases:
  pg=d.new_page(width=620,height=850);pg.insert_font(fontname='JF',fontbuffer=font)
  def put(x,y,v,k='n'):
   if not v:return
   pg.insert_text((x,y),v,fontsize=10,fontname='helv' if v.isascii() else 'JF',color=(1,1,1) if k=='white' else (0,0,0),render_mode=3 if k=='invisible' else 0)
   if k=='covered':pg.draw_rect(fitz.Rect(x-1,y-13,x+28,y+3),fill=(1,1,1),color=None,overlay=True)
  put(34,28,'令和８年分 給与所得の源泉徴収票')
  for ix,(label,v) in enumerate(FIELDS):
   put(37,51+23*ix,label);put(119,51+23*ix,('?' if label=='G08' and n=='invalid-withholding' else v))
  put(42,241,tag)
  for x,v,k in atoms:put(x,241,v,k)
 d.save(p,garbage=4,deflate=True);d.close()
def launch(t,path1,path2,*args):
 proc=subprocess.run([sys.executable,'-B',str(t/'withholding_reader.py'),'--input',str(path1),'--output',str(path2),*args],text=True,capture_output=True,timeout=90)
 if proc.returncode:raise RuntimeError(proc.stdout+' '+proc.stderr)
def rows(f):
 with f.open(encoding='utf-8-sig',newline='') as s:return list(csv.DictReader(s,delimiter='\t'))
def run(label,t):
 f=C/(label+'-import.tsv');edit=C/(label+'-edit.tsv');g=C/(label+'-recalc.tsv')
 launch(t,p,f,'--batch-bridge','--batch-target-year','2026')
 seq=rows(f)
 cols=json.loads(subprocess.check_output([sys.executable,'-B','-c','import json,batch_manual_edit;print(json.dumps(batch_manual_edit.INPUT_COLUMNS))'],cwd=t,text=True))
 with edit.open('x',encoding='ascii',newline='') as s:
  w=csv.DictWriter(s,fieldnames=cols,delimiter='\t',lineterminator='\n',extrasaction='ignore');w.writeheader();w.writerows(seq)
 launch(t,edit,g,'--batch-recalculate');re=rows(g)
 assert len(seq)==len(re)==len(cases)
 def brief(r):return [r['PAGE'],r['STATUS'],r['REFERENCE_LIMIT'],r['REASON'],r['EDIT_WARNINGS']]
 out={n:{'goal':goal,'import':brief(r),'recalc':brief(s)} for (n,_,_,goal),r,s in zip(cases,seq,re)}
 j=C/(label+'.json');j.write_text(json.dumps({'source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'observations':out},indent=2,ensure_ascii=False))
 print('cases',len(out),'recalc state/amount same',sum(y['import'][1:3]==y['recalc'][1:3] for y in out.values()),'mismatch',[(n,y['import'][1:3],y['recalc'][1:3],y['goal']) for n,y in out.items() if y['import'][1:3]!=({'H':['HOLD',''],'P':['PROVISIONAL','34000']}[y['goal']])])
if __name__=='__main__':
 if not p.exists():emit()
 run(sys.argv[1],Path(sys.argv[2]).resolve())
