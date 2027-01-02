"""Synthetic G13 spouse-deduction PDF integrity and replay regression."""
import sys,json,csv,hashlib,unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import fitz
from withholding_reader import extract
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS
# Invented codes and values in an anonymous multipage PDF.
CASES={
 "no_box":[],"blank":[(50,"G13")],"plain_zero":[(50,"G13"),(105,"0")],"unit":[(50,"G13"),(105,"円")],
 "valid_zero_yen":[(50,"G13"),(105,"0"),(140,"円")],
 "ineligible_positive":[(50,"G13"),(105,"380000")],
 "invalid_only":[(50,"G13"),(105,"?")],"partial":[(50,"G13"),(105,"0"),(142,"?")],
 "minus":[(50,"G13"),(105,"-"),(135,"0")],"two_values":[(50,"G13"),(105,"0"),(136,"0")],
 "repeated":[(50,"G13"),(105,"0"),(185,"G13"),(240,"0")],
 "fused":[(50,"G13?"),(125,"0")],"fused_X":[(50,"G13X"),(125,"0")],
 "long_with_value":[(50,"G13UNKNOWN"),(165,"1000")],
 "remote_id":[(350,"G13UNKNOWN"),(465,"1000")],
 "remarks":[(25,"摘要"),(60,"G13UNKNOWN"),(165,"1000")],
 "remote_short":[(385,"G13X"),(450,"0")], "remote_question":[(385,"G13?")], "bare_short_no_evidence":[(50,"G13X")], "genuine_spouse":[(50,"G13"),(105,"380000")],
 "marked_exact_note":[(250,"摘要"),(310,"G13"),(375,"X")], "genuine_and_note":[(50,"G13"),(105,"0"),(250,"摘要"),(310,"G13"),(375,"X")], "bad_code_bad_ink":[(50,"G13?"),(114,"?")],
 "neighbour":[(50,"G13"),(105,"0"),(150,"E04"),(193,"1000")],
}
def run():
 with TemporaryDirectory() as td:
  root=Path(td);pdf=root/'synthetic.pdf'
  with fitz.open() as doc:
   font=fitz.Font('cjk').buffer
   for label,row in CASES.items():
    p=doc.new_page(width=595,height=842);p.insert_font(fontname='FixtureCJK',fontbuffer=font)
    def put(x,y,s):
     p.insert_text((x,y),s,fontname='FixtureCJK' if not s.isascii() else 'helv',fontsize=11)
    put(50,25,'令和８年分 給与所得の源泉徴収票')
    for i,(k,v) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),('7000000','5200000','1670000','284300','1000000','670000'))):
     put(50,50+i*25,k);put(110,50+i*25,({'G06':'2050000','G08':'222000'}.get(k,v) if label=='genuine_spouse' else v))
    if label=='genuine_spouse':
     put(50,255,'G09');put(105,255,'1');put(50,280,'G43');put(105,280,'0')
    for x,s in row:put(x,225,s)
   doc.save(pdf,garbage=4,deflate=True)
  old_hash=hashlib.sha256(pdf.read_bytes()).hexdigest()
  rows=all_page_rows(pdf,2026)
  def load(path):
   with path.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
  stages=[]
  imp=root/'import.tsv';write_batch_bridge(rows,imp);rows=load(imp)
  for seq in range(3):
   stages.append([[r['STATUS'],r['REFERENCE_LIMIT'],r['EDIT_WARNINGS'],r['FILING_LIMIT'],any(r[k] for k in REPORT_COLUMNS)] for r in rows])
   if seq==2:break
   src=root/f'edit{seq}.tsv';out=root/f'res{seq}.tsv'
   with src.open('x',encoding='ascii',newline='') as f:
    w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',extrasaction='ignore');w.writeheader();w.writerows(rows)
   recalculate_file(src,out);rows=load(out)
  assert hashlib.sha256(pdf.read_bytes()).hexdigest()==old_hash
  result={}
  for i,name in enumerate(CASES):
   e=extract(pdf,page_number=i+1)
   result[name]={'field':e['fields'].get('spouse_deduction_reference'),'warnings':e['warnings'],'stages':[a[i] for a in stages]}
  return result

class NativeSpouseAmountIntegrity(unittest.TestCase):
 def test_physical_pdf_and_unchanged_edit(self):
  rows=run()
  changed={'invalid_only','partial','minus','repeated','fused','fused_X','long_with_value','bad_code_bad_ink'}
  prior_hold={'two_values','neighbour','ineligible_positive'}
  for name,res in rows.items():
   with self.subTest(name=name):
    if name in changed:
     self.assertIsNone(res['field'])
     self.assertIn('AMBIGUOUS_spouse_deduction_reference',res['warnings'])
    for state,limit,warnings,filing,report in res['stages']:
     self.assertEqual(filing,'')
     if name in changed or name in prior_hold:
      self.assertEqual((state,limit,report),('HOLD','',False))
      if name in changed:self.assertIn('AMBIGUOUS_SPOUSE_DEDUCTION_REFERENCE',warnings.split('|'))
     else:
      self.assertEqual((state,limit),('PROVISIONAL','87000' if name=='genuine_spouse' else '109000'))
    if name in ('plain_zero','valid_zero_yen'):self.assertEqual(res['field'],0)
    if name in ('blank','unit','no_box'):self.assertIsNone(res['field'])
    if name=='genuine_spouse':self.assertEqual(res['field'],380000)
if __name__=='__main__':unittest.main()
