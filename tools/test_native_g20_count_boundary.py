"""Synthetic single-page native count lane only; no real slip or tax-law changes."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows, REPORT_COLUMNS
from withholding_reader import extract
import test_native_personal_relief as fixtures


class NativeCountLaneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.NativePersonalReliefMarks.setUpClass()

    @staticmethod
    def add_page(doc, tokens):
        p = doc.new_page(width=595.28, height=841.89)
        fixtures.NativePersonalReliefMarks._put(p, 50, 25, "令和８年分 給与所得の源泉徴収票", 11)
        for i, (tag, val) in enumerate((
            ("G04",1440000), ("G05",700000), ("G06",1040000),
            ("G08",0), ("G26",0), ("G46",1040000),
        )):
            fixtures.NativePersonalReliefMarks._put(p, 50, 50 + 25 * i, tag, 11, "helv")
            fixtures.NativePersonalReliefMarks._put(p, 110, 50 + 25 * i, str(val), 11, "helv")
        for x, y, token in tokens:
            fixtures.NativePersonalReliefMarks._put(p, x, y, token, 10, "helv")

    def test_single_count_read_and_malformed(self):
        for name, tokens, count, limit in (
            ("no code", [], None, 7000),
            ("blank", [(50,225,"G20")], None, 7000),
            ("zero", [(50,225,"G20"),(110,225,"0")], 0, 7000),
            ("one", [(50,225,"G20"),(110,225,"1")], 1, 0),
            ("damaged", [(50,225,"G20"),(110,225,"?")], None, None),
            ("suffix", [(50,225,"G20"),(110,225,"1?")], None, None),
            ("sign", [(50,225,"G20"),(110,225,"-1")], None, None),
            ("fragment", [(50,225,"G20"),(110,225,"0"),(127,225,"?")], None, None),
            ("fused", [(50,225,"G201")], None, None),
            ("fused damaged letter", [(50,225,"G20O")], None, None),
            ("duplicate", [(50,225,"G20"),(110,225,"0"), (50,250,"G20"),(110,250,"0")], None,None),
            ("overbound", [(50,225,"G20"),(110,225,"31")], None,None),
            ("grouping", [(50,225,"G20"),(110,225,"0,001")], None,None),
            ("neighbor", [(50,225,"G20"),(110,225,"1"),(150,225,"G73"),(190,225,"0")], 1, 0),
        ):
            with self.subTest(name=name), TemporaryDirectory() as tmp, fixtures.NativePersonalReliefMarks.fitz.open() as doc:
                self.add_page(doc, tokens)
                p=Path(tmp)/"synthetic.pdf"; p.write_bytes(doc.tobytes())
                e=extract(p)
                self.assertEqual(e["fields"].get("under16_count"), count)
                r=make_automatic_reference(e,2026)
                if limit is None:
                    self.assertIn("UNSUPPORTED_G20_UNPARSED_COUNT", e["warnings"])
                    self.assertEqual(r, {"status":"HOLD","reason":"DOCUMENT_UNRELIABLE"})
                else:
                    self.assertNotIn("UNSUPPORTED_G20_UNPARSED_COUNT", e["warnings"])
                    self.assertEqual((r["status"],r["limit"]), ("AUTO_REFERENCE",limit))

    def test_unsafe_count_glyphs(self):
        F = fixtures.NativePersonalReliefMarks
        for variant in ("tiny", "overlapping", "invisible"):
            with self.subTest(variant=variant), TemporaryDirectory() as tmp, F.fitz.open() as doc:
                self.add_page(doc, [(50,225,"G20")])
                page=doc[0]
                if variant == "tiny":
                    page.insert_text((110,225),"1",fontsize=1,fontname="helv")
                elif variant == "overlapping":
                    page.insert_text((110,225),"1",fontsize=10,fontname="helv")
                    page.insert_text((111.5,225),"0",fontsize=10,fontname="helv")
                else:
                    page.insert_text((110,225),"1",fontsize=10,fontname="helv",render_mode=3)
                p=Path(tmp)/"synthetic.pdf";p.write_bytes(doc.tobytes())
                e=extract(p)
                self.assertIn("UNSUPPORTED_G20_UNPARSED_COUNT",e["warnings"])
                self.assertEqual(make_automatic_reference(e,2026),
                                 {"status":"HOLD","reason":"DOCUMENT_UNRELIABLE"})

    def test_source_label_and_paint_order(self):
        F = fixtures.NativePersonalReliefMarks
        for kind in ("mode3_label","alpha0_label","white_label","covered_value","covered_label",
                     "partial_cover","late_nearby","cover_before","blank_hidden_label"):
            with self.subTest(kind=kind), TemporaryDirectory() as tmp, F.fitz.open() as doc:
                self.add_page(doc, [])
                page=doc[0]
                if kind == "cover_before":
                    page.draw_rect((107,213,120,230), color=None, fill=(1,1,1))
                style = ({"render_mode":3} if kind in {"mode3_label","blank_hidden_label"}
                         else {"fill_opacity":0} if kind == "alpha0_label"
                         else {"color":(1,1,1)} if kind == "white_label" else {})
                page.insert_text((50,225),"G20",fontsize=10,fontname="helv", **style)
                if kind != "blank_hidden_label":
                    page.insert_text((110,225),"1",fontsize=10,fontname="helv")
                rect = {"covered_value":(107,212,121,230),"covered_label":(48,212,72,230),
                        "partial_cover":(110,214,114,220),"late_nearby":(130,212,143,230)}.get(kind)
                if rect:
                    page.draw_rect(rect,color=None,fill=(1,1,1))
                p=Path(tmp)/"synthetic.pdf";p.write_bytes(doc.tobytes());e=extract(p)
                if kind in {"late_nearby","cover_before"}:
                    self.assertEqual(e["fields"]["under16_count"],1)
                    self.assertEqual(make_automatic_reference(e,2026)["status"],"AUTO_REFERENCE")
                else:
                    self.assertIn("UNSUPPORTED_G20_UNPARSED_COUNT",e["warnings"])
                    self.assertNotIn("under16_count",e["fields"])
                    self.assertEqual(make_automatic_reference(e,2026),
                                     {"status":"HOLD","reason":"DOCUMENT_UNRELIABLE"})

    def test_annotations_and_optional_content(self):
        F=fixtures.NativePersonalReliefMarks
        for kind in ("annot_label","annot_digit","annot_clear","layer_label","layer_digit"):
            with self.subTest(kind=kind), TemporaryDirectory() as tmp, F.fitz.open() as doc:
                self.add_page(doc,[])
                page=doc[0]
                hidden=doc.add_ocg("nonprinting",on=0) if kind.startswith("layer") else 0
                page.insert_text((50,225),"G20",fontsize=10,fontname="helv",
                                 oc=hidden if kind=="layer_label" else 0)
                page.insert_text((110,225),"1",fontsize=10,fontname="helv",
                                 oc=hidden if kind=="layer_digit" else 0)
                if kind.startswith("annot"):
                    x={"annot_label":49,"annot_digit":108,"annot_clear":136}[kind]
                    ann=page.add_rect_annot((x,211,x+20,230))
                    ann.set_colors(stroke=(1,1,1),fill=(1,1,1));ann.update()
                path=Path(tmp)/"source.pdf";path.write_bytes(doc.tobytes());e=extract(path)
                if kind=="annot_clear":
                    self.assertEqual(e["fields"]["under16_count"],1)
                    self.assertEqual(make_automatic_reference(e,2026)["status"],"AUTO_REFERENCE")
                else:
                    self.assertNotIn("under16_count",e["fields"])
                    self.assertIn("UNSUPPORTED_G20_UNPARSED_COUNT",e["warnings"])
                    self.assertEqual(make_automatic_reference(e,2026)["status"],"HOLD")

    def test_batch_covered_person_is_local(self):
        with TemporaryDirectory() as tmp, fixtures.NativePersonalReliefMarks.fitz.open() as doc:
            for i, value in enumerate(("0","1","1")):
                self.add_page(doc, [(50,225,"G20"),(110,225,value)])
                if i == 1:
                    doc[i].draw_rect((107,212,121,230),color=None,fill=(1,1,1))
            path=Path(tmp)/"batch.pdf";path.write_bytes(doc.tobytes())
            rows=all_page_rows(path,2026)
            self.assertEqual([(r["STATUS"],r["REFERENCE_LIMIT"]) for r in rows],
                             [("PROVISIONAL",7000),("HOLD",""),("PROVISIONAL",0)])
            self.assertTrue(all(rows[1][k]=="" for k in ("FILING_LIMIT",*REPORT_COLUMNS)))

    def test_real_multi_page_target_batch_preserves_neighbors(self):
        with TemporaryDirectory() as tmp, fixtures.NativePersonalReliefMarks.fitz.open() as doc:
            for v in ("0","1?","1"):
                self.add_page(doc, [(50,225,"G20"),(110,225,v)])
            p=Path(tmp)/"synthetic.pdf"; p.write_bytes(doc.tobytes())
            rows=all_page_rows(p,2026)
            self.assertEqual([r["PAGE"] for r in rows],[1,2,3])
            self.assertEqual([(r["STATUS"],r["REFERENCE_LIMIT"]) for r in rows],
                             [("PROVISIONAL",7000),("HOLD",""),("PROVISIONAL",0)])
            self.assertTrue(all(rows[1][k]=="" for k in ("FILING_LIMIT",*REPORT_COLUMNS)))

if __name__=="__main__":
    unittest.main()
