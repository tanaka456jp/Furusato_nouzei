import sys, tempfile, hashlib,json
from pathlib import Path
import fitz,pypdfium2
sys.path.insert(0,sys.argv[1])
from withholding_reader import pdf_words,extract
from recipient_name import from_e03,decode
cases=("normal","split","right_neighbor","other_row_label","duplicate_heading","duplicate_label",
       "cross_right","cross_left","overlap","off_row","no_label","no_heading","far_other")
def build(path):
    doc=fitz.open()
    for case in cases:
        p=doc.new_page(width=595,height=842)
        def put(x,y,val,size=10,font="japan"):
            p.insert_text((x,y),val,fontsize=size,fontname=font)
        put(55,60,"令和8年分",12);put(245,62,"給与所得の源泉徴収票",11)
        if case!="no_heading":put(50,90,"支払を受ける者",8)
        if case=="duplicate_heading":put(350,90,"支払を受ける者",8)
        if case!="no_label":put(50,120,"氏名",8)
        if case=="duplicate_label":put(18,120,"氏名",8)
        put(77,120,"E03",7,"helv")
        if case=="split":put(110,120,"合成",10);put(152,120,"甲",10)
        else:put(155 if case=="cross_left" else 110,120,"合成甲",10)
        if case=="cross_right":put(310,120,"架空乙",12)
        if case=="cross_left":put(89,120,"別人",12)
        if case=="overlap":put(125,120,"架空乙",10)
        if case=="off_row":put(113,129,"別人",12)
        if case=="right_neighbor":put(330,120,"支払者",8)
        if case=="other_row_label":put(50,235,"氏名",8)
        if case=="far_other":put(110,280,"別人",10)
        for i,(tag,amount) in enumerate((("G04",3200000),("G05",2160000),("G06",1350000),
                                         ("G08",41300),("G26",310000),("G46",1040000))):
            put(50,150+i*25,tag,8,"helv");put(110,150+i*25,str(amount),12,"helv")
    doc.save(path);doc.close()
with tempfile.TemporaryDirectory(prefix="synthetic-E03-") as folder:
    f=Path(folder)/"fixture.pdf";build(f);before=hashlib.sha256(f.read_bytes()).hexdigest()
    doc=pypdfium2.PdfDocument(str(f));out={}
    for i,case in enumerate(cases):
        p=doc[i];tp=p.get_textpage();w=pdf_words(tp,p.get_bbox()[3])
        direct=from_e03(w);tp.close();p.close()
        r=extract(f,page_number=i+1,include_recipient_name=True)
        name=decode(r.get("recipient_name_hex",""))
        out[case]={"direct_name":direct,"name":name,"words":[[round(x,2) for x in item[:4]]+[item[4]] for item in w if item[1]<140],"amounts":r.get("fields"),"status":r.get("status"),"warnings":r.get("warnings")}
    doc.close();assert hashlib.sha256(f.read_bytes()).hexdigest()==before
    print(json.dumps(out,ensure_ascii=False,indent=2))
