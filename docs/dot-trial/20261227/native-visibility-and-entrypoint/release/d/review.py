"""Independent synthetic evidence contract checks; no release, print, or executable output."""
import sys, json, codecs, hashlib, io, tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import prepare_official_excel_release as m
product = Path(m.__file__).read_bytes()
pin = hashlib.sha1(b"blob "+str(len(product)).encode()+b"\0"+product).hexdigest()
paper = dict(schema="furusato-physical-paper-manual/v2", candidate_archive_sha256="2"*64,
    printed_workbook_sha256="3"*64, tax_year=2026, expected_limit_yen=0, observed_limit_yen=0,
    physical_printer_confirmed=True, one_page_a4_checked=True,paper_physically_observed=True,
    paper_readability_reviewed=True,tax_amounts_cross_checked=True,only_synthetic_data=True,
    reviewer_role="external_reviewer",manual_human_review=True,release_decision="HOLD")
preflight = dict(candidate_archive_sha256="2"*64,candidate_workbook_sha256="3"*64,
                 candidate_reader_sha256="4"*64,private_review_records=5)
counter={}
def passed(k):counter[k]=counter.get(k,0)+1
with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as td:
    tmp=Path(td); pp=tmp/"p"; rr=tmp/"r"; mm=tmp/"m"; ss=tmp/"s"
    argv=["check","--head","1"*40,"--run-id","1","--version","v4.18.36","--candidate",str(tmp/"none"),"--expected-sha256","2"*64,"--output-folder",str(tmp/"unused"),"--ci-receipt",str(rr),"--private-manifest",str(mm),"--signature-evidence",str(ss)]
    def run(raw,slot=None):
        for f in (rr, mm, ss):f.write_bytes(b'{}')
        pp.write_bytes(raw if raw is not None else b'not supplied')
        if slot:slot.write_bytes(raw)
        arg=argv+([] if raw is None or slot else ["--physical-paper-review",str(pp)])
        with patch.object(sys,'argv',arg),patch.object(m,'stage') as end,patch.object(m,'verify',return_value=preflight),redirect_stdout(io.StringIO()):
            res=m.main()
            return res,end.call_args.args[-1] if end.call_count else None
    js=lambda p:json.dumps(p,indent=1).encode()
    for yr in (2025,2026):
      for role in ("external_reviewer","qa_operator"):
       for amount in (0,100000000):
        base=js(dict(paper,tax_year=yr,reviewer_role=role,expected_limit_yen=amount,observed_limit_yen=amount))
        for newline in (b'\n',b'\r',b'\r\n'):
         for bom in (b'',codecs.BOM_UTF8):
          raw=bom+base.replace(b'\n',newline); code,report=run(raw)
          assert code==0 and report['print_report_sha256']==hashlib.sha256(raw).hexdigest() and report['release_decision']=='HOLD' and report['state']=='STAGED_NOT_PUBLISHED'
          passed('valid_format_gate_and_raw_digest')
    for field,val in dict.fromkeys(('physical_printer_confirmed','one_page_a4_checked','tax_amounts_cross_checked','paper_physically_observed','paper_readability_reviewed','manual_human_review','only_synthetic_data'),1).items():
        assert run(js(dict(paper,**{field:val})))==(2,None);passed('paper_schema_gate')
    for key,val in [('tax_year',True),('tax_year',2027),('expected_limit_yen',True),('observed_limit_yen',1),('expected_limit_yen',-1),('printed_workbook_sha256','f'*64),('candidate_archive_sha256','f'*64),('reviewer_role',''),('release_decision','PASS'),('extra','SYNTHETIC')]:
        assert run(js(dict(paper,**{key:val})))==(2,None);passed('paper_schema_gate')
    for f in (pp,rr,mm,ss):
        for raw in (b'\xff', b'{"X":NaN}', b'{"D":1,"D":2}',b'{"D":'):
            assert run(raw,None if f==pp else f)==(2,None);passed('invalid_bytes_json_all_inputs')
    for f in (pp,rr,mm,ss):
        for size,good in [(511999,True),(512000,True),(512001,False),(0,False)]:
            raw=js(paper) if f==pp else b'{}'
            raw=raw.ljust(size,b' ') if size else b''
            c,r=run(raw,None if f==pp else f)
            assert (c==0)==good and bool(r)==good;passed('size_boundary_all_inputs')
    code,report=run(None);assert code==0 and report['print_report_sha256'] is None and report['release_decision']=='HOLD';passed('paper_omitted_existing_gate')
print(json.dumps({'product':pin,'counts':counter,'total':sum(counter.values())}))
