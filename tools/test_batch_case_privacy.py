"""Check the copy/clear guard against the real built XLSX, without running Excel VBA."""
from pathlib import Path
import re
import tempfile
import unittest

from openpyxl import load_workbook
from build_workbook import build

ROOT = Path(__file__).resolve().parents[1]
BATCH = '一括計算一覧'
EDITOR = '一括入力修正'
REPORT = '自動試算根拠'
REGIONS = {
    (BATCH, 'A6:V105'), (BATCH, 'X6:X105'), (EDITOR, 'A6:AI105'),
    (REPORT, 'B3:B19'), (REPORT, 'B20:D23'),
}


def proc(source, name):
    return re.search(rf'^(?:Private|Public) (Sub|Function) {name}\(.*?^End \1$',
                     source, flags=re.M | re.S).group()


class BatchCasePrivacy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        path = Path(cls.tmp.name) / 'review.xlsx'
        build(ROOT / 'workbook' / 'baseline.xlsx', path)
        cls.book = load_workbook(path, data_only=False)
        cls.addClassCleanup(cls.book.close)
        cls.source = (ROOT / 'vba' / 'TaxLawUpdater.bas').read_text(encoding='utf-8')
        cls.save = proc(cls.source, 'SaveCaseToFile')
        cls.clear = proc(cls.source, 'ClearBatchOverviewWithConfirm')
        predicate = re.search(r'If (\w+)\(\) Then\s+Err\.Raise vbObjectError \+ 361', cls.save)[1]
        cls.guard = proc(cls.source, predicate)
        cls.regions = set(re.findall(r'ThisWorkbook\.Worksheets\("([^"]+)"\)\.Range\("([^"]+)"\)', cls.guard))

    def residue(self):
        # Structural XLSX model of nonempty cells, not execution of VBA.
        return any(cell.value is not None for sheet, region in self.regions
                   for row in self.book[sheet][region] for cell in row)

    def test_actual_blank_template_preserves_permanent_formulas_and_labels(self):
        self.assertFalse(self.residue())
        self.assertTrue(all(self.book[BATCH][f'W{i}'].data_type == 'f' for i in range(6, 106)))
        self.assertTrue(self.book[EDITOR]['A5'].value)
        self.assertTrue(self.book[REPORT]['A3'].value)
        self.assertFalse(self.book[EDITOR]['H6'].protection.locked)
        self.assertEqual(self.book[REPORT].sheet_state, 'veryHidden')

    def test_copy_blocks_partial_data_without_page_number(self):
        cases = [(BATCH, 'A6', '合成甲'), (BATCH, 'D105', 123), (BATCH, 'V105', 0),
                 (BATCH, 'X6', 'SYNTHETIC'), (EDITOR, 'A6', '合成乙'), (EDITOR, 'H6', 0),
                 (EDITOR, 'G105', 'TEST'), (EDITOR, 'AI105', 1234), (EDITOR, 'I105', '=""'),
                 (REPORT, 'B3', '合成丙'), (REPORT, 'B19', 0), (REPORT, 'B23', 'TEST')]
        for sheet, address, value in cases:
            with self.subTest(sheet=sheet, address=address):
                cell = self.book[sheet][address]
                self.assertIsNone(cell.value)
                try:
                    cell.value = value
                    self.assertIsNone(self.book[BATCH]['B6'].value)
                    self.assertTrue(self.residue())
                finally:
                    cell.value = None
        self.assertFalse(self.residue())

    def test_page_number_and_ordinary_single_case_are_distinct(self):
        self.book[BATCH]['B105'] = 100
        try:
            self.assertTrue(self.residue())
        finally:
            self.book[BATCH]['B105'] = None
        self.assertFalse(self.residue())

    def test_save_and_confirmed_cleanup_share_narrow_guard(self):
        self.assertEqual(self.regions, REGIONS)
        self.assertIn('= .CountA(', self.guard)
        self.assertIn('> 0', self.guard)
        self.assertNotIn('On Error Resume Next', self.guard)
        self.assertLess(self.save.index('If BatchCopyContainsPersonData()'), self.save.index('ThisWorkbook.SaveCopyAs'))
        self.assertRegex(self.clear, r'If Not BatchCopyContainsPersonData\(\) Then Exit Sub')
        self.assertLess(self.clear.index('vbDefaultButton2'), self.clear.index('\n    ClearBatchOverview\n'))
        self.assertIn('If Not BatchOverviewHasRecords()', proc(self.source, 'ExportAllBatchReferencePDFsToFolder'))
        self.assertIn('If Not BatchOverviewHasRecords()', proc(self.source, 'WriteBatchEditorInputFile'))
        self.assertIn('If Not BatchOverviewHasRecords()', proc(self.source, 'RecalculateBatchFromEditor'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
