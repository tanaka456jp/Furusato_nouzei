"""Actual synthetic native PDF G28/G45 integrity, no taxpayer data."""
from pathlib import Path
import tempfile,csv,sys,json,hashlib,unittest
import fitz
from withholding_reader import extract
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import all_page_rows,write_batch_bridge
CASES=[
('no-box',None,None,None),('zero','G28','0',None),('blank','G28',None,None),('unit','G28','円',None),('malformed-amount','G28','0','?'),('negative-fragment','G28','0','-'),('fused-tag','G28X','0',None),('fused-digit','G281','0',None),('fused-punctuation','G28:','0',None),('long-benign','G28REPORT','0',None),('positive','G28','1000',None),('duplicate','G28','0','DUP'),('old-zero','G45','0',None),('old-blank','G45',None,None),('old-malformed','G45','0','?'),('old-fused','G45X','0',None),('old-fused-digit','G451','0',None),('old-positive','G45','1000',None),('cross-tag','G28','0','N01'),('two-digit','G28','0','2'),('old-duplicate','G45','0','DUP'),('old-negative','G45','0','-'),('old-unit','G45','円',None),('long-code-lane','G28REPORT','0','LONG'),('old-long-code-lane','G45REPORT','0','LONG'),('distant-remark','G28REPORT','0','DISTANT'),('old-distant-remark','G45REPORT','0','DISTANT'),('separate-unit-zero','G28','0','円'),('old-separate-unit-zero','G45','0','円'),
]
def build_pdf(path):
 font=fitz.Font('cjk').buffer
 with fitz.open() as doc:
  for label,tag,value,extra in CASES:
   p=doc.new_page(width=595.28,height=841.89)
   p.insert_font(fontname='FixtureCJK',fontbuffer=font)
   p.insert_text((50,25),'令和８年分 給与所得の源泉徴収票',fontname='FixtureCJK',fontsize=11)
   for i,(code,val) in enumerate((('G04','7000000'),('G05','5200000'),('G06','1670000'),('G08','284300'),('G26','1000000'),('G46','670000'))):
    y=50+i*25;p.insert_text((50,y),code,fontsize=11);p.insert_text((110,y),val,fontsize=11)
   if tag:
    p.insert_text((400 if extra=='DISTANT' else 50,225),tag,fontsize=11)
    if value is not None:p.insert_text((510 if extra=='DISTANT' else 160 if extra=='LONG' else 110,225),value,fontname='FixtureCJK',fontsize=11)
    if extra=='DUP':p.insert_text((50,250),tag,fontsize=11);p.insert_text((110,250),'0',fontsize=11)
    elif extra and extra not in ('LONG','DISTANT'):p.insert_text((145,225),extra,fontname='FixtureCJK',fontsize=11)
   # distant non-code name with prefix; must not become an amount
  doc.save(path)
def read(p):
 with p.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
def write(p,rows):
 with p.open('x',encoding='ascii',newline='') as f:
  w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n');w.writeheader();w.writerows([{k:r[k] for k in INPUT_COLUMNS} for r in rows])
def run():
 with tempfile.TemporaryDirectory(prefix='quake-native-probe-') as d:
  d=Path(d);p=d/'test.pdf';build_pdf(p);sha=hashlib.sha256(p.read_bytes()).hexdigest()
  imp=all_page_rows(p,2026);tsv=d/'imp.tsv';write_batch_bridge(imp,tsv);rows=read(tsv)
  def compact(x):return [x['STATUS'],x['REASON'],x['REFERENCE_LIMIT'],x['EDIT_WARNINGS']]
  out={}
  for i,(label,*_) in enumerate(CASES):
   e=extract(p,page_number=i+1);out[label]=[e.get('fields',{}).get('earthquake_deduction_reference'),e.get('fields',{}).get('old_long_premium_reference'),e['warnings'],compact(rows[i])]
  for n in range(2):
   e=d/f'e{n}.tsv';o=d/f'o{n}.tsv';write(e,rows);recalculate_file(e,o);rows=read(o)
   for i,(label,*_) in enumerate(CASES):out[label].append(compact(rows[i]))
  assert hashlib.sha256(p.read_bytes()).hexdigest()==sha
  return out
class NativeQuakeAmountIntegrity(unittest.TestCase):
    def test_physical_pdf_and_two_unchanged_edit_passes(self):
        result=run()
        malformed={'malformed-amount','negative-fragment','fused-tag','fused-digit',
                   'fused-punctuation','duplicate','old-malformed','old-fused',
                   'old-fused-digit','old-duplicate','old-negative','long-code-lane',
                   'old-long-code-lane'}
        controls={'no-box','zero','blank','unit','old-zero','old-blank','old-unit',
                  'cross-tag','distant-remark','old-distant-remark',
                  'separate-unit-zero','old-separate-unit-zero'}
        for name in malformed:
            with self.subTest(name=name):
                fields=result[name]
                field='old_long_premium_reference' if name.startswith('old-') else 'earthquake_deduction_reference'
                self.assertIsNone(fields[1 if name.startswith('old-') else 0])
                self.assertIn('AMBIGUOUS_'+field,fields[2])
                for stage in fields[3:]:
                    self.assertEqual(stage[0],'HOLD')
                    self.assertEqual(stage[2],'')
                    self.assertIn('AMBIGUOUS_'+field.upper(),stage[3])
        for name in controls:
            with self.subTest(name=name):
                for stage in result[name][3:]:
                    self.assertEqual(stage[0],'PROVISIONAL')
                    self.assertEqual(stage[2],'109000')
        # Separately printed zero and unit only remain distinct.
        for name in ('zero','separate-unit-zero'):
            self.assertEqual(result[name][0],0)
        for name in ('old-zero','old-separate-unit-zero'):
            self.assertEqual(result[name][1],0)
        self.assertIsNone(result['blank'][0])
        self.assertIsNone(result['unit'][0])
        self.assertIsNone(result['old-blank'][1])
        self.assertIsNone(result['old-unit'][1])
        self.assertEqual(result['two-digit'][3][0],'HOLD')

if __name__=='__main__':
    unittest.main(verbosity=2)
