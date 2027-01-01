"""Local synthetic before/after OOXML and Japanese font proxy; no native Excel."""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import math
import sys
from xml.etree import ElementTree as ET
from PIL import ImageFont
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"regression/tools"))
from test_batch_editor_trial_header import construct_editor, CAPTION
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
before_width='''        editor.column_dimensions[letter].width = (
            25 if idx == 1 else 14 if idx in (2, 3, 4) else 18)'''
after_width='''        # AI is the only optional trial-donation input. Its long wrapped
        # header explains both the thousand-yen unit and the blank fallback;
        # retain the existing compact header/frozen columns and widen just AI.
        editor.column_dimensions[letter].width = (
            40 if letter == "AI" else 25 if idx == 1 else 14 if idx in (2, 3, 4) else 18)'''
ns={"s":"http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
def normalized_xml(name,data):
    node=ET.fromstring(data)
    if name=="docProps/core.xml":
        for child in node:
            if child.tag.endswith("}created") or child.tag.endswith("}modified"):
                child.text="SYNTHETIC_TIME"
    return ET.tostring(node)
for branch,old_sha,new_sha,pane in [
    ("dedicated","b397c02f05467aff6b6736f3383a6e6fd1480d5d","68f07f98f0fc1e66de626ef3dc283431d48d8d81","D6"),
    ("formal","7810c4501db8b43723ee6c0cb364aa85ba426a94","990e4ba6ea7ef280918a4da5c190c31805c6c871","D6"),
    ("pr9","d334b686c3efe0d80469eb1bec09028fa62964ca","58ebe85a71950387a00fc300fc4f9637343b05f2","H6")]:
    paths=[ROOT/tree/branch/"tools/build_workbook.py" for tree in ("base","candidate")]
    old,new=[p.read_bytes() for p in paths]
    assert [blob(old),blob(new)]==[old_sha,new_sha]
    assert new.count(after_width.encode())==1 and new.replace(after_width.encode(),before_width.encode())==old
    files=[]
    for stage,p in zip(("before","after"),paths):
        book,sheet=construct_editor(p)
        trial=(None,2000,17000,1_000_000_000)
        for row in range(6,106):
            sheet[f"A{row}"]="架空表示専用"
            sheet[f"B{row}"]=row-5
            sheet[f"C{row}"]=2026
            sheet[f"AI{row}"]=trial[(row-6)%4]
        book.active["A1"]="表示確認用（合成）"
        book.active["B1"]="='一括入力修正'!AI7"
        file=ROOT/"evidence"/f"{branch}-{stage}.xlsx"
        book.save(file);book.close();files.append(file)
    with ZipFile(files[0]) as a,ZipFile(files[1]) as b:
        assert a.namelist()==b.namelist()
        changed=[]
        for name in a.namelist():
            before,after=a.read(name),b.read(name)
            if name=="xl/worksheets/sheet2.xml":
                aa,bb=ET.fromstring(before),ET.fromstring(after)
                c0=aa.findall(".//s:col[@min='35'][@max='35']",ns)
                c1=bb.findall(".//s:col[@min='35'][@max='35']",ns)
                assert len(c0)==len(c1)==1 and c0[0].attrib["width"]=="18" and c1[0].attrib["width"]=="40"
                c0[0].set("width","40")
                assert ET.tostring(aa)==ET.tostring(bb)
                changed.append(name+":"+str(c1[0].attrib))
            else:
                assert (before==after or (name=="docProps/core.xml" and normalized_xml(name,before)==normalized_xml(name,after))),name
    a,b=[load_workbook(p,data_only=False) for p in files]
    s0,s1=[w["一括入力修正"] for w in (a,b)]
    assert s0.freeze_panes==s1.freeze_panes==pane and s0.auto_filter.ref==s1.auto_filter.ref=="A5:AI105"
    assert s0["AI5"].value==s1["AI5"].value==CAPTION
    pairs=0
    for row in range(1,106):
        for col in range(1,36):
            c0,c1=s0.cell(row,col),s1.cell(row,col)
            assert (c0.value,c0.style_id,c0.data_type,c0.number_format,c0.protection.locked)==(c1.value,c1.style_id,c1.data_type,c1.number_format,c1.protection.locked)
            pairs+=1
    a.close();b.close()
    print(branch,"actual exact editor block synthetic XLSX saved/reloaded; OOXML only",changed,"cell pairs",pairs,"frozen",pane)
font_path="/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
def wrapping(font,text,width):
    # Japanese character break proxy; actual Office renderer/kinsoku and
    # actual Yu Gothic/Normal-width metrics are not available.
    lines=[""]
    for c in text:
        if lines[-1] and font.getlength(lines[-1]+c)>width:
            lines.append(c)
        else:lines[-1]+=c
    return lines
old_clip=new_clip=0
cases=[]
for dpi in (96,120,144):
    for zoom in (0.8,1.0):
        font=ImageFont.truetype(font_path,round(9*dpi/72*zoom),index=0)
        asc,desc=font.getmetrics()
        for mdw in (6,7,8):
            h=44*dpi/72*zoom
            results=[]
            for width in (18,40):
                # Excel character width * assumed maximum digit width; reserve
                # the filter icon conservatively against physical DPI (not zoom).
                avail=math.floor((mdw*width)*dpi/96*zoom-17*dpi/96)
                lines=wrapping(font,CAPTION,avail)
                needed=len(lines)*(asc+desc)+4*dpi/96
                results.append((avail,len(lines),round(needed,2),needed>h))
            old_clip+=results[0][3];new_clip+=results[1][3]
            cases.append((dpi,zoom,mdw,round(h,2),*results))
            print("FONT_PROXY",cases[-1])
assert old_clip>0 and new_clip==0
# Only compare approximate span; actual screen, Excel ribbon, zoom, Normal font
# and horizontal scroll are not measured or certified.
for pane,cols in [("D6",[25,14,14]),("H6",[25,14,14,14,18])]:
    vals=[round((sum(w*mdw+5 for w in cols+[40]))*1.5*.8,1) for mdw in (6,7,8)]
    print("MODELED_FROZEN_PLUS_AI_PX",pane,vals)
print("FONT",font.getname(),"cases",len(cases),"old clip",old_clip,"new clip",new_clip,
      "width only; actual Windows/Excel/PDF/1366x768@150% NOT_RUN")
