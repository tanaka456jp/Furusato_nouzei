"""Isolated synthetic proof. No product patch or private inputs."""
import json
import hashlib
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
import pypdfium2 as pdf
import pypdfium2.raw as raw
import fitz

ROOT=Path(__file__).resolve().parent
if len(sys.argv) != 2:
    raise SystemExit('usage: python visual_probe.py PATH_TO_FIXED_REPOSITORY_ROOT')
sys.path.insert(0,str(Path(sys.argv[1]).resolve()/'tools'))
from withholding_reader import pdf_words, _NATIVE_VALUE_SPAN, _next_native_code_on_row
from two_up_withholding import _has_relief_graphics

cases = {
    'optional-blank': 'blank',
    'ordinary-zero': 'zero',
    'ordinary-one': 'one', # textual guard catches independently
    'vector-one': 'vector',
    'vector-one-over-hidden-zero': 'vector_hidden',
    'vector-one-over-whitezero': 'vector_white',
    'raster-one': 'raster',
    'raster-over-hidden-zero': 'raster_hidden',
    'raster-adjacent': 'outside_image',
    'logo-outside': 'outside_logo',
    'logo-inside': 'inside_logo',
    'long-rule-through-cell': 'long_rule',
    'global-vertical-rule': 'long_vertical',
    'short-cell-separator-stroke': 'bar',
    'vertical-glyph-one-exactly-same-stroke': 'bar',
    'thin-dash-in-cell': 'dash',
    'small-unfilled-outline': 'small_box',
    'long-outline': 'big_box',
    'prior-row-vector': 'above',
    'near-other-row-vector': 'above_near',
    'vector-behind-same-row-G74': 'neighbor',
    'vector-inside-before-same-row-G74': 'left_neighbor',
    'image-behind-same-row-G74': 'neighbor_image',
    'vector-crosses-next-cell-boundary': 'cross_neighbor',
    'annotation-in-cell': 'annotation',
    'full-page-raster-background': 'full_background',
    'form-object-containing-outside-art': 'form_outside',

}

def make_pdf(path):
    with fitz.open() as bit:
        bp=bit.new_page(width=24,height=18)
        bp.insert_text((3,14),'1',fontsize=12)
        image=bp.get_pixmap().tobytes('png')
    with fitz.open() as doc:
        for c,kind in cases.items():
            pg=doc.new_page(width=595,height=842)
            pg.insert_text((40,245),'G73',fontsize=10)
            if kind=='zero': pg.insert_text((100,245),'0',fontsize=10)
            if kind=='one': pg.insert_text((100,245),'1',fontsize=10)
            if kind.endswith('hidden'): pg.insert_text((100,245),'0',fontsize=10,render_mode=3)
            if kind.endswith('white'): pg.insert_text((100,245),'0',fontsize=10,color=(1,1,1))
            if kind.startswith('vector'):
                pg.draw_polyline([(100,236),(105,232),(105,245)],color=(0,0,0),width=1.5)
            if kind.startswith('raster'):
                pg.insert_image(fitz.Rect(97,226,125,248),stream=image)
            if kind=='outside_image': pg.insert_image(fitz.Rect(280,226,308,248),stream=image)
            if kind=='outside_logo': pg.draw_circle((310,240),4,color=(0,0,0),fill=(0,0,0))
            if kind=='inside_logo': pg.draw_circle((104,240),4,color=(0,0,0),fill=(0,0,0))
            if kind=='bar': pg.draw_line((105,232),(105,245),color=(0,0,0),width=.6)
            if kind=='dash': pg.draw_line((100,240),(110,240),color=(0,0,0),width=.6)
            if kind=='long_rule': pg.draw_line((40,241),(500,241),color=(0,0,0),width=.6)
            if kind=='long_vertical': pg.draw_line((103,170),(103,315),color=(0,0,0),width=.6)
            if kind=='small_box': pg.draw_rect((95,233,114,246),color=(0,0,0),width=.6)
            if kind=='big_box': pg.draw_rect((35,220,208,257),color=(0,0,0),width=.6)
            if kind=='above': pg.draw_polyline([(100,219),(105,215),(105,228)],color=(0,0,0),width=1)
            if kind=='above_near': pg.draw_polyline([(100,226),(105,222),(105,235)],color=(0,0,0),width=1)
            if kind.endswith('neighbor') or kind in ('neighbor_image','cross_neighbor'):
                pg.insert_text((119,245),'G74',fontsize=10)
            if kind=='neighbor':
                pg.draw_polyline([(148,236),(153,232),(153,245)],color=(0,0,0),width=1.5)
            if kind=='left_neighbor':
                pg.draw_polyline([(100,236),(105,232),(105,245)],color=(0,0,0),width=1.5)
            if kind=='neighbor_image': pg.insert_image(fitz.Rect(149,226,173,248),stream=image)
            if kind=='cross_neighbor':
                pg.draw_polyline([(116,236),(123,232),(123,245)],color=(0,0,0),width=1.5)
            if kind=='full_background':
                with fitz.open() as bg:
                    g=bg.new_page(width=595,height=842)
                    g.draw_line((25,170),(25,315),color=(0,0,0),width=.6)
                    g.draw_line((200,220),(510,220),color=(0,0,0),width=.6)
                    bgimage=g.get_pixmap().tobytes('png')
                    pg.insert_image(fitz.Rect(0,0,595,842),stream=bgimage,overlay=False)
            if kind=='form_outside':
                # Form container overlaps the entire lane, but actual ink does not.
                with fitz.open() as bg:
                    g=bg.new_page(width=595,height=842)
                    g.draw_circle((310,241),2,color=(0,0,0),fill=(0,0,0))
                    pg.show_pdf_page(pg.rect,bg,0,overlay=False)
            if kind=='annotation':
                a=pg.add_rect_annot((98,233,115,247)); a.set_colors(stroke=(0,0,0)); a.update()
        doc.save(path)

