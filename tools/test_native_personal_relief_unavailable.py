"""In-process, synthetic withholding-slip checks for unavailable footer text.

Run this file in its own process. Only that process enters the explicit
native font-search contrast; no production font configuration is changed.
"""
import ctypes
import sys
import unittest

import fitz
import pypdfium2
import pypdfium2.raw as raw

from bulk_salary_only import all_page_rows
import test_native_personal_relief as fixture_mod
from withholding_reader import extract, pdf_page_count

FLAG = "UNSUPPORTED_PERSONAL_RELIEF_TEXT_UNAVAILABLE"


class UnembeddedFixture:
    fitz = fitz
    pdfium = pypdfium2
    _single = fixture_mod.NativePersonalReliefMarks._single
    _grid = fixture_mod.NativePersonalReliefMarks._grid
    _footer = fixture_mod.NativePersonalReliefMarks._footer
    _contents = fixture_mod.NativePersonalReliefMarks._contents

    @staticmethod
    def _put(page, x, y, text, size=7, font="japan"):
        # Deliberately keep this negative fixture separate from the
        # embedded fonts used to make positive fixtures deterministic.
        if font == "fixture-cjk":
            font = "japan"  # Inherited helper defaults must remain unembedded here.
        page.insert_text((x, y), text, fontsize=size, fontname=font)


def empty_native_font_search():
    from pypdfium2 import _library_scope, internal

    paths = (ctypes.c_char_p * 2)(b"/nonexistent-synthetic-pdfium-fonts", None)
    config = raw.FPDF_LIBRARY_CONFIG(
        version=2, m_pUserFontPaths=ctypes.cast(paths, ctypes.POINTER(ctypes.POINTER(ctypes.c_char))))
    _library_scope.destroy_lib()
    raw.FPDF_InitLibraryWithConfig(config)
    from pypdfium2.internal import bases
    flag = bases.LIBRARY_AVAILABLE
    if type(flag) is bool:
        bases.LIBRARY_AVAILABLE = True
    else:
        flag.value = True
    return paths, config


