"""Synthetic two-up public PDF path + actual manual editor wire."""
import csv,tempfile,unittest
from pathlib import Path
from test_two_up_g26_lower_fragments import LowerG26
from bulk_salary_only import write_batch_bridge, REPORT_COLUMNS, native_hold_reason
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
class G26Diagnostic(unittest.TestCase):
 def test_mixed_recalculation(self):
  fixture=LowerG26();fixture.setUpClass()
  for side in (0,1):
   for kind in ('fragments','space'):
    with self.subTest(side=side,kind=kind), tempfile.TemporaryDirectory() as d:
     rows=fixture.read(kind,side)
     self.assertEqual(rows[side]['REASON'],'PDF_SOCIAL_AND_DEDUCTIONS_REVIEW')
     with open(Path(d)/'in.tsv','w',encoding='ascii',newline='') as f:
      w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n')
      w.writeheader();w.writerows([{k:r[k] for k in INPUT_COLUMNS} for r in rows])
     recalculate_file(Path(d)/'in.tsv',Path(d)/'out.tsv')
     with open(Path(d)/'out.tsv',encoding='ascii',newline='') as f:r=list(csv.DictReader(f,delimiter='\t'))
     self.assertEqual((r[side]['STATUS'],r[side]['REASON']),('HOLD','PDF_SOCIAL_AND_DEDUCTIONS_REVIEW'))
     self.assertTrue(all(r[side][k]=='' for k in ['REFERENCE_LIMIT','FILING_LIMIT','SOCIAL_INSURANCE','EDIT_SOCIAL_INSURANCE',*REPORT_COLUMNS]))
     self.assertEqual(r[1-side]['STATUS'],'PROVISIONAL')
 def test_native_specific_and_unknown(self):
  w='INVALID_MULTIFORM_social_insurance'
  for extra,want in [([], 'PDF_G26_INCLUDED_REVIEW'),(['UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW'],'PDF_SOCIAL_AND_DEDUCTIONS_REVIEW'),(['UNSUPPORTED_OTHER'],'PDF_MULTIPLE_SOURCE_REVIEW')]:
   self.assertEqual(native_hold_reason({'format':'PDF_TEXT','warnings':[w,*extra]}),want)
  self.assertEqual(native_hold_reason({'format':'STRUCTURED_JSON','warnings':[w]}),'AUTO_SOURCE_HOLD')
if __name__=='__main__':unittest.main()
