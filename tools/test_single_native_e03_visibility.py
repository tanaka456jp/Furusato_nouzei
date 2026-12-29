"""Native single-slip PDFium checks. All records are invented; no real documents."""
from unittest import TestCase
import test_native_personal_relief as fixtures
from withholding_reader import extract
from bulk_salary_only import all_page_rows

class SingleNativeRecipient(TestCase):
    @staticmethod
    def evaluate(changed, treatment, *, dimensions=(595.28, 841.89), rows_only=False,
                 large_first_only=False):
        import fitz
        f = fixtures.NativePersonalReliefMarks()
        f.fitz = fitz
        import pypdfium2
        f.pdfium = pypdfium2
        with fitz.open() as doc:
            for i in range(2):
                w, h = (595.28, 841.89) if i and large_first_only else dimensions
                p = doc.new_page(width=w, height=h)
                f._single(p)
                f._footer(p, y=610)
                for x,y,label,s in ((33,110,'支払を受ける者','heading'),(40,201,'氏名','label'),(100,201,'E03','code'),(155,201,'例甲' if i == 0 else '例乙','value')):
                    is_target = i == 0 and changed == s
                    kw = {}
                    if is_target:
                        if treatment == 'nonpainting':
                            kw['render_mode'] = 3
                        elif treatment == 'transparent':
                            kw['fill_opacity'] = 0
                        elif treatment == 'gray':
                            kw['color'] = (.45,.45,.45)
                        elif treatment == 'spaced':
                            label = '例甲 乙丙'
                        elif treatment == 'separate':
                            label = '例甲'
                        elif treatment == 'white':
                            kw['color'] = (1,1,1)
                    if s == 'code':
                        font = 'helv'
                    else:
                        font = 'FixtureCJK'
                        p.insert_font(fontname=font,fontbuffer=fixtures.fixture_cjk_font())
                    def rect():
                        width = 65 if s=='heading' else 23
                        return fitz.Rect(x-1,y-11,x+width+1,y+4)
                    if is_target and treatment=='under':
                        p.draw_rect(rect(),fill=(1,1,1),color=None)
                    p.insert_text((x,y),label,fontsize=10,fontname=font,**kw)
                    if is_target and treatment=='separate':
                        p.insert_text((x+29,y),'乙丙',fontsize=10,fontname=font)
                    if is_target and treatment=='partial':
                        p.draw_rect(fitz.Rect(x+10,y-12,x+23,y+3),fill=(1,1,1),color=None)
                    if is_target and treatment=='annotation':
                        p.add_rect_annot(rect()).update()
                    if is_target and treatment=='covered':
                        p.draw_rect(rect(),fill=(1,1,1),color=None)
            with f._contents(doc) as path:
                if rows_only:
                    return all_page_rows(path,2026)
                ordinary = extract(path, page_number=1)
                assert "recipient_name_hex" not in ordinary
                assert "UNSUPPORTED_MULTIFORM_RECIPIENT_REVIEW" not in ordinary["warnings"]
                records = [extract(path,page_number=i,include_recipient_name=True) for i in (1,2)]
                rows = all_page_rows(path,2026)
                return [(bool(r.get('recipient_name_hex')),row['STATUS'],row['REFERENCE_LIMIT'],r.get('warnings',[]),row['RECIPIENT_NAME_HEX']) for r,row in zip(records,rows)]

    def test_each_cited_element_must_be_visible_and_bound_to_the_original_page(self):
        from recipient_name import encode
        for cue in ("heading","label","code","value"):
            for treatment in ("nonpainting","transparent","white","covered","annotation"):
                with self.subTest(cue=cue,treatment=treatment):
                    a,b = self.evaluate(cue,treatment)
                    self.assertEqual((a[0],a[1],a[2],a[4]),(False,"HOLD","",""))
                    self.assertIn("UNSUPPORTED_MULTIFORM_RECIPIENT_REVIEW",a[3])
                    self.assertEqual((b[0],b[1],b[2],b[4]),(True,"PROVISIONAL",34000,encode("例乙")))

    def test_positive_print_is_not_a_blanket_geometry_veto(self):
        from recipient_name import encode
        for size in ((595.28,841.89),(612,792)):
            for treatment in ("ordinary","under","gray","spaced","separate"):
                with self.subTest(size=size,treatment=treatment):
                    a,b = self.evaluate("value",treatment,dimensions=size)
                    self.assertEqual((a[0],a[1],a[2]),(True,"PROVISIONAL",34000))
                    self.assertIn(a[4], {encode("例甲 乙丙"),encode("例甲乙丙")}
                                    if treatment in {"spaced","separate"} else {encode("例甲")})
                    self.assertEqual(b[4],encode("例乙"))

    def test_no_char_owner_fallback_must_bind_a_complete_plain_text_object(self):
        from unittest.mock import patch
        import pypdfium2.raw as raw
        for treatment in ("ordinary","spaced","separate","nonpainting","partial","covered"):
            with self.subTest(treatment=treatment), patch.object(raw,"FPDFText_GetTextObject",None):
                a,b = self.evaluate("value",treatment)
                good = treatment in {"ordinary","spaced","separate"}
                self.assertEqual((a[0],a[1]),(good,"PROVISIONAL" if good else "HOLD"))
                self.assertEqual((b[0],b[1],b[2]),(True,"PROVISIONAL",34000))

    def test_restore_failure_discards_only_that_slip(self):
        from unittest.mock import patch
        import pypdfium2.raw as raw
        original = raw.FPDFPageObj_SetIsActive
        failed = []
        def cannot_restore_once(obj, active):
            if active and not failed:
                failed.append(True)
                return False
            return original(obj, active)
        with patch.object(raw, "FPDFPageObj_SetIsActive", side_effect=cannot_restore_once):
            a,b = self.evaluate("value","ordinary",rows_only=True)
        self.assertEqual(failed,[True])
        self.assertEqual((a["STATUS"],a["RECIPIENT_NAME_HEX"],a["REFERENCE_LIMIT"]),("HOLD","",""))
        self.assertEqual((b["STATUS"],b["REFERENCE_LIMIT"]),("PROVISIONAL",34000))

    def test_page_budget_does_not_allocate_or_claim_a_huge_form(self):
        from unittest.mock import patch
        from recipient_name import encode
        import math
        import pypdfium2
        render = pypdfium2.PdfPage.render
        visited = []
        def bounded(page, *args, **kwargs):
            w, h = page.get_size()
            visited.append((w, h))
            self.assertLessEqual(max(w, h), 10_000)
            self.assertLessEqual(math.ceil(w*2)*math.ceil(h*2),
                                 20_000_000)
            return render(page, *args, **kwargs)
        # 10,001 x 490 isolates the length guard; 2,500 x 2,500 isolates
        # the area guard. 1,684 x 2,384 (A1) remains within both limits.
        for size, permitted in (((10001, 490), False), ((2500, 2500), False),
                                ((595.28, 841.89), True), ((612, 792), True),
                                ((1684, 2384), True)):
            with self.subTest(size=size), patch.object(pypdfium2.PdfPage, "render", bounded):
                visited.clear()
                a,b = self.evaluate("value","ordinary",dimensions=size,large_first_only=True)
                self.assertEqual((a[0],a[1],a[2]),(True,"PROVISIONAL",34000)
                                 if permitted else (False,"HOLD",""))
                self.assertEqual((b[0],b[1],b[2],b[4]),
                                 (True,"PROVISIONAL",34000,encode("例乙")))
                self.assertTrue(visited)  # the healthy page really was rendered
                if not permitted:
                    self.assertIn("UNSUPPORTED_MULTIFORM_RECIPIENT_REVIEW",a[3])
                    self.assertTrue(all(w < 1000 and h < 1000 for w,h in visited))
