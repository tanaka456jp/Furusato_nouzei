"""Native physical PDF housing tax mismatch must not become an unchanged scenario."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv,hashlib,unittest
import fitz
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS
from batch_manual_edit import INPUT_COLUMNS,recalculate_file

def make(path):
    cases=[]
    with fitz.open() as doc:
        for year in (2025,2026):
            for withheld in (0,100,3000,280000):
                cases.append((year,withheld))
                page=doc.new_page(width=595,height=842)
                def put(x,y,v,size=9):
                    v=str(v);page.insert_text((x,y),v,fontsize=size,fontname='japan' if not v.isascii() else 'helv')
                put(55,62,f'令和{year-2018}年分',12);put(243,63,'給与所得の源泉徴収票',12)
                basic,used=(630000,286500) if year==2025 else (670000,278500)
                for i,(k,v) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),(7000000,5200000,1000000+basic,withheld,1000000,basic))):
                    put(50,147+i*25,k);put(115,147+i*25,v,12)
                put(50,335,'G29');put(115,335,used,12)
                put(50,375,'G35');put(115,375,1,12)
                put(50,410,'G36');put(115,410,300000,12)
                for x,v in zip((50,83,119,147,175),('N01','令和','6','1','1')):put(x,465,v,10)
        doc.save(path)
    return cases
class HousingSourceTaxReplay(unittest.TestCase):
    def test_housing_tax_contradiction_retains_reimport(self):
        with TemporaryDirectory() as td:
            root=Path(td);pdf=root/'synthetic.pdf';cases=make(pdf)
            source_sha=hashlib.sha256(pdf.read_bytes()).hexdigest()
            rows=all_page_rows(pdf,2026)
            before=root/'import.tsv';write_batch_bridge(rows,before)
            with before.open(encoding='ascii',newline='') as f:rows=list(csv.DictReader(f,delimiter='\t'))
            for stage in range(3):
                for (year,withheld),row in zip(cases,rows,strict=True):
                    with self.subTest(year=year,withheld=withheld,stage=stage):
                        if withheld==0:
                            self.assertEqual(row['STATUS'],'PROVISIONAL')
                            self.assertTrue(row['REFERENCE_LIMIT'])
                            self.assertNotIn('INVALID_EDITOR_G08_REIMPORT',row['EDIT_WARNINGS'])
                        else:
                            self.assertEqual(row['STATUS'],'HOLD')
                            self.assertIn('INVALID_EDITOR_G08_REIMPORT',row['EDIT_WARNINGS'])
                            self.assertEqual(row['EDIT_INCOME_TAX_WITHHELD'],str(withheld))
                            self.assertTrue(all(row[k]=='' for k in ('REFERENCE_LIMIT','FILING_LIMIT','FILING_TRIAL_DONATION','FILING_TRIAL_BURDEN',*REPORT_COLUMNS)))
                            self.assertEqual(row['REASON'],'SOURCE_TAX_NOT_RECONCILED' if stage==0 else 'EDIT_G08_SOURCE_REIMPORT_REQUIRED')
                if stage==2:break
                src=root/f'edit{stage}.tsv';dst=root/f'out{stage}.tsv'
                with src.open('x',encoding='ascii',newline='') as f:
                    w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,extrasaction='ignore',delimiter='\t');w.writeheader();w.writerows(rows)
                old=src.read_bytes();recalculate_file(src,dst);self.assertEqual(src.read_bytes(),old)
                with dst.open(encoding='ascii',newline='') as f:rows=list(csv.DictReader(f,delimiter='\t'))
            self.assertEqual(hashlib.sha256(pdf.read_bytes()).hexdigest(),source_sha)
if __name__=='__main__':unittest.main()
