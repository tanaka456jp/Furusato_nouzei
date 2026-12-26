"""Two-up G08 native ink: an invisible amount is not evidence of zero or tax."""
import csv
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import test_native_personal_relief as fixtures
from bulk_salary_only import all_page_rows
from withholding_reader import extract


class NativeG08Paint(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = fixtures.NativePersonalReliefMarks()
        cls.f.setUpClass()

    def write(self, path, side, kind, zero=False):
        f = self.f
        with f.fitz.open() as doc:
            page = doc.new_page(width=841.89, height=595.28)
            for i, shift in enumerate((0, 418.1)):
                put = f._put
                def changed(pg, x, y, text, size, font):
                    if i != side:
                        return put(pg, x, y, text, size, font)
                    if zero:
                        text = {'3200000':'2000000', '2160000':'1260000',
                                '1350000':'1260000', '310000':'220000',
                                '41300':'0'}.get(text,text)
                    if (x, y) != (shift+355,121):
                        return put(pg,x,y,text,size,font)
                    if kind == 'partial':
                        # A painted prefix must not authenticate its unpainted tail.
                        put(pg,x,y,text[:2],size,font)
                        x += f.fitz.get_text_length(text[:2],fontname=font,fontsize=size)
                        text = text[2:]
                    mode, fill, stroke = {
                        'visible':(0,1,1), 'invisible':(3,1,1), 'clip_only':(7,1,1),
                        'fill_alpha0':(0,0,1), 'stroke_alpha0':(1,1,0),
                        'both_alpha0':(2,0,0), 'visible_stroke':(1,0,1),
                        'paint_one':(2,0,1), 'partial':(3,1,1)
                    }[kind]
                    pg.insert_text((x,y),text,fontname=font,fontsize=size,
                                   render_mode=mode,fill_opacity=fill,stroke_opacity=stroke)
                with mock.patch.object(f,"_put",side_effect=changed):
                    f._grid(page,shift,'合成乙' if i else '合成甲')
            doc.save(path,garbage=4,deflate=True)

    def test_each_amount_and_neighbour(self):
        with TemporaryDirectory() as td:
            path = Path(td)/"synthetic.pdf"
            self.write(path,0,'visible')
            standard = all_page_rows(path,target_year=2026)
            for side in (0,1):
                for kind, zero in (
                    ('visible',False),('visible',True),('invisible',False),
                    ('invisible',True),('clip_only',False),('fill_alpha0',True),
                    ('stroke_alpha0',False),('both_alpha0',False),('partial',False),
                    ('visible_stroke',True),('paint_one',False)
                ):
                    with self.subTest(side=side,kind=kind,zero=zero):
                        self.write(path,side,kind,zero)
                        source=extract(path,page_number=side+1)
                        rows=all_page_rows(path,target_year=2026)
                        self.assertEqual(rows[1-side],standard[1-side])
                        row=rows[side]
                        if kind in ('visible','visible_stroke','paint_one'):
                            self.assertEqual(row['STATUS'],'PROVISIONAL')
                            self.assertEqual(row['SOURCE_TAX'],0 if zero else 41300)
                            self.assertGreater(row['REFERENCE_LIMIT'],0)
                            self.assertNotIn('INVALID_MULTIFORM_income_tax_withheld',source['warnings'])
                        else:
                            self.assertNotIn('income_tax_withheld',source['fields'])
                            self.assertIn('INVALID_MULTIFORM_income_tax_withheld',source['warnings'])
                            self.assertEqual((row['STATUS'],row['SOURCE_TAX'],row['REFERENCE_LIMIT']),
                                             ('HOLD','',''))

    def test_real_batch_cli(self):
        with TemporaryDirectory() as td:
            path=Path(td)/'synthetic.pdf'
            out=Path(td)/'out.tsv'
            self.write(path,1,'invisible',zero=True)
            result=subprocess.run([sys.executable,str(Path(__file__).with_name('withholding_reader.py')),
                                   '--input',str(path),'--output',str(out),'--batch-bridge',
                                   '--batch-target-year','2026'],capture_output=True,text=True,
                                  check=True,timeout=45)
            self.assertIn('BATCH_ROWS_READY',result.stdout)
            with out.open(encoding='utf-8-sig',newline='') as stream:
                rows=list(csv.DictReader(stream,delimiter='\t'))
            self.assertEqual([(r['STATUS'],r['SOURCE_TAX']) for r in rows],
                             [('PROVISIONAL','41300'),('HOLD','')])
            self.assertEqual(rows[1]['REFERENCE_LIMIT'],'')
