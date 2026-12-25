"""No actual slips: absent/misplaced count heading on synthetic printed panels."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bulk_salary_only import all_page_rows
import test_native_personal_relief as fixtures
from withholding_reader import extract


class UnassignedPanelCount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = fixtures.NativePersonalReliefMarks()
        cls.f.setUpClass()

    def make(self, path, pairs):
        with self.f.fitz.open() as doc:
            for n, pair in enumerate(pairs):
                p = doc.new_page(width=841.89, height=595.28)
                for side, (heading, value) in enumerate(pair):
                    d = 418.1 * side
                    self.f._grid(p, d, "架空" + "甲乙丙丁戊己庚辛"[2*n+side])
                    def put(x, y, v):
                        p.insert_text((d+x, y), v, fontsize=7, fontname="helv")
                    if isinstance(heading, list):
                        for x,text in heading:
                            put(x,151,text)
                    elif isinstance(heading, tuple):
                        x, text = heading
                        if text == "年  １６":
                            self.f._put(p, d+x, 151, text, 7)
                        else:
                            put(x, 151, text)
                    elif heading == "aside":
                        put(331, 151, "16")
                    elif heading == "apart":
                        put(309, 143, "1")
                        put(314, 152, "6")
                    elif heading in ("lookalike", "quantity"):
                        self.f._put(p, d+309, 150, "①⑥" if heading == "lookalike" else "16人", 5)
                    elif heading == "unit":
                        self.f._put(p, d+311, 148, "人", 6)
                    elif heading == "full":
                        # Unrotated wrapped type in a recognized panel.
                        for i, chunk in enumerate(("１６歳", "未満の", "扶養親", "族の数")):
                            self.f._put(p, d+309, 134+7*i, chunk, 5)
                    elif heading:
                        put(310, 151, heading)
                    if value:
                        put(312, 169, value)
            doc.save(path, garbage=4, deflate=True)

    def test_source_assignment(self):
        fail, blank = None, 0
        cases = [
            (((None,"1"),("16","2")), (fail,2)),
            ((("16","01"),(None,"0")), (1,fail)),
            (((None,None),("16",None)), (blank,blank)),
            ((("12","3"),("116","2")), (fail,fail)),
            ((("aside","7"),("16","30")), (fail,30)),
            ((("apart","1"),("unit","2")), (fail,fail)),
            ((("1",None),(None,"16")), (fail,fail)),
            ((("full","1"),("unit",None)), (1,blank)),
            ((("lookalike","1"),("quantity", "0")), (fail,fail)),
        ]
        with TemporaryDirectory() as td:
            for i,(pair,expected) in enumerate(cases):
                path=Path(td)/f"pair{i}.pdf"
                self.make(path,[pair])
                for side,count in enumerate(expected,1):
                    with self.subTest(pair=pair,side=side):
                        rec=extract(path,side)
                        self.assertEqual("INVALID_MULTIFORM_under16_count" in rec["warnings"],count is fail)
                        self.assertEqual(rec["fields"].get("under16_count"),count)

    def test_native_tokens_are_not_clipped_at_heading_edge(self):
        cases = (
            ((("116",303), ("16X",320)), (None,None)),
            ((("X16",303), ("161",320.5)), (None,None)),
            ((("2           16",284), ("16         2",312)), (1,1)),
            ((("1 6",310), ("16",310)), (None,1)),
            ((("年  １６",302), ("16",310)), (1,1)),
            # Tokens split by a PDF writer are not necessarily separated in
            # print. Only an actual gap makes these neighbours distinct.
            ((([(303.7,"1"),(307.59,"16")]), ([(320.1,"16"),(327.884,"X")])), (None,None)),
            ((([(293,"2"),(309,"16")]), ([(311,"16"),(335,"2")])), (1,1)),
        )
        with TemporaryDirectory() as td:
            for i,(markers,expected) in enumerate(cases):
                path=Path(td)/f"edge{i}.pdf"
                self.make(path,[tuple(((marker if isinstance(marker,list) else (marker[1],marker[0])),"1")
                                     for marker in markers)])
                for side,count in enumerate(expected,1):
                    with self.subTest(markers=markers,side=side):
                        rec=extract(path,side)
                        self.assertEqual(rec["fields"].get("under16_count"),count)
                        self.assertEqual("INVALID_MULTIFORM_under16_count" in rec["warnings"],count is None)

    def test_batch_preserves_identity_and_excludes_unassigned_count(self):
        pairs=[((None,"1"),("16","1")), (("16","0"),(None,"0")),
               ((None,None),("16","01")), (("12",None),("16","1"))]
        with TemporaryDirectory() as td:
            path=Path(td)/"fictitious.pdf"; self.make(path,pairs)
            rows=all_page_rows(path,2026)
            self.assertEqual([r["PAGE"] for r in rows],list(range(1,9)))
            self.assertEqual(len({r["RECIPIENT_NAME_HEX"] for r in rows}),8)
            self.assertEqual([(r["STATUS"],r["REFERENCE_LIMIT"]) for r in rows],
                             [("HOLD",""),("PROVISIONAL",34000),("PROVISIONAL",34000),
                              ("HOLD",""),("PROVISIONAL",34000),("PROVISIONAL",34000),
                              ("HOLD",""),("PROVISIONAL",34000)])


if __name__=="__main__":
    unittest.main()
