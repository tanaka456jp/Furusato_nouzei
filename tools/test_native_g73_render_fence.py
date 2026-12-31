"""Probe whether a G73 neighbouring G marker contributed *any* contrast."""
from pathlib import Path
import tempfile,sys,hashlib,json,unittest
from unittest import mock
import fitz
r=Path(__file__).resolve().parent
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

class G73BoundaryRender(unittest.TestCase):
 def test_import_replay_and_visual_controls(self):
  values=rows()
  ambiguous={"covered","hidden","hidden-with-logo","white","positive","letter"}
  for key,row in values.items():
   tag,style=key.split(".")
   with self.subTest(tag=tag,style=style):
    hold=(style in ambiguous or tag in {"G72","G74"} and style not in {"zero-value","no-value"})
    for phase in ("initial","recalc"):
     status,amount,warnings=row[phase]
     self.assertEqual((status,amount),("HOLD","") if hold else ("PROVISIONAL","34000"))
     self.assertEqual("UNSUPPORTED_SPECIAL_RELATIVE_SUBORDINATE_COUNT" in warnings.split("|"),style in ambiguous)
    self.assertNotIn("special_relative_subordinate_count",row["source"]["fields"])
 def test_crop_fault_is_a_hold_without_stopping_other_rows(self):
  from withholding_reader import _g73_nonprinting_boundary_veto
  words=[(50.,100.,67.,112.,"G73"),(95.,100.,112.,112.,"G61"),(144.,100.,151.,112.,"?")]
  page=mock.Mock();page.get_rotation.return_value=0;page.get_size.return_value=(595.,842.)
  page.get_bbox.return_value=(0.,0.,595.,842.)
  for error in (RuntimeError, OSError,ValueError):
   page.render.side_effect=error("synthetic fault")
   self.assertTrue(_g73_nonprinting_boundary_veto(page,words))
   self.assertFalse(_g73_nonprinting_boundary_veto(page,words[:-1]))
  page.render.side_effect=None
  wrong=mock.Mock();wrong.width=1;wrong.height=1;page.render.return_value=wrong
  self.assertTrue(_g73_nonprinting_boundary_veto(page,words));wrong.close.assert_called_once()
  broken=mock.Mock();broken.width=34;broken.height=24;broken.to_pil.side_effect=RuntimeError("mock conversion")
  page.render.return_value=broken;self.assertTrue(_g73_nonprinting_boundary_veto(page,words));broken.close.assert_called_once()
if __name__=="__main__": unittest.main()
