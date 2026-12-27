from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from io import BytesIO
from unittest.mock import patch
import fitz, math
import test_two_up_native_partial_mask as T
from test_native_personal_relief import NativePersonalReliefMarks
from pypdfium2 import raw
fb=FontBuilder(1000,isTTF=True)
fb.setupGlyphOrder(['.notdef','zero']);fb.setupCharacterMap({48:'zero'})
p=TTGlyphPen(None)
for x0,y0,x1,y1 in [(50,625,500,700),(50,0,500,75),(50,0,130,235),(420,0,500,235),(50,455,130,700),(420,455,500,700)]:
    p.moveTo((x0,y0));p.lineTo((x1,y0));p.lineTo((x1,y1));p.lineTo((x0,y1));p.closePath()
fb.setupGlyf({'.notdef':TTGlyphPen(None).glyph(),'zero':p.glyph()})
fb.setupHorizontalMetrics({'.notdef':(556,0),'zero':(556,50)})
fb.setupHorizontalHeader(ascent=800,descent=-200)
fb.setupNameTable({'familyName':'SyntheticPanel','styleName':'Regular','psName':'SyntheticPanel','fullName':'SyntheticPanel'})
fb.setupOS2();fb.setupPost();fb.setupMaxp();b=BytesIO();fb.save(b)
T.TwoUpPartialMask.setUpClass();m=T.TwoUpPartialMask()
orig=NativePersonalReliefMarks._put
for side in (0,1):
    for style in ('intrinsic','through-gap','hollow-box'):
        def draw(page,x,y,s,size=7,font='fixture-cjk'):
            if (x,y)!=(372+418.1*side,328) or s!='0':
                return orig(page,x,y,s,size,font)
            page.insert_font(fontname='FixturePanel',fontbuffer=b.getvalue())
            page.insert_text((x,y),'0',fontname='FixturePanel',fontsize=size)
            if style=='through-gap':
                page.draw_rect(fitz.Rect(x-1,y-size*.41,x+size*.65,y-size*.285),color=None,fill=(1,),width=0)
            elif style=='hollow-box':
                page.draw_rect(fitz.Rect(x-2,y-size*.72,x+size*.72,y+.8),color=(.22,),fill=None,width=.12)
        with patch.object(NativePersonalReliefMarks,'_put',new=staticmethod(draw)):
            ink,src,rows=m.probe(side,'income_adjustment','bare')
        print(side,style,ink,src['fields'].get('income_adjustment'),rows[side]['STATUS'],rows[side]['REFERENCE_LIMIT'],rows[1-side]['REFERENCE_LIMIT'])
        assert src['fields'].get('income_adjustment')==0 and rows[side]['REFERENCE_LIMIT']==34000 and rows[1-side]['REFERENCE_LIMIT']==34000
