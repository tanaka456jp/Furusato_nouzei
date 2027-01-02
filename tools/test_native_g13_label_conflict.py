"""Physical synthetic PDF with disputed native G13 vs independently labelled amount."""
import csv,hashlib,json,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import fitz
from withholding_reader import extract
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS
from audit_withholding_reconciliation import progressive_income_tax
from automatic_slip_reference import make_automatic_reference
CASES=[
 ('no_label',0,False,[]),('no_code',None,False,[]),
 ('same_zero',0,False,['配偶者（特別）控除の額：0円']),
 ('neutral_missing_zero',None,False,['配偶者（特別）控除の額：0 円']),
 ('empty_label',0,False,['配偶者（特別）控除の額：']),
 ('unit_label',0,False,['配偶者（特別）控除の額：円']),
 ('zero_positive',0,False,['配偶者（特別）控除の額：380,000円']),
 ('missing_positive',None,False,['配偶者（特別）控除の額：380000円']),
 ('invalid_label',0,False,['配偶者（特別）控除の額：?円']),
 ('malformed_groups',0,False,['配偶者（特別）控除の額：38,00円']),
 ('negative',0,False,['配偶者（特別）控除の額：-1円']),
 ('zero_then_positive',0,False,['配偶者（特別）控除の額：0円','配偶者（特別）控除の額：380000円']),
 ('same_twice',0,False,['配偶者（特別）控除の額：0円','配偶者（特別）控除の額：0円']),
 ('ascii_parens',0,False,['配偶者(特別)控除の額:380000円']),
 ('fullwidth_amount',0,False,['配偶者（特別）控除の額：３８０，０００円']),
 ('unrelated_label',0,False,['配偶者（特別）控除適用：380000円']),
 ('remark_prefix',0,False,['摘要　配偶者（特別）控除の額：380000円']),
 ('valid_spouse',380000,True,[]),
 ('same_spouse',380000,True,['配偶者（特別）控除の額：380,000円']),
 ('same_spouse_ascii',380000,True,['配偶者(特別)控除の額:380000円']),
 ('spouse_zero_label',380000,True,['配偶者（特別）控除の額：0円']),
 ('spouse_other_label',380000,True,['配偶者（特別）控除の額：330000円']),
 ('spouse_invalid_label',380000,True,['配偶者（特別）控除の額：不明']),
 ('already_invalid_spouse',380000,False,[]),
]
def build(pdf,year):
 with fitz.open() as doc:
  font=fitz.Font('cjk').buffer
  for name,g13,spouse,labels in CASES:
   p=doc.new_page(width=595,height=842);p.insert_font(fontname='FixtureCJK',fontbuffer=font)
   def put(x,y,s):
    s=str(s);p.insert_text((x,y),s,fontname='FixtureCJK' if not s.isascii() else 'helv',fontsize=11)
   put(50,25,f'令和{year-2018}年分 給与所得の源泉徴収票')
   basic=630000 if year==2025 else 670000
   total=1000000+basic+(380000 if spouse else 0)
   # Existing synthetic known R8 fixture. R7 tax differs only through its
   # printed basic amount. Reuse existing national progressive calculation.
   tax=progressive_income_tax((5200000-total)//1000*1000)*1021//100000*100
   for i,(k,v) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),(7000000,5200000,total,tax,1000000,basic))):
    put(50,50+i*25,k);put(110,50+i*25,v)
   if g13 is not None:put(50,225,'G13');put(110,225,g13)
   if spouse:
    put(50,255,'G09');put(110,255,1);put(50,280,'G43');put(110,280,0)
   for i,label in enumerate(labels):put(50,345+i*28,label)
  doc.save(pdf,garbage=4,deflate=True)
def load(path):
 with path.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
def run():
 results={}
 with TemporaryDirectory() as td:
  root=Path(td)
  for year in (2025,2026):
   pdf=root/f'{year}.pdf';build(pdf,year);before=hashlib.sha256(pdf.read_bytes()).hexdigest()
   initial=all_page_rows(pdf,year)
   assert len(initial)==len(CASES)
   wire=root/f'{year}-import.tsv';write_batch_bridge(initial,wire);rows=load(wire)
   stages=[]
   for stage in range(3):
    stages.append([[r['STATUS'],r['REFERENCE_LIMIT'],r['REASON'],r['EDIT_WARNINGS'],r['FILING_LIMIT'],
                    any(r[k] for k in REPORT_COLUMNS),r['EDIT_SPOUSE_DEDUCTION_REFERENCE']] for r in rows])
    if stage==2:break
    inp=root/f'{year}-{stage}.tsv';out=root/f'{year}-{stage}-out.tsv'
    with inp.open('x',encoding='ascii',newline='') as f:
     w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',extrasaction='ignore');w.writeheader();w.writerows(rows)
    recalculate_file(inp,out);rows=load(out)
   assert hashlib.sha256(pdf.read_bytes()).hexdigest()==before
   for i,(name,g13,spouse,labels) in enumerate(CASES):
    e=extract(pdf,page_number=i+1)
    results[f'{year}-{name}']={'field':e['fields'].get('spouse_deduction_reference'),'warnings':e['warnings'],
                              'stages':[s[i] for s in stages],
                              'auto_status':make_automatic_reference(e,year)['status']}
 return results

class NativeG13LabelConflict(unittest.TestCase):
 def test_actual_pdf_and_two_tsv_recalculations(self):
  changed={'zero_positive','missing_positive','invalid_label','malformed_groups','negative',
           'zero_then_positive','ascii_parens','fullwidth_amount','spouse_zero_label',
           'spouse_other_label','spouse_invalid_label'}
  invalid={'invalid_label','malformed_groups','negative','spouse_invalid_label'}
  observed=run()
  self.assertEqual(len(observed),48)
  for key,result in observed.items():
   year,name=key.split('-',1)
   with self.subTest(year=year,case=name):
    if name in changed:
     flag=('INVALID_LABELLED_' if name in invalid else 'CONFLICT_')+'spouse_deduction_reference'
     self.assertIsNone(result['field'])
     self.assertIn(flag,result['warnings'])
     self.assertEqual(result['auto_status'],'HOLD')
     for state,limit,reason,warnings,filing,report,source in result['stages']:
      self.assertIn(flag.upper(),warnings.split('|'))
      self.assertEqual((state,limit,filing,report,source),('HOLD','','',False,''))
    elif name=='already_invalid_spouse':
     for state,limit,reason,warnings,filing,report,source in result['stages']:
      self.assertEqual((state,limit,filing,report),('HOLD','','',False))
    else:
     expected='87000' if name in {'valid_spouse','same_spouse','same_spouse_ascii'} else '109000'
     for state,limit,reason,warnings,filing,report,source in result['stages']:
      self.assertEqual((state,limit),('PROVISIONAL',expected))
     self.assertNotIn('CONFLICT_spouse_deduction_reference',result['warnings'])
     self.assertNotIn('INVALID_LABELLED_spouse_deduction_reference',result['warnings'])

if __name__=='__main__':unittest.main()

