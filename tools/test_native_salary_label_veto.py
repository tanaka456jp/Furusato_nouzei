"""Synthetic native PDF salary G04/G05/G06: an explicit label can veto only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from withholding_reader import extract
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows

FIELDS = (
    ("G04", "支払金額", "salary_gross", 3200000),
    ("G05", "給与所得控除後の金額", "salary_reference", 2160000),
    ("G06", "所得控除の額の合計額", "deductions_reference", 1350000),
    ("G08", "源泉徴収税額", "income_tax_withheld", 41300),
    ("G26", "社会保険料等の金額", "social_insurance", 310000),
    ("G46", "基礎控除の額", "basic_reference", 1040000),
)
SCENARIOS = ("code-only", "equal", "equal-fullwidth", "equal-repeat", "different",
             "zero-disagrees", "invalid-comma", "blank", "two-labels-conflict",
             "bad-then-good", "good-then-bad", "missing-code-positive-label")
NORMAL = frozenset(SCENARIOS[:4])
CASES = [(field, kind) for field in FIELDS[:3] for kind in SCENARIOS]


def case_values(n, case):
    if case == "code-only":
        return []
    if case == "equal-fullwidth":
        return [format(n, ",").translate(str.maketrans("0123456789,", "０１２３４５６７８９，"))]
    return {
        "equal": [str(n)], "equal-repeat": [str(n), str(n)], "different": [str(n+1)],
        "zero-disagrees": ["0"], "invalid-comma": ["12,34"], "blank": [""],
        "two-labels-conflict": [str(n), str(n+1)], "bad-then-good": ["?", str(n)],
        "good-then-bad": [str(n), "?"], "missing-code-positive-label": [str(n)],
    }[case]


def write_pdf(path, cases, label_only=False):
    import fitz
    font = fitz.Font("cjk").buffer
    with fitz.open() as doc:
        for field, case in cases:
            page = doc.new_page(width=595, height=842)
            page.insert_font(fontname="FixtureCJK", fontbuffer=font)
            def put(x, y, s, family="FixtureCJK"):
                page.insert_text((x,y), s, fontsize=11, fontname=family)
            put(50, 25, "令和８年分 給与所得の源泉徴収票")
            for i, (code, label, key, n) in enumerate(FIELDS):
                y = 50 + 25*i
                if label_only:
                    put(50,y,f"{label}：{n}")
                else:
                    put(50,y,code,"helv")
                    if code != field[0] or case != "missing-code-positive-label":
                        put(110,y,str(n),"helv")
            if not label_only:
                for i,v in enumerate(case_values(field[3],case)):
                    put(50,265+25*i,f"{field[1]}：{v}")
        doc.save(str(path), garbage=4, deflate=True)


class NativeSalaryLabelVeto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import fitz
            import pypdfium2
        except ImportError as exc:
            raise unittest.SkipTest("PyMuPDF and PDFium required") from exc
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.path = Path(cls.tmp.name) / "synthetic-native.pdf"
        write_pdf(cls.path, CASES)

    def test_page_veto_and_unaffected_sibling_values(self):
        for i, ((_,_,key,_), case) in enumerate(CASES, 1):
            with self.subTest(page=i, key=key, case=case):
                row = extract(self.path, page_number=i)
                self.assertEqual(row["format"], "PDF_PAGE_SELECTED")
                for _,_,other,n in FIELDS:
                    if other == key and case not in NORMAL:
                        self.assertNotIn(key, row["fields"])
                    else:
                        self.assertEqual(row["fields"].get(other), n)
                actual = make_automatic_reference(row, 2026)
                self.assertEqual(actual.get("limit"), 34000 if case in NORMAL else None)
                if case not in NORMAL:
                    self.assertEqual(actual["status"], "HOLD")
                    prefix = ("INVALID_LABELLED_" if case in {"invalid-comma","blank",
                              "bad-then-good","good-then-bad"} else "CONFLICT_")
                    self.assertIn(prefix+key, row["warnings"])

    def test_batch_continues_through_all_independent_people(self):
        rows = all_page_rows(self.path, target_year=2026)
        self.assertEqual(len(rows), len(CASES))
        for i, (row, (_,case)) in enumerate(zip(rows, CASES), 1):
            with self.subTest(page=i, case=case):
                self.assertEqual(row["PAGE"], i)
                self.assertEqual(row["STATUS"], "PROVISIONAL" if case in NORMAL else "HOLD")
                self.assertEqual(row["REFERENCE_LIMIT"], 34000 if case in NORMAL else "")

    def test_single_slip_and_label_only_baseline(self):
        for case, all_labels, limit in [("equal",False,34000),("different",False,None),
                                        ("code-only",True,34000)]:
            with self.subTest(case=case, all_labels=all_labels):
                p = Path(self.tmp.name)/("synthetic-"+case+".pdf")
                write_pdf(p, [(FIELDS[1],case)], label_only=all_labels)
                row = extract(p)
                self.assertEqual(row["format"], "PDF_TEXT")
                self.assertEqual(make_automatic_reference(row,2026).get("limit"),limit)
                if limit is None:
                    self.assertEqual(row["status"],"REQUIRES_REVIEW")


if __name__ == "__main__":
    unittest.main()
