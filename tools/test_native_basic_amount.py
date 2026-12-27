"""Independent generated native text PDFs; no private documents or law model changes."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from bulk_salary_only import all_page_rows
from withholding_reader import extract, extract_labelled
import test_native_personal_relief as native_fixture


class NativeBasicAmount(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = native_fixture.NativePersonalReliefMarks()
        cls.fixture.setUpClass()
        cls.fitz = cls.fixture.fitz

    def single(self, pieces, *, anchor="G46", label=None, neighbors=False, amount_y=175, g47_layout=None):
        with self.fitz.open() as doc:
            p = doc.new_page(width=595.28, height=841.89)
            def put(x, y, text, font="helv", size=11):
                self.fixture._put(p, x, y, text, size, font)
            put(50, 25, "令和８年分 給与所得の源泉徴収票", "japan")
            for j, pair in enumerate((("G04",3200000), ("G05",2160000),
                                      ("G06",1350000), ("G08",41300), ("G26",310000))):
                put(50, 50 + j*25, pair[0])
                put(110, 50+j*25, str(pair[1]))
            if anchor:
                put(50, 175, anchor)
            for piece in pieces:
                put(piece[0], amount_y, piece[1], *(piece[2:] or ("helv",)))
            if neighbors:
                put(12, 175, "G45", size=8)
                put(35, 175, "0", size=8)
                put(195, 175, "G47")
                put(228, 175, "0")
            if g47_layout is not None:
                put(g47_layout[0], 175, "G47")
                put(g47_layout[1], 175, "0")
            if label is not None:
                put(50, 205, "基礎控除の額："+label, "japan")
            with self.fixture._contents(doc) as path:
                return extract(path), all_page_rows(path, target_year=2026)[0]

    def two_up(self, slots, *, neighbor=False, batch=False, title_offset=0, kerning=None):
        with self.fitz.open() as doc:
            p=doc.new_page(width=841.89, height=595.28)
            cut=841.89/2-2.8
            for i, shift in enumerate((0,cut)):
                put = self.fixture._put
                def skip_amount(page, x, y, content, *style):
                    if (x,y)==(shift+299,328):
                        return
                    if content == "給与所得の源泉徴収票":
                        x += title_offset
                    return put(page,x,y,content,*style)
                with mock.patch.object(self.fixture, "_put", side_effect=skip_amount):
                    self.fixture._grid(p,shift,"架空 試験")
                for piece in slots[i]:
                    font = piece[3] if len(piece)>3 else "helv"
                    size = piece[4] if len(piece)>4 else 9
                    put(p,shift+piece[0],piece[1],piece[2],size,font)
                    if kerning and i in kerning and len(piece[2]) == 8:
                        # Pure synthetic one-object native PDF kerning. TJ
                        # moves the pen without adding a printed whitespace.
                        split, adjustment = kerning[i]
                        ref = p.get_contents()[-1]
                        raw = doc.xref_stream(ref)
                        encoded = piece[2].encode("ascii").hex().encode("ascii")
                        pos = 2 * split
                        original = b"[<" + encoded + b">]TJ"
                        prepared = (b"[<" + encoded[:pos] + b"> " + str(adjustment).encode("ascii")
                                    + b" <" + encoded[pos:] + b">]TJ")
                        self.assertEqual(raw.count(original),1)
                        doc.update_stream(ref, raw.replace(original,prepared))
                if neighbor:
                    put(p,shift+372,328,"0",9,"helv")
            with self.fixture._contents(doc) as path:
                reports = [extract(path, page_number=i) for i in (1,2)]
                return (reports, all_page_rows(path, target_year=2026)) if batch else reports

    def assert_unknown(self, result, row=None):
        self.assertNotIn("basic_reference",result["fields"])
        self.assertTrue(any(w in result["warnings"] for w in (
            "UNSUPPORTED_G46_UNPARSED_AMOUNT","UNSUPPORTED_G46_UNOBSERVED_AMOUNT",
            "INVALID_MULTIFORM_basic_reference","INVALID_MULTIFORM_MISSING_basic_reference",
            "CONFLICT_basic_reference","INVALID_LABELLED_basic_reference")))
        self.assertEqual(result["status"],"REQUIRES_REVIEW")
        if row:
            self.assertEqual(row["STATUS"],"HOLD")
            self.assertEqual(row["REFERENCE_LIMIT"],"")

    def test_single_discarded_sign_or_unknown_character_is_not_amount(self):
        for parts in (((93,"−","japan"),(110,"1040000")),
                      ((90,"-"),(110,"1040000")),
                      ((110,"1040000"),(171,"?")),
                      ((110,"1040000"),(171,"X")),
                      ((110,"1040000"),(178,"0")),
                      ((110,"?"),), ()):
            with self.subTest(parts=parts):
                self.assert_unknown(*self.single(parts))

    def test_single_adjacent_cells_and_explicit_zero_are_not_reassigned(self):
        for raw, value, font in (("1040000",1040000,"helv"),
                                 ("1,040,000",1040000,"helv"),
                                 ("１０４００００",1040000,"japan"),
                                 ("0",0,"helv")):
            with self.subTest(raw=raw):
                report, _ = self.single(((110,raw,font),),neighbors=True)
                self.assertEqual(report["fields"].get("basic_reference"),value,report)
                self.assertEqual(report["fields"].get("old_long_premium_reference"),0)
                self.assertEqual(report["fields"].get("income_adjustment"),0)
                self.assertEqual(report["fields"].get("income_tax_withheld"),41300)
                self.assertEqual(report["fields"].get("social_insurance"),310000)
        self.assert_unknown(*self.single((),neighbors=True))

    def test_fused_code_and_label_conflicts_do_not_fill_native_box(self):
        self.assert_unknown(*self.single(((110,"1040000"),), anchor="G46-"))
        self.assert_unknown(*self.single(((110,"1040000"),), label="0"))
        self.assert_unknown(*self.single(((110,"1040000"),), label="?"))
        self.assert_unknown(*self.single((), label="1040000"))
        row, _ = self.single(((110,"1040000"),), label="1040000")
        self.assertEqual(row["fields"].get("basic_reference"),1040000)

    def test_structured_label_keeps_zero_and_refuses_unknown(self):
        for value, expected in (("0",0),("０",0),("1,040,000",1040000)):
            f,w=extract_labelled("基礎控除の額："+value,with_flags=True)
            self.assertEqual(f,{"basic_reference":expected})
            self.assertEqual(w,[])
        for value in ("","-","−","?","0?","104 0000"):
            f,w=extract_labelled("基礎控除の額："+value,with_flags=True)
            self.assertEqual(f,{})
            self.assertEqual(w,["INVALID_LABELLED_basic_reference"])

    def test_fused_adjacent_code_does_not_poison_g26_on_same_row(self):
        with self.fitz.open() as doc:
            p=doc.new_page(width=595.28, height=841.89)
            def put(x,y,text,font="helv"):
                self.fixture._put(p,x,y,text,11,font)
            put(25,25,"令和８年分 給与所得の源泉徴収票","japan")
            for y, tag, value in ((65,"G04","3200000"),(90,"G05","2160000"),
                                  (115,"G06","1350000"),(140,"G08","41300")):
                put(50,y,tag)
                put(110,y,value)
            put(50,175,"G26")
            put(90,175,"310000")
            put(151,175,"G46?")
            put(191,175,"1040000")
            with self.fixture._contents(doc) as path:
                report=extract(path)
        self.assert_unknown(report)
        self.assertEqual(report["fields"].get("social_insurance"),310000)
        self.assertFalse(any("G26" in w for w in report["warnings"]))

    def test_explicit_label_zero_passes_text_reader_not_reading_confirmation(self):
        header=("令和８年分\n支払金額：3200000\n給与所得控除後の金額：2160000\n"
                "所得控除の額の合計額：1350000\n源泉徴収税額：41300\n"
                "社会保険料等の金額：310000\n")
        with TemporaryDirectory() as temp:
            p=Path(temp)/"synthetic-labels.txt"
            p.write_text(header+"基礎控除の額：０\n",encoding="utf-8")
            report=extract(p)
            self.assertEqual(report["fields"].get("basic_reference"),0)
            self.assertEqual(report["format"],"TEXT_LABELS")
            p.write_text(header+"基礎控除の額：？\n",encoding="utf-8")
            self.assert_unknown(extract(p))

    def test_two_up_numeric_groups_or_marks_held_in_affected_slot_only(self):
        good=((299,328,"1040000"),)
        controls=(((299,328,"1040000"),(337,328,"?")),
                  ((295,328,"-"),(301,328,"1040000")),
                  ((299,328,"104"),(323,328,"0000")),
                  ((299,328,"104 0000"),),
                  ((299,328,"?"),), ())
        for bad in controls:
            for i in (0,1):
                with self.subTest(bad=bad,slot=i):
                    result = self.two_up((bad,good) if i==0 else (good,bad),neighbor=True)
                    self.assert_unknown(result[i])
                    self.assertEqual(result[1-i]["fields"].get("basic_reference"),1040000)
                    self.assertEqual(result[1-i]["fields"].get("income_adjustment"),0)
                    self.assertEqual(result[1-i]["fields"].get("social_insurance"),310000)

    def test_two_up_clear_zero_and_grouped_positive_stay_observed(self):
        result=self.two_up((((299,328,"0"),),((295,328,"1,040,000"),)),neighbor=True)
        self.assertEqual([r["fields"].get("basic_reference") for r in result],[0,1040000])
        self.assertEqual([r["fields"].get("income_adjustment") for r in result],[0,0])


    def test_single_word_with_overlapping_real_glyphs_must_hold(self):
        self.assert_unknown(*self.single(((118,"104"),(129,"0000")),amount_y=180))

    def test_single_regular_word_and_same_field_unit_keep_observation(self):
        for raw,font in (("1040000","helv"),("1,040,000","tibo"),
                         ("１，０４０，０００","japan")):
            with self.subTest(raw=raw):
                report,_=self.single(((110,raw,font),(175,"円","japan")),neighbors=True)
                self.assertEqual(report["fields"].get("basic_reference"),1040000,report)
                self.assertEqual(report["fields"].get("income_tax_withheld"),41300)
                self.assertEqual(report["fields"].get("social_insurance"),310000)
        blank,row=self.single((),neighbors=True)
        self.assert_unknown(blank,row)

    def test_two_up_boundary_cannot_truncate_leading_digit_or_minus(self):
        ordinary=((299,328,"1040000"),)
        ambiguous=((((290,328,"91040000"),), 0),
                   (((291,328,"−","japan",8),(299,328,"1040000")), 1.8))
        for pieces, offset in ambiguous:
            for slot in (0,1):
                with self.subTest(pieces=pieces,slot=slot):
                    reports,rows=self.two_up((pieces,ordinary) if slot==0 else (ordinary,pieces),
                                             neighbor=True,batch=True,title_offset=offset)
                    self.assert_unknown(reports[slot],rows[slot])
                    other=1-slot
                    self.assertEqual(reports[other]["fields"].get("basic_reference"),1040000)
                    self.assertEqual(reports[other]["fields"].get("income_adjustment"),0)
                    self.assertEqual(reports[other]["fields"].get("income_tax_withheld"),41300)
                    self.assertEqual(reports[other]["fields"].get("social_insurance"),310000)
                    self.assertEqual(rows[other]["STATUS"],"PROVISIONAL")

    def test_two_up_sharp_right_boundary_holds_only_connected_digit(self):
        good=((299,328,"1040000"),)
        digit=((304,328,"1040000"),(340.2,328,"9"))
        outside_q=((304,328,"1040000"),(340.2,328,"?"))
        for side in (0,1):
            reports,rows=self.two_up((digit,good) if side==0 else (good,digit),
                                     neighbor=True,batch=True)
            self.assert_unknown(reports[side], rows[side])
            reports,rows=self.two_up((outside_q,good) if side==0 else (good,outside_q),
                                     neighbor=True,batch=True)
            self.assertEqual(reports[side]["fields"].get("basic_reference"),1040000,reports[side])
            self.assertEqual(reports[side]["fields"].get("income_adjustment"),0)
            self.assertEqual(rows[side]["STATUS"],"PROVISIONAL")

    def test_two_up_guard_does_not_change_following_single_slip(self):
        with self.fitz.open() as doc:
            first=doc.new_page(width=841.89,height=595.28)
            self.fixture._grid(first,0,"架空 千代")
            self.fixture._grid(first,841.89/2-2.8,"架空 京子")
            last=doc.new_page(width=595.28,height=841.89)
            self.fixture._single(last)
            with self.fixture._contents(doc) as path:
                self.assertEqual(len(all_page_rows(path,target_year=2026)),3)
                current=extract(path,page_number=3)
            self.assertEqual(current["format"],"PDF_PAGE_SELECTED")
            self.assertEqual(current["fields"].get("basic_reference"),1040000)
            self.assertEqual(current["fields"].get("income_tax_withheld"),41300)
            self.assertEqual(current["fields"].get("social_insurance"),310000)
            self.assertFalse(any("G46" in v or "basic_reference" in v for v in current["warnings"]))

    def test_two_up_runs_cannot_lose_an_outside_digit_between_glyph_boxes(self):
        normal=((299,328,"1040000"),)
        for x, payload in ((287.6,"91040000"),(287.8,"91040000"),
                           (288.0,"91040000"),(288.2,"91040000"),
                           (305.8,"10400009"),(306.0,"10400009")):
            for slot in (0,1):
                with self.subTest(x=x,payload=payload,slot=slot):
                    bad=((x,328,payload),)
                    rs,rows=self.two_up((bad,normal) if slot==0 else (normal,bad),
                                       neighbor=True,batch=True)
                    self.assert_unknown(rs[slot],rows[slot])
                    sibling=1-slot
                    self.assertEqual(rs[sibling]["fields"].get("basic_reference"),1040000)
                    self.assertEqual(rs[sibling]["fields"].get("income_adjustment"),0)
                    self.assertEqual(rs[sibling]["fields"].get("income_tax_withheld"),41300)
                    self.assertEqual(rs[sibling]["fields"].get("social_insurance"),310000)
                    self.assertEqual(rows[sibling]["STATUS"],"PROVISIONAL")

    def test_two_up_independent_outer_glyph_does_not_poison_full_owned_value(self):
        normal=((299,328,"1040000"),)
        for adjoining in (((288,328,"9"),(293.004,328,"1040000")),
                          ((306,328,"1040000"),(341.028,328,"9"))):
            for slot in (0,1):
                with self.subTest(adjoining=adjoining,slot=slot):
                    rs,rows=self.two_up((adjoining,normal) if slot==0 else (normal,adjoining),
                                       neighbor=True,batch=True)
                    self.assertEqual(rs[slot]["fields"].get("basic_reference"),1040000,rs[slot])
                    self.assertEqual(rows[slot]["STATUS"],"PROVISIONAL")
                    self.assertEqual(rs[slot]["fields"].get("income_adjustment"),0)

    def test_existing_ascii_comma_in_japanese_font_not_certified(self):
        # The geometry change is two-up only; this pre-existing single-slip
        # hold does not become accepted by changing G46 object ownership.
        self.assert_unknown(*self.single(((110,"1,040,000","japan"),),g47_layout=(198,227)))
        report,_=self.single(((110,"1,040,000","japan"),))
        self.assertEqual(report["fields"].get("basic_reference"),1040000)

    def test_missing_native_identity_holds_only_adjacent_ambiguous_boundary(self):
        normal=((299,328,"1040000"),)
        edge=((288,328,"91040000"),)
        with mock.patch("pypdfium2.raw.FPDFText_GetTextObject",None):
            rs, rows = self.two_up((edge,normal),neighbor=True,batch=True)
            self.assert_unknown(rs[0],rows[0])
            self.assertEqual(rs[1]["fields"].get("basic_reference"),1040000)
            self.assertEqual(rows[1]["STATUS"],"PROVISIONAL")

    def test_generated_tj_gap_is_not_a_printed_run_separator(self):
        normal=((299,328,"1040000"),)
        boundaries=((287.2,"91040000",1),(305,"10400009",7))
        for x,amount,split in boundaries:
            adjusted=((x,328,amount),)
            for slot in (0,1):
                for gap in (-110,-150,-230,-320,-600,-1000):
                    with self.subTest(x=x,slot=slot,adjustment=gap):
                        rs,rows=self.two_up((adjusted,normal) if slot==0 else (normal,adjusted),
                                            neighbor=True,batch=True,kerning={slot:(split,gap)})
                        self.assert_unknown(rs[slot],rows[slot])
                        self.assertEqual(rs[1-slot]["fields"].get("basic_reference"),1040000)
                        self.assertEqual(rs[1-slot]["fields"].get("social_insurance"),310000)
                        self.assertEqual(rs[1-slot]["fields"].get("income_adjustment"),0)
                        self.assertEqual(rows[1-slot]["STATUS"],"PROVISIONAL")

    def test_a_real_printed_space_still_separates_outer_digit(self):
        normal=((299,328,"1040000"),)
        for distinct in (((286,328,"9 1040000"),),((306,328,"1040000 9"),)):
            for slot in (0,1):
                with self.subTest(distinct=distinct,slot=slot):
                    rs,rows=self.two_up((distinct,normal) if slot==0 else (normal,distinct),
                                        neighbor=True,batch=True)
                    self.assertEqual(rs[slot]["fields"].get("basic_reference"),1040000)
                    self.assertEqual(rows[slot]["STATUS"],"PROVISIONAL")


if __name__ == "__main__":
    # Existing workbook CI invokes this module directly. Both classes are
    # executed there; ordinary unittest discovery still finds each file once.
    import unittest
    from test_two_up_amount_owner_fallback import MissingCharOwner
    from test_two_up_native_owner_visibility import NativeOwnerVisibility
    from test_two_up_native_partial_mask import TwoUpPartialMask

    unittest.main()
