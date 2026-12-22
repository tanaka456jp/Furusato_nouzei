"""Real anonymous PDF regressions at the bounded native Form frontier."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

import fitz
import pypdfium2
import pypdfium2.raw as raw

from bulk_salary_only import all_page_rows
import test_native_personal_relief as fixture_mod
from two_up_withholding import native_form_scan_warnings
from withholding_reader import extract, pdf_page_count


SCAN_LIMIT = "UNSUPPORTED_NATIVE_FORM_SCAN_LIMIT"
OWNERSHIP = "UNSUPPORTED_NATIVE_FORM_OWNERSHIP_UNVERIFIED"
BUDGET = "UNSUPPORTED_NATIVE_FORM_SCAN_BUDGET"


class NativeFormFrontiers(unittest.TestCase):
    __test__ = False  # direct loading is reserved for the synthetic worker

    @classmethod
    def setUpClass(cls):
        cls.fixture = fixture_mod.NativePersonalReliefMarks()
        cls.fixture.setUpClass()

    @staticmethod
    def _add_form(page, wrappers, points, clip=None, angle=0):
        # The initial text is deliberately unembedded and can disappear
        # under the empty native font profile. No original slips are read.
        documents = []
        try:
            source = fitz.open()
            documents.append(source)
            p = source.new_page(width=page.rect.width, height=page.rect.height)
            if points:
                for x, y in points:
                    p.insert_text((x, y), "○", fontname="japan", fontsize=7)
            else:
                p.draw_rect(fitz.Rect(4, 4, 8, 8))
                source.update_stream(p.get_contents()[0], b"q Q")
            for _ in range(wrappers):
                outer = fitz.open()
                documents.append(outer)
                expanded = outer.new_page(width=p.rect.width, height=p.rect.height)
                expanded.show_pdf_page(expanded.rect, source, 0)
                source, p = outer, expanded
            page.show_pdf_page(page.rect, source, 0, rotate=angle)
            if clip is not None:
                x0, y0, x1, y1 = clip
                xref = page.get_contents()[-1]
                document = page.parent
                commands = document.xref_stream(xref)
                height = page.rect.height
                literal = f"q {x0} {height-y1} {x1-x0} {y1-y0} re W n ".encode("ascii")
                document.update_stream(xref, literal + commands + b" Q")
        finally:
            for document in reversed(documents):
                document.close()

    def _read(self, sides, wrappers, *, clip=None, next_page=False, angle=0):
        with fitz.open() as document:
            spread = document.new_page(width=841.89, height=595.28)
            self.fixture._grid(spread, 0, "合成甲")
            self.fixture._grid(spread, 418.1, "合成乙")
            self._add_form(spread, wrappers, sides, clip, angle)
            if next_page:
                p = document.new_page(width=595.28, height=841.89)
                self.fixture._single(p)
            with self.fixture._contents(document) as path:
                count = pdf_page_count(path)
                self.assertEqual(count, 3 if next_page else 2)
                evidence = [extract(path, n) for n in range(1, count + 1)]
                return evidence, all_page_rows(path, target_year=2026)

    def _assert_gate(self, evidence, row, flag):
        self.assertIn(flag, evidence["warnings"])
        self.assertEqual(evidence["status"], "REQUIRES_REVIEW")
        self.assertEqual(row["STATUS"], "HOLD")
        self.assertEqual(row["REFERENCE_LIMIT"], "")
        self.assertEqual(evidence["fields"]["basic_reference"], 1_040_000)

    def test_shallow_and_empty_frontier_are_not_called_uninspected(self):
        for points, wrappers in ((((140, 492),), 2), ((), 3)):
            with self.subTest(points=points, wrappers=wrappers):
                evidence, rows = self._read(points, wrappers, next_page=True)
                for i, (item, row) in enumerate(zip(evidence, rows)):
                    self.assertFalse({SCAN_LIMIT, OWNERSHIP, BUDGET} & set(item["warnings"]))
                    if i == 0 and points:
                        self.assertIn("UNSUPPORTED_PERSONAL_RELIEF_TEXT_UNAVAILABLE", item["warnings"])
                        self.assertEqual(row["STATUS"], "HOLD")
                    else:
                        self.assertEqual(row["STATUS"], "PROVISIONAL")

    def test_unproved_ownership_is_limited_to_the_physical_page(self):
        for wrappers in (3, 4):
            for angle in (0, 180):
                with self.subTest(wrappers=wrappers, angle=angle):
                    evidence, rows = self._read(((140, 492),), wrappers, next_page=True, angle=angle)
                    for i in (0, 1):
                        self._assert_gate(evidence[i], rows[i], OWNERSHIP)
                    self.assertNotIn(OWNERSHIP, evidence[2]["warnings"])
                    self.assertEqual(rows[2]["STATUS"], "PROVISIONAL")

    def test_explicit_clip_protects_unrelated_sibling(self):
        locations = ((140, 492), (558, 492))
        for other, clip in ((1, (10, 450, 300, 550)), (0, (500, 450, 730, 550))):
            with self.subTest(clip=clip):
                evidence, rows = self._read(locations, 3, clip=clip, next_page=True)
                self._assert_gate(evidence[1 - other], rows[1 - other], SCAN_LIMIT)
                for i in (other, 2):
                    self.assertFalse({SCAN_LIMIT, OWNERSHIP, BUDGET} & set(evidence[i]["warnings"]))
                    self.assertEqual(rows[i]["STATUS"], "PROVISIONAL")

    def test_single_native_route_does_not_require_readable_title_for_veto(self):
        with fitz.open() as doc:
            p = doc.new_page(width=595.28, height=841.89)
            self.fixture._put(p, 50, 25, "令和８年分", 11)
            for y, (tag, value) in enumerate((
                    ("G04", 3200000), ("G05", 2160000), ("G06", 1350000),
                    ("G08", 41300), ("G26", 310000), ("G46", 1040000))):
                self.fixture._put(p, 50, 50 + y * 25, tag, 11, "helv")
                self.fixture._put(p, 110, 50 + y * 25, str(value), 11, "helv")
            self._add_form(p, 3, ((140, 648),))
            p2 = doc.new_page(width=595.28, height=841.89)
            self.fixture._single(p2)
            with self.fixture._contents(doc) as path:
                rows = all_page_rows(path, target_year=2026)
                self._assert_gate(extract(path, 1), rows[0], SCAN_LIMIT)
                self.assertEqual(rows[1]["STATUS"], "PROVISIONAL")
                self.assertNotIn(SCAN_LIMIT, extract(path, 2)["warnings"])

    def test_counter_failure_and_budget_are_not_clear(self):
        with fitz.open() as document:
            p = document.new_page()
            for i in range(6):
                p.draw_rect(fitz.Rect(10 * i, 50, 10 * i + 5, 60))
            self._add_form(p, 2, ((140, 492),))
            with pypdfium2.PdfDocument(document.tobytes()) as pdf:
                page = pdf[0]
                height = page.get_height()
                with mock.patch("two_up_withholding._NATIVE_FORM_SCAN_OBJECTS", 3):
                    self.assertEqual(native_form_scan_warnings(page, height), [BUDGET])
                with mock.patch.object(raw, "FPDFFormObj_CountObjects", return_value=-1):
                    self.assertEqual(native_form_scan_warnings(page, height), [OWNERSHIP])
                self.assertEqual(native_form_scan_warnings(page, height), [])
        with fitz.open() as document:
            p = document.new_page()
            self._add_form(p, 3, ((140, 492),))
            with pypdfium2.PdfDocument(document.tobytes()) as pdf:
                page = pdf[0]
                self.assertEqual(native_form_scan_warnings(page, page.get_height()), [SCAN_LIMIT])
                real_matrix = raw.FPDFPageObj_GetMatrix
                reads = 0

                def missing_frontier_matrix(obj, target):
                    nonlocal reads
                    reads += 1
                    return False if reads == 8 else real_matrix(obj, target)

                with mock.patch.object(raw, "FPDFPageObj_GetMatrix", side_effect=missing_frontier_matrix):
                    self.assertEqual(native_form_scan_warnings(page, page.get_height()), [OWNERSHIP])
                self.assertEqual(reads, 8)


def run_current_font_matrix():
    result = unittest.TextTestRunner(verbosity=1).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(NativeFormFrontiers))
    if result.testsRun != 5 or result.skipped or not result.wasSuccessful():
        return False
    print("NATIVE_FORM_FRONTIER_PROFILE_PASS")
    return True


def run_empty_font_matrix():
    # Only the dedicated synthetic child changes font lookup.
    from test_native_personal_relief_unavailable import empty_native_font_search
    owner = empty_native_font_search()
    assert owner is not None
    return run_current_font_matrix()


class NativeFormFrontierLauncher(unittest.TestCase):
    def test_bounded_frontiers_in_native_font_worker(self):
        proc = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--empty-native-fonts"],
            capture_output=True, text=True, timeout=180, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr[-6000:])
        self.assertIn("NATIVE_FORM_FRONTIER_PROFILE_PASS", proc.stdout)


def load_tests(loader, tests, pattern):
    return loader.loadTestsFromTestCase(NativeFormFrontierLauncher)


if __name__ == "__main__":
    if sys.argv[1:] != ["--empty-native-fonts"]:
        unittest.main()
    else:
        raise SystemExit(0 if run_empty_font_matrix() else 1)
