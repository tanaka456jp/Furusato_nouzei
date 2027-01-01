import os,pathlib,sys,tempfile,csv,io,unittest.mock as m
sys.path.insert(0,sys.argv[1])
import batch_manual_edit as ed
from bulk_salary_only import pack_editor_source
def row(insurance):
  record={"year":2026,"format":"PDF_TEXT","warnings":[],"municipality_hint":{"class":"STANDARD"},"fields":{"salary_gross":7000000,"salary_reference":5200000,"social_insurance":insurance,"income_tax_withheld":284300}}
  s=io.StringIO(newline="");w=csv.DictWriter(s,fieldnames=ed.INPUT_COLUMNS,delimiter="\t",lineterminator="\n");w.writeheader();w.writerow({"PAGE":1,"RECIPIENT_NAME_HEX":"",**pack_editor_source(record,2026)});return s.getvalue().encode("ascii")
def status(p):
  if not p.exists():return "NO_OUTPUT"
  x=list(csv.DictReader(io.StringIO(p.read_text("ascii")),delimiter="\t"))[0];return (x["STATUS"],x["REFERENCE_LIMIT"],x["SOCIAL_INSURANCE"])
with tempfile.TemporaryDirectory() as t:
 root=pathlib.Path(t); source=root/"in";out=root/"out";peer=root/"peer"
 a,b=row(1000000),row(1100000); assert len(a)==len(b)
 source.write_bytes(a);peer.write_bytes(b)
 orig=pathlib.Path.open
 def swap(self,*args,**kwargs):
   if self==source: os.replace(peer,source)
   return orig(self,*args,**kwargs)
 with m.patch.object(pathlib.Path,"open",swap): ed.recalculate_file(source,out)
 print("BASE_PATH_OPEN_SWAP",status(out))
 out.unlink(); source.write_bytes(a)
 orig_sync=os.fsync
 def late(fd):
  orig_sync(fd);out.write_bytes(b"peer")
 try:
  with m.patch.object(os,"fsync",late):ed.recalculate_file(source,out)
  result="accepted"
 except Exception as e:result=f"{type(e).__name__}:{e}"
 print("BASE_LATE_OUTPUT",result,"peer retained",out.read_bytes()==b"peer")
