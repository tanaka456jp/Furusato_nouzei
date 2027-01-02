"""Synthetic source/target year consistency at the actual TSV writer boundary."""
import csv
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import fitz
from bulk_salary_only import all_page_rows, write_batch_bridge
from batch_manual_edit import INPUT_COLUMNS, recalculate_file


def physical_slips(path):
    with fitz.open() as doc:
        font = fitz.Font('cjk').buffer
        for year in (2025, 2026, 2026):
            page = doc.new_page(width=595, height=842)
            page.insert_font(fontname='FixtureCJK', fontbuffer=font)
            page.insert_text((50, 25), f'令和{year-2018}年分 給与所得の源泉徴収票',
                             fontname='FixtureCJK', fontsize=11)
            basic, tax = (630000, 292500) if year == 2025 else (670000, 284300)
            if len(doc) == 3:
                tax += 100
            for i, (key, value) in enumerate(zip(
                    ('G04','G05','G06','G08','G26','G46'),
                    (7000000,5200000,1000000+basic,tax,1000000,basic))):
                page.insert_text((50,50+i*25), key, fontsize=11)
                page.insert_text((110,50+i*25), str(value), fontsize=11)
        doc.save(path)


class ReportYearBinding(unittest.TestCase):
    def test_import_and_reedit_keep_source_and_target_distinct(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            pdf = root/'synthetic.pdf'
            physical_slips(pdf)
            rows = all_page_rows(pdf, 2026)
            self.assertEqual([r['STATUS'] for r in rows], ['PROVISIONAL','PROVISIONAL','HOLD'])
            self.assertEqual([(r['YEAR'],r['R_SOURCE_YEAR'],r['EDIT_SOURCE_YEAR'],r['EDIT_TARGET_YEAR'])
                              for r in rows[:2]], [(2026,2025,2025,2026),(2026,2026,2026,2026)])
            original = root/'original.tsv'
            write_batch_bridge(rows,original)
            before = original.read_bytes()
            variants = [
                {'R_SOURCE_YEAR':2026}, {'EDIT_SOURCE_YEAR':2026},
                {'EDIT_TARGET_YEAR':2025}, {'YEAR':2025,'R_SOURCE_YEAR':2026},
                {'EDIT_SOURCE_YEAR':''}, {'EDIT_TARGET_YEAR':''},
                {'EDIT_SOURCE_YEAR':2025.0}, {'EDIT_TARGET_YEAR':2026.0},
                {'YEAR':2025,'EDIT_TARGET_YEAR':2025,'R_SOURCE_YEAR':2026,'EDIT_SOURCE_YEAR':2026},
                {'YEAR':2025}, {'EDIT_SOURCE_YEAR':2027},
                {'EDIT_TARGET_YEAR':2027}, {'R_SOURCE_YEAR':2024},
                {'R_SOURCE_YEAR':True},
            ]
            for delta in variants:
                with self.subTest(delta=delta):
                    changed = deepcopy(rows)
                    changed[0].update(delta)
                    with self.assertRaises(ValueError):
                        write_batch_bridge(changed, original)
                    self.assertEqual(original.read_bytes(), before)
            with original.open(encoding='ascii', newline='') as handle:
                wire=list(csv.DictReader(handle,delimiter='\t'))
            for stage in range(2):
                edit,out=root/f'edit{stage}.tsv',root/f'res{stage}.tsv'
                with edit.open('x',encoding='ascii',newline='') as handle:
                    writer=csv.DictWriter(handle, fieldnames=INPUT_COLUMNS,
                        delimiter='\t',extrasaction='ignore')
                    writer.writeheader();writer.writerows(wire)
                recalculate_file(edit,out)
                with out.open(encoding='ascii',newline='') as handle:
                    wire=list(csv.DictReader(handle,delimiter='\t'))
                self.assertEqual([(r['YEAR'],r['R_SOURCE_YEAR'],r['EDIT_SOURCE_YEAR'],r['EDIT_TARGET_YEAR'])
                    for r in wire[:2]], [('2026','2025','2025','2026'),('2026','2026','2026','2026')])
                self.assertEqual(wire[2]['STATUS'],'HOLD')

if __name__=='__main__': unittest.main()
