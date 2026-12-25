"""Synthetic PDFium single G20 count/anchor occlusion comparisons."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import test_native_personal_relief as fixtures
from withholding_reader import extract
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows
F=fixtures.NativePersonalReliefMarks
F.setUpClass()
def add_base(doc):
 p=doc.new_page(width=595.28,height=841.89)
 F._put(p,50,25,"令和８年分 給与所得の源泉徴収票",11)
 for i,(tag,val) in enumerate((("G04",1440000),("G05",700000),("G06",1040000),("G08",0),("G26",0),("G46",1040000))):
  F._put(p,50,50+25*i,tag,11,"helv"); F._put(p,110,50+25*i,str(val),11,"helv")
 return p
def make(p,variant):
 if variant=="absent":return
 if variant=="prior_white_digit":
  p.draw_rect(F.fitz.Rect(108,213,122,227),color=None,fill=(1,1,1))
 label={"hidden_label":dict(render_mode=3),"alpha0_label":dict(fill_opacity=0),"white_label":dict(color=(1,1,1))}.get(variant,{})
 p.insert_text((50,225),"G20",fontsize=10,fontname="helv",**label)
 if variant!="blank":
  val="0" if variant=="zero" else "1"
  p.insert_text((110,225),val,fontsize=10,fontname="helv")
 if variant in ("cover_digit","cover_label","cover_both","partial_digit","cover_black_digit","nonoverlap_after"):
  rect={"cover_digit":(108,213,122,227),"cover_label":(48,213,75,227),"cover_both":(48,213,122,227),
       "partial_digit":(110,220,116,227),"cover_black_digit":(108,213,122,227),"nonoverlap_after":(140,213,150,227)}[variant]
  p.draw_rect(F.fitz.Rect(*rect),color=None,fill=(0,0,0) if variant=="cover_black_digit" else (1,1,1))
results={}
for variant in ("absent","blank","zero","one","prior_white_digit","nonoverlap_after","hidden_label","alpha0_label","white_label","cover_digit","cover_label","cover_both","partial_digit","cover_black_digit"):
 with TemporaryDirectory() as tmp, F.fitz.open() as doc:
  make(add_base(doc),variant)
  p=Path(tmp)/"synthetic.pdf";p.write_bytes(doc.tobytes())
  e=extract(p);r=make_automatic_reference(e,2026)
  results[variant]={"count":e.get("fields",{}).get("under16_count"),"warning":"UNSUPPORTED_G20_UNPARSED_COUNT" in e.get("warnings",[]), "status":r.get("status"),"limit":r.get("limit")}
with TemporaryDirectory() as tmp,F.fitz.open() as doc:
 for i in ("zero","cover_label","one"):make(add_base(doc),i)
 p=Path(tmp)/"synthbatch.pdf";p.write_bytes(doc.tobytes()); rows=all_page_rows(p,2026)
 results["siblings"]=[{"page":r["PAGE"],"status":r["STATUS"],"limit":r["REFERENCE_LIMIT"]} for r in rows]
print(json.dumps(results,ensure_ascii=False,indent=2))
