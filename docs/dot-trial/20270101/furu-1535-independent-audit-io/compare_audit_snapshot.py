"""Physical PDF mutations at real reader boundaries; no source amounts in evidence."""
import contextlib,io,os,sys,tempfile,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,sys.argv[1])
import audit_withholding_reconciliation as audit
import withholding_reader as reader
from test_audit_withholding_snapshot import AuditSnapshot
import fitz

result={}
for mode in ("stable","replace_after_count","replace_after_first","rewrite_after_first","remove_after_count"):
    for original,replacement in (((0,1000),(0,0)),((0,0),(0,1000)),((0,1000,1000),(0,0,0)),((0,0,0),(0,1000,1000))):
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/"source.pdf"; other=Path(td)/"peer.pdf"
            obj=AuditSnapshot();obj.fitz=fitz
            source.write_bytes(obj.document(original));peer=obj.document(replacement)
            c0,e0=reader.pdf_page_count,reader.extract
            reads=0
            def mutate():
                if mode=="remove_after_count":source.unlink()
                elif mode=="rewrite_after_first":source.write_bytes(peer)
                elif mode!="stable":
                    other.write_bytes(peer);os.replace(other,source)
            def count(*a,**kw):
                n=c0(*a,**kw)
                if mode.endswith("after_count"):mutate()
                return n
            def extract(*a,**kw):
                global reads
                reads+=1
                r=e0(*a,**kw)
                if reads==1 and mode.endswith("after_first"):mutate()
                return r
            expected=f"SUMMARY={len(original)} MATCH={original.count(0)} NOT_COMPARABLE=0 MISMATCH={sum(t!=0 for t in original)}"
            out=io.StringIO()
            try:
                with patch.object(reader,"pdf_page_count",side_effect=count),patch.object(reader,"extract",side_effect=extract),patch.object(sys,"argv",["audit","--input",str(source),"--all-pages"]),contextlib.redirect_stdout(out):
                    code=audit.main()
                outcome="EXACT_ORIGINAL" if expected in out.getvalue() and code==int(any(original)) else "WRONG_RESULT"
                if outcome=="WRONG_RESULT" and code==0 and any(original):outcome="FALSE_MATCH"
                if outcome=="WRONG_RESULT" and code==1 and not any(original):outcome="FALSE_MISMATCH"
            except Exception as exc:
                outcome="EXCEPTION_"+type(exc).__name__
            k=f"{mode}:{len(original)}:{int(any(original))}"
            result[k]=outcome
print(json.dumps(result,indent=2,sort_keys=True))
