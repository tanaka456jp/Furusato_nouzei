"""Synthetic native PDFs only. An unlabeled number never supplies a tax fact."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import REPORT_COLUMNS, all_page_rows
from withholding_reader import extract
from test_native_g20_count_boundary import NativeCountLaneTests as _fixture
from test_native_personal_relief import NativePersonalReliefMarks as _form

# unittest discovers imported TestCase classes; expose functions, not classes.
add_page = _fixture.add_page
setup = _form.setUpClass
def new_doc():
    import fitz
    return fitz.open()
del _fixture, _form

WARNING = "UNSUPPORTED_NATIVE_UNASSIGNED_COUNT"


class NativeUnassignedCount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup()

    def test_unlabelled_source_and_controls(self):
        for case, tokens, expect in (
            ("unassigned one", [(110,225,"1")], None),
            ("unassigned printed zero", [(110,225,"0")], None),
            ("unassigned padded count", [(110,225,"01")], None),
            ("unassigned padded count three digits", [(110,225,"001")], None),
            ("unassigned 31 is not zero", [(110,225,"31")], None),
            ("gap between two known rows", [(110,187,"2")], None),
            ("no code no value", [], 7000),
            ("label present blank", [(50,225,"G20")], 7000),
            ("label present one", [(50,225,"G20"),(110,225,"1")], 0),
            ("number in next unrelated column", [(320,225,"1")], 7000),
            ("footer outside table", [(110,805,"1")], 7000),
            ("page caption", [(83,225,"Page"),(110,225,"1")], 7000),
            ("owned by neighboring tag", [(50,225,"G21"),(110,225,"1")], 7000),
            ("owned by alternate field", [(50,225,"E03"),(110,225,"1")], 7000),
            ("extra unassigned beside labeled value", [(50,225,"G21"),(85,225,"4"),(110,225,"1")], None),
        ):
            with self.subTest(case=case), TemporaryDirectory() as d, new_doc() as doc:
                add_page(doc, tokens)
                path=Path(d)/"synth.pdf";path.write_bytes(doc.tobytes())
                e=extract(path)
                r=make_automatic_reference(e,2026)
                self.assertEqual(WARNING in e["warnings"], expect is None)
                if expect is None:
                    self.assertNotIn("under16_count", e["fields"])
                    self.assertEqual(r, {"status":"HOLD","reason":"DOCUMENT_UNRELIABLE"})
                else:
                    self.assertEqual((r["status"],r["limit"]),("AUTO_REFERENCE",expect))

    def test_source_relative_not_fixed_coords_and_right_alignment(self):
        from test_native_personal_relief import NativePersonalReliefMarks as F
        for align in ("left","right"):
            for scale in (.85,1.2):
                with self.subTest(align=align,scale=scale), TemporaryDirectory() as d,new_doc() as doc:
                    pg=doc.new_page(width=595.28,height=841.89)
                    F._put(pg,42,26,"令和８年分 給与所得の源泉徴収票",11)
                    for i,(tag,v) in enumerate((("G04","1440000"),("G05","700000"),("G06","1040000"),
                                                ("G08","0"),("G26","0"),("G46","1040000"),("", "1"))):
                        size=11*scale;y=102+(i+(not tag))*23*scale
                        if tag: F._put(pg,115,y,tag,size,"helv")
                        width=F.fitz.get_text_length(v,fontname="helv",fontsize=size)
                        F._put(pg,180 if align=="left" else 216-width,y,v,size,"helv")
                    path=Path(d)/"synth.pdf";path.write_bytes(doc.tobytes())
                    e=extract(path)
                    self.assertIn(WARNING,e["warnings"])
                    self.assertNotIn("under16_count",e["fields"])
                    self.assertEqual(make_automatic_reference(e,2026)["status"],"HOLD")

    def test_invisible_or_covered_caption_or_code_cannot_claim_number(self):
        for kind in ("hidden_label","covered_label","hidden_page","normal_label","normal_page"):
            with self.subTest(kind=kind), TemporaryDirectory() as d, new_doc() as doc:
                add_page(doc,[])
                page=doc[0]
                caption=kind.endswith("page")
                x,text=(83,"Page") if caption else (50,"E03")
                page.insert_text((x,225),text,fontsize=10, fontname="helv",
                                 render_mode=3 if kind.startswith("hidden") else 0)
                page.insert_text((110,225),"1",fontsize=10,fontname="helv")
                if kind=="covered_label":
                    page.draw_rect((49,212,72,228),color=None,fill=(1,1,1))
                path=Path(d)/"synth.pdf";path.write_bytes(doc.tobytes())
                e=extract(path)
                ok=kind.startswith("normal")
                self.assertEqual(WARNING in e["warnings"], not ok)
                self.assertEqual(make_automatic_reference(e,2026)["status"],"AUTO_REFERENCE" if ok else "HOLD")

    def test_person_unit_word_and_caption(self):
        from test_native_personal_relief import NativePersonalReliefMarks as F
        for printed, owner, visible, expect in (
            ("1人",None,True,None), ("１人",None,True,None), ("１名",None,True,None),
            ("０名",None,True,None), ("001名",None,True,None), ("31人",None,True,None),
            ("1人","G21",True,7000), ("１名","N18",True,7000),
            ("1人","G21",False,None), ("１名","Page",True,None),
            ("1","Page",True,7000), ("1","G21",True,7000),
            ("1 人","Page",True,None),
        ):
            with self.subTest(printed=printed,owner=owner,visible=visible), TemporaryDirectory() as d,new_doc() as doc:
                # Independent D's page geometry, not the fixture generator's.
                page=doc.new_page(width=595.28,height=841.89)
                F._put(page,42,31,"令和８年分 給与所得の源泉徴収票",11)
                for i,(tag,v) in enumerate((("G04","1440000"),("G05","700000"),("G06","1040000"),
                                            ("G08","0"),("G26","0"),("G46","1040000"))):
                    F._put(page,64,76+i*25,tag,11,"helv")
                    F._put(page,128,76+i*25,v,11,"helv")
                if owner:
                    page.insert_text((104 if owner=="Page" else 64,239),owner,fontsize=9,
                                     fontname="helv",render_mode=0 if visible else 3)
                if printed=="1 人":
                    F._put(page,128,239,"1",9)
                    F._put(page,141,239,"人",9)
                else:
                    F._put(page,128,239,printed,9)
                path=Path(d)/"synthetic.pdf";path.write_bytes(doc.tobytes())
                e=extract(path);r=make_automatic_reference(e,2026)
                self.assertEqual(WARNING in e["warnings"], expect is None)
                self.assertNotIn("under16_count",e["fields"])
                self.assertEqual((r["status"],r.get("limit")),
                                 ("HOLD",None) if expect is None else ("AUTO_REFERENCE",expect))

    def test_right_aligned_numeric_prefix_before_attached_unit(self):
        from test_native_personal_relief import NativePersonalReliefMarks as F
        from withholding_reader import pdf_words
        import pypdfium2
        with TemporaryDirectory() as d,new_doc() as doc:
            # Right alignment is witnessed by scalar amounts. The native
            # digit's right edge aligns with them, not the combined word's.
            page=doc.new_page(width=595.28,height=841.89)
            F._put(page,42,31,"令和８年分 給与所得の源泉徴収票",11)
            for i,(tag,v) in enumerate((("G04","1440000"),("G05","700000"),("G06","1040000"),
                                        ("G08","0"),("G26","0"),("G46","1040000"))):
                F._put(page,64,76+i*25,tag,11,"helv")
                width=F.fitz.get_text_length(v,fontname="helv",fontsize=11)
                F._put(page,150-width,76+i*25,v,11,"helv")
            F._put(page,141,239,"１名",9)
            path=Path(d)/"synthetic.pdf";path.write_bytes(doc.tobytes())
            # Ensure actual extractor returns fused CJK word.
            with pypdfium2.PdfDocument(path) as pdf:
                p=pdf[0];tp=p.get_textpage()
                self.assertTrue(any(w[4]=="１名" for w in pdf_words(tp,p.get_bbox()[3])))
                tp.close();p.close()
            e=extract(path)
            self.assertIn(WARNING,e["warnings"])
            self.assertNotIn("under16_count",e["fields"])
            self.assertEqual(make_automatic_reference(e,2026)["status"],"HOLD")

    def test_ambiguous_owner_from_dislocated_column(self):
        from test_native_personal_relief import NativePersonalReliefMarks as F
        # All six independent table witnesses have label x64 and value x128.
        # Moving an apparent owner off that label column does not confirm
        # its span across another cell, even if the generic G-code lookup
        # can still reach the orphan glyph.
        for owner,x,expect in (
            ("G21",64,7000),("N18",64,7000),("E12",64,7000),
            ("G21",30,None),("N18",18,None),("G99",2,None),
            ("G21",68,7000),
        ):
            with self.subTest(owner=owner,x=x), TemporaryDirectory() as d,new_doc() as doc:
                page=doc.new_page(width=595.28,height=841.89)
                F._put(page,42,31,"令和８年分 給与所得の源泉徴収票",11)
                for i,(tag,v) in enumerate((("G04","1440000"),("G05","700000"),("G06","1040000"),
                                            ("G08","0"),("G26","0"),("G46","1040000"))):
                    F._put(page,64,76+i*25,tag,11,"helv")
                    F._put(page,128,76+i*25,v,11,"helv")
                F._put(page,x,239,owner,9,"helv")
                F._put(page,128,239,"1人",9)
                path=Path(d)/"synthetic.pdf";path.write_bytes(doc.tobytes())
                e=extract(path);r=make_automatic_reference(e,2026)
                self.assertNotIn("under16_count",e["fields"])
                self.assertEqual(WARNING in e["warnings"],expect is None)
                self.assertEqual((r["status"],r.get("limit")),
                                 ("HOLD",None) if expect is None else ("AUTO_REFERENCE",expect))

    def test_blank_g20_elsewhere_does_not_own_orphan_count(self):
        remote = [(420,790,"G20")]
        owner = [(50,225,"G21"),(110,225,"1")]
        for name, tokens, status, limit, count in (
            ("bare orphan plus remote blank", [(110,225,"1")]+remote, "HOLD",None,None),
            ("printed zero orphan plus remote blank", [(110,225,"0")]+remote, "HOLD",None,None),
            ("blank G20 on separated table row", [(110,225,"1"),(50,202,"G20")], "HOLD",None,None),
            ("remote blank without orphan", remote, "AUTO_REFERENCE",7000,None),
            ("owned unrelated count plus remote blank", owner+remote, "AUTO_REFERENCE",7000,None),
            ("explicit local zero", [(50,225,"G20"),(110,225,"0")], "AUTO_REFERENCE",7000,0),
            ("explicit local one", [(50,225,"G20"),(110,225,"1")], "AUTO_REFERENCE",0,1),
            ("blank local G20 and no orphan", [(50,225,"G20")], "AUTO_REFERENCE",7000,None),
            ("duplicate G20 remains rejected", [(50,225,"G20"),(110,225,"0")]+remote,"HOLD",None,None),
        ):
            with self.subTest(name=name), TemporaryDirectory() as d, new_doc() as doc:
                add_page(doc, tokens)
                path=Path(d)/"synthetic.pdf"; path.write_bytes(doc.tobytes())
                result=extract(path); ref=make_automatic_reference(result,2026)
                self.assertEqual((ref["status"], ref.get("limit"),result["fields"].get("under16_count")),
                                 (status,limit,count))
                if name in {"bare orphan plus remote blank","printed zero orphan plus remote blank",
                            "blank G20 on separated table row"}:
                    self.assertIn(WARNING, result["warnings"])
                if name=="duplicate G20 remains rejected":
                    self.assertIn("UNSUPPORTED_G20_UNPARSED_COUNT",result["warnings"])

    def test_observed_g20_owns_its_own_number_only(self):
        # Identical numbers on different rows are not interchangeable.
        remote_zero = [(420,790,"G20"),(470,790,"0")]
        remote_one = [(420,790,"G20"),(470,790,"1")]
        off_column_one = [(18,225,"G20"),(110,225,"1")]
        cases = (
            ("remote zero; orphan one", remote_zero+[(110,225,"1")],None,None),
            ("remote zero; orphan same zero", remote_zero+[(110,225,"0")],None,None),
            ("remote one; orphan same one", remote_one+[(110,225,"1")],None,None),
            ("remote one; orphan zero", remote_one+[(110,225,"0")],None,None),
            ("nonstandard genuine one; orphan same one", off_column_one+[(110,201,"1")],None,None),
            ("remote zero only", remote_zero,7000,0),
            ("remote one only", remote_one,0,1),
            ("remote zero; unrelated local count labelled",remote_zero+[(50,225,"E12"),(110,225,"1")],7000,0),
            ("nonstandard genuine labelled one",off_column_one,0,1),
            ("real local zero; unconnected margin one",[(50,225,"G20"),(110,225,"0"),(485,740,"1")],7000,0),
        )
        for name, tokens, limit, count in cases:
            with self.subTest(name=name), TemporaryDirectory() as d, new_doc() as doc:
                add_page(doc,tokens)
                path=Path(d)/"synthetic.pdf"; path.write_bytes(doc.tobytes())
                result=extract(path); ref=make_automatic_reference(result,2026)
                self.assertEqual(WARNING in result["warnings"],limit is None)
                self.assertEqual((ref["status"],ref.get("limit"),result["fields"].get("under16_count")),
                                 ("HOLD" if limit is None else "AUTO_REFERENCE",limit,count))

    def test_batch_local_hold(self):
        with TemporaryDirectory() as d, new_doc() as doc:
            for tokens in ([(50,225,"G20"),(110,225,"0")],[(110,225,"1")],
                           [(50,225,"G20"),(110,225,"1")],[]):
                add_page(doc,tokens)
            path=Path(d)/"synth.pdf";path.write_bytes(doc.tobytes())
            rows=all_page_rows(path,2026)
            self.assertEqual([(r["STATUS"],r["REFERENCE_LIMIT"]) for r in rows],
                             [("PROVISIONAL",7000),("HOLD",""),("PROVISIONAL",0),("PROVISIONAL",7000)])
            self.assertTrue(all(rows[1][k]=="" for k in ("FILING_LIMIT",*REPORT_COLUMNS)))
