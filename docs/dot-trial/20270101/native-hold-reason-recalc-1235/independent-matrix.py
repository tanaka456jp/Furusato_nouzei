"""Independent synthetic TSV through real CLI. No PDFs or customer data."""
from pathlib import Path
import csv,copy,subprocess,sys,json,hashlib,tempfile,itertools,os
role=sys.argv[1]
folder=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(folder))
from bulk_salary_only import pack_editor_source,NATIVE_REVIEW_REASONS,ALLOWED_SOURCE_WARNINGS
from batch_manual_edit import INPUT_COLUMNS,REPORT_COLUMNS
from recipient_name import encode
root=Path(__file__).resolve().parent
BASELINE=role.endswith("base")
def sha(p):
 b=Path(p).read_bytes();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

def record(warnings=(),fmt="PDF_TEXT",year=2026):
 return {"year":year,"format":fmt,"warnings":list(warnings),"municipality_hint":{"class":"STANDARD"},
         "fields":{"salary_gross":7_000_000,"salary_reference":5_200_000,"social_insurance":1_000_000,"income_tax_withheld":284300}}
rows=[];labels=[]
def add(name,warnings=(),fmt="PDF_TEXT",year=2026,target=2026,change=None):
 x={"PAGE":len(rows)+1,"RECIPIENT_NAME_HEX":encode("架空資料甲" if len(rows)%2 else "架空資料乙"),
    **pack_editor_source(record(warnings,fmt,year),target)}
 if change: x.update(change)
 labels.append(name);rows.append(x)

add("normal-first")
for key in NATIVE_REVIEW_REASONS:
 add("single:"+key,(key,))
 add("selected:"+key,(key,"MULTIPAGE_SELECTED_PAGE_REVIEW","INCOMPLETE_OR_UNVERIFIED"),"PDF_PAGE_SELECTED")
g26="UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW";g26b="UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED"
g46="INVALID_LABELLED_basic_reference";g47="INVALID_MULTIFORM_income_adjustment"
for n,ws in (("same-category",[g26,g26b]),("duplicated",[g26,g26]),("different-category",[g26,g47]),
             ("different-reversed",[g47,g26]),("unknown-mixed",[g46,"UNSUPPORTED_NOT_A_REAL_READER_CODE"]),
             ("unknown-neutral",[g26,"UNKNOWN_METADATA_TOKEN"]),("unknown-only",["UNSUPPORTED_NOT_A_REAL_READER_CODE"]),
             ("unknown-lookalike",["PDF_G26_INCLUDED_REVIEW"]),("overflow",[f"UNSUPPORTED_FAKE_{i}_"+"Q"*20 for i in range(12)]),
             ("allowed-only",["MULTIPAGE_SELECTED_PAGE_REVIEW","INCOMPLETE_OR_UNVERIFIED"])):
 add(n,ws)
add("structured-known",[g26],"STRUCTURED_JSON")
add("selected-unknown",["INVALID_FUTURE_TOKEN"],"PDF_PAGE_SELECTED")

