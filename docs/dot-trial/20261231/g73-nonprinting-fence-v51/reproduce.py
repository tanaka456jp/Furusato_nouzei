"""Probe whether a G73 neighbouring G marker contributed *any* contrast."""
from pathlib import Path
import tempfile,sys,hashlib,json
import fitz
r=Path(sys.argv[1]).resolve()/'tools';sys.path.insert(0,str(r))
from test_native_special_relative_diagnostic import run
from withholding_reader import extract
def render(p):
 cases=[]
 with fitz.open() as doc:
  font=fitz.Font('cjk').buffer
  for tag in ('G61','G99','G72','G74'):
   for style in ('visible','hidden','white','covered','visible-with-logo','hidden-with-logo','white-on-black','other-row','out-of-range','earlier-visible','no-value','zero-value','positive','letter'):
    cases.append([tag,style])
    pg=doc.new_page(width=595,height=842);pg.insert_font(fontname="SynthJp",fontbuffer=font)
    def put(x,y,t,**k):pg.insert_text((x,y),t,fontsize=10,fontname="helv" if t.isascii() else "SynthJp",**k)
    put(42,26,"令和８年分 給与所得の源泉徴収票")
    for i,(c,v) in enumerate((('G04',3200000),('G05',2160000),('G06',1350000),('G08',41300),('G26',310000),('G46',1040000))):
     put(45,51+i*23,c);put(112,51+i*23,str(v))
    put(50,236,"G73")
    x=224 if style=='out-of-range' else 113
    y=265 if style=='other-row' else 236
    if style=='earlier-visible': put(83,236,"G60")
    if 'logo' in style:pg.draw_rect((410,210,432,229),fill=(.4,.1,.7))
    if style=='white-on-black':pg.draw_rect((x-2,y-12,x+30,y+4),color=(0,0,0),fill=(0,0,0))
    put(x,y,tag,render_mode=3 if style in ('hidden','hidden-with-logo','positive','letter','earlier-visible','no-value','zero-value','out-of-range','other-row') else 0,
        color=(1,1,1) if style in ('white','white-on-black') else (0,0,0))
    if style=='covered':pg.draw_rect((x-2,y-15,x+32,y+5),color=(1,1,1),fill=(1,1,1))
    if style!='no-value':put(x+41,y,('3' if style=='positive' else 'x' if style=='letter' else '0' if style=='zero-value' else '?'))
  doc.save(str(p),deflate=True,garbage=4)
 return cases
def rows():
 with tempfile.TemporaryDirectory() as tmp:
  t=Path(tmp);p=t/'fixture.pdf';cases=render(p);h=hashlib.sha256(p.read_bytes()).digest()
  i,a=run(r,t,p);assert len(i)==len(a)==len(cases) and hashlib.sha256(p.read_bytes()).digest()==h
  return {tag+'.'+style:{'source':extract(p,page_number=k+1),'initial':[b['STATUS'],b['REFERENCE_LIMIT'],b['EDIT_WARNINGS']],'recalc':[c['STATUS'],c['REFERENCE_LIMIT'],c['EDIT_WARNINGS']]} for k,((tag,style),b,c) in enumerate(zip(cases,i,a))}
if __name__=='__main__': print(json.dumps(rows(),sort_keys=True,indent=2))
