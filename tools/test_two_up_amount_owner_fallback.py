"""Native PDFs with only the optional char-owner API disabled; synthetic data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import pypdfium2.raw as raw
from bulk_salary_only import all_page_rows
from withholding_reader import extract
import test_native_personal_relief as fixture


class MissingCharOwner(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = fixture.NativePersonalReliefMarks()
        cls.f.setUpClass()

    def read(self, key, bad, side, *, missing=True):
        f = self.f
        coordinates = {'basic_reference': (299, 328), 'income_adjustment': (372, 328),
                       'income_tax_withheld': (355, 121)}
        x0, y0 = coordinates[key]
        with TemporaryDirectory() as temp, f.fitz.open() as doc:
            page = doc.new_page(width=841.89, height=595.28)
            for i, shift in enumerate((0., 418.1)):
                original = f._put

                def put(pg, x, y, text, size, font):
                    if i != side or (x, y) != (shift+x0, y0) or bad == 'ordinary':
                        return original(pg, x, y, text, size, font)
                    if bad == 'edge':
                        return original(pg, shift+288, y, '91040000', size, font)
                    if bad == 'separate':
                        original(pg, x, y, text[:1], size, font)
                        x += f.fitz.get_text_length(text[:1], fontname=font, fontsize=size)
                        return original(pg, x, y, text[1:], size, font)
                    if bad in ('text_clip','rect_clip'):
                        original(pg, x, y, text, size, font)
                        ref = pg.get_contents()[-1]
                        st = doc.xref_stream(ref)
                        clip = (b'5 5 5 5 re W n' if bad=='rect_clip' else
                                b'BT /helv 6 Tf 1 0 0 1 23 30 Tm 7 Tr (Z) Tj ET')
                        doc.update_stream(ref, b'q\n'+clip+b'\n'+st.replace(b'BT',b'BT 0 Tr',1)+b'\nQ')
                        return
                    if bad == 'overlay':
                        original(pg, x, y, text, size, font)
                        pg.draw_rect(f.fitz.Rect(x+1,y-5,x+3,y-2), color=None, fill=(1,1,1))
                        return
                    if bad == 'hidden_last' and len(text) > 1:
                        original(pg, x, y, text[:-1], size, font)
                        x += f.fitz.get_text_length(text[:-1], fontname=font, fontsize=size)
                        text = text[-1]
                    modes = {'hidden': (3,1,1), 'hidden_last': (3,1,1),
                             'transparent': (0,0,1), 'clip_only': (7,1,1)}
                    mode, fa, sa = modes[bad]
                    pg.insert_text((x,y), text, fontname=font, fontsize=size,
                                   render_mode=mode, fill_opacity=fa, stroke_opacity=sa)

                with mock.patch.object(f, '_put', side_effect=put):
                    f._grid(page, shift, '架空甲' if not i else '架空乙')
                    f._put(page, shift+372, 328, '0', 9, 'helv')
            path = Path(temp)/'synthetic-two-up.pdf'
            doc.save(path, garbage=4, deflate=True)
            # The complete native file is read by the production parser. The
            # unavailable endpoint itself is the only mocked reader feature.
            fake = None if missing else (lambda *_: None)
            original_bytes = path.read_bytes()
            try:
                with mock.patch('pypdfium2.raw.FPDFText_GetTextObject', fake):
                    return (extract(path,page_number=side+1), all_page_rows(path,target_year=2026))
            finally:
                self.assertEqual(path.read_bytes(), original_bytes)

    def test_source_evidence_is_slot_local_on_both_sides(self):
        for side in (0, 1):
            with self.subTest(side=side):
                good, rows = self.read('basic_reference','ordinary',side)
                for key,val in (('basic_reference',1040000), ('income_adjustment',0),
                                ('income_tax_withheld',41300)):
                    self.assertEqual(good['fields'].get(key), val)
                self.assertEqual([(r['STATUS'],r['REFERENCE_LIMIT']) for r in rows],
                                 [('PROVISIONAL',34000), ('PROVISIONAL',34000)])
            for key in ('basic_reference','income_adjustment','income_tax_withheld'):
                for bad in ('hidden','transparent','clip_only','hidden_last','rect_clip','text_clip'):
                    with self.subTest(side=side, key=key, bad=bad):
                        bad_report, mixed = self.read(key,bad,side)
                        self.assertNotIn(key,bad_report['fields'])
                        self.assertIn('INVALID_MULTIFORM_'+key,bad_report['warnings'])
                        self.assertEqual((mixed[side]['STATUS'],mixed[side]['REFERENCE_LIMIT']),('HOLD',''))
                        self.assertEqual((mixed[1-side]['STATUS'],mixed[1-side]['REFERENCE_LIMIT']),
                                         ('PROVISIONAL',34000))
                        self.assertEqual(mixed[1-side],rows[1-side])

    def test_ambiguous_binding_not_recovered_from_geometric_guess(self):
        for side in (0, 1):
            for bad in ('edge','separate','overlay'):
                with self.subTest(side=side,bad=bad):
                    report, rows = self.read('basic_reference',bad,side)
                    self.assertNotIn('basic_reference',report['fields'])
                    self.assertEqual((rows[side]['STATUS'],rows[side]['REFERENCE_LIMIT']),('HOLD',''))
                    self.assertEqual((rows[1-side]['STATUS'],rows[1-side]['REFERENCE_LIMIT']),
                                     ('PROVISIONAL',34000))

    def test_present_but_unsuccessful_lookup_is_not_reinterpreted(self):
        report, rows = self.read('basic_reference','ordinary',0,missing=False)
        self.assertNotIn('basic_reference',report['fields'])
        self.assertEqual([(r['STATUS'],r['REFERENCE_LIMIT']) for r in rows],
                         [('HOLD',''), ('HOLD','')])

    def test_failed_restore_discards_in_memory_page(self):
        set_active = raw.FPDFPageObj_SetIsActive
        for failure in ('error_return','exception'):
            def broken_restore(obj, active):
                if active:
                    if failure == 'exception':
                        raise RuntimeError('synthetic restoration fault')
                    return 0
                return set_active(obj, active)
            with self.subTest(failure=failure), mock.patch.object(
                    raw, 'FPDFPageObj_SetIsActive', side_effect=broken_restore):
                with self.assertRaisesRegex(ValueError, 'AMOUNT_WITNESS_PAGE_RESTORE_FAILED'):
                    self.read('basic_reference','ordinary',0)
        # The independent fresh parse after both injected stops is unaffected.
        actual, rows = self.read('basic_reference','ordinary',0)
        self.assertEqual(actual['fields'].get('basic_reference'),1040000)
        self.assertEqual([r['STATUS'] for r in rows],['PROVISIONAL','PROVISIONAL'])