def intersects(a,b):
    return min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1])

def raw_observation(page, region):
    top=page.get_bbox()[3]
    objects=[]
    for o in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH,raw.FPDF_PAGEOBJ_IMAGE,raw.FPDF_PAGEOBJ_FORM],max_depth=1):
        l,b,r,t=o.get_bounds(); bbox=[l,top-t,r,top-b]
        if intersects(bbox,region):
            objects.append([int(o.type),[round(x,3) for x in bbox]])
    return objects

with TemporaryDirectory(dir=ROOT) as t:
    path=Path(t)/'synthetic.pdf'; make_pdf(path)
    out={}
    with pdf.PdfDocument(path) as doc:
        for i,(case,kind) in enumerate(cases.items()):
            with closing(doc[i]) as page:
                with closing(page.get_textpage()) as tp:
                    top=page.get_bbox()[3]; words=pdf_words(tp,top)
                    code=next(w for w in words if w[4]=='G73')
                    right=min([code[2]+_NATIVE_VALUE_SPAN]+[w[0] for w in words if w[4]=='G74' and _next_native_code_on_row(code,w)])
                    narrow=(code[2]+1,code[1],right,code[3])
                    wide=(code[2]+1,code[1]-9,right,code[3]+9)
                    r={'native_words':[w[4] for w in words],
                        'narrow_box':narrow,'wide_box':wide,
                        'existing_graphics_narrow':_has_relief_graphics(page,top,[narrow]),
                        'existing_graphics_wide':_has_relief_graphics(page,top,[wide]),
                        'all_overlap_narrow':raw_observation(page,narrow),
                        'all_overlap_wide':raw_observation(page,wide),
                        'annotations':raw.FPDFPage_GetAnnotCount(page)}
                    out[case]=r
        assert out['short-cell-separator-stroke']==out['vertical-glyph-one-exactly-same-stroke']
        # The same vector object can be a ruler or a printed numeral. The
        # pixels themselves also identify neither intention.
        same_render=[]
        for k in ('short-cell-separator-stroke','vertical-glyph-one-exactly-same-stroke'):
            with closing(doc[list(cases).index(k)]) as p:
                with closing(p.render(scale=2)) as bmp:
                    same_render.append(hashlib.sha256(bmp.to_pil().tobytes()).hexdigest())
        assert same_render[0]==same_render[1]
        print('Identical raster SHA256:',same_render[0])
    print('case | current helper narrow/wide | raw overlap narrow/wide | annotations')
    for k,r in out.items():
        print(k, r['existing_graphics_narrow'],r['existing_graphics_wide'],len(r['all_overlap_narrow']),len(r['all_overlap_wide']),r['annotations'])
    (ROOT/'visual_result.json').write_text(json.dumps(out,indent=2,ensure_ascii=False))
