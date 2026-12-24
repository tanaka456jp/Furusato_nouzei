"""Real in-memory native-PDF parsing; only synthetic names and amounts."""
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from unittest import TestCase, mock

from bulk_salary_only import all_page_rows
from withholding_reader import extract, pdf_page_count


@lru_cache(maxsize=1)
def fixture_cjk_font():
    import fitz
    # The independent fixture writer bundles this font. No font asset is
    # copied into the repository or obtained from an external service.
    return fitz.Font("cjk").buffer


class NativePersonalReliefMarks(TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import fitz
            import pypdfium2
        except ImportError as exc:
            from unittest import SkipTest
            raise SkipTest("PDFium or independent PyMuPDF fixtures unavailable") from exc
        cls.fitz = fitz
        cls.pdfium = pypdfium2

    @staticmethod
    def _put(page, x, y, text, size=7, font="fixture-cjk"):
        # For positive native-text fixtures, embed the independent writer's
        # bundled CJK font instead of depending on the reader host's fallback.
        # The generated documents contain only synthetic text. Keep explicit
        # nonembedded-font fixtures as separate fail-closed controls. An
        # explicitly supplied "japan" remains the original PDF font,
        # including the G46/G47 sign and grouping negative controls.
        if font == "fixture-cjk":
            font = "FixtureCJK"
            page.insert_font(fontname=font, fontbuffer=fixture_cjk_font())
        elif font == "japan-unembedded":
            font = "japan"  # Explicit host-dependent negative-control fixture.
        page.insert_text((x, y), text, fontsize=size, fontname=font)

    def _grid(self, page, shift, name):
        def put(x, y, text, size=7, font="fixture-cjk"):
            self._put(page, shift + x, y, text, size, font)
        put(103.5, 23, "令和８年分", 13)
        put(192.2, 23, "給与所得の源泉徴収票", 13)
        put(106, 98, "支払金額")
        put(180, 96, "給与所得控除後の金額", 5)
        put(257, 98, "所得控除の額の合計額", 6)
        put(338.7, 100, "源泉徴収税額")
        put(118.4, 178.7, "社会保険料等の金額")
        put(268, 322, "基礎控除の額", 3.8)
        put(63, 259.5, "新生命保険料", 4)
        put(135, 259.5, "旧生命保険料", 4)
        put(71, 53, "東京都千代田区", 9)
        put(260, 89, name, 11)
        for x, value in zip((125, 198, 270, 355), (3200000, 2160000, 1350000, 41300)):
            put(x, 121, str(value), 11, "helv")
        put(151, 200, "310000", 9, "helv")
        put(299, 328, "1040000", 9, "helv")

    def _single(self, page):
        self._put(page, 50, 25, "令和８年分 給与所得の源泉徴収票", 11)
        for y, (tag, value) in enumerate((
            ("G04", 3200000), ("G05", 2160000), ("G06", 1350000),
            ("G08", 41300), ("G26", 310000), ("G46", 1040000),
        )):
            self._put(page, 50, 50 + y * 25, tag, 11, "helv")
            self._put(page, 110, 50 + y * 25, str(value), 11, "helv")

    def _footer(self, page, shift=0, marks=(), *, anchors=True, y=454,
                omit=(), start=140):
        if anchors:
            for x, label in zip((start, start + 21, start + 42), ("寡婦", "ひとり親", "勤労学生")):
                for i, char in enumerate(label):
                    if char not in omit:
                        self._put(page, shift + x, y + 27*i/(len(label)-1), char)
        for cell, mark in marks:
            x = shift + start + cell * 21
            if mark == "vector":
                page.draw_circle(self.fitz.Point(x + 3, y + 35), 3)
            elif mark == "wide_check":
                page.draw_polyline([
                    (x - 9, y + 36), (x + 3, y + 46), (x + 18, y + 32)])
            elif mark == "horizontal_rule":
                page.draw_line((shift + 30, y + 36), (shift + 380, y + 36))
            elif mark == "annotation":
                page.add_rect_annot(self.fitz.Rect(x, y + 32, x + 6, y + 38))
            elif mark == "image":
                pixmap = self.fitz.Pixmap(self.fitz.csRGB, self.fitz.IRect(0, 0, 2, 2), 0)
                pixmap.clear_with(15)
                page.insert_image(self.fitz.Rect(x, y + 32, x + 6, y + 38), pixmap=pixmap)
            else:
                self._put(page, x, y + 38, mark)

    @contextmanager
    def _contents(self, doc):
        data = doc.tobytes()
        @contextmanager
        def open_synthetic(path):
            with self.pdfium.PdfDocument(data) as document:
                yield document
        stat_result = mock.Mock(st_size=len(data))
        with mock.patch("withholding_reader.open_pdf", side_effect=open_synthetic), \
                mock.patch.object(Path, "stat", return_value=stat_result):
            yield Path("synthetic-native-withholding.pdf")

    def _single_result(self, marks=(), *, anchors=True, omit=()):
        with self.fitz.open() as doc:
            page = doc.new_page(width=595.28, height=841.89)
            self._single(page)
            self._footer(page, marks=marks, anchors=anchors, y=610, omit=omit)
            with self._contents(doc) as path:
                self.assertEqual(pdf_page_count(path), 1)
                return extract(path), all_page_rows(path, target_year=2026)[0]

    def test_fixture_font_profile_is_explicit(self):
        # Check only fixture provenance here, not tax classification. The
        # real-reader positive and absent-font veto controls stay separate.
        with self.fitz.open() as doc:
            page = doc.new_page()
            self._put(page, 40, 40, "寡婦")
            self._put(page, 40, 80, "寡婦", font="japan-unembedded")
            self._put(page, 40, 120, "−", font="japan")
            fonts = doc.get_page_fonts(0)
            embedded = [row for row in fonts if row[4] == "FixtureCJK"]
            self.assertEqual(len(embedded), 1)
            self.assertGreater(len(doc.extract_font(embedded[0][0])[3]), 0)
            controls = [row for row in fonts if row[4] == "japan"]
            self.assertEqual(len(controls), 1)
            self.assertEqual(len(doc.extract_font(controls[0][0])[3]), 0)

    def test_unmarked_and_marks_outside_cells_leave_source_fields_unchanged(self):
        blank, blank_row = self._single_result()
        self.assertEqual(blank["status"], "READY_FOR_EXCEL_CROSSCHECK")
        self.assertEqual(blank_row["STATUS"], "PROVISIONAL")
        outside, _ = self._single_result(((3, "○"),))
        self.assertEqual(outside["fields"], blank["fields"])
        self.assertEqual(outside["warnings"], blank["warnings"])

    def test_mark_candidates_are_distinct_but_never_tax_qualification(self):
        blank, _ = self._single_result()
        for cell, flag in enumerate((
            "UNSUPPORTED_WIDOW_MARK_REVIEW", "UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW",
        )):
            with self.subTest(cell=cell):
                result, row = self._single_result(((cell, "○"),))
                self.assertIn(flag, result["warnings"])
                self.assertEqual(result["status"], "REQUIRES_REVIEW")
                self.assertEqual(result["fields"], blank["fields"])
                self.assertEqual(result["year"], blank["year"])
                self.assertEqual(row["STATUS"], "HOLD")
                self.assertEqual(row["REFERENCE_LIMIT"], "")


    def test_personal_relief_reason_labels_are_observation_only(self):
        for cell,reason in ((0,"PDF_WIDOW_MARK_REVIEW"),(1,"PDF_SINGLE_PARENT_MARK_REVIEW")):
            evidence,row=self._single_result(((cell,"○"),))
            self.assertEqual(row["STATUS"],"HOLD")
            self.assertEqual(row["REASON"],reason)
            self.assertEqual(row["REFERENCE_LIMIT"],"")
            self.assertEqual(row["FILING_LIMIT"],"")
        for marks in (((0,"○"),(1,"○")),((0,"vector"),),((0,"?"),)):
            evidence,row=self._single_result(marks)
            self.assertEqual(row["STATUS"],"HOLD")
            self.assertEqual(row["REASON"],"PDF_RELIEF_MARK_REVIEW")
            self.assertEqual(row["REFERENCE_LIMIT"],"")
    def test_combined_relief_deduction_and_other_warning_diagnostics(self):
        from bulk_salary_only import native_hold_reason
        for flag,reason in [("UNSUPPORTED_WIDOW_MARK_REVIEW","PDF_WIDOW_AND_DEDUCTIONS_REVIEW"),
                            ("UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW","PDF_SINGLE_PARENT_AND_DEDUCTIONS_REVIEW")]:
            for fmt in ("PDF_TEXT","PDF_PAGE_SELECTED"):
                warnings=[flag,"UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW","INCOMPLETE_OR_UNVERIFIED"]
                self.assertEqual(native_hold_reason(dict(format=fmt,warnings=warnings)),reason)
                for extra in ("INVALID_MULTIFORM_basic_reference","UNSUPPORTED_PERSONAL_RELIEF_GRAPHIC_REVIEW","OTHER_UNKNOWN"):
                    self.assertEqual(native_hold_reason(dict(format=fmt,warnings=warnings+[extra])),"PDF_MULTIPLE_SOURCE_REVIEW")
            self.assertEqual(native_hold_reason(dict(format="STRUCTURED_JSON",warnings=[flag])),"AUTO_SOURCE_HOLD")

    def test_multiple_neighbor_or_unknown_marks_do_not_select_a_personal_category(self):
        for marks in (((0, "○"), (1, "○")), ((0, "?"),), ((2, "○"),)):
            with self.subTest(marks=marks):
                result, row = self._single_result(marks)
                self.assertIn("UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_MARKS", result["warnings"])
                self.assertEqual(row["STATUS"], "HOLD")

    def test_visible_non_text_marks_are_review_only(self):
        for marker in ("vector", "annotation", "image"):
            with self.subTest(marker=marker):
                result, row = self._single_result(((0, marker),))
                self.assertIn("UNSUPPORTED_PERSONAL_RELIEF_GRAPHIC_REVIEW", result["warnings"])
                self.assertEqual(row["STATUS"], "HOLD")

    def test_partial_footer_with_local_mark_vetoes_without_naming_category(self):
        for omit in (("生",), tuple("婦ひとり親勤労学生")):
            with self.subTest(omit=omit):
                marked, row = self._single_result(((0, "○"),), omit=omit)
                self.assertEqual(row["STATUS"], "HOLD")
                self.assertIn("UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT",
                              marked["warnings"])
                for marks in ((), ((3, "○"),)):
                    control, row = self._single_result(marks, omit=omit)
                    self.assertEqual(control["status"], "READY_FOR_EXCEL_CROSSCHECK")
                    self.assertEqual(row["STATUS"], "PROVISIONAL")

    def test_missing_label_inferred_for_veto_only_in_aligned_footer(self):
        examples = ((0, "寡婦"), (0, "寡"), (1, "ひとり親"))
        for cell, omitted in examples:
            with self.subTest(cell=cell, omitted=omitted):
                marked, row = self._single_result(((cell, "○"),), omit=tuple(omitted))
                self.assertIn("UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT",
                              marked["warnings"])
                self.assertEqual(row["STATUS"], "HOLD")
                for marks in ((), ((3, "○"),)):
                    control, row = self._single_result(marks, omit=tuple(omitted))
                    self.assertEqual(control["status"], "READY_FOR_EXCEL_CROSSCHECK")
                    self.assertEqual(row["STATUS"], "PROVISIONAL")

    def test_partial_widow_label_with_local_kana_check_holds(self):
        marked, row = self._single_result(((0, "レ"),),
                                         omit=tuple("婦ひとり親勤労学生"))
        self.assertIn("UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT", marked["warnings"])
        self.assertEqual(row["STATUS"], "HOLD")

    def test_unfamiliar_text_in_known_cell_with_damaged_neighbor_holds(self):
        marked, row = self._single_result(((0, "?"),), omit=("生",))
        self.assertIn("UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT", marked["warnings"])
        self.assertEqual(row["STATUS"], "HOLD")

    def test_large_check_crossing_cell_holds_but_page_ruling_does_not(self):
        marked, row = self._single_result(((0, "wide_check"),))
        self.assertIn("UNSUPPORTED_PERSONAL_RELIEF_GRAPHIC_REVIEW", marked["warnings"])
        self.assertEqual(row["STATUS"], "HOLD")
        for omit in ((), ("生",), tuple("婦ひとり親勤労学生")):
            with self.subTest(omit=omit):
                control, row = self._single_result(((0, "horizontal_rule"),), omit=omit)
                self.assertEqual(control["status"], "READY_FOR_EXCEL_CROSSCHECK")
                self.assertEqual(row["STATUS"], "PROVISIONAL")

    def test_blank_printed_rule_does_not_count_as_an_entered_mark(self):
        from two_up_withholding import _has_relief_graphics
        box = (135, 645, 152, 662)
        for filled in (False, True):
            with self.subTest(filled=filled), self.fitz.open() as doc:
                page = doc.new_page(width=595.28, height=841.89)
                page.draw_rect(self.fitz.Rect(*box), fill=(0, 0, 0) if filled else None)
                with self.pdfium.PdfDocument(doc.tobytes()) as pdf:
                    physical = pdf[0]
                    try:
                        self.assertEqual(_has_relief_graphics(
                            physical, physical.get_size()[1], [box]), filled)
                    finally:
                        physical.close()

    def test_g08_conflict_and_g26_noise_are_not_masked_by_personal_mark(self):
        with self.fitz.open() as doc:
            page = doc.new_page(width=595.28, height=841.89)
            self._single(page)
            self._footer(page, marks=((1, "○"),), y=610)
            self._put(page, 50, 230, "源泉徴収税額: 41301", 11)
            self._put(page, 145, 150, "oops", 9, "helv")
            with self._contents(doc) as path:
                result = extract(path)
                self.assertEqual(result["status"], "REQUIRES_REVIEW")
                self.assertIn("UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW", result["warnings"])
                self.assertIn("CONFLICT_income_tax_withheld", result["warnings"])
                self.assertIn("UNSUPPORTED_G26_UNPARSED_AMOUNT", result["warnings"])
                self.assertNotIn("income_tax_withheld", result["fields"])
                self.assertNotIn("social_insurance", result["fields"])

    def test_neighbor_graphics_do_not_overlap_an_extrapolated_slot_box(self):
        from two_up_withholding import glyphs, personal_relief_flags
        for partial in ((), ("生",)):
            with self.subTest(partial=partial), self.fitz.open() as doc:
                page = doc.new_page(width=841.89, height=595.28)
                self._footer(page, omit=partial, start=369)
                page.draw_polyline([(423, 490), (426, 495), (429, 486)])
                with self.pdfium.PdfDocument(doc.tobytes()) as pdf:
                    native = pdf[0]
                    text_page = native.get_textpage()
                    try:
                        width, height = native.get_size()
                        self.assertEqual(personal_relief_flags(
                            glyphs(text_page, height), height=height,
                            slot_bounds=(0, width / 2), page=native), [])
                    finally:
                        text_page.close()
                        native.close()

    def test_side_and_final_single_page_are_separate_logical_slots(self):
        with self.fitz.open() as doc:
            spread = doc.new_page(width=841.89, height=595.28)
            self._grid(spread, 0, "合成甲")
            self._grid(spread, 418.1, "合成乙")
            self._footer(spread, marks=((0, "○"),))
            self._footer(spread, 418.1)
            single = doc.new_page(width=595.28, height=841.89)
            self._single(single)
            self._footer(single, marks=((1, "○"),), y=610)
            with self._contents(doc) as path:
                self.assertEqual(pdf_page_count(path), 3)
                self.assertEqual(extract(path)["format"], "MULTIPAGE_REVIEW")
                first, second, third = [extract(path, n) for n in (1, 2, 3)]
                self.assertIn("UNSUPPORTED_WIDOW_MARK_REVIEW", first["warnings"])
                self.assertFalse(any("MARK_REVIEW" in warning for warning in second["warnings"]))
                self.assertIn("UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW", third["warnings"])
                rows = all_page_rows(path, target_year=2026)
                self.assertEqual([r["PAGE"] for r in rows], [1, 2, 3])
                self.assertEqual([r["STATUS"] for r in rows], ["HOLD", "PROVISIONAL", "HOLD"])
