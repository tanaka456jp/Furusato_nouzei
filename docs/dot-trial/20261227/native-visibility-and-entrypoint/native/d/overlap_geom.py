import fitz,pypdfium2 as pf
for adjustment in (0,230,375,485,550,556):
    d=fitz.open();p=d.new_page(width=841.89,height=595.28);p.insert_text((355,121),'41300',fontname='helv',fontsize=11);ref=p.get_contents()[-1];s=d.xref_stream(ref);d.update_stream(ref,s.replace(b'[<3431333030>]TJ',b'[<34313330> '+str(adjustment).encode()+b' <30>]TJ'))
    with pf.PdfDocument(d.tobytes()) as pd:
        pg=pd[0];tp=pg.get_textpage();digits=[tp.get_charbox(i) for i in range(tp.count_chars())];a,b=digits[-2:];frac=(min(a[2],b[2])-max(a[0],b[0]))/min(a[2]-a[0],b[2]-b[0]);print(adjustment,tp.get_text_bounded().strip(),len(digits), round(frac,3),flush=True)
        tp.close();pg.close()
