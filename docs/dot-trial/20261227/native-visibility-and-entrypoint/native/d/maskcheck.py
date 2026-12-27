import fitz
for text,size in [('41300',11),('1040000',9)]:
 def make(s,amount):
    d=fitz.open(); p=d.new_page(width=841.89,height=595.28)
    p.insert_text((355,121),s,fontname='helv',fontsize=size)
    if amount:
        ref=p.get_contents()[-1];st=d.xref_stream(ref)
        old=b'[<'+s.encode().hex().encode()+b'>]TJ';new=b'[<'+s[:-1].encode().hex().encode()+b'> '+str(amount).encode()+b' <'+s[-1:].encode().hex().encode()+b'>]TJ'
        d.update_stream(ref,st.replace(old,new))
    with fitz.open(stream=d.tobytes(),filetype='pdf') as dc:
        a=dc[0]; b=a.get_pixmap(matrix=fitz.Matrix(4,4),clip=fitz.Rect(354,108,406,124),colorspace=fitz.csGRAY).samples
        g=[c for block in a.get_text('rawdict')['blocks'] for l in block['lines'] for sp in l['spans'] for c in sp['chars']]
        return b,g
 base,_=make(text,0);short,_=make(text[:-1],0)
 for k in (375,485,550,556):
    b,chars=make(text,k)
    def met(x):
        q={i for i,v in enumerate(b) if v<200};r={i for i,v in enumerate(x) if v<200};return round(len(q&r)/len(q|r),4)
    print(text,k,'IoU shorter vs full',met(short),met(base),'last origins',[(c['c'],c['origin']) for c in chars[-2:]])