def run_negative_controls():
    fixture = UnembeddedFixture()
    t = unittest.TestCase()

    def single(add_footer, add_object=None):
        with fitz.open() as doc:
            page = doc.new_page(width=595.28, height=841.89)
            fixture._single(page)
            add_footer(page)
            if add_object is not None:
                add_object(page)
            with fixture._contents(doc) as path:
                return extract(path), all_page_rows(path, target_year=2026)[0]

    def ensure_hold(result, row):
        t.assertIn(FLAG, result["warnings"])
        t.assertEqual(result["status"], "REQUIRES_REVIEW")
        t.assertEqual(row["STATUS"], "HOLD")
        t.assertEqual(row["REFERENCE_LIMIT"], "")
        t.assertEqual(result["fields"]["basic_reference"], 1_040_000)
        t.assertNotIn("widow", result["fields"])
        t.assertNotIn("single_parent", result["fields"])

    cases = 0
    for mark in ("○", "?", "vector", "annotation", "image", "wide_check"):
        for index in (0, 1, 2):
            result, row = single(lambda p: fixture._footer(p, y=610, marks=((index, mark),)))
            ensure_hold(result, row)
            cases += 1
    for omit in (("生",), ("寡", "婦"), tuple("婦ひとり親勤労学生")):
        ensure_hold(*single(lambda p: fixture._footer(p, y=610, omit=omit, marks=((0, "○"),))))
        cases += 1

    def embedded_footer(page, shift=0, y=610):
        page.insert_font(fontname="VisibleFixtureCJK", fontbuffer=fitz.Font("cjk").buffer)
        for x, label in zip((140, 161, 182), ("寡婦", "ひとり親", "勤労学生")):
            for i, ch in enumerate(label):
                page.insert_text((x + shift, y + 27 * i / (len(label) - 1)), ch,
                                 fontsize=7, fontname="VisibleFixtureCJK")

    ensure_hold(*single(embedded_footer, lambda p: fixture._put(p, 140, 648, "○")))
    cases += 1
    for x, y, value, font, render_mode in (
            (206, 648, "○", "japan", 0),   # beyond the known relief cells
            (140, 715, "○", "japan", 0),   # below the known mark row
            (140, 648, "○", "japan", 3),   # invisible-text rendering mode
            (140, 648, " ", "helv", 0),    # genuine Latin whitespace
            (140, 648, " ", "VisibleFixtureCJK", 0),
            (550, 95, "○", "japan", 0),    # outside both registered review regions
    ):
        result, row = single(embedded_footer, lambda p: p.insert_text(
            (x, y), value, fontsize=7, fontname=font, render_mode=render_mode))
        t.assertNotIn(FLAG, result["warnings"])
        t.assertEqual(row["STATUS"], "PROVISIONAL")
        cases += 1
    for angle in (90, 180, 270):
        ensure_hold(*single(embedded_footer, lambda p: p.insert_text(
            (140, 648), "○", fontsize=7, fontname="japan", rotate=angle)))
        cases += 1

    def put_form(page, x, y, scale=1, angle=0):
        with fitz.open() as source:
            form = source.new_page(width=40, height=40)
            form.insert_text((20, 20), "○", fontsize=7, fontname="japan")
            d = 20 * scale
            page.show_pdf_page(fitz.Rect(x - d, y - d, x + d, y + d),
                               source, 0, rotate=angle)

    for scale in (0.5, 1, 2):
        for angle in (0, 90, 180, 270):
            ensure_hold(*single(embedded_footer, lambda p: put_form(p, 140, 648, scale, angle)))
            outside_result, outside_row = single(embedded_footer, lambda p: put_form(p, 206, 648, scale, angle))
            t.assertNotIn(FLAG, outside_result["warnings"])
            t.assertEqual(outside_row["STATUS"], "PROVISIONAL")
            cases += 2

    for mode, fill, stroke in ((0, 0, 1), (1, 1, 0), (2, 0, 0), (2, 1, 0), (2, 0, 1)):
        result, row = single(embedded_footer, lambda p: p.insert_text(
            (140, 648), "○", fontsize=7, fontname="japan", render_mode=mode,
            fill_opacity=fill, stroke_opacity=stroke))
        if mode == 2 and (fill or stroke):
            t.assertEqual(result["status"], "REQUIRES_REVIEW")
            t.assertEqual(row["STATUS"], "HOLD")
            t.assertTrue(any(w in result["warnings"] for w in (FLAG, "UNSUPPORTED_WIDOW_MARK_REVIEW")))
        else:
            t.assertNotIn(FLAG, result["warnings"])
            # A pre-existing text warning remains conservative even if
            # this new native veto has no visible paint to establish.
            if "UNSUPPORTED_WIDOW_MARK_REVIEW" in result["warnings"]:
                t.assertEqual(row["STATUS"], "HOLD")
            else:
                t.assertEqual(row["STATUS"], "PROVISIONAL")
        cases += 1

    # Without a host CJK font, the unembedded source names are independently
    # untrustworthy. Keep that HOLD, and contrast with an embedded-name grid
    # so the healthy neighbor test isolates the intended footer fault.
    for embedded_grid in (False, True):
        grid_fixture = fixture_mod.NativePersonalReliefMarks() if embedded_grid else fixture
        grid_fixture.fitz = fitz
        grid_fixture.pdfium = pypdfium2
        for marked_side in (0, 1):
            with fitz.open() as doc:
                spread = doc.new_page(width=841.89, height=595.28)
                for side, shift in enumerate((0, 418.1)):
                    grid_fixture._grid(spread, shift, "合成甲" if side == 0 else "合成乙")
                    embedded_footer(spread, shift, 454)
                    if side == marked_side:
                        put_form(spread, shift + 140, 492, 2, 90)
                with grid_fixture._contents(doc) as path:
                    t.assertEqual(pdf_page_count(path), 2)
                    chosen, neighbor = [extract(path, i + 1) for i in (marked_side, 1 - marked_side)]
                    rows = all_page_rows(path, target_year=2026)
                    ensure_hold(chosen, rows[marked_side])
                    t.assertNotIn(FLAG, neighbor["warnings"])
                    if embedded_grid:
                        t.assertNotIn("UNSUPPORTED_MULTIFORM_RECIPIENT_REVIEW", neighbor["warnings"])
                        t.assertEqual(rows[1 - marked_side]["STATUS"], "PROVISIONAL")
                        t.assertEqual(rows[1 - marked_side]["REFERENCE_LIMIT"], 34000)
                    else:
                        t.assertIn("UNSUPPORTED_MULTIFORM_RECIPIENT_REVIEW", neighbor["warnings"])
                        t.assertEqual(rows[1 - marked_side]["STATUS"], "HOLD")
                        t.assertEqual(rows[1 - marked_side]["REFERENCE_LIMIT"], "")
                    cases += 1

    print(f"Native missing-font PDF contrasts passed: {cases}")
    return cases


if __name__ == "__main__":
    if sys.argv[1:] != ["--empty-native-fonts"]:
        raise SystemExit("use --empty-native-fonts in a separate process")
    _font_search_owner = empty_native_font_search()  # keep ctypes data alive
    run_negative_controls()
