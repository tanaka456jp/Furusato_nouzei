"""Real fictional PDFs, source fields and two no-edit TSV replays."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv,hashlib,unittest
import fitz
from withholding_reader import extract
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
CASES={
 'spouse_zero':(True,[(50,'G43'),(105,'0')]),
 'spouse_zero_unit':(True,[(50,'G43'),(105,'0'),(140,'円')]),
 'spouse_positive':(True,[(50,'G43'),(105,'250000')]),
 'spouse_absent':(True,[]),'spouse_blank':(True,[(50,'G43')]),
 'spouse_partial':(True,[(50,'G43'),(105,'0'),(142,'?')]),
 'spouse_negative':(True,[(50,'G43'),(105,'-'),(135,'0')]),
 'spouse_duplicate':(True,[(50,'G43'),(105,'0'),(185,'G43'),(240,'0')]),
 'spouse_double_number':(True,[(50,'G43'),(105,'0'),(142,'0')]),
 'spouse_fused':(True,[(50,'G43?'),(125,'0')]),
 'spouse_neighbor':(True,[(50,'G43'),(105,'0'),(150,'E04'),(200,'1000')]),
 'spouse_remote_note':(True,[(50,'G43'),(105,'0'),(250,'摘要'),(310,'G43'),(375,'X')]),
 'spouse_corrupt_number':(True,[(50,'G43'),(105,'1,00')]),
 'spouse_marked_id':(True,[(50,'G43'),(105,'0'),(250,'摘要'),(310,'G43LONG'),(375,'1000')]),
 'no_spouse':(False,[]),'no_spouse_zero':(False,[(50,'G43'),(105,'0')]),
 'no_spouse_partial':(False,[(50,'G43'),(105,'0'),(140,'?')]),
 'no_spouse_negative':(False,[(50,'G43'),(105,'-'),(135,'0')]),
 'no_spouse_unknown':(False,[(50,'G43'),(105,'X')]),
 'no_spouse_repeat':(False,[(50,'G43'),(105,'0'),(185,'G43'),(240,'0')]),
 'no_spouse_fused':(False,[(50,'G43X'),(125,'0')]),
 'no_spouse_long':(False,[(50,'G43UNKNOWN'),(165,'1000')]),
 'no_spouse_remote':(False,[(350,'G43UNKNOWN'),(465,'1000')]),
 'no_spouse_remarks':(False,[(25,'摘要'),(60,'G43UNKNOWN'),(165,'1000')]),
 'no_spouse_remote_short':(False,[(385,'G43X'),(450,'0')]),
 'no_spouse_remote_question':(False,[(385,'G43?')]),

 'sole_numeric_fused':(False,[(50,'G430')]),
 'sole_signed_fused':(False,[(50,'G43-0')]),
 'sole_question_fused':(False,[(50,'G43?')]),
 'sole_long_latin':(False,[(50,'G43ABC')]),
 'remote_numeric_fused':(False,[(385,'G430')]),
 'remote_question_fused':(False,[(385,'G43?')]),
 'remarks_numeric_fused':(False,[(25,'摘要'),(60,'G430')]),
 'no_spouse_bad_code_ink':(False,[(50,'G43?'),(114,'?')]),
}
def run():
 with TemporaryDirectory() as d:
  root=Path(d);pdf=root/'synthetic.pdf'
  with fitz.open() as doc:
   font=fitz.Font('cjk').buffer
   for label,(spouse,row) in CASES.items():
    p=doc.new_page(width=595,height=842);p.insert_font(fontname='FixtureCJK',fontbuffer=font)
    def put(x,y,s):p.insert_text((x,y),s,fontname='FixtureCJK' if not s.isascii() else 'helv',fontsize=11)
    put(50,25,'令和８年分 給与所得の源泉徴収票')
    for i,(k,v) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),('7000000','5200000','1670000','284300','1000000','670000'))):
     put(50,50+i*25,k);put(110,50+i*25,({'G06':'2050000','G08':'222000'}.get(k,v) if spouse else v))
    if spouse:
     put(50,255,'G09');put(105,255,'1');put(50,280,'G13');put(105,280,'380000')
    for x,s in row:put(x,225,s)
   doc.save(pdf,garbage=4,deflate=True)
  digest=hashlib.sha256(pdf.read_bytes()).hexdigest()
  def load(p):
   with p.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
  first=root/'imp.tsv';write_batch_bridge(all_page_rows(pdf,2026),first);rows=load(first)
  stages=[]
  for seq in range(3):
   stages.append([[r['STATUS'],r['REFERENCE_LIMIT'],r['EDIT_WARNINGS'],r['FILING_LIMIT'],any(r[k] for k in REPORT_COLUMNS)] for r in rows])
   if seq==2:break
   src=root/f'e{seq}.tsv';out=root/f'o{seq}.tsv'
   with src.open('x',encoding='ascii',newline='') as f:
    w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',extrasaction='ignore');w.writeheader();w.writerows(rows)
   recalculate_file(src,out);rows=load(out)
  assert hashlib.sha256(pdf.read_bytes()).hexdigest()==digest
  res={}
  for i,name in enumerate(CASES):
   e=extract(pdf,page_number=i+1);res[name]={'field':e['fields'].get('spouse_income_reference'),'warnings':e['warnings'],'stages':[x[i] for x in stages]}
  return res
class NativeSpouseIncomeIntegrity(unittest.TestCase):
 def test_physical_pdf_and_two_no_edit_replays(self):
  rows=run()
  changed={"spouse_partial","spouse_negative","spouse_duplicate","spouse_fused",
    "spouse_corrupt_number","no_spouse_partial","no_spouse_negative","no_spouse_unknown",
    "no_spouse_repeat","no_spouse_fused","no_spouse_long","no_spouse_bad_code_ink",
    "sole_numeric_fused","sole_signed_fused","sole_question_fused"}
  ordinary_hold={"spouse_absent","spouse_blank","spouse_double_number"}
  diagnostic="AMBIGUOUS_spouse_income_reference"
  for name,r in rows.items():
   with self.subTest(name=name):
    if name in changed:
     self.assertIsNone(r["field"])
     self.assertIn(diagnostic,r["warnings"])
    elif name=="spouse_double_number":
     self.assertIn(diagnostic,r["warnings"])
    else:
     self.assertNotIn(diagnostic,r["warnings"])
    for state,limit,warnings,filing,report in r["stages"]:
     self.assertEqual(filing,"")
     if name in changed or name in ordinary_hold:
      self.assertEqual((state,limit,report),("HOLD","",False))
      if name in changed:self.assertIn(diagnostic.upper(),warnings.split("|"))
     elif name=="no_spouse_zero":
      # Older PR9 accepts explicit 0 in this ineligible/no-deduction route;
      # dedicated/formal separately hold it. This source change must not
      # erase the explicit observed zero or add ambiguity.
      self.assertEqual(r["field"],0)
     else:
      self.assertEqual((state,limit),("PROVISIONAL","87000" if CASES[name][0] else "109000"))
    if name in ("spouse_zero","spouse_zero_unit","spouse_neighbor","spouse_remote_note","spouse_marked_id"):
     self.assertEqual(r["field"],0)
    if name=="spouse_positive":self.assertEqual(r["field"],250000)
    if name in ("spouse_absent","spouse_blank","no_spouse","no_spouse_remote","no_spouse_remarks","no_spouse_remote_short","no_spouse_remote_question"):
     self.assertIsNone(r["field"])
if __name__=='__main__':unittest.main()
