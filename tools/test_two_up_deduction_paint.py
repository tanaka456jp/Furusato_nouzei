"""Two-up native G46/G47: an unpainted deduction amount is not evidence."""
import unittest
from unittest.mock import patch

import test_native_personal_relief as fixtures
from bulk_salary_only import all_page_rows
from withholding_reader import extract


class DeductionPaint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = fixtures.NativePersonalReliefMarks()
        cls.fixture.setUpClass()

    def read(self, key, side, style):
        f = self.fixture
        with f.fitz.open() as doc:
            page = doc.new_page(width=841.89, height=595.28)
            for i, shift in enumerate((0., 418.1)):
                original = f._put

                def put(pg, x, y, value, size, font):
                    if i != side or (x, y) != (shift + (299 if key == 'basic_reference' else 372), 328):
                        return original(pg, x, y, value, size, font)
                    if style == 'absent':
                        return
                    if style == 'hidden_tail':
                        # The final digit alone is non-painting. Keep the
                        # native amount identical to the ordinary control.
                        prefix, value = value[:-1], value[-1]
                        if prefix:
                            original(pg, x, y, prefix, size, font)
                            x += f.fitz.get_text_length(prefix, fontname=font, fontsize=size)
                    mode, fill, stroke = {
                        'visible': (0, 1, 1), 'invisible': (3, 1, 1), 'clip_only': (7, 1, 1),
                        'transparent': (0, 0, 1), 'hidden_tail': (3, 1, 1),
                        'stroke_only': (1, 0, 1), 'either': (2, 0, 1)
                    }[style]
                    pg.insert_text((x, y), value, fontsize=size, fontname=font, render_mode=mode,
                                   fill_opacity=fill, stroke_opacity=stroke)

                with patch.object(f, '_put', side_effect=put):
                    f._grid(page, shift, '架空甲' if not i else '架空乙')
                    f._put(page, shift + 372, 328, '0', 9, 'helv')
            with f._contents(doc) as path:
                return extract(path, page_number=1+side), all_page_rows(path, target_year=2026)

    def test_both_deductions_and_both_slips(self):
        for key in ('basic_reference', 'income_adjustment'):
            for side in (0, 1):
                base, normal_rows = self.read(key, side, 'visible')
                self.assertEqual(normal_rows[side]['STATUS'], 'PROVISIONAL')
                self.assertEqual(normal_rows[side]['REFERENCE_LIMIT'], 34000)
                self.assertEqual(base['fields'][key], 1040000 if key == 'basic_reference' else 0)
                for style in ('invisible', 'clip_only', 'transparent', 'hidden_tail',
                              'stroke_only', 'either', 'absent'):
                    with self.subTest(key=key, side=side, style=style):
                        actual, rows = self.read(key, side, style)
                        self.assertEqual(rows[1-side], normal_rows[1-side])
                        row = rows[side]
                        self.assertEqual({k:v for k,v in actual['fields'].items() if k != key},
                                         {k:v for k,v in base['fields'].items() if k != key})
                        if style in ('stroke_only', 'either'):
                            self.assertEqual(row, normal_rows[side])
                            self.assertEqual(actual['fields'], base['fields'])
                        elif style == 'absent':
                            self.assertNotIn('INVALID_MULTIFORM_' + key, actual['warnings'])
                            self.assertNotIn(key, actual['fields'])
                            self.assertEqual(row['STATUS'], 'HOLD' if key == 'basic_reference' else 'PROVISIONAL')
                        else:
                            self.assertIn('INVALID_MULTIFORM_' + key, actual['warnings'])
                            self.assertNotIn(key, actual['fields'])
                            self.assertEqual((row['STATUS'], row['REFERENCE_LIMIT']), ('HOLD',''))
