"""Real fictional PDFs, source fields and two no-edit TSV replays."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv,hashlib,unittest
import fitz
from withholding_reader import extract,write_bridge
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
CASES={
 'absent':(False,[]), 'blank':(False,[(50,'G32')]),
 'bare_unit':(False,[(50,'G32'),(105,'円')]),
 'zero':(False,[(50,'G32'),(105,'0')]),
 'zero_unit':(False,[(50,'G32'),(105,'0'),(145,'円')]),
 'positive_matched':(False,[(50,'G32'),(105,'100000')]),
 'positive_unit_matched':(False,[(50,'G32'),(105,'100000'),(160,'円')]),
 'low_blank':(False,[(50,'G32')]),
 'low_zero':(False,[(50,'G32'),(105,'0')]),
 'low_long':(False,[(50,'G32UNREADABLE'),(165,'100000')]),
 'low_partial':(False,[(50,'G32'),(105,'0'),(145,'?')]),
 'partial_zero':(False,[(50,'G32'),(105,'0'),(142,'?')]),
 'signed_zero':(False,[(50,'G32'),(105,'-'),(142,'0')]),
 'unknown':(False,[(50,'G32'),(105,'X')]),
 'repeated':(False,[(50,'G32'),(105,'0'),(185,'G32'),(240,'0')]),
 'fused':(False,[(50,'G32X'),(125,'0')]),
 'long_local':(False,[(50,'G32UNREADABLE'),(165,'100000')]),
 'long_local_zero':(False,[(50,'G32UNREADABLE'),(165,'0')]),
 'long_local_unknown':(False,[(50,'G32UNREADABLE'),(165,'?')]),
 'long_bare':(False,[(50,'G32UNREADABLE')]),
 'long_remote':(False,[(350,'G32UNREADABLE'),(465,'100000')]),
 'long_remarks':(False,[(25,'摘要'),(60,'G32UNREADABLE'),(165,'100000')]),
 'exact_remarks':(False,[(50,'G32'),(105,'0'),(250,'摘要'),(310,'G32UNREADABLE'),(415,'100000')]),
 'neighbor_field':(False,[(50,'G32'),(105,'0'),(150,'E04'),(200,'1000')]),
 'long_neighbor_field':(False,[(50,'G32UNREADABLE'),(150,'E04'),(200,'1000')]),
 'sole_fused_numeric':(False,[(50,'G320')]),
 'sole_fused_sign':(False,[(50,'G32-0')]),
 'sole_fused_question':(False,[(50,'G32?')]),
}

def run():
 with TemporaryDirectory() as d:
  root=Path(d);pdf=root/'synthetic.pdf'
  with fitz.open() as doc:
   font=fitz.Font('cjk').buffer
   for label,(spouse,row) in CASES.items():
    p=doc.new_page(width=595,height=842);p.insert_font(fontname='FixtureCJK',fontbuffer=font)
    def put(x,y,s):p.insert_text((x,y),s,fontname='FixtureCJK' if not s.isascii() else 'helv',fontsize=11)
    is_low=label.startswith('low_')
    matched=label in ('positive_matched','positive_unit_matched')
    put(50,25,'令和７年分 給与所得の源泉徴収票' if is_low else '令和８年分 給与所得の源泉徴収票')
    values = ('960000','310000','950000','0','0','950000') if is_low else ('7000000','5200000','1710000' if matched else '1670000','276100' if matched else '284300','1000000','670000')
    for i,(k,v) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),values)):
     put(50,50+i*25,k);put(110,50+i*25,v)
    if matched:
     put(50,255,'G27');put(105,255,'40000')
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
   e=extract(pdf,page_number=i+1)
   e["automatic_reference"]=make_automatic_reference(e,2026)
   single=root/f"single-{i}.tsv";write_bridge(e,single)
   with single.open(encoding="utf-8",newline="") as src:
    wire=dict(csv.reader(src,delimiter="\t"))
   res[name]={'field':e['fields'].get('medical_care'),'warnings':e['warnings'],
              'stages':[x[i] for x in stages],'single':wire}
  return res
class NativeMedicalPremiumIntegrity(unittest.TestCase):
 def test_pdf_source_field_and_no_edit_replays(self):
  rows=run()
  ambiguous={"partial_zero","signed_zero","unknown","repeated","fused",
             "long_local","long_local_zero","long_local_unknown",
             "sole_fused_numeric","sole_fused_sign","sole_fused_question",
             "low_long","low_partial"}
  maybe_zero={"zero","zero_unit","low_zero","exact_remarks","neighbor_field"}
  positive={"positive_matched","positive_unit_matched"}
  for label,r in rows.items():
   with self.subTest(label=label):
    warnings=set(r["warnings"])
    if label in ambiguous:
     self.assertIsNone(r["field"])
     self.assertTrue(warnings & {"AMBIGUOUS_medical_care","UNSUPPORTED_G32_UNPARSED_AMOUNT"})
     self.assertTrue(set(r["single"]["WARNINGS"].split(";")) & {"AMBIGUOUS_medical_care","UNSUPPORTED_G32_UNPARSED_AMOUNT"})
     self.assertEqual(r["single"]["AUTO_STATUS"],"HOLD")
     self.assertNotIn("AUTO_LIMIT",r["single"])
     self.assertNotIn("medical_care",r["single"])
    else:
     self.assertFalse(warnings & {"AMBIGUOUS_medical_care","UNSUPPORTED_G32_UNPARSED_AMOUNT"})
     self.assertEqual(r["field"], 0 if label in maybe_zero else 100000 if label in positive else None)
    for status,limit,warning,filing,report in r["stages"]:
     self.assertEqual(filing,"")
     if label in ambiguous:
      self.assertEqual((status,limit,report),("HOLD","",False))
      self.assertTrue(set(warning.split("|")) & {"AMBIGUOUS_MEDICAL_CARE","UNSUPPORTED_G32_UNPARSED_AMOUNT"})
     else:
      self.assertEqual((status,limit),("PROVISIONAL","108000" if label in positive else "0" if label.startswith("low_") else "109000"))

if __name__=="__main__":unittest.main()
