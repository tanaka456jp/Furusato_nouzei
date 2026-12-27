"""Two independent synthetic slips; exercise the real PDFium char-owner binding."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, SkipTest

import pypdfium2.raw as raw
import test_native_personal_relief as fixture
from bulk_salary_only import all_page_rows
from withholding_reader import extract

COORDS = {'income_tax_withheld':(355,121,'41300'), 'basic_reference':(299,328,'1040000'),
          'income_adjustment':(372,328,'0')}


class NativeOwnerVisibility(TestCase):
    @classmethod
    def setUpClass(cls):
        if not callable(getattr(raw,'FPDFText_GetTextObject',None)):
            raise SkipTest('actual native PDFium char owner required')
        cls.f = fixture.NativePersonalReliefMarks()
        cls.f.setUpClass()

    def read(self, side, key, variant):
        f = self.f
        X,Y,exp = COORDS[key]
        roi=None
        with TemporaryDirectory() as temp, f.fitz.open() as doc:
            page = doc.new_page(width=841.89,height=595.28)
            for i, shift in enumerate((0.,418.1)):
                original = f._put
                def put(pg,x,y,text,size,font):
                    nonlocal roi
                    if i!=side or (x,y)!=(shift+X,Y):
                        return original(pg,x,y,text,size,font)
                    self.assertEqual(text,exp)
                    n=f.fitz.get_text_length(text,fontname=font,fontsize=size)
                    roi=f.fitz.Rect(x-.5,y-size,x+n+.5,y+1)
                    if variant=='absent': return
                    if variant=='gray':
                        return pg.insert_text((x,y),text,fontname=font,fontsize=size,color=(.72,))
                    if variant=='reverse':
                        pg.draw_rect(roi,color=None,fill=(0,))
                        return pg.insert_text((x,y),text,fontname=font,fontsize=size,color=(1,))
                    if variant=='split-visible' and len(text)>1:
                        original(pg,x,y,text[:1],size,font)
                        step=f.fitz.get_text_length(text[:1],fontname=font,fontsize=size)
                        return original(pg,x+step,y,text[1:],size,font)
                    if variant=='stroke':
                        return pg.insert_text((x,y),text,fontname=font,fontsize=size,render_mode=1)
                    original(pg,x,y,text,size,font)
                    if variant.startswith('tj:'):
                        self.assertEqual(key,'income_tax_withheld')
                        ref=pg.get_contents()[-1]; stream=doc.xref_stream(ref)
                        prior=b'[<3431333030>]TJ'
                        self.assertEqual(stream.count(prior),1)
                        advance=int(variant.split(':')[1])
                        doc.update_stream(ref,stream.replace(prior,
                            f'[<34313330> {advance} <30>]TJ'.encode('ascii')))
                    elif variant in ('widget','widget-elsewhere','widget-beside'):
                        w=f.fitz.Widget(); w.field_name='fictional-widget'
                        w.field_type=f.fitz.PDF_WIDGET_TYPE_TEXT; w.field_value=''
                        w.rect=(roi if variant=='widget' else
                                f.fitz.Rect(x,y+14,x+n,y+24) if variant=='widget-beside'
                                else f.fitz.Rect(12,510,44,527))
                        w.fill_color=[1,1,1]; w.border_width=0; pg.add_widget(w)
                    elif variant in ('rectangle-outside','text-outside','full-clip'):
                        ref=pg.get_contents()[-1]; stream=doc.xref_stream(ref)
                        clip={'rectangle-outside':b'5 5 5 5 re W n',
                              'text-outside':b'BT /helv 6 Tf 1 0 0 1 23 30 Tm 7 Tr (Z) Tj ET',
                              'full-clip':b'0 0 842 596 re W n'}[variant]
                        doc.update_stream(ref,b'q\n'+clip+b'\n'+stream.replace(b'BT',b'BT 0 Tr',1)+b'\nQ')
                    elif variant in ('white-cover','foreign-ink','last-covered'):
                        left=x+(f.fitz.get_text_length(text[:-1],fontname=font,fontsize=size)
                                if variant=='last-covered' and len(text)>1 else -.5)
                        pg.draw_rect(f.fitz.Rect(left,y-size,roi.x1,roi.y1),color=None,fill=(1,))
                        if variant=='foreign-ink':
                            # A source-agnostic "does this ROI contain ink?" check would succeed.
                            pg.draw_line((x,y-3),(x+n,y-3),color=(0,),width=1)
                    else:
                        self.assertIn(variant,('visible','split-visible'))
                with mock.patch.object(f,'_put',side_effect=put):
                    f._grid(page,shift,'合成乙' if i else '合成甲')
                    f._put(page,shift+372,328,'0',9,'helv')
            path=Path(temp)/'fictional-two-up.pdf'
            doc.save(path,garbage=4,deflate=True)
            before=path.read_bytes()
            with f.fitz.open(path) as independent:
                pm=independent[0].get_pixmap(matrix=f.fitz.Matrix(4,4),clip=roi,colorspace=f.fitz.csGRAY)
                dark=sum(v<220 for v in pm.samples)
            try:
                record,rows=extract(path,page_number=side+1),all_page_rows(path,target_year=2026)
            finally:
                self.assertEqual(path.read_bytes(),before)
        return dark,record,rows

    def test_visible_and_nonvisible_amounts_both_slots(self):
        for key,(_,_,number) in COORDS.items():
            for side in (0,1):
                with self.subTest(key=key,side=side,variant='visible'):
                    count,source,baseline=self.read(side,key,'visible')
                    self.assertGreater(count,5)
                    self.assertEqual(source['fields'][key],int(number))
                    self.assertEqual([r['REFERENCE_LIMIT'] for r in baseline],[34000,34000])
                for variant in ('rectangle-outside','text-outside','white-cover','stroke','full-clip','gray','reverse','split-visible'):
                    with self.subTest(key=key,side=side,variant=variant):
                        count,rec,rows=self.read(side,key,variant)
                        self.assertEqual(rows[1-side],baseline[1-side])
                        if variant in ('stroke','full-clip','gray','reverse','split-visible'):
                            self.assertGreater(count,5)
                            self.assertEqual(rows[side],baseline[side])
                            self.assertEqual(rec['fields'],source['fields'])
                        else:
                            self.assertEqual(count,0,'independent rendering still has ink')
                            self.assertNotIn(key,rec['fields'])
                            self.assertIn('INVALID_MULTIFORM_'+key,rec['warnings'])
                            self.assertEqual((rows[side]['STATUS'],rows[side]['REFERENCE_LIMIT']),('HOLD',''))

    def test_neighbouring_or_unrelated_ink_does_not_authenticate_hidden_digit(self):
        for key,(_,_,number) in COORDS.items():
            for side in (0,1):
                _,_,control=self.read(side,key,'visible')
                for style in ('foreign-ink','last-covered'):
                    with self.subTest(key=key,side=side,variant=style):
                        count,report,rows=self.read(side,key,style)
                        if style=='foreign-ink' or len(number)>1:
                            self.assertGreater(count,5)
                        else:
                            self.assertEqual(count,0)
                        self.assertNotIn(key,report['fields'])
                        self.assertIn('INVALID_MULTIFORM_'+key,report['warnings'])
                        self.assertEqual((rows[side]['STATUS'],rows[side]['REFERENCE_LIMIT']),('HOLD',''))
                        self.assertEqual(rows[1-side],control[1-side])

    def test_restore_failure_aborts_instead_of_reading_a_modified_page(self):
        set_active=raw.FPDFPageObj_SetIsActive
        def refuse_restore(obj,active):
            return False if active else set_active(obj,False)
        with mock.patch.object(raw,'FPDFPageObj_SetIsActive',side_effect=refuse_restore):
            with self.assertRaisesRegex(ValueError,'AMOUNT_WITNESS_PAGE_RESTORE_FAILED'):
                self.read(0,'basic_reference','visible')
        _,source,rows=self.read(0,'basic_reference','visible')
        self.assertEqual(source['fields']['basic_reference'],1040000)
        self.assertEqual([r['REFERENCE_LIMIT'] for r in rows],[34000,34000])

    def test_interactive_appearance_is_local_without_initializing_forms(self):
        for key in COORDS:
            for side in (0,1):
                _,source,reference=self.read(side,key,'visible')
                for style in ('widget','widget-beside','widget-elsewhere'):
                    with self.subTest(key=key,side=side,style=style):
                        ink,report,rows=self.read(side,key,style)
                        self.assertEqual(rows[1-side],reference[1-side])
                        if style=='widget':
                            self.assertEqual(ink,0)
                            self.assertNotIn(key,report['fields'])
                            self.assertIn('INVALID_MULTIFORM_'+key,report['warnings'])
                            self.assertEqual({k:v for k,v in source['fields'].items() if k!=key},
                                             report['fields'])
                            self.assertEqual((rows[side]['STATUS'],rows[side]['REFERENCE_LIMIT']),('HOLD',''))
                        else:
                            self.assertGreater(ink,5)
                            self.assertEqual(report['fields'],source['fields'])
                            self.assertEqual(rows,reference)

    def test_g08_one_owner_two_overlapping_zeroes_do_not_count_twice(self):
        key='income_tax_withheld'
        for side in (0,1):
            _,source,control=self.read(side,key,'visible')
            for advance in (-35,0,45,95,415,455,485):
                with self.subTest(side=side,advance=advance):
                    ink,report,rows=self.read(side,key,f'tj:{advance}')
                    self.assertGreater(ink,5)
                    self.assertEqual(rows[1-side],control[1-side])
                    if advance < 400:
                        self.assertEqual(report['fields'],source['fields'])
                        self.assertEqual(rows,control)
                    else:
                        self.assertNotIn(key,report['fields'])
                        self.assertIn('INVALID_MULTIFORM_'+key,report['warnings'])
                        self.assertEqual((rows[side]['STATUS'],rows[side]['REFERENCE_LIMIT']),('HOLD',''))
                        self.assertEqual({k:v for k,v in source['fields'].items() if k!=key},
                                         report['fields'])


if __name__ == '__main__':
    import unittest
    unittest.main(verbosity=2)
