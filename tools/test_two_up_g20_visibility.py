"""Invented A4 spreads: run real PDFium through extraction and batch output."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import test_native_personal_relief as fixture
from bulk_salary_only import all_page_rows
from withholding_reader import extract


class TwoUpG20Ink(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f=fixture.NativePersonalReliefMarks()
        cls.f.setUpClass()
        cls.fitz=cls.f.fitz

    def write(self,path,variants):
        with self.fitz.open() as doc:
            for n,(left,right) in enumerate(variants,1):
                p=doc.new_page(width=841.89,height=595.28)
                for side,variant in enumerate((left,right)):
                    d=418.1*side
                    self.f._grid(p,d,"架空"+("甲","乙","丙","丁","戊","己")[2*n-2+side])
                    if variant=="mark_only":
                        p.draw_line((d+314,161),(d+314,170),width=.45)
                        continue
                    if variant=="blank": continue
                    p.insert_text((d+310,151),"16",fontsize=7,fontname="helv",
                                  render_mode=3 if variant=="hidden_heading" else 0)
                    if variant=="prior":
                        p.draw_rect(self.fitz.Rect(d+310,160,d+322,170),color=None,fill=(1,1,1))
                    if variant=="aside":
                        p.draw_rect(self.fitz.Rect(d+330,160,d+342,170),color=None,fill=(1,1,1))
                    v={"zero":"0","padded":"01","bad":"1?","large":"31","suffix":"1,","two":"12"}.get(variant,"1")
                    p.insert_text((d+313,169),v,fontsize=8 if variant!="tiny" else 1,
                                  fontname="helv",render_mode=3 if variant=="invisible" else 0,
                                  color=(1,1,1) if variant=="white" else (0,0,0),
                                  fill_opacity=0 if variant=="transparent" else 1)
                    if variant in ("covered","covered_heading"):
                        y=169 if variant=="covered" else 151
                        p.draw_rect(self.fitz.Rect(d+309,y-8,d+321,y+1),color=None,fill=(1,1,1))
                    elif variant=="adjacent_stroke":
                        p.draw_line((d+323,161),(d+323,170),width=.45)
                    elif variant=="strike":
                        p.draw_line((d+310,166),(d+323,166),width=.65)
                    elif variant=="duplicate":
                        p.insert_text((d+313,169),"1",fontsize=8,fontname="helv")
            doc.save(path,garbage=4,deflate=True)

    def test_batch_preserves_siblings_and_identity(self):
        cases=[("invisible","ok"),("ok","covered"),("hidden_heading","blank")]
        with TemporaryDirectory() as td:
            path=Path(td)/"synthetic.pdf";self.write(path,cases)
            rows=all_page_rows(path,2026)
            self.assertEqual([r["PAGE"] for r in rows],list(range(1,7)))
            self.assertEqual(len({r["RECIPIENT_NAME_HEX"] for r in rows}),6)
            self.assertEqual([(r["STATUS"],r["REFERENCE_LIMIT"]) for r in rows],
                             [("HOLD",""),("PROVISIONAL",34000),("PROVISIONAL",34000),
                              ("HOLD",""),("HOLD",""),("PROVISIONAL",34000)])

    def test_glyphs_and_rules(self):
        with TemporaryDirectory() as td:
            for n,variant in enumerate(("ok","two","blank","zero","padded","prior","aside","covered","covered_heading","invisible",
                                      "hidden_heading","white","transparent","tiny","bad","suffix",
                                      "large","strike","duplicate","mark_only","adjacent_stroke")):
                path=Path(td)/f"synthetic{n}.pdf"; self.write(path,[(variant,"ok")])
                for num in (1,2):
                    with self.subTest(variant=variant,num=num):
                        e=extract(path,num)
                        if num==2 or variant in ("blank","ok","two","zero","padded","prior","aside"):
                            self.assertNotIn("INVALID_MULTIFORM_under16_count",e["warnings"])
                            self.assertEqual(e["fields"].get("under16_count"),
                                1 if num==2 else {"blank":0,"ok":1,"two":12,"zero":0,"padded":1,"prior":1,"aside":1}[variant])
                        else:
                            self.assertIn("INVALID_MULTIFORM_under16_count",e["warnings"])
                            self.assertNotIn("under16_count",e["fields"])


if __name__=="__main__":
    unittest.main()