add("new-target-before-source-known",[g26],target=2025)
add("new-target-before-source-clear",[],target=2025)
add("salary-mismatch-priority",[g26],change={"EDIT_SALARY_REFERENCE":1})
add("missing-gross-priority",[g46],change={"EDIT_SALARY_GROSS":""})
add("missing-source-tax-priority",[g47],change={"EDIT_INCOME_TAX_WITHHELD":""})
add("only-g26-missing",[g26],change={"EDIT_SOCIAL_INSURANCE":""})
add("g26-missing-plus-unknown",[g26,"UNSUPPORTED_NOT_A_REAL_READER_CODE"],change={"EDIT_SOCIAL_INSURANCE":""})
add("g26-g46-missing",[g26,g46],change={"EDIT_SOCIAL_INSURANCE":""})
add("g26-with-gross-missing",[g26],change={"EDIT_SOCIAL_INSURANCE":"","EDIT_SALARY_GROSS":""})
add("missing-social-no-warning",[],change={"EDIT_SOCIAL_INSURANCE":""})
add("g26-missing-structured",[g26],"STRUCTURED_JSON",change={"EDIT_SOCIAL_INSURANCE":""})
add("normal-last")
assert len(labels)==len(set(labels))
def execute(group,expect_fail=False):
 with tempfile.TemporaryDirectory(prefix="furu-editor-ui-e-") as td:
  source=Path(td)/"input.tsv";dst=Path(td)/"output.tsv"
  with source.open("w",encoding="ascii",newline="") as stream:
   writer=csv.DictWriter(stream,fieldnames=INPUT_COLUMNS,delimiter="\t",lineterminator="\n")
   writer.writeheader();writer.writerows(group)
  prior=source.read_bytes()
  p=subprocess.run([sys.executable,str(folder/"withholding_reader.py"),"--input",str(source),"--output",str(dst),"--batch-recalculate"],
                   cwd=folder,env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1"),capture_output=True,text=True)
  assert source.read_bytes()==prior
  if expect_fail:assert p.returncode!=0 and not dst.exists(),(p.returncode,p.stdout,p.stderr);return p.stdout.strip(),p.stderr.strip()
  if p.returncode!=0:
   from batch_manual_edit import recalculate_file
   try:recalculate_file(source,Path(td)/"debug.tsv")
   except Exception as ex:raise AssertionError((p.returncode,p.stdout,p.stderr,type(ex).__name__,str(ex))) from ex
   raise AssertionError((p.returncode,p.stdout,p.stderr))
  assert "BATCH_RECALCULATED_PROVISIONAL" in p.stdout
  with dst.open(encoding="ascii",newline="") as stream:return list(csv.DictReader(stream,delimiter="\t"))
results=[]
# Bound batch size independently and mix clean controls in the same CLI.
for start in range(0,len(rows),45):
 batch=rows[start:start+45]
 # Physical PAGE is constrained by editor. Rebase only the batch-local row index.
 batch=[dict(row,PAGE=i) for i,row in enumerate(batch,1)]
 entries=execute(batch)
 assert len(entries)==len(batch)
 repeated=execute([{k:r[k] for k in INPUT_COLUMNS} for r in entries])
 assert entries==repeated,[(labels[start+i],x.get("REASON"),y.get("REASON")) for i,(x,y) in enumerate(zip(entries,repeated)) if x!=y]
 for offset,out in enumerate(entries):
  name=labels[start+offset]
  if name.startswith("normal"):
   assert out["STATUS"]=="PROVISIONAL" and out["REFERENCE_LIMIT"],(name,out)
  elif out["STATUS"]=="HOLD":
   assert not any(out.get(k) for k in ("REFERENCE_LIMIT","FILING_LIMIT","FILING_TRIAL_DONATION","FILING_TRIAL_BURDEN")),name
  results.append({"name":name,"input":batch[offset],"output":out})
# File-level invalid source warning syntax/unknown case must not create output.
invalid=[dict(rows[0],PAGE=1,EDIT_WARNINGS="UNSUPPORTED_INVALID!"),dict(rows[0],PAGE=1,EDIT_WARNINGS="unsupported_bad"),dict(rows[0],PAGE=1,EDIT_SOURCE_YEAR="")]
failures=[execute([entry],True) for entry in invalid]
payload={"role":role,"hash":sha(folder/"batch_manual_edit.py"),"rows":results,"invalid":failures}
(root/(role+".json")).write_text(json.dumps(payload,ensure_ascii=False,indent=2))
print(role,payload["hash"],len(results),"valid CLI rows",len(failures),"invalid CLI files",flush=True)
for x in results:
 print(x["name"],x["output"]["STATUS"],x["output"]["REASON"],x["output"]["REFERENCE_LIMIT"],flush=True)
