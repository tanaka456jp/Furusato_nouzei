"""Native two-up G04/G05/G06: only printed, person-local amounts may be used."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless, mock

import pypdfium2.raw as raw
from bulk_salary_only import all_page_rows
from withholding_reader import extract
import test_native_personal_relief as fixture


FIELDS = {
    "salary_gross": (125, "3200000"),
    "salary_reference": (198, "2160000"),
    "deductions_reference": (270, "1350000"),
}


class TwoUpSalaryVisibility(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = fixture.NativePersonalReliefMarks()
        cls.fixture.setUpClass()

    def probe(self, side, key, style):
        fx = self.fixture
        x0, expected = FIELDS[key]
        roi = None
        with TemporaryDirectory() as temp, fx.fitz.open() as doc:
            page = doc.new_page(width=841.89, height=595.28)
            for pos, shift in enumerate((0., 418.1)):
                original = fx._put

                def paint(pg, x, y, token, size, font):
                    nonlocal roi
                    if pos != side or (x, y) != (shift + x0, 121):
                        return original(pg, x, y, token, size, font)
                    self.assertEqual(token, expected)
                    width = lambda t: fx.fitz.get_text_length(t, fontname=font, fontsize=size)
                    roi = fx.fitz.Rect(x-.5, y-size, x+width(token)+.5, y+1)
                    def draw(value=token, start=x, **params):
                        return pg.insert_text((start, y), value, fontsize=size, fontname=font, **params)
                    if style == "nonpainting":
                        return draw(render_mode=3)
                    if style == "alpha-zero":
                        return draw(fill_opacity=0)
                    if style == "gray":
                        return draw(color=(.7,))
                    if style == "stroke":
                        return draw(render_mode=1)
                    if style == "reverse":
                        pg.draw_rect(roi, color=None, fill=(0,))
                        return draw(color=(1,))
                    if style == "split":
                        draw(token[:2])
                        return draw(token[2:], x+width(token[:2]))
                    draw()
                    if style in ("cover", "foreign-ink", "cover-last"):
                        mask = fx.fitz.Rect(roi)
                        if style == "cover-last":
                            mask.x0 = x + width(token[:-1])
                        pg.draw_rect(mask, color=None, fill=(1,))
                        if style == "foreign-ink":
                            pg.draw_line((x, y-3), (x+width(token), y-3), color=(0,), width=1)
                    elif style.startswith("tj:"):
                        # Two identical final digits from the same operator. The
                        # ordinary placement must survive, not the overprint.
                        ref = pg.get_contents()[-1]
                        payload = doc.xref_stream(ref)
                        text_hex = token.encode("ascii").hex().encode("ascii")
                        old = b"[<" + text_hex + b">]TJ"
                        self.assertEqual(payload.count(old), 1)
                        advance = str(int(style.partition(":")[2])).encode("ascii")
                        new = b"[<" + text_hex[:-2] + b"> " + advance + b" <" + text_hex[-2:] + b">]TJ"
                        doc.update_stream(ref, payload.replace(old, new))
                    else:
                        self.assertEqual(style, "visible")

                with mock.patch.object(fx, "_put", side_effect=paint):
                    fx._grid(page, shift, ("架空甲", "架空乙")[pos])
                    fx._put(page, shift+372, 328, "0", 9, "helv")
            path = Path(temp)/"synthetic.pdf"
            doc.save(path, garbage=4, deflate=True)
            before = path.read_bytes()
            with fx.fitz.open(path) as independent:
                img = independent[0].get_pixmap(matrix=fx.fitz.Matrix(4,4), clip=roi,
                                                  colorspace=fx.fitz.csGRAY)
                ink = sum(v < 220 for v in img.samples)
            try:
                return ink, extract(path, page_number=side+1), all_page_rows(path, target_year=2026)
            finally:
                self.assertEqual(before, path.read_bytes())

    @skipUnless(callable(getattr(raw, "FPDFText_GetTextObject", None)), "requires native PDFium char owner")
    def test_visible_source_and_unreadable_alternatives_both_recipients(self):
        for key, (_, value) in FIELDS.items():
            for side in (0, 1):
                ink, source, normal = self.probe(side, key, "visible")
                self.assertGreater(ink, 5)
                self.assertEqual(source["fields"][key], int(value))
                self.assertEqual([(r["STATUS"], r["REFERENCE_LIMIT"]) for r in normal],
                                 [("PROVISIONAL", 34000)]*2)
                for style in ("nonpainting", "alpha-zero", "cover", "cover-last", "foreign-ink",
                              "stroke", "gray", "reverse", "split"):
                    with self.subTest(key=key, side=side, style=style):
                        n, actual, rows = self.probe(side, key, style)
                        self.assertEqual(rows[1-side], normal[1-side])
                        if style in ("stroke", "gray", "reverse", "split"):
                            self.assertGreater(n, 5)
                            self.assertEqual(source["fields"], actual["fields"])
                            self.assertEqual(rows, normal)
                        else:
                            if style in ("nonpainting", "alpha-zero", "cover"):
                                self.assertEqual(n, 0)
                            else:
                                self.assertGreater(n, 5)  # Other ink remains.
                            self.assertEqual({k:v for k,v in source["fields"].items() if k != key},
                                             actual["fields"])
                            self.assertIn("INVALID_MULTIFORM_"+key, actual["warnings"])
                            self.assertEqual((rows[side]["STATUS"], rows[side]["REFERENCE_LIMIT"]),
                                             ("HOLD", ""))

    def test_same_owner_superimposed_digits(self):
        for key in FIELDS:
            for side in (0, 1):
                _, ref, normal = self.probe(side, key, "visible")
                for spacing in (35, 440):
                    with self.subTest(key=key, side=side, spacing=spacing):
                        n, data, rows = self.probe(side, key, "tj:"+str(spacing))
                        self.assertGreater(n, 5)
                        self.assertEqual(rows[1-side], normal[1-side])
                        if spacing < 400:
                            self.assertEqual(data["fields"], ref["fields"])
                            self.assertEqual(rows, normal)
                        else:
                            self.assertEqual(data["fields"], {k:v for k,v in ref["fields"].items() if k != key})
                            self.assertIn("INVALID_MULTIFORM_"+key, data["warnings"])
                            self.assertEqual((rows[side]["STATUS"], rows[side]["REFERENCE_LIMIT"]),
                                             ("HOLD", ""))


    def test_older_api_only_allows_an_unambiguous_ordinary_field(self):
        # Disable only the optional char-owner binding; use the same physical
        # PDF and production entry points, not synthetic OCR or parser mocks.
        with mock.patch.object(raw, "FPDFText_GetTextObject", None, create=True):
            for key, (_, value) in FIELDS.items():
                for side in (0, 1):
                    _, ref, normal = self.probe(side, key, "visible")
                    self.assertEqual(ref["fields"][key], int(value))
                    self.assertEqual([(r["STATUS"], r["REFERENCE_LIMIT"]) for r in normal],
                                     [("PROVISIONAL", 34000)]*2)
                    for style in ("cover", "split", "tj:440"):
                        with self.subTest(key=key, side=side, style=style):
                            _, report, rows = self.probe(side, key, style)
                            self.assertEqual(rows[1-side], normal[1-side])
                            self.assertEqual(report["fields"], {k:v for k,v in ref["fields"].items() if k != key})
                            self.assertIn("INVALID_MULTIFORM_"+key, report["warnings"])
                            self.assertEqual((rows[side]["STATUS"], rows[side]["REFERENCE_LIMIT"]),
                                             ("HOLD", ""))

    def test_failed_restoration_never_returns_a_partial_amount(self):
        set_active = raw.FPDFPageObj_SetIsActive
        with mock.patch.object(raw, "FPDFPageObj_SetIsActive",
                               side_effect=lambda obj, active: False if active else set_active(obj, False)):
            with self.assertRaisesRegex(ValueError, "AMOUNT_WITNESS_PAGE_RESTORE_FAILED"):
                self.probe(0, "salary_gross", "visible")
        _, report, rows = self.probe(0, "salary_gross", "visible")
        self.assertEqual(report["fields"]["salary_gross"], 3200000)
        self.assertEqual([r["REFERENCE_LIMIT"] for r in rows], [34000, 34000])


if __name__ == "__main__":
    import unittest
    unittest.main()
