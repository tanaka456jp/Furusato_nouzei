"""Synthetic ZIP comparison. Neither real release archives nor Excel/Windows used."""
import hashlib, importlib.util, io, json, pathlib, struct, stat, sys, warnings, zipfile
from collections import Counter
D=pathlib.Path(__file__).resolve().parent
def load(name,p):
    spec=importlib.util.spec_from_file_location(name,p)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
old=load("old",D/"original/tools/record_ci_acceptance.py")
v3=load("v3",D/"oldv3/tools/record_ci_acceptance.py")
candidate=load("candidate",pathlib.Path(sys.argv[1])) if len(sys.argv)>1 else v3
HEAD="a"*40
FILES={
"Furusato_nouzei.xlsm":b"synthetic xlsm bytes",
"FurusatoDocumentReader.exe":b"synthetic exe bytes",
"README.txt":("# 次期版 ReadyToUse 実機検証用\n"+HEAD+"\n正式配布HOLD\n").encode(),
"NOT_FOR_PUBLIC_RELEASE.txt":b"NOT FOR PUBLIC DISTRIBUTION"}
report={"schema":"furusato-ready-to-use-review/v1","head_sha":HEAD,"package_class":"SYNTHETIC_CI_REVIEW_ONLY","release_decision":"HOLD","signing_state":"NOT_VERIFIED",
**{key:hashlib.sha256(FILES[name]).hexdigest() for key,name in (("accepted_workbook_sha256","Furusato_nouzei.xlsm"),("reader_sha256","FurusatoDocumentReader.exe"),("review_readme_sha256","README.txt"))}}
jobs=dict.fromkeys(old.JOBS,"success")
class Streaming(io.BytesIO):
    def seek(self,*a): raise io.UnsupportedOperation("stream")
def archive(method,stream,target=None,kind=None,dos=0):
    buf=Streaming() if stream else io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
        for n,v in FILES.items():
            info=zipfile.ZipInfo(n)
            info.compress_type=method
            info.create_system=3
            info.external_attr=((stat.S_IFREG if n!=target or kind is None else kind)|0o644)<<16
            if target==n: info.external_attr|=dos
            z.writestr(info,v)
    return buf.getvalue()
def offsets(a):
    with zipfile.ZipFile(io.BytesIO(a)) as z:
        return [(i.header_offset,i.compress_size) for i in z.infolist()]
def evala(data):
    path=D/"synthetic.zip"
    path.write_bytes(data)
    r=dict(report,ready_to_use_review_sha256=hashlib.sha256(data).hexdigest())
    outcomes=[]
    for m in (old,v3,candidate):
        try:
            t=m.evaluate(HEAD,123,jobs,r,path)
            assert t["release_decision"]=="HOLD" and t["review_only"] is True
            outcomes.append("PASS_REVIEW_HOLD")
        except ValueError as e:
            outcomes.append(str(e))
    assert data==path.read_bytes()
    return tuple(outcomes)
C=Counter()
for method in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
    for stream in (False,True):
        valid=archive(method,stream)
        outcome=evala(valid);assert outcome==("PASS_REVIEW_HOLD",)*3;C["valid"]+=1
        for off,packed in offsets(valid):
            def mutate(pos):
                b=bytearray(valid); b[pos]^=1
                return bytes(b)
            for field in (10,): # DOS date/time not material, remain valid
                outcome=evala(mutate(off+field));assert outcome==("PASS_REVIEW_HOLD",)*3;C["valid_metadata"]+=1
            if not stream:
                for field in (14,18,22):
                    outcome=evala(mutate(off+field))
                    assert outcome==("PASS_REVIEW_HOLD","REVIEW_ZIP_LOCAL_HEADER_MISMATCH","REVIEW_ZIP_LOCAL_HEADER_MISMATCH");C["rejected_local_size_crc"]+=1
            else:
                nlen,elen=struct.unpack_from("<HH",valid,off+26)
                desc=off+30+nlen+elen+packed
                assert valid[desc:desc+4]==b"PK\x07\x08"
                for field in range(4):
                    outcome=evala(mutate(desc+4*field))
                    assert outcome==("PASS_REVIEW_HOLD","REVIEW_ZIP_LOCAL_HEADER_MISMATCH","REVIEW_ZIP_LOCAL_HEADER_MISMATCH");C["rejected_descriptor"]+=1
        for target in FILES:
            for kind,dos in [(stat.S_IFLNK,0),(stat.S_IFREG,0x400),(stat.S_IFIFO,0),(stat.S_IFREG,0x10)]:
                b=archive(method,stream,target,kind,dos)
                outcome=evala(b)
                assert outcome==("PASS_REVIEW_HOLD","REVIEW_ZIP_MEMBERS_INVALID","REVIEW_ZIP_MEMBERS_INVALID");C["rejected_member"]+=1
print(json.dumps(C,indent=2))
