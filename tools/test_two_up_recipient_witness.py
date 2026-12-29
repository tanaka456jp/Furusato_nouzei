"""Synthetic ordinary recipient layout regressions; no source materials or private names."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, SkipTest

import pypdfium2.raw as raw
import test_native_personal_relief as fixture
from recipient_name import encode
from bulk_salary_only import all_page_rows


class TwoUpRecipientWitness(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = fixture.NativePersonalReliefMarks()
        cls.f.setUpClass()

    def read(self, side=0, mode="normal", token="架空受付甲"):
        f = self.f
        names = ["架空受付甲", "架空受付乙"]
        names[side] = token
        with TemporaryDirectory() as folder, f.fitz.open() as doc:
            page = doc.new_page(width=841.89, height=595.28)
            for i, shift in enumerate((0., 418.1)):
                put = f._put
                def draw(pg, x, y, text, size, font):
                    if i == side and (x, y) == (shift+260, 89):
                        if mode == "wrap":
                            # Ordinary small-print surname and given-name line wrap.
                            # A single-row parser must not interleave these lines.
                            put(pg, x, 82.7, text[:2], 5, font)
                            return put(pg, x, 88.7, text[2:], 5, font)
                        if mode == "wrap_above":
                            return put(pg, x, 75, text[:2] + "\n" + text[2:], size, font)
                        if mode == "wrap_below":
                            put(pg, shift+326, 86, text[:2], size, font)
                            return put(pg, shift+326, 97, text[2:], size, font)
                        if mode == "reading_note":
                            put(pg, x, 76, "カタカナ", 5, font)
                            return put(pg, x, y, text, size, font)
                        if mode == "fit":
                            return put(pg, x, y, text, 8, font)
                        if mode == "left_truncation":
                            return put(pg, shift+246, y, text, size, font)
                        if mode == "split_left":
                            put(pg, shift+246, y, text[0], size, font)
                            return put(pg, shift+257, y, text[1:], size, font)
                        if mode == "split_right":
                            put(pg, x, y, text[:13], size, font)
                            return put(pg, shift+403, y, text[13:], size, font)
                        if mode == "independent_fields":
                            # Separate text outside the cell is not a continuation.
                            put(pg, shift+217, y, "欄外", size, font)
                            put(pg, x, y, text[:2], size, font)
                            return put(pg, x+55, y, text[2:], size, font)
                    return put(pg, x, y, text, size, font)
                with mock.patch.object(f, "_put", draw):
                    f._grid(page, shift, names[i])
            path = Path(folder)/"anonymous-native-forms.pdf"
            doc.save(path)
            before = path.read_bytes()
            try:
                rows = all_page_rows(path, target_year=2026)
            finally:
                self.assertEqual(path.read_bytes(), before)
            return rows, names

    def test_printed_single_line_names_and_neighbour_preserved(self):
        for side in range(2):
            for token in ("架空受付甲", "架空一二三", "架空受付甲乙丙丁戊己", "ALPHA"):
                with self.subTest(side=side, n=len(token)):
                    rows, names = self.read(side, token=token)
                    self.assertEqual([r["RECIPIENT_NAME_HEX"] for r in rows], [encode(n) for n in names])
                    self.assertEqual([r["REFERENCE_LIMIT"] for r in rows], [34000, 34000])

    def test_wrapped_candidate_not_reordered_or_forwarded(self):
        for side in range(2):
            base, _ = self.read(side)
            rows, _ = self.read(side, mode="wrap")
            self.assertEqual(rows[1-side], base[1-side])
            self.assertEqual((rows[side]["STATUS"], rows[side]["REFERENCE_LIMIT"],
                              rows[side]["RECIPIENT_NAME_HEX"]), ("HOLD", "", ""))

    def test_horizontal_truncation_cannot_become_an_accepted_prefix_or_suffix(self):
        # 14/16 CJK letters at the usual size overrun the right edge. A
        # left-justified print that begins outside the cell can lose its
        # opening letter. Independently rendered split runs must not escape
        # the check merely because the same initial name is in another object.
        for side in range(2):
            base, _ = self.read(side)
            long = "一二三四五六七八九十甲乙丙丁戊己"
            for mode, token in (("normal", long[:14]), ("normal", long),
                                ("split_right", long[:14]),
                                ("left_truncation", "架空受付甲"),
                                ("split_left", "架空受付甲")):
                with self.subTest(side=side, mode=mode, length=len(token)):
                    rows, _ = self.read(side, mode=mode, token=token)
                    self.assertEqual(rows[1-side], base[1-side])
                    self.assertEqual((rows[side]["STATUS"], rows[side]["REFERENCE_LIMIT"],
                                      rows[side]["RECIPIENT_NAME_HEX"]), ("HOLD", "", ""))

    def test_long_name_that_fits_and_separate_other_fields_remain_readable(self):
        for side in range(2):
            base, _ = self.read(side)
            for mode, token, expected in (
                ("fit", "一二三四五六七八九十甲乙丙丁", "一二三四五六七八九十甲乙丙丁"),
                ("fit", "一二三四五六七八九十甲乙丙丁戊己", "一二三四五六七八九十甲乙丙丁戊己"),
                ("independent_fields", "合成名", "合成 名"),
            ):
                with self.subTest(side=side, mode=mode, length=len(token)):
                    rows, _ = self.read(side, mode=mode, token=token)
                    self.assertEqual(rows[1-side], base[1-side])
                    self.assertEqual((rows[side]["STATUS"], rows[side]["REFERENCE_LIMIT"],
                                      rows[side]["RECIPIENT_NAME_HEX"]),
                                     ("PROVISIONAL", 34000, encode(expected)))

    def test_adjacent_full_size_ideographic_line_cannot_leave_only_part_of_name(self):
        for side in range(2):
            base, _ = self.read(side)
            for mode in ("wrap_above", "wrap_below"):
                with self.subTest(side=side, mode=mode):
                    rows, _ = self.read(side, mode=mode, token="架空丁")
                    self.assertEqual(rows[1-side], base[1-side])
                    self.assertEqual((rows[side]["STATUS"], rows[side]["REFERENCE_LIMIT"],
                                      rows[side]["RECIPIENT_NAME_HEX"]), ("HOLD", "", ""))
            rows, names = self.read(side, mode="reading_note")
            self.assertEqual(rows[1-side], base[1-side])
            self.assertEqual((rows[side]["STATUS"], rows[side]["REFERENCE_LIMIT"],
                              rows[side]["RECIPIENT_NAME_HEX"]),
                             ("PROVISIONAL", 34000, encode(names[side])))

    def test_unavailable_owner_evidence_does_not_become_a_name(self):
        if not callable(getattr(raw, "FPDFText_GetTextObject", None)):
            raise SkipTest("direct owner lookup unavailable")
        import two_up_withholding as mod
        original = mod._amount_paint_owner
        def missing(tp, index, api):
            # Isolate the ownership contract: the PDF and neighbouring form
            # remain unmodified, but the native proof for one name is missing.
            l,b,r,t = tp.get_charbox(index)
            if 252 <= (l+r)/2 < 405 and 78 <= tp.page.get_height()-(b+t)/2 < 90:
                return None
            return original(tp,index,api)
        base, _ = self.read()
        with mock.patch.object(mod, "_amount_paint_owner", side_effect=missing):
            rows, _ = self.read()
        self.assertEqual(rows[1], base[1])
        self.assertEqual((rows[0]["STATUS"], rows[0]["REFERENCE_LIMIT"], rows[0]["RECIPIENT_NAME_HEX"]),
                         ("HOLD", "", ""))

    def test_existing_single_object_names_with_compatibility_api(self):
        with mock.patch.object(raw, "FPDFText_GetTextObject", None, create=True):
            rows, names = self.read()
        self.assertEqual([r["RECIPIENT_NAME_HEX"] for r in rows], [encode(n) for n in names])
        self.assertEqual([r["REFERENCE_LIMIT"] for r in rows], [34000, 34000])
