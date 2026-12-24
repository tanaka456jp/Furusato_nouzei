import sys, tempfile
from pathlib import Path
from unittest import mock
import fitz
from test_native_personal_relief import NativePersonalReliefMarks
from bulk_salary_only import all_page_rows
from withholding_reader import open_pdf,pdf_slip_slots
from two_up_withholding import detect
f=NativePersonalReliefMarks(); f.setUpClass()
def page(doc, sides, label, amount=None):
    p=doc.new_page(width=841.89,height=595.28)
    for i in sides:
        original=f._put
        def put(pg,x,y,txt,size=7,font="fixture-cjk"):
            if txt=="310000" and y==200 and amount is not None:txt=amount
            original(pg,x,y,txt,size,font)
        with mock.patch.object(f,"_put",side_effect=put):
            f._grid(p,418.1*i,label+("左" if i==0 else "右"))
    return p
def slots(p):
    with open_pdf(p) as doc:return pdf_slip_slots(doc)
out=[]
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/"fixture.pdf"
    for side in (0,1):
        for count in (1,2,3,5):
            with fitz.open() as doc:
                for i in range(count):page(doc,(0,1),"架空"+("一二三四五"[i]))
                page(doc,(side,),"最終架空",amount="310000")
                doc.save(p)
            sl=slots(p); rows=all_page_rows(p,2026)
            assert len(sl)==len(rows)==2*count+1 and sl[-1][1] is not None
            assert all(x["STATUS"]=="PROVISIONAL" and len(x)==55 for x in rows), [(x["STATUS"],x.get("REASON"),x.get("RECIPIENT_NAME_HEX"),len(x)) for x in rows]
            assert len(set([r["RECIPIENT_NAME_HEX"] for r in rows]))==2*count+1
            assert {k:v for k,v in rows[-1].items() if k not in ("PAGE","RECIPIENT_NAME_HEX")}=={k:v for k,v in rows[side].items() if k not in ("PAGE","RECIPIENT_NAME_HEX")}
            out.append("normal:"+str(side)+":"+str(count));p.unlink()
        for kind in ("zero_width_path","cross_white_path","opposite_small_text","opposite_white_text","opposite_invisible_text","rotation","annotation_occupied"):
            with fitz.open() as doc:
                page(doc,(0,1),"対照")
                q=page(doc,(side,),"異常")
                x=(1-side)*418.1+50
                if kind=="zero_width_path":q.draw_line((x,75),(x,80),width=0)
                if kind=="cross_white_path":q.draw_line((410,70),(430,70),color=(1,1,1),width=1)
                if kind=="opposite_small_text":q.insert_text((x,150),"9",fontsize=1)
                if kind=="opposite_white_text":q.insert_text((x,200),"B",fontsize=8,color=(1,1,1))
                if kind=="opposite_invisible_text":q.insert_text((x,200),"B",fontsize=8,render_mode=3)
                if kind=="rotation":q.set_rotation(180)
                if kind=="annotation_occupied":q.add_text_annot((418.1*side+40,100),"synthetic")
                doc.save(p)
            try:
                r=slots(p)
            except ValueError:out.append("hold:"+str(side)+":"+kind)
            else:
                if kind=="rotation":
                    # The rotated title may not be detectably qualified: old single path must fail calculation.
                    rows=all_page_rows(p,2026)
                    assert rows[-1]["STATUS"]=="HOLD" and rows[-1]["REFERENCE_LIMIT"]==""
                    out.append("legacy-hold:"+str(side)+":"+kind)
                else:raise AssertionError((side,kind,r))
            p.unlink()
print("\n".join(out));print("independent_pdf_cases",len(out))
# Additional occupied-side obscuration: allowed-width plain black strokes
# conceal the social insurance glyphs, so numeric output must still HOLD.
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"synthetic.pdf"
    for side in (0,1):
        with fitz.open() as doc:
            page(doc,(0,1),"対照")
            q=page(doc,(side,),"架空丙");shift=418.1*side
            for k in range(53):
                q.draw_line((shift+150,188+k*.25),(shift+183,188+k*.25),width=0.6)
            doc.save(p)
        rows=all_page_rows(p,2026)
        assert rows[-1]["STATUS"]=="HOLD" and rows[-1]["SOCIAL_INSURANCE"]=="" and rows[-1]["REFERENCE_LIMIT"]==""
        print("dense-occupied-strokes:HOLD",side)
        p.unlink()
# Mixed machine-field namespaces including high code numbers cannot fall
# through into either unrelated reader.
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"synthetic.pdf";n=0
    for side in (0,1):
        for code in ("G00","G49","G50","G72","G74","G99"):
            with fitz.open() as doc:
                page(doc,(0,1),"架空先")
                q=page(doc,(side,),"架空末")
                q.insert_text((418.1*side+25,250),code+" 7700000",fontsize=8)
                doc.save(p)
            try: slots(p)
            except ValueError as e: assert str(e)=="UNVERIFIED_TERMINAL_FIELD_LAYOUT",str(e)
            else: raise AssertionError((side,code))
            p.unlink();n+=1
    print("mixed-namespaces-held",n)
