"""Actual native synthetic physical glyph budget, no original material."""
from pathlib import Path
import fitz,pypdfium2,tempfile,json,sys,subprocess
root=Path(__file__).parent
with tempfile.TemporaryDirectory() as td:
 path=Path(td)/'synthetic.pdf'
 with fitz.open() as d:
    p=d.new_page(width=841.89,height=595.28)
    p.insert_text((255,85),"A"*270,fontsize=.5,fontname="helv")
    d.save(path)
 rows={}
 for lane in ('f','m'):
    r=subprocess.run([sys.executable,'-c',"""import sys;sys.path.insert(0,sys.argv[1]);import pypdfium2;from two_up_withholding import _name_edge_conflict;d=pypdfium2.PdfDocument(sys.argv[2]);p=d[0];t=p.get_textpage();print(t.count_chars(),_name_edge_conflict(t,p.get_height(),0))""",str(root/lane/'v3/tools'),str(path)],capture_output=True,text=True)
    assert r.returncode==0,r.stderr
    rows[lane]=r.stdout.strip()
    assert rows[lane]=='270 True',rows
(root/'CAP_RESULT.json').write_text(json.dumps(rows)+'\n')
print(rows)
