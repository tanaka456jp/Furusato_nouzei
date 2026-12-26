"""Synthetic native two-person PDFs: G26 must be one coherent printed amount."""
import unittest
import test_native_g26_included as fixtures
from bulk_salary_only import all_page_rows


class LowerG26(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = fixtures.NativeG26Included()
        cls.f.setUpClass()

    def read(self, kind, side):
        with self.f.fitz.open() as src:
            pg = src.new_page(width=841.89, height=595.28)
            for i, off in enumerate((0, 418.1)):
                self.f._grid(pg, shift=off, lower=None if i == side else '310000', spread=True)
            off = (0,418.1)[side]
            def write(x, text):
                self.f.base._put(pg, x+off, 200, text, 9, 'helv')
            if kind == 'fragments':
                write(123, '310'); write(163,'000')
            elif kind == 'space':
                write(124, '310 000')
            elif kind == 'adjacent_fragments':
                write(140, '310'); write(155.01,'000')
            else:
                write(140, kind)
            with self.f.base._contents(src) as path:
                rows = all_page_rows(path, target_year=2026)
            return rows

    def test_native_public_batch(self):
        for side in (0,1):
            for kind in ('fragments','space','adjacent_fragments','310000','310,000'):
                with self.subTest(side=side,kind=kind):
                    rows=self.read(kind,side)
                    other=rows[1-side]
                    self.assertEqual((other['STATUS'],other['SOCIAL_INSURANCE']),('PROVISIONAL',310000))
                    if kind in ('fragments','space'):
                        self.assertEqual((rows[side]['STATUS'],rows[side]['SOCIAL_INSURANCE'],rows[side]['EDIT_SOCIAL_INSURANCE'],rows[side]['REFERENCE_LIMIT']),('HOLD','','',''))
                    else:
                        self.assertEqual((rows[side]['STATUS'],rows[side]['SOCIAL_INSURANCE']),('PROVISIONAL',310000))
