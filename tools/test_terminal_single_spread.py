"""Synthetic PDFium logical-slot/reader regressions; no real slips or tax oracle."""
import csv
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import test_native_g26_included as fixtures
from bulk_salary_only import all_page_rows
from withholding_reader import extract, open_pdf, pdf_slip_slots


class TerminalSingleSpread(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = fixtures.NativeG26Included()
        cls.f.setUpClass()

    def _spread(self, doc, sides, prefix="架空", hold_side=None):
        f = self.f
        p = doc.new_page(width=841.89, height=595.28)
        for side in sides:
            shift = side * 418.1
            f.base._grid(p, shift, prefix + ("甲" if not side else "乙"))
            if side == hold_side:
                f._upper(p, shift=shift, spread=True)
        return p

    def _slots(self, path):
        with open_pdf(path) as doc:
            return pdf_slip_slots(doc)

    def _cli(self, path, tsv):
        reader = Path(__file__).with_name("withholding_reader.py")
        result = subprocess.run([sys.executable, "-B", str(reader), "--input", str(path),
                                 "--batch-bridge", "--batch-target-year", "2026",
                                 "--output", str(tsv)], capture_output=True, timeout=90)
        return result

    def test_eleven_fictional_people_final_left_and_right(self):
        f = self.f
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            observed = []
            for side in (0, 1):
                with self.subTest(side=side), f.fitz.open() as doc:
                    for label in ("一", "二", "三", "四", "五"):
                        self._spread(doc, (0, 1), prefix="架空" + label)
                    self._spread(doc, (side,), prefix="架空六")
                    fn = tmp / f"sample{side}.pdf"
                    tsv = tmp / f"sample{side}.tsv"
                    doc.save(fn, garbage=4, deflate=True)
                    result = self._cli(fn, tsv)
                    self.assertEqual((result.returncode, result.stdout.strip()), (0,b"BATCH_ROWS_READY"))
                    rows = list(csv.DictReader(StringIO(tsv.read_text("ascii")), delimiter="\t"))
                    self.assertEqual(len(rows), 11)
                    self.assertTrue(all(len(r) == 55 for r in rows))
                    self.assertEqual([r["PAGE"] for r in rows], list(map(str,range(1,12))))
                    self.assertEqual(len(set(r["RECIPIENT_NAME_HEX"] for r in rows)), 11)
                    self.assertTrue(all(r["STATUS"] == "PROVISIONAL" for r in rows))
                    ref = rows[side]
                    self.assertEqual({k:v for k,v in rows[-1].items() if k not in ("PAGE","RECIPIENT_NAME_HEX")},
                                     {k:v for k,v in ref.items() if k not in ("PAGE","RECIPIENT_NAME_HEX")})
                    observed.append(rows[:10])
            self.assertEqual(*observed)

    def test_final_person_tax_hold_not_a_count_error(self):
        f = self.f
        for side in (0,1):
            with self.subTest(side=side), tempfile.TemporaryDirectory() as tmp, f.fitz.open() as doc:
                self._spread(doc, (0,1))
                self._spread(doc, (side,), hold_side=side)
                p=Path(tmp)/"synthetic.pdf"; doc.save(p)
                rows=all_page_rows(p,2026)
                self.assertEqual([r["STATUS"] for r in rows],["PROVISIONAL","PROVISIONAL","HOLD"])
                self.assertIn("UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW", extract(p,3)["warnings"])
                self.assertEqual(rows[-1]["REFERENCE_LIMIT"], "")

    def test_unknown_opposite_half_is_structural_hold_never_legacy_single(self):
        f=self.f
        for side in (0,1):
            for kind in ("fragment","invisible","white","line","cross","annotation","image","form","mixed_code","mixed_high_code","bad_geometry"):
                with self.subTest(side=side,kind=kind), tempfile.TemporaryDirectory() as tmp, f.fitz.open() as doc:
                    self._spread(doc,(0,1))
                    if kind == "bad_geometry":
                        page=doc.new_page(width=841.89,height=595.28)
                        f.base._grid(page,side*418.1+5,"架空")
                    else:
                        page=self._spread(doc,(side,))
                    x=(1-side)*418.1+35
                    if kind=="fragment": page.insert_text((x,160),"1700",fontsize=9)
                    if kind=="invisible": page.insert_text((x,160),"G08",fontsize=9,render_mode=3)
                    if kind=="white": page.insert_text((x,160),"0",fontsize=9,color=(1,1,1))
                    if kind=="line": page.draw_line((x,110),(x+20,110))
                    if kind=="cross": page.draw_line((385,267),(450,267))
                    if kind=="annotation": page.add_rect_annot(f.fitz.Rect(x,110,x+50,125))
                    if kind=="image":
                        pix=f.fitz.Pixmap(f.fitz.csRGB,f.fitz.IRect(0,0,2,2),0);pix.clear_with(255)
                        page.insert_image(f.fitz.Rect(x,245,x+10,250),pixmap=pix)
                    if kind=="form":
                        with f.fitz.open() as inner:
                            ip=inner.new_page(width=40,height=30);ip.insert_text((5,15),"0")
                            page.show_pdf_page(f.fitz.Rect(x,245,x+40,275),inner,0)
                    if kind=="mixed_high_code": page.insert_text((side*418.1+25,250),"G74 2",fontsize=8)
                    if kind=="mixed_code": page.insert_text((side*418.1+25,250),"G04 7700000",fontsize=8)
                    p=Path(tmp)/"synthetic.pdf";doc.save(p)
                    with self.assertRaises(ValueError):
                        self._slots(p)
                    if kind == "fragment" and side == 0:
                        out=Path(tmp)/"result.tsv";out.write_bytes(b"UNCHANGED")
                        result=self._cli(p,out)
                        self.assertNotEqual(result.returncode,0)
                        self.assertEqual(out.read_bytes(),b"UNCHANGED")

    def test_partial_final_pair_cannot_be_counted_as_one_legacy_row(self):
        f = self.f
        for missing in ("支払金額", "所得控除の額の合計額", "源泉徴収税額"):
            for title_side in (0, 1, None):
                with self.subTest(missing=missing, title_side=title_side), tempfile.TemporaryDirectory() as tmp, f.fitz.open() as doc:
                    self._spread(doc, (0, 1))
                    page = doc.new_page(width=841.89, height=595.28)
                    original = f.base._put
                    def put(pg, x, y, value, *args, **kwargs):
                        side = int(x >= 418)
                        if value == missing or (value == "給与所得の源泉徴収票" and side != title_side):
                            return
                        return original(pg, x, y, value, *args, **kwargs)
                    with mock.patch.object(f.base, "_put", put):
                        f.base._grid(page, 0, "架空甲")
                        f.base._grid(page, 418.1, "架空乙")
                    source = Path(tmp) / "synthetic.pdf"
                    doc.save(source)
                    with self.assertRaisesRegex(ValueError, "UNVERIFIED_TERMINAL_PARTIAL_PAIR"):
                        self._slots(source)
                    if title_side == 0:
                        destination = Path(tmp) / "result.tsv"
                        result = self._cli(source, destination)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse(destination.exists())

    def test_repeated_footer_words_on_one_legacy_slip_are_not_a_pair(self):
        f = self.f
        with tempfile.TemporaryDirectory() as tmp, f.fitz.open() as doc:
            self._spread(doc, (0, 1))
            page = doc.new_page(width=841.89, height=595.28)
            f.base._single(page)
            for x in (35, 453.1):
                for y, value in zip((415, 435, 455),
                                    ("支払金額について", "社会保険料等の金額について", "基礎控除の額について")):
                    f.base._put(page, x, y, value)
            source = Path(tmp) / "synthetic.pdf"
            doc.save(source)
            slots = self._slots(source)
            self.assertEqual(len(slots), 3)
            self.assertIsNone(slots[-1][1])

    def test_hidden_occupied_value_holds_that_slip_only(self):
        f=self.f
        for side in (0,1):
            for kind in ("invisible","white","zero_alpha","covered","render_clip"):
                with self.subTest(side=side,kind=kind), tempfile.TemporaryDirectory() as tmp, f.fitz.open() as doc:
                    self._spread(doc,(0,1))
                    insert=f.fitz.Page.insert_text
                    def put(pg,*args,**kwargs):
                        if str(args[1])=="310000":
                            if kind=="invisible": kwargs["render_mode"]=3
                            if kind=="white": kwargs["color"]=(1,1,1)
                            if kind=="zero_alpha": kwargs["fill_opacity"]=0
                            if kind=="render_clip": kwargs["render_mode"]=7
                        return insert(pg,*args,**kwargs)
                    with mock.patch.object(f.fitz.Page,"insert_text",put):
                        pg=self._spread(doc,(side,))
                    if kind=="covered":
                        x=418.1*side
                        pg.draw_rect(f.fitz.Rect(x+150,187,x+187,204),color=None,fill=(1,1,1))
                    p=Path(tmp)/"synthetic.pdf";doc.save(p)
                    self.assertEqual(len(self._slots(p)),3)
                    rows=all_page_rows(p,2026)
                    self.assertEqual([r["STATUS"] for r in rows],["PROVISIONAL","PROVISIONAL","HOLD"])
                    self.assertEqual(rows[-1]["REASON"],"PAGE_READ_ERROR")
                    self.assertTrue(all(not rows[-1][k] for k in ("SALARY_GROSS","SOCIAL_INSURANCE","REFERENCE_LIMIT","FILING_LIMIT","RECIPIENT_NAME_HEX")))

    def test_transformed_ink_intersections_and_readable_rule_controls(self):
        f=self.f
        for side in (0,1):
            for kind in ("tiny","thin","flat","strike","diagonal","ordinary_rule","clean"):
                with self.subTest(side=side,kind=kind), tempfile.TemporaryDirectory() as tmp, f.fitz.open() as doc:
                    self._spread(doc,(0,1)); insert=f.fitz.Page.insert_text
                    def put(pg,pos,txt,**kw):
                        if txt=="310000":
                            if kind=="tiny":kw["fontsize"]=0.05
                            if kind=="thin":kw["morph"]=(f.fitz.Point(pos),f.fitz.Matrix(0.015,1))
                            if kind=="flat":kw["morph"]=(f.fitz.Point(pos),f.fitz.Matrix(1,0.015))
                        return insert(pg,pos,txt,**kw)
                    with mock.patch.object(f.fitz.Page,"insert_text",put):
                        pg=self._spread(doc,(side,))
                    x=418.1*side
                    if kind=="strike":pg.draw_line((x+148,197),(x+182,197),width=0.8)
                    if kind=="diagonal":pg.draw_line((x+151,201),(x+180,193),width=0.5)
                    if kind=="ordinary_rule":pg.draw_line((x+149,204),(x+185,204),width=0.8)
                    p=Path(tmp)/"synthetic.pdf";doc.save(p)
                    self.assertEqual(len(self._slots(p)),3)
                    rows=all_page_rows(p,2026)
                    expected="PROVISIONAL" if kind in ("clean","ordinary_rule") else "HOLD"
                    self.assertEqual([r["STATUS"] for r in rows],["PROVISIONAL","PROVISIONAL",expected])
                    if expected=="HOLD":
                        self.assertEqual(rows[-1]["REASON"],"PAGE_READ_ERROR")
                        self.assertEqual(rows[-1]["SOCIAL_INSURANCE"],"")
                        self.assertEqual(rows[-1]["REFERENCE_LIMIT"],"")

    def test_opt_in_only_last_after_a_real_pair(self):
        f=self.f
        for pages,expected in (((1,),[False]),((1,1),[False,False]),
                              ((2,1,1),[True,True,False,False]),((2,2),[True,True,True,True])):
            with self.subTest(pages=pages), tempfile.TemporaryDirectory() as tmp, f.fitz.open() as doc:
                for count in pages: self._spread(doc,range(count))
                p=Path(tmp)/"synthetic.pdf";doc.save(p)
                slots=self._slots(p)
                self.assertEqual([shift is not None for _,shift in slots],expected)
        with tempfile.TemporaryDirectory() as tmp,f.fitz.open() as doc:
            self._spread(doc,(0,1))
            portrait=doc.new_page(width=595.28,height=841.89);f.base._single(portrait)
            p=Path(tmp)/"synthetic.pdf";doc.save(p)
            self.assertIsNone(self._slots(p)[-1][1])
