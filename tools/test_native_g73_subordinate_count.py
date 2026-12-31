"""Generated native PDFs only; run the exact reader and batch no-edit bridge."""
from pathlib import Path
import sys, tempfile, json, hashlib, unittest
r=Path(__file__).resolve().parent
from test_native_special_relative_diagnostic import run
from withholding_reader import extract
import fitz
cases={
"absent":[], "empty":[(49,"G73")], "unit":[(49,"G73"),(110,"人")],"zero":[(49,"G73"),(105,"0")],
"positive":[(49,"G73"),(108,"1")],"undecipherable":[(49,"G73"),(108,"?")],"negative":[(49,"G73"),(108,"-1")],
"zero-junk":[(49,"G73"),(100,"0"),(120,"?")],"zero-and-sign":[(49,"G73"),(100,"-"),(120,"0")],
"decimal":[(49,"G73"),(100,"0.5")],"bounded-unknown":[(49,"G73"),(100,"unknown")],
"duplicate":[(49,"G73"),(212,"G73")],"fused":[(49,"G73?")],"unrelated-long":[(49,"G73NAME")],
"separate-zero-unit":[(49,"G73"),(105,"0"),(126,"人")],"joined-half":[(49,"G73"),(105,"0人")],
"joined-full":[(49,"G73"),(105,"０人")],"joined-one":[(49,"G73"),(105,"１人")],
"joined-wrong-unit":[(49,"G73"),(105,"０円")],"neighbour":[(49,"G73"),(98,"G61"),(145,"150")],
"neighbour-after":[(49,"G73"),(98,"?"),(145,"G61"),(179,"1")],
"other-deductions":[(48,"G72"),(80,"0"),(124,"G73"),(154,"?"),(205,"G74"),(239,"0")],
"double-zero":[(49,"G73"),(105,"00")],"joined-hidden":[(49,"G73"),(105,"０人")],
"joined-white":[(49,"G73"),(105,"０人")],"joined-covered":[(49,"G73"),(105,"０人")],
}
for mark in ("E00", "E99", "N99", "L99"):
 cases[mark+"-numeric"]=[(49,"G73"),(111,mark),(152,"4")]
 cases[mark+"-damaged"]=[(49,"G73"),(111,mark),(152,"?")]
for mark in ("E05","N01","L01","E03"):
 for form in ("plain-damage", "hidden-damage", "white-damage", "covered-damage", "offset-damage"):
  cases[mark+"-"+form]=[(49,"G73"),(111,mark),(152,"?")]
for mark in ("E05","N01","L24"):
 for style in ("plain","blank-before","zero-before","positive-before","invalid-before","hidden","white","covered","offset","overlap"):
  cc=[(49,"G73")]
  if style=="zero-before":cc.append((82,"0"))
  if style=="positive-before":cc.append((82,"1"))
  if style=="invalid-before":cc.append((82,"?"))
  cc += [(112 if style=="blank-before" else 111,mark),(116 if style=="overlap" else 152,"4")]
  cases[mark+"-"+style]=cc
def make_doc(path):
 font=fitz.Font('cjk').buffer
 with fitz.open() as doc:
  for case,values in cases.items():
   p=doc.new_page(width=595,height=842); p.insert_font(fontname='ArtificialCJK',fontbuffer=font)
   def put(x,y,t,**kw):p.insert_text((x,y),t,fontsize=11,fontname='helv' if t.isascii() else 'ArtificialCJK',**kw)
   put(50,25,"令和８年分 給与所得の源泉徴収票")
   for i,(tag,n) in enumerate([("G04",3200000),("G05",2160000),("G06",1350000),("G08",41300),("G26",310000),("G46",1040000)]):
    put(49,50+24*i,tag);put(107,50+24*i,str(n))
   for x,t in values:
    put(x,229+(5 if case.endswith(("-offset","-offset-damage")) and x==111 else 0),t,render_mode=3 if (case=="joined-hidden" and x==105 or case.endswith(("-hidden","-hidden-damage")) and x==111) else 0,
        color=(1,1,1) if (case=="joined-white" and x==105 or case.endswith(("-white","-white-damage")) and x==111) else (0,0,0))
   if case=='joined-covered':p.draw_rect((104,210,140,237),fill=(1,1,1),color=(1,1,1))
   if case.endswith(("-covered","-covered-damage")) and x!=105:p.draw_rect((110,214,133,231),fill=(1,1,1),color=(1,1,1))
  doc.save(str(path),garbage=4,deflate=True)
def run_probe():
 with tempfile.TemporaryDirectory() as temp:
  t=Path(temp); doc=t/'test.pdf'; make_doc(doc); h=hashlib.sha256(doc.read_bytes()).hexdigest()
  imp,rec=run(r,t,doc)
  assert h==hashlib.sha256(doc.read_bytes()).hexdigest() and len(imp)==len(rec)==len(cases)
  return {key:dict(raw=extract(doc,page_number=i+1),imp={k:str(row[k]) for k in ('STATUS','REFERENCE_LIMIT','REASON','EDIT_WARNINGS')},rec={k:str(after[k]) for k in ('STATUS','REFERENCE_LIMIT','REASON','EDIT_WARNINGS')}) for i,(key,row,after) in enumerate(zip(cases,imp,rec))}

class NativeG73SubordinateCount(unittest.TestCase):
 def test_occupied_damaged_secondary_count_fails_closed_without_inventing_a_field(self):
  readings=run_probe()
  clear={"absent","empty","unit","zero","separate-zero-unit","joined-half","joined-full",
         "neighbour","unrelated-long"}
  warning="UNSUPPORTED_SPECIAL_RELATIVE_SUBORDINATE_COUNT"
  for case, row in readings.items():
   with self.subTest(case=case):
    for phase in ("imp", "rec"):
     state=row[phase]
     if case in clear or case.endswith("-plain-damage"):
      self.assertEqual((state["STATUS"],state["REFERENCE_LIMIT"]),("PROVISIONAL","34000"))
      self.assertNotIn(warning,state["EDIT_WARNINGS"].split("|"))
     else:
      self.assertEqual((state["STATUS"],state["REFERENCE_LIMIT"]),("HOLD",""))
    self.assertNotIn("special_relative_subordinate_count",row["raw"]["fields"])
    self.assertNotIn("under16_count",row["raw"]["fields"])
    self.assertEqual(row["raw"]["fields"]["salary_gross"],3200000)
    if case=="other-deductions":
     self.assertEqual(row["raw"]["fields"]["special_relative_count"],0)
     self.assertEqual(row["raw"]["fields"]["special_relative_deduction_reference"],0)
if __name__=="__main__": unittest.main()
