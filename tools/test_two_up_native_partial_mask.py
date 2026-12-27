"""A visible top/bottom outline alone cannot authenticate an occluded printed amount."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
import test_native_personal_relief as fixture
import pypdfium2.raw as raw
from withholding_reader import extract
from bulk_salary_only import all_page_rows


class TwoUpPartialMask(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = fixture.NativePersonalReliefMarks()
        cls.f.setUpClass()

    def probe(self, side, key, treatment):
        f = self.f
        X,Y = {'income_tax_withheld':(355,121),'basic_reference':(299,328),
               'income_adjustment':(372,328)}[key]
        box = None
        with TemporaryDirectory() as tmp, f.fitz.open() as doc:
            pg=doc.new_page(width=841.89,height=595.28)
            for i,dx in enumerate((0.,418.1)):
                write=f._put
                def put(pg,x,y,s,size,font):
                    nonlocal box
                    if i!=side or (x,y)!=(dx+X,Y):
                        return write(pg,x,y,s,size,font)
                    n=f.fitz.get_text_length(s,fontname=font,fontsize=size)
                    box=f.fitz.Rect(x-.4,y-size,x+n+.4,y+1)
                    rect=f.fitz.Rect(box.x0,y-.48*size,box.x1,y-.20*size)
                    if treatment in ('last-mask','stack-mask','offset-stack-mask'):
                        rect.x0=x+f.fitz.get_text_length(s[:-1],fontname=font,fontsize=size)-.04
                    if treatment=='above':
                        rect=f.fitz.Rect(rect.x0,rect.y0-size,rect.x1,rect.y1-size)
                    if treatment=='beneath':
                        pg.draw_rect(rect,color=None,fill=(1,),width=0)
                    write(pg,x,y,s,size,font)
                    if treatment not in ('bare','beneath'):
                        pg.draw_rect(rect,color=None,fill=(1,),width=0,
                                     fill_opacity=.04 if treatment=='translucent' else 1.)
                        if treatment in ('stack-mask','offset-stack-mask'):
                            overlay=(f.fitz.Rect(rect.x0+.22,rect.y0,rect.x1+.22,rect.y1)
                                     if treatment=='offset-stack-mask' else rect)
                            pg.draw_rect(overlay,color=None,fill=(1,),width=0)
                with mock.patch.object(f,'_put',side_effect=put):
                    f._grid(pg,dx,['合成甲','合成乙'][i])
                    f._put(pg,dx+372,328,'0',9,'helv')
            path=Path(tmp)/'fictional.pdf'
            doc.save(path,deflate=True,garbage=4)
            digest=lambda:hashlib.sha256(path.read_bytes()).digest()
            before=digest()
            with f.fitz.open(path) as inspect:
                bitmap=inspect[0].get_pixmap(matrix=f.fitz.Matrix(4,4),clip=box,colorspace=f.fitz.csGRAY)
                ink=sum(v<220 for v in bitmap.samples)
            result,rows=extract(path,page_number=side+1),all_page_rows(path,target_year=2026)
            self.assertEqual(before,digest())
        return ink,result,rows

    def test_material_native_digit_interruption(self):
        for side in (0,1):
            for key in ('income_tax_withheld','basic_reference','income_adjustment'):
                n,ref,control=self.probe(side,key,'bare')
                self.assertGreater(n,0)
                self.assertEqual([r['REFERENCE_LIMIT'] for r in control],[34000,34000])
                for mode in ('whole-mask','last-mask','beneath','above','translucent'):
                    with self.subTest(side=side,key=key,mode=mode):
                        ink,src,rows=self.probe(side,key,mode)
                        self.assertEqual(rows[1-side],control[1-side])
                        if mode.endswith('mask'):
                            self.assertTrue(0<ink<n)
                            self.assertEqual(src['fields'],{k:v for k,v in ref['fields'].items() if k!=key})
                            self.assertIn('INVALID_MULTIFORM_'+key,src['warnings'])
                            self.assertEqual((rows[side]['STATUS'],rows[side]['REFERENCE_LIMIT']),('HOLD',''))
                        else:
                            self.assertEqual(src['fields'],ref['fields'])
                            self.assertEqual(rows,control)

    def test_duplicate_and_shifted_masks_do_not_hide_each_others_effect(self):
        for side in (0,1):
            for key in ('income_tax_withheld','basic_reference','income_adjustment'):
                n,ref,control=self.probe(side,key,'bare')
                for mode in ('stack-mask','offset-stack-mask'):
                    with self.subTest(side=side,key=key,mode=mode):
                        ink,record,rows=self.probe(side,key,mode)
                        self.assertTrue(0<ink<n)
                        self.assertEqual(record['fields'],{k:v for k,v in ref['fields'].items() if k!=key})
                        self.assertIn('INVALID_MULTIFORM_'+key,record['warnings'])
                        self.assertEqual((rows[side]['STATUS'],rows[side]['REFERENCE_LIMIT']),('HOLD',''))
                        self.assertEqual(rows[1-side],control[1-side])

    def test_path_restore_failure_cannot_publish_numeric_result(self):
        enable = raw.FPDFPageObj_SetIsActive
        refused = []
        def refuse_once(obj, active):
            if active and raw.FPDFPageObj_GetType(obj) == raw.FPDF_PAGEOBJ_PATH and not refused:
                refused.append(True)
                return False
            return enable(obj,active)
        with mock.patch.object(raw,'FPDFPageObj_SetIsActive',side_effect=refuse_once):
            with self.assertRaisesRegex(ValueError,'AMOUNT_WITNESS_PAGE_RESTORE_FAILED'):
                self.probe(0,'income_tax_withheld','last-mask')
        self.assertEqual(refused,[True])

if __name__=='__main__':
    import unittest
    unittest.main(verbosity=2)
