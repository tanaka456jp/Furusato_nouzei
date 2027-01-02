from pathlib import Path
import csv,json,subprocess,sys,tempfile
root=Path(__file__).parent
cases=("right_truncated","left_truncated","right_straddle","left_straddle","normal","normal_split","normal_right","normal_left","separate_outside","missing_name")
sys.path.insert(0,str(root/'f/base/tools'))
from test_native_personal_relief import NativePersonalReliefMarks
from unittest.mock import patch
import fitz
f=NativePersonalReliefMarks()
f.setUpClass()
def sheet(doc,kind,side,sides=(0,1),size=11):
    page=doc.new_page(width=841.89,height=595.28)
    orig=f._put
    for slot in sides:
        var="合成甲乙" if slot==0 else "合成丙丁"
        def put(pg,x,y,text,fs=7,font="fixture-cjk"):
            if slot!=side or text!=var or y!=89:
                return orig(pg,x,y,text,fs,font)
            shift=slot*418.1
            def at(x,t,fs=size):orig(pg,shift+x,89,t,fs,"fixture-cjk")
            if kind=="right_truncated":at(405-size*1.7,"合成架") # two selected centres and omitted end
            elif kind=="left_truncated":at(252-size*1.65,"架空甲乙")
            elif kind=="right_straddle":at(405-size*.85,"合")
            elif kind=="left_straddle":at(252-size*.15,"合")
            elif kind=="normal_split":
                at(260,"合成");at(260+size*2+5,"甲乙")
            elif kind=="normal_right":at(405-size*4-2,"合成甲乙")
            elif kind=="normal_left":at(254,"合成甲乙")
            elif kind=="separate_outside":
                at(260,"合成甲乙"); at(245,"注",5);at(409,"注",5)
            elif kind=="missing_name":return
            else:at(260,var)
        with patch.object(f,"_put",side_effect=put):
            f._grid(page,slot*418.1,var)
    return page
worker=r'''
from pathlib import Path
import sys,json
sys.path.insert(0,sys.argv[1])
from withholding_reader import extract,pdf_content, pdf_page_count
from bulk_salary_only import all_page_rows
from recipient_name import decode
result=[]
for p in sorted(Path(sys.argv[2]).glob("*.pdf")):
    try:
        n=pdf_page_count(p)
        rows=all_page_rows(p,2026)
        raw=[extract(p,i+1,include_recipient_name=True) for i in range(n)]
        names=[decode(x.get("recipient_name_hex","")) for x in raw]
        result.append((p.name,n,raw,rows,names))
    except Exception as exc:
        result.append((p.name,"exception",type(exc).__name__,str(exc),[]))
print(json.dumps(result,ensure_ascii=False))
'''
def run(tools,paths):
    r=subprocess.run([sys.executable,'-c',worker,str(tools),str(paths)],capture_output=True,text=True)
    if r.returncode:raise RuntimeError(r.stderr)
    return {row[0]:row[1:] for row in json.loads(r.stdout)}
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    for size in (7,10,11):
        for side in (0,1):
            for kind in cases:
                with fitz.open() as d:
                    sheet(d,kind,side,size=size)
                    d.save(p/f'{kind}-{side}-{size}.pdf')
    for lane in ('f','m'):
        a=run(root/lane/'base/tools',p)
        b=run(root/lane/'v3'/'tools',p)
        for key in a:
            print(lane,key,a[key][0],a[key][-1],b[key][-1], (list(x['STATUS'] for x in a[key][2]) if a[key][0]!='exception' else a[key][1:3]), (list(x['STATUS'] for x in b[key][2]) if b[key][0]!='exception' else None))
        (root/f'{lane}_v3_raw.json').write_text(json.dumps({"old":a,"new":b},ensure_ascii=False,indent=1))
