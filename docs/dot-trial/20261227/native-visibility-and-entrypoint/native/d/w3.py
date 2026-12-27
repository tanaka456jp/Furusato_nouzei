from pathlib import Path
from unittest.mock import patch
import hashlib,sys,json
import fitz
from test_native_personal_relief import NativePersonalReliefMarks
from withholding_reader import extract
from bulk_salary_only import all_page_rows
import pypdfium2.raw as raw
F=NativePersonalReliefMarks();F.setUpClass()
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def one(v,side=0,tgt=(355,121),expected=None):
    doc=fitz.open()
    p=doc.new_page(width=841.89,height=595.28)
    rr=[]
    for i,shift in enumerate([0.,418.1]):
        orig=F._put
        def put(pg,x,y,text,size,font):
            if i!=side or (x,y)!=(shift+tgt[0],tgt[1]):return orig(pg,x,y,text,size,font)
            n=fitz.get_text_length(text,fontname=font,fontsize=size)
            bbox=fitz.Rect(x-.4,y-size,x+n+.4,y+1)
            rr.append(bbox)
            if v=='split' or v=='split-hidden':
                X=x
                for j,c in enumerate(text):
                    orig(pg,X,y,c,size,font)
                    if v=='split-hidden' and j==len(text)-1:
                        pg.draw_rect(fitz.Rect(X,y-size,x+n+.4,y+1),width=0,color=None,fill=(1.,))
                    X+=fitz.get_text_length(c,fontname=font,fontsize=size)
            elif v=='reverse':
                pg.draw_rect(bbox,width=0,color=None,fill=(0.,))
                pg.insert_text((x,y),text,fontsize=size,fontname=font,color=(1.,))
            elif v.startswith('gray'):
                pg.insert_text((x,y),text,fontsize=size,fontname=font,color=(int(v[4:])/255.,))
            else:
                orig(pg,x,y,text,size,font)
                if v=='norm':pass
                elif v=='offclip':
                    ref=pg.get_contents()[-1];s=doc.xref_stream(ref);doc.update_stream(ref,b'q 0 0 1 1 re W n\n'+s+b'\nQ')
                elif v=='cover':
                    pg.draw_rect(bbox,width=0,color=None,fill=(1.,))
                elif v in ('widget','widget-alongside','widget-outside','widget-third-gap'):
                    widget=fitz.Widget();widget.field_name='w1';widget.field_type=fitz.PDF_WIDGET_TYPE_TEXT
                    widget.rect=(bbox if v=='widget' else fitz.Rect(shift+7,200,shift+24,218) if v=='widget-outside' else fitz.Rect(x+1,y+35,x+9,y+45) if v=='widget-alongside' else fitz.Rect(413,280,415,285));widget.field_value='';widget.fill_color=[1,1,1];widget.border_width=0
                    pg.add_widget(widget)
                elif v=='annotation':
                    a=pg.add_rect_annot(bbox);a.set_colors(stroke=(1.,), fill=(1.,));a.set_border(width=0);a.set_flags(fitz.PDF_ANNOT_IS_PRINT);a.update()
                elif v.startswith('bar'):
                    frac,thickness=map(float,v[3:].split(':'))
                    z=y-size*frac
                    pg.draw_rect(fitz.Rect(x-.4,z-size*thickness/2,x+n+.4,z+size*thickness/2),width=0,color=None,fill=(1.,))
                else:raise ValueError(v)
        with patch.object(F,'_put',side_effect=put):
            F._grid(p,shift,['合成甲','合成乙'][i]);F._put(p,shift+372,328,'0',9,'helv')
    name=Path('sim.pdf')
    doc.save(name,deflate=True,garbage=4);doc.close();before=digest(name)
    with fitz.open(name) as d:
        bits=d[0].get_pixmap(matrix=fitz.Matrix(4,4),clip=rr[0],colorspace=fitz.csGRAY,annots=True).samples
    rows=all_page_rows(name,target_year=2026)
    target=rows[side]; sibling=rows[1-side]
    key={(355,121):'income_tax_withheld',(299,328):'basic_reference',(372,328):'income_adjustment'}[tgt]
    report=extract(name,page_number=side+1)
    s=f"{side}/{key} {v} ink(<220)={sum(x<220 for x in bits)} min={min(bits)}; v={report['fields'].get(key)} warn={'INVALID_MULTIFORM_'+key in report['warnings']} target={target['STATUS']},{target['REFERENCE_LIMIT']} sib={sibling['STATUS']},{sibling['REFERENCE_LIMIT']} unchanged={digest(name)==before}"
    print(s,flush=True)
    return target,sibling

if __name__=='__main__':
    for side in [0,1]:
        for col in [(355,121),(299,328),(372,328)]:
            controls=one('norm',side,col)
            for v in ['widget','widget-alongside','widget-outside','widget-third-gap']:
                got=one(v,side,col)
                assert got[1]==controls[1], ('sibling',v,side,col)
                if v=='widget':
                    assert (got[0]['STATUS'],got[0]['REFERENCE_LIMIT'])==('HOLD','')
                else:
                    assert got[0]==controls[0], (v,col,side,got[0]['STATUS'])
