"""Synthetic PDF -> typed TSV writer; original/destination protected."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv,copy,hashlib,unittest
import fitz
from bulk_salary_only import all_page_rows,write_batch_bridge,EDIT_COLUMNS,REPORT_COLUMNS,FILING_TRIAL_COLUMNS,FILING_COLUMNS,NAME_COLUMNS

def fixture(path):
    with fitz.open() as doc:
        p=doc.new_page(width=595,height=842)
        def put(x,y,t):p.insert_text((x,y),str(t),fontname='japan' if not str(t).isascii() else 'helv',fontsize=9)
        put(54,27,'令和08年分 給与所得の源泉徴収票')
        for n,(k,v) in enumerate(zip(['G04','G05','G06','G08','G26','G46'],[7000000,5200000,1680000,282300,1010000,670000])):
            put(54,65+n*25,k);put(129,65+n*25,v)
        doc.save(path)
def legacy(rows):
    return [{k:w for k,w in row.items() if k not in {*EDIT_COLUMNS,*FILING_TRIAL_COLUMNS,*FILING_COLUMNS,*NAME_COLUMNS,*REPORT_COLUMNS}} for row in rows]

class BridgeNumericContract(unittest.TestCase):
    def test_core_money_year_and_reference_are_not_arbitrary_text(self):
        with TemporaryDirectory() as td:
            root=Path(td);pdf=root/'synthetic.pdf';fixture(pdf)
            rows=all_page_rows(pdf,2026);self.assertEqual(rows[0]['STATUS'],'PROVISIONAL')
            before=hashlib.sha256(pdf.read_bytes()).hexdigest()
            hold={'STATUS':'HOLD','REASON':'SOURCE_REVIEW_REQUIRED','REFERENCE_LIMIT':'',
              'FILING_LIMIT':'','FILING_TRIAL_DONATION':'','FILING_TRIAL_BURDEN':'',**dict.fromkeys(REPORT_COLUMNS,'')}
            bad=[{'REFERENCE_LIMIT':x} for x in ('',None,False,-1000,12345,'109000',10**9+1000,109000.0,'UNKNOWN')]
            bad += [{'SALARY_GROSS':x} for x in (-1,True,'7000000',10**12+1,None)]
            bad += [{'SOURCE_TAX':282300.0},{'TOTAL_DEDUCTIONS':-1000},{'SALARY_INCOME':'5200000'},
                     {'SOCIAL_INSURANCE':'UNKNOWN'}, {'YEAR':2024},{'YEAR':'2026'},
                     {**hold,'SOURCE_TAX':-1000},{**hold,'YEAR':True}]
            for i,delta in enumerate(bad):
                for mode in ('full','legacy'):
                    with self.subTest(i=i,mode=mode):
                        v=copy.deepcopy(rows);v[0].update(delta)
                        if mode=='legacy':v=legacy(v)
                        target=root/'out.tsv';target.write_bytes(b'prior')
                        with self.assertRaises(ValueError):write_batch_bridge(v,target)
                        self.assertEqual(target.read_bytes(),b'prior')
            for delta in ({}, {'REFERENCE_LIMIT':0}, {'REFERENCE_LIMIT':10**9}, hold,
                          {**hold,'YEAR':'','SOURCE_TAX':'','SALARY_GROSS':None}):
                for mode in ('full','legacy'):
                    v=copy.deepcopy(rows);v[0].update(delta)
                    if mode=='legacy':v=legacy(v)
                    target=root/'valid.tsv';write_batch_bridge(v,target)
                    self.assertTrue(target.read_bytes())
            self.assertEqual(hashlib.sha256(pdf.read_bytes()).hexdigest(),before)
if __name__=='__main__':unittest.main()
