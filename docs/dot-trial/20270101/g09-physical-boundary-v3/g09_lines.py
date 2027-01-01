"""Actual synthetic-only PDF CLI matrix for two-up G09 guard."""
import csv,hashlib,json,sys,tempfile,subprocess
from pathlib import Path
import fitz
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent/'furu-31-1435-review-c/physical.pdf'
assert hashlib.sha256(BASE.read_bytes()).hexdigest()=='76e7c1ce70aca2e7300424993d1afa7d2f4e28c07f1ac0907ef5923aa56507a3'
cases=('blank','top_rule','bottom_rule','left_rule','right_rule','interior_horizontal','interior_vertical','short_diagonal','center_filled_thin','adjacent_horizontal')
def put_x(page,x,y):
 page.draw_line((x,y),(x+6,y+6),color=(0,0,0),width=1)
 page.draw_line((x,y+6),(x+6,y),color=(0,0,0),width=1)
def make(path):
 with fitz.open(BASE) as src,fitz.open() as d:
  title=[x for x in src[0].get_text('words') if '給与所得の源泉徴収票' in x[4]]
  shift=title[1][0]-title[0][0];assert 350<shift<500
  for case in cases:
   d.insert_pdf(src,from_page=0,to_page=0);p=d[-1]
   if case in ('vector_x','both_x'):put_x(p,41,162)
   if case in ('right_vector_x','both_x'):put_x(p,41+shift,162)
   if case=='boundary_mixed':p.insert_text((26.3,169),'?1',fontsize=8)
   if case=='left_adjacent':p.draw_line((20,163),(28,168),color=(0,0,0),width=0.7)
   if case=='frame':p.draw_rect(fitz.Rect(31,161,85,171),color=(0,0,0),width=.45)
   if case=='annotation':p.add_rect_annot(fitz.Rect(40,162,46,168)).update()
   if case=='valid_circle':p.insert_font(fontname='FixtureCJK',fontbuffer=fitz.Font('cjk').buffer);p.insert_text((41,169),'○',fontsize=8,fontname='FixtureCJK')
   if case=='known_one':p.insert_text((41,169),'1',fontsize=8)
   if case=='two_digits':p.insert_text((41,169),'11',fontsize=8)
   if case=='invisible_x':p.insert_text((41,169),'X',fontsize=8,render_mode=3)
   line={'top_rule':((31,161),(85,161)), 'bottom_rule':((31,171),(85,171)), 'left_rule':((31,161),(31,171)), 'right_rule':((85,161),(85,171)), 'interior_horizontal':((31,166),(85,166)), 'interior_vertical':((50,161),(50,171)), 'short_diagonal':((40,162),(48,169)), 'adjacent_horizontal':((0,166),(28,166))}
   if case in line:p.draw_line(*line[case],color=(0,0,0),width=.65)
   if case=='center_filled_thin':p.draw_rect(fitz.Rect(32,165.5,84,166.5),color=None,fill=(0,0,0))
  d.save(path,garbage=4,deflate=True)
if __name__=='__main__':
 tools=Path(sys.argv[1]).resolve(); out=Path(sys.argv[2]).resolve()
 sys.path.insert(0,str(tools));import batch_manual_edit as ed
 p=ROOT/'g09-lines.pdf'
 if not p.exists():make(p)
 def read(p):
  with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
 def cli(*args):subprocess.run([sys.executable,'-B',str(tools/'withholding_reader.py'),*map(str,args)],check=True,capture_output=True,timeout=90)
 with tempfile.TemporaryDirectory(dir=ROOT) as x:
  t=Path(x);i=t/'import.tsv';r=t/'recalc.tsv';e=t/'edit.tsv'
  cli('--input',p,'--output',i,'--batch-bridge','--batch-target-year','2026')
  rows=read(i)
  with e.open('w',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=ed.INPUT_COLUMNS,extrasaction='ignore',delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
  cli('--input',e,'--output',r,'--batch-recalculate')
  rec=read(r);assert len(rows)==len(rec)==2*len(cases)
  res=[]
  for j,(a,b) in enumerate(zip(rows,rec)):
   val=lambda v:[v['STATUS'],v['REFERENCE_LIMIT']]
   res.append(dict(case=cases[j//2],side=j%2,imported=val(a),replayed=val(b),warnings=a['EDIT_WARNINGS']))
  out.write_text(json.dumps(res,ensure_ascii=False,indent=2)+'\n')
