"""Independent synthetic paired PDF source/semantic tests. Run with selected PYTHONPATH."""
import argparse, tempfile, json, os, sys, time, subprocess
from unittest.mock import patch
from pathlib import Path
import fitz, pypdfium2
from bulk_salary_only import all_page_rows
from withholding_reader import extract
from test_native_personal_relief import NativePersonalReliefMarks
F=NativePersonalReliefMarks();F.setUpClass()
def singbase(p):
    F._put(p,50,25,"令和８年分 給与所得の源泉徴収票",11)
    for i,(k,v) in enumerate(zip(['G04','G05','G06','G08','G26','G46'],[1440000,700000,1040000,0,0,1040000])):
        F._put(p,50,50+25*i,k,11,"helv");F._put(p,110,50+25*i,str(v),11,'helv')
def pdf(mode,side,target,fx,val):
    doc=fitz.open()
    if mode=='single':
        for i in range(2):
            p=doc.new_page(width=595.28,height=841.89);singbase(p)
            place(p,'label','G20',50,225,target,fx,10) if side==i else place(p,'','','','','', '',0) 
            if side!=i: p.insert_text((50,225),'G20',fontsize=10);p.insert_text((110,225),'1',fontsize=10)
            elif val is not None: place(p,'digit',str(val),110,225,target,fx,10)
    else:
        p=doc.new_page(width=841.89,height=595.28)
        for i in (0,1):
            dx=418.1*i
            put=F._put
            money={'3200000':'1440000','2160000':'700000','1350000':'1040000','41300':'0','310000':'0'}
            def low(pg,x,y,text,size=7,font='fixture-cjk'):
                return put(pg,x,y,money.get(text,text),size,font)
            with patch.object(F,'_put',side_effect=low):
                F._grid(p,dx,'架空'+'甲乙'[i])
            if i!=side:p.insert_text((dx+313,169),'1',fontsize=8)
            elif val is not None: place(p,'digit',str(val),dx+313,169,target,fx,8)
            elif fx=='blank_mark':p.draw_line((dx+311.1,163.2),(dx+319.5,168),width=.5)
    bs=doc.tobytes(garbage=3,deflate=False);doc.close();return bs
def place(p,role,token,x,y,trg,fx,fs):
    if not token: return
    if role!=trg:fx='plain'
    b=fitz.Rect(x-.2,y-.88*fs,x+fitz.get_text_length(token,fontname='helv',fontsize=fs)+.3,y+.8)
    k={'fontsize':fs,'fontname':'helv'}
    if fx=='hide':k['render_mode']=3
    if fx=='clip':k['render_mode']=7
    if fx=='white':k['color']=(1,1,1)
    if fx=='alpha0':k['fill_opacity']=0
    if fx=='tiny':k['fontsize']=.5
    if fx=='flat':k['morph']=(fitz.Point(x,y),fitz.Matrix(1,.025))
    if fx=='narrow':k['morph']=(fitz.Point(x,y),fitz.Matrix(.02,1))
    def paint_form():
        with fitz.open() as mask:
            pg=mask.new_page(width=40,height=20);pg.draw_rect(pg.rect,color=None,fill=(1,1,1))
            p.show_pdf_page(b,mask,0,keep_proportion=False)
    if fx=='nested_before':paint_form()
    if fx=='nested_text':
        with fitz.open() as part:
            pg=part.new_page(width=60,height=30);pg.insert_text((2,18),token,**k)
            p.show_pdf_page(fitz.Rect(x-2,y-18,x+58,y+12),part,0,keep_proportion=False)
        return
    if fx=='before':p.draw_rect(b,fill=(1,1,1),color=None)
    p.insert_text((x,y),token,**k)
    if fx=='nested_after':paint_form()
    if fx=='annotation':
        a=p.add_rect_annot(b);a.set_colors(stroke=(1,1,1),fill=(1,1,1));a.set_border(width=1);a.update()
    if fx=='adj_mark':p.draw_line((b.x1+2,y-5),(b.x1+2,y-.1),width=.4)
    if fx=='cover':p.draw_rect(b,color=None,fill=(1,1,1))
    if fx=='partial':p.draw_rect(fitz.Rect(b.x0,b.y0,(b.x0+b.x1)/2,b.y1),color=None,fill=(1,1,1))
    if fx=='outside':p.draw_rect(fitz.Rect(b.x1+2,b.y0,b.x1+4,b.y1),color=None,fill=(1,1,1))
def run(mode,side,target,fx,val):
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'SYNTHETIC.pdf';f.write_bytes(pdf(mode,side,target,fx,val))
        rows=all_page_rows(f,2026)
        assert len(rows)==2,[len(rows),mode,side,target,fx]
        return [(r.get('PAGE'),r.get('STATUS'),r.get('REASON'),r.get('REFERENCE_LIMIT'),r.get('FILING_LIMIT')) for r in rows]
def study(args):
    out=[]; fail=[]; modes=('single','two') if args.mode=='both' else (args.mode,)
    for mode in modes:
        for side in (0,1):
            controls={}
            for val in (0,1,None):
                controls[val]=run(mode,side,'digit','plain',val)
            for trg in (('label','digit') if mode=='single' else ('digit',)):
                for fx in args.kinds.split(','):
                    val='01' if fx=='leading' else 1 if fx not in ('blank','zero','blank_mark') else 0 if fx=='zero' else None
                    if trg=='label' and fx in ('blank','zero'):continue
                    rows=run(mode,side,trg,fx,val); r=rows[side]
                    safe=fx in ('plain','before','nested_before','outside','blank','zero','leading')
                    ok=(r==controls.get(val,controls[1])[side] and r[1]=='PROVISIONAL') if safe else (r[1]=='HOLD' and r[3] in ('',None) and r[4] in ('',None))
                    sibling=rows[1-side]==controls.get(val,controls[1])[1-side] and rows[1-side][1]=='PROVISIONAL'
                    case=dict(mode=mode,side=side,target=trg,effect=fx,rows=rows,ok=bool(ok and sibling),sibling_ok=sibling)
                    out.append(case)
                    if not case['ok']:fail.append((mode,side,trg,fx,r,sibling))
                    Path(args.out).write_text(json.dumps(out,ensure_ascii=False,indent=1))
            print(mode,side,'cases',len(out),'failed',len(fail),flush=True)
    print('FAIL',fail,flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('out');a.add_argument('--mode',default='both');a.add_argument('--kinds',default='plain,zero,blank,hide,clip,white,alpha0,tiny,flat,narrow,before,cover,partial,outside');study(a.parse_args())
