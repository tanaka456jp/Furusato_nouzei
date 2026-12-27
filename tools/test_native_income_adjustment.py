
"""Native G47 and explicit pension-remark contrasts; generated documents only."""
from unittest import TestCase

from bulk_salary_only import all_page_rows
from withholding_reader import extract, extract_labelled
import test_native_personal_relief as fixture_module


class NativeIncomeAdjustment(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = fixture_module.NativePersonalReliefMarks()
        cls.fixture.setUpClass()
        cls.fitz = cls.fixture.fitz

    def single(self, *items, labelled=(), remarks=(), unrelated=(), anchor=True):
        with self.fitz.open() as doc:
            p = doc.new_page(width=595.28, height=841.89)
            self.fixture._single(p)
            if anchor:
                self.fixture._put(p, 195, 175, "G47", 11, "helv")
            for item in items:
                x, txt = item[:2]
                self.fixture._put(p, x, 175, txt, *(item[2:] or (11, "helv")))
            for x, y, text in unrelated:
                self.fixture._put(p, x, y, text, 11, "helv")
            for i, text in enumerate(labelled):
                self.fixture._put(p, 50, 200+15*i, text, 11, "japan")
            for x, y, text in remarks:
                self.fixture._put(p, x, y, text, 9, "japan")
            with self.fixture._contents(doc) as path:
                return extract(path), all_page_rows(path, target_year=2026)[0]

    def two_up(self, side, items=(), remarks=(), *, last=False):
        with self.fitz.open() as doc:
            p = doc.new_page(width=841.89, height=595.28)
            for i, shift in enumerate((0, 841.89/2-2.8)):
                self.fixture._grid(p, shift, "架空 試験")
                if i == side:
                    for x, text, size, font in items:
                        self.fixture._put(p, shift+x, 328, text, size, font)
                    for x, y, text in remarks:
                        self.fixture._put(p, shift+x, y, text)
                else:
                    self.fixture._put(p, shift+372, 328, "0", 9, "helv")
            if last:
                p = doc.new_page(width=595.28, height=841.89)
                self.fixture._single(p)
            with self.fixture._contents(doc) as path:
                reports = [extract(path, page_number=i) for i in range(1, 4 if last else 3)]
                return reports, all_page_rows(path, target_year=2026)

    def assert_hold(self, report, row, warning, *, no_amount=True):
        self.assertIn(warning, report["warnings"])
        if no_amount:
            self.assertNotIn("income_adjustment", report["fields"])
            self.assertEqual(row["EDIT_INCOME_ADJUSTMENT"], "")
        self.assertEqual(report["fields"]["basic_reference"], 1040000)
        self.assertEqual(report["fields"]["social_insurance"], 310000)
        self.assertEqual(report["fields"]["income_tax_withheld"], 41300)
        self.assertEqual(row["STATUS"], "HOLD")
        self.assertEqual(row["REFERENCE_LIMIT"], "")

    def assert_healthy(self, report, row, value=None):
        self.assertEqual(report["fields"].get("income_adjustment"), value)
        self.assertEqual(report["fields"]["basic_reference"], 1040000)
        self.assertEqual(report["fields"]["social_insurance"], 310000)
        self.assertEqual(report["fields"]["income_tax_withheld"], 41300)
        self.assertEqual(row["STATUS"], "PROVISIONAL")
        self.assertEqual(row["REFERENCE_LIMIT"], 34000)

    def test_single_discarded_sign_unknown_character_or_multiple_clear_tokens(self):
        for seq in (((225, "−", 9, "japan"), (245, "0")),
                    ((245, "-20,000"),), ((245, "0"), (264, "?")), ((245, "?"),),
                    ((245, "0"), (268, "0")), ((245, "0"), (264, "X")),
                    ((245, "0"), (264, "＋", 9, "japan")), ((235, "1"), (237, "0"))):
            with self.subTest(seq=seq):
                self.assert_hold(*self.single(*seq), "UNSUPPORTED_G47_UNPARSED_AMOUNT")

    def test_fused_and_repeated_anchors_are_not_blank_or_zero(self):
        for joined in ("G47-0", "G47?", "G470"):
            with self.subTest(joined=joined):
                self.assert_hold(*self.single((195, joined), anchor=False),
                                 "UNSUPPORTED_G47_UNPARSED_AMOUNT")
        self.assert_hold(*self.single((245,"0"), (272,"G47"), (297,"0")),
                         "UNSUPPORTED_G47_UNPARSED_AMOUNT")

    def test_single_blank_absent_explicit_zero_and_neighbour(self):
        self.assert_healthy(*self.single())
        self.assert_healthy(*self.single(anchor=False))
        for items in (((245,"0"),), ((245,"０",11,"japan"),),
                      ((245,"0"),(269,"G48"),(299,"9")),
                      ((245,"0"),(265,"円",11,"japan"),(286,"G48"))):
            with self.subTest(items=items):
                self.assert_healthy(*self.single(*items), 0)

    def test_single_explicit_optional_label_only_vetoes_a_read(self):
        self.assert_hold(*self.single((245,"0"),labelled=("所得金額調整控除額：?",)),
                         "INVALID_LABELLED_income_adjustment")
        self.assert_hold(*self.single((245,"0"),labelled=("所得金額調整控除の額：10",)),
                         "CONFLICT_income_adjustment")
        self.assert_hold(*self.single(labelled=("所得金額調整控除の額：0",)),
                         "CONFLICT_income_adjustment")
        self.assertEqual(extract_labelled("所得金額調整控除の額：０"), {"income_adjustment":0})
        self.assertEqual(extract_labelled("所得金額調整控除額：10,000"), {"income_adjustment":10000})

    def test_two_up_invalids_hold_only_their_own_slip_and_keep_last_portrait(self):
        for idx in (0,1):
            for bits in (((358.8,"-0",9,"helv"),), ((359.2,"−",8,"japan"),(367,"0",9,"helv")),
                         ((372,"0",9,"helv"),(408.4,"?",9,"helv")),
                         ((372,"0",9,"helv"),(393,"0",9,"helv")),
                         ((372,"0",9,"helv"),(380,"X",9,"helv")),
                         ((373,"-20,000",9,"helv"),), ((376,"1",9,"helv"), (377,"0",9,"helv"))):
                with self.subTest(idx=idx,bits=bits):
                    reports, rows = self.two_up(idx,bits,last=True)
                    self.assert_hold(reports[idx], rows[idx], "INVALID_MULTIFORM_income_adjustment")
                    self.assert_healthy(reports[1-idx], rows[1-idx], 0)
                    self.assert_healthy(reports[-1], rows[-1])

    def test_two_up_blank_separate_neighbour_and_zero_stay_usable(self):
        for idx in (0,1):
            for bits, value in (((),None),(((372,"0",9,"helv"),),0),
                                (((348,"9",9,"helv"), (372,"0",9,"helv")), 0),
                                (((372,"0",9,"helv"), (414,"?",9,"helv")), 0)):
                with self.subTest(idx=idx,bits=bits):
                    reports, rows = self.two_up(idx,bits)
                    self.assert_healthy(reports[idx],rows[idx],value)
                    self.assert_healthy(reports[1-idx],rows[1-idx],0)

    def test_positive_explicit_pension_remarks_are_never_published_as_salary_only(self):
        for raw in ("公的年金等に係る雑所得：１２３４５円",
                    "公的年金等の雑所得額：１，２３４円",
                    "公的年金等に係る雑所得の金額：１円"):
            with self.subTest(raw=raw):
                self.assert_hold(*self.single(remarks=((50,222,"（摘要）"),(50,239,raw))),
                                 "UNSUPPORTED_WITHHOLDING_REMARKS_REVIEW")
                for idx in (0,1):
                    reports, rows = self.two_up(idx,remarks=((65,228,raw),),last=True)
                    self.assert_hold(reports[idx],rows[idx],"UNSUPPORTED_WITHHOLDING_REMARKS_REVIEW")
                    self.assert_healthy(reports[1-idx],rows[1-idx],0)
                    self.assert_healthy(reports[-1],rows[-1])

    def test_zero_pension_insurance_separated_or_unlocated_text_is_not_positive_pension(self):
        for raw in ("公的年金等に係る雑所得：０円","新個人年金保険料：１２３４５円",
                    "公的年金等に係る雑所得：該当なし","公的年金等に係る雑所得"):
            with self.subTest(raw=raw):
                self.assert_healthy(*self.single(remarks=((50,222,"（摘要）"),(50,239,raw))))
                reports, rows = self.two_up(0,remarks=((65,228,raw),))
                self.assert_healthy(reports[0],rows[0])
        raw="公的年金等に係る雑所得：１２３４５円"
        self.assert_healthy(*self.single(remarks=((50,239,raw),)))
        self.assert_healthy(*self.single(remarks=((50,222,"（摘要）"),(50,301,raw))))
        self.assert_healthy(*self.single(remarks=((50,222,"（摘要）"),(50,238,"公的年金等に係る雑所得："),
                                                (50,248,"１２３４５円"))))

    def test_single_alphabetic_suffix_never_becomes_absent_adjustment(self):
        for text in ("G47X", "G47Z9", "G47O", "G47X123"):
            with self.subTest(text=text):
                self.assert_hold(*self.single((220,text),(290,"0"),anchor=False),
                                 "UNSUPPORTED_G47_UNPARSED_AMOUNT")
        self.assert_healthy(*self.single((220,"G47"),(290,"0"),anchor=False), 0)
        self.assert_healthy(*self.single((245,"0"),(269,"G48"),(299,"9")), 0)

    def test_single_g47_prefix_in_unrelated_rows_does_not_own_a_field(self):
        for text in ("G47Project", "G47X31"):
            for y in (550, 640, 720):
                for observed in (False, True):
                    with self.subTest(text=text, y=y, observed=observed):
                        pieces = ((220, "G47"), (290, "0")) if observed else ()
                        self.assert_healthy(
                            *self.single(*pieces, unrelated=((120, y, text),), anchor=False),
                            0 if observed else None,
                        )

    def test_single_g47_outside_neighbor_cell_is_ignored_but_damage_stays_local(self):
        unrelated = ((120, 640, "G47Project"),)
        self.assert_healthy(*self.single((220, "G47"), (253, "0"), (274, "G48"),
                                          (301, "9"), (339, "G47X31"),
                                          unrelated=unrelated, anchor=False), 0)
        self.assert_healthy(*self.single((264, "G48"), (291, "9"), (330, "G47Project"),
                                          unrelated=unrelated, anchor=False))
        for x in (205, 220, 240):
            for text in ("G47X", "G47Z9", "G47O", "G47X123", "G47-0", "G470"):
                with self.subTest(x=x, text=text):
                    self.assert_hold(*self.single((x, text), (295, "0"),
                                                  unrelated=unrelated, anchor=False),
                                     "UNSUPPORTED_G47_UNPARSED_AMOUNT")
        self.assert_hold(*self.single((235, "1"), (237, "0"), unrelated=unrelated),
                         "UNSUPPORTED_G47_UNPARSED_AMOUNT")

    def test_overlapping_neighbor_codes_do_not_make_g47_veto_order_dependent(self):
        from withholding_reader import extract_codes

        same_box_left = [(50, 160, 72, 172, "G46"), (50, 160, 72, 172, "G48")]
        const_left = [(110, 160, 148, 172, "1040000"), (220, 160, 248, 172, "G47X"),
                      (290, 160, 296, 172, "0")]
        same_box_right = [(290, 160, 312, 172, "G48"), (290, 160, 312, 172, "G49")]
        const_right = [(220, 160, 248, 172, "G47X"), (265, 160, 272, 172, "0")]
        for equal, suffix in ((same_box_left, const_left), (same_box_right, const_right)):
            for boxes in (equal, equal[::-1]):
                fields, flags = extract_codes(boxes + suffix, strict_native_g46=True,
                                              strict_native_g47=True)
                self.assertNotIn("income_adjustment", fields)
                self.assertIn("UNSUPPORTED_G47_UNPARSED_AMOUNT", flags)

    def test_single_g47_without_a_form_locator_still_requires_review(self):
        from withholding_reader import extract_codes

        fields, flags = extract_codes([(200, 160, 228, 172, "G47X"),
                                       (289, 160, 296, 172, "0")],
                                      strict_native_g47=True)
        self.assertNotIn("income_adjustment", fields)
        self.assertIn("UNSUPPORTED_G47_UNPARSED_AMOUNT", flags)

    def test_clear_g47_damage_on_separate_visual_rows_still_vetoes(self):
        # A G46 anchor at y=175 does not make a broken G47 on another
        # supported source row disappear or become an optional blank.
        for y in (186, 189):
            for text in ("G47-20000", "G4720000", "G47?", "G47X"):
                with self.subTest(y=y, text=text):
                    self.assert_hold(*self.single(anchor=False,
                                                  unrelated=((220, y, text), (310, y, "20000"))),
                                     "UNSUPPORTED_G47_UNPARSED_AMOUNT")

    def test_same_visual_row_with_large_g47_latin_ink_is_not_dropped(self):
        # The 36pt code glyphs share the y=175 baseline with 11pt G46,
        # but their bounding-box midpoints are more than 9pt apart.
        for font_size in (28, 36, 48):
            for text in ("G47Z9", "G47X31", "G47-20000"):
                with self.subTest(font_size=font_size, text=text):
                    self.assert_hold(*self.single((220, text, font_size, "helv"),
                                                  (460, "0", font_size, "helv"), anchor=False),
                                     "UNSUPPORTED_G47_UNPARSED_AMOUNT")
        # A long Latin identifier on another form row is not evidence
        # of G47 merely because a neighboring number exists on that row.
        self.assert_healthy(*self.single(anchor=False,
                                         unrelated=((220, 640, "G47X31"), (310, 640, "0"))))

    def test_single_tight_glyph_box_unavailable_preserves_conservative_geometry(self):
        from unittest.mock import patch
        from pypdfium2 import PdfiumError, PdfTextPage
        from pypdfium2.raw import FPDFText_GetUnicode

        get_box = PdfTextPage.get_charbox

        def no_tight_code_glyph(page, index, loose=False):
            if not loose and FPDFText_GetUnicode(page, index) == ord("G"):
                raise PdfiumError("synthetic missing tight glyph box")
            return get_box(page, index, loose=loose)

        from withholding_reader import extract_codes, pdf_words

        for baseline, size, value, must_hold in ((175, 36, "G47Z9", True),
                                                  (640, 11, "G47X31", False)):
            with self.fitz.open() as document:
                page = document.new_page(width=595.28, height=841.89)
                self.fixture._single(page)
                self.fixture._put(page, 220, baseline, value, size, "helv")
                self.fixture._put(page, 460, baseline, "0", size, "helv")
                with self.fixture.pdfium.PdfDocument(document.tobytes()) as native:
                    actual = native[0]
                    text = actual.get_textpage()
                    try:
                        ink = {}
                        with patch.object(PdfTextPage, "get_charbox", no_tight_code_glyph):
                            words = pdf_words(text, actual.get_bbox()[3], native_g47_ink_rows=ink)
                        self.assertFalse(ink)
                    finally:
                        text.close()
                        actual.close()
                fields, flags = extract_codes(words, strict_native_g46=True,
                                              strict_native_g47=True, native_g47_ink_rows=ink)
                self.assertEqual("UNSUPPORTED_G47_UNPARSED_AMOUNT" in flags, must_hold)
                self.assertEqual(fields["basic_reference"], 1040000)
                self.assertNotIn("income_adjustment", fields)

    def test_two_up_g47_edge_straddlers_with_center_outside(self):
        from two_up_withholding import glyphs
        for side in (0,1):
            shift = side * (841.89/2 - 2.8)
            for mark, x, edge in (("-",361.2,363), ("X",406.8,409)):
                with self.subTest(side=side,mark=mark):
                    with self.fitz.open() as doc:
                        page=doc.new_page(width=841.89,height=595.28)
                        self.fixture._put(page,shift+x,328,mark,9,"helv")
                        with self.fixture.pdfium.PdfDocument(doc.tobytes()) as native:
                            pg=native[0]; text=pg.get_textpage()
                            try:
                                ink=glyphs(text,595.28)
                            finally:
                                text.close(); pg.close()
                    [(center, y, character, left, right)]=ink
                    self.assertEqual(character,mark)
                    self.assertTrue(322 <= y < 330 and left+.05 < shift+edge < right-.05)
                    self.assertFalse(shift+363 <= center < shift+409)
                    for extra in ((), ((372,"0",9,"helv"),)):
                        reports, rows = self.two_up(side, extra+((x,mark,9,"helv"),), last=True)
                        self.assert_hold(reports[side], rows[side], "INVALID_MULTIFORM_income_adjustment")
                        self.assert_healthy(reports[1-side], rows[1-side], 0)
                        self.assert_healthy(reports[-1], rows[-1])

    def test_two_up_complete_outside_characters_leave_other_cells_unchanged(self):
        for side in (0,1):
            outside=((357.9,"-",9,"helv"),(414,"X",9,"helv"),(348,"9",9,"helv"))
            for extra, expected in (((),None),(((372,"0",9,"helv"),),0)):
                with self.subTest(side=side,expected=expected):
                    reports, rows = self.two_up(side, outside+extra, last=True)
                    self.assert_healthy(reports[side],rows[side],expected)
                    self.assert_healthy(reports[1-side],rows[1-side],0)
                    self.assert_healthy(reports[-1],rows[-1])

    def test_explicit_positive_pension_amount_uses_veto_not_tax_calculation(self):
        for amount in ("１２３４５円。", "１２万円", "１．５万円"):
            line="公的年金等に係る雑所得："+amount
            self.assert_hold(*self.single(remarks=((50,222,"（摘要）"),(50,239,line))),
                             "UNSUPPORTED_WITHHOLDING_REMARKS_REVIEW")
            for i in (0,1):
                reports,rows=self.two_up(i,remarks=((65,228,line),))
                self.assert_hold(reports[i],rows[i],"UNSUPPORTED_WITHHOLDING_REMARKS_REVIEW")
                self.assert_healthy(reports[1-i],rows[1-i],0)
        self.assert_healthy(*self.single(remarks=((50,222,"（摘要）"),
                             (50,239,"公的年金等に係る雑所得：０．００万円。"))))


if __name__ == "__main__":
    import unittest

    unittest.main()
