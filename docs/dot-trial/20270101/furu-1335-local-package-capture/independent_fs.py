"""Independent synthetic POSIX source-capture/no-clobber checks; not Windows release."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from zipfile import ZipFile, ZIP_STORED
from io import BytesIO
from hashlib import sha256,sha1
import errno,os,sys,json
from openpyxl import Workbook

root=Path(__file__).resolve().parents[1]/"furu-01-1335-evidence-e"
sys.path.insert(0,str(root/"candidate/tools"))
import assemble_excel_candidate_local as a
from make_excel_release_readme import render
V="v4.18.36"; H="a"*40
data=Path(a.__file__).read_bytes()
assert sha1(f"blob {len(data)}\0".encode()+data).hexdigest()=="9a198889aed05c9cd8be776ae8f732ec830d9e24"
fixture=root/"candidate/tools/test_release_candidate_branding.py"
data=fixture.read_bytes();assert sha1(f"blob {len(data)}\0".encode()+data).hexdigest()=="c18d82f6a36c53875662d55c62adccb410daf4b5"

def inputs(d):
    workbook=Workbook();workbook.active.title="操作画面"
    workbook.active["A1"]="ふるさと納税 寄附限度額試算    "+V
    workbook.create_sheet("住宅確申寄附検算")["A1"]="確定申告・住宅ローン控除併用：寄附額別の実税負担差分"
    out=BytesIO();workbook.save(out);workbook.close()
    with ZipFile(out,"a",ZIP_STORED) as z:
        z.writestr("synthetic/pad",b"I"*110000)
    b=d/"Furusato_nouzei.xlsm";r=d/"FurusatoDocumentReader.exe";m=d/"README.txt";dest=d/"candidate.zip"
    b.write_bytes(out.getvalue());r.write_bytes(b"SYNTHETIC-NOT-EXECUTABLE-"*500);m.write_bytes(render(V,H))
    return b,r,m,dest

def run(paths):return a.assemble(*paths,V,H)
def reject(paths,err):
    try:run(paths)
    except err:return
    raise AssertionError("expected rejection")

def no_stage(d):
    assert not list(d.glob(".furusato-candidate-*"))

rows=[]
# Stable exact bytes and actual multi-process equivalent concurrent file creation:
# the barrier makes both threads reach the same real OS create-only operation.
with TemporaryDirectory(prefix="furu-independent-peer-") as t:
    d=Path(t);paths=inputs(d);dest=paths[-1];captured=[p.read_bytes() for p in paths[:-1]]
    barrier=Barrier(2,timeout=20);real=a._publish_create_only
    def competing(stage,out):
        barrier.wait();return real(stage,out)
    def attempt(_):
        try:return ("success",run(paths))
        except FileExistsError:return ("peer_hold",None)
    with patch.object(a,"_publish_create_only",side_effect=competing),ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(attempt,(0,1)))
    assert sorted(r[0] for r in results)==["peer_hold","success"]
    digest=next(v for k,v in results if k=="success")
    assert digest==sha256(dest.read_bytes()).hexdigest()
    with ZipFile(dest) as z:
        assert [z.read(p.name) for p in paths[:-1]]==captured
    assert [p.read_bytes() for p in paths[:-1]]==captured
    no_stage(d);rows.append("ACTUAL_CONCURRENT_CREATE_ONE_SUCCESS_ONE_HOLD_EXACT_ARCHIVE")

# Distinct source names aliasing the same physical file must be rejected.
with TemporaryDirectory(prefix="furu-independent-hardlink-") as t:
    d=Path(t);paths=inputs(d);b,r,_,dest=paths
    r.unlink();os.link(b,r)
    assert b.stat().st_ino==r.stat().st_ino
    reject(paths,ValueError);assert not dest.exists()
    assert b.read_bytes()==r.read_bytes();no_stage(d)
    rows.append("ACTUAL_HARDLINK_SOURCE_ALIAS_HELD")

# Actual same-size in-place source change with mtime reset, and metadata-only
# changes to an unchanged byte sequence, must not pass final re-capture.
for variant in ("same_size_inplace","metadata_only"):
    with TemporaryDirectory(prefix="furu-independent-source-") as t:
        d=Path(t);paths=inputs(d);_,r,_,dest=paths
        original=r.read_bytes();st=r.stat();real=a._archive_pin
        def after_stage(path,*args,**kwargs):
            value=real(path,*args,**kwargs)
            if path.name=="candidate.zip" and args and len(args)>1:
                if variant=="same_size_inplace":
                    r.write_bytes(b"Z"*len(original));os.utime(r,ns=(st.st_atime_ns,st.st_mtime_ns))
                else:os.utime(r,ns=(st.st_atime_ns,st.st_mtime_ns+10**9))
            return value
        with patch.object(a,"_archive_pin",side_effect=after_stage):reject(paths,ValueError)
        assert not dest.exists()
        assert r.read_bytes()==(b"Z"*len(original) if variant=="same_size_inplace" else original)
        no_stage(d);rows.append("ACTUAL_SOURCE_"+variant.upper()+"_HELD")

# The source-independent create-only publication must preserve each kind of
# pre-existing peer, not merely a plain file.
for kind in ("directory","symlink"):
    with TemporaryDirectory(prefix="furu-independent-peer-kind-") as t:
        d=Path(t);paths=inputs(d);dest=paths[-1];peer=d/"peer-content"
        peer.write_bytes(b"private synthetic peer")
        real=a._publish_create_only
        def late_peer(stage,out):
            if kind=="directory":
                out.mkdir();(out/"peer.txt").write_bytes(b"peer directory")
            else:out.symlink_to(peer)
            return real(stage,out)
        with patch.object(a,"_publish_create_only",side_effect=late_peer):reject(paths,OSError)
        if kind=="directory":assert dest.is_dir() and (dest/"peer.txt").read_bytes()==b"peer directory"
        else:assert dest.is_symlink() and peer.read_bytes()==b"private synthetic peer"
        no_stage(d);rows.append("ACTUAL_LATE_"+kind.upper()+"_PRESERVED")

with TemporaryDirectory(prefix="furu-independent-unsupported-") as t:
    d=Path(t);paths=inputs(d)
    with patch.object(a.os,"link",side_effect=OSError(errno.EXDEV,"synthetic unsupported link")):
        reject(paths,OSError)
    assert not paths[-1].exists();no_stage(d)
    rows.append("UNSUPPORTED_CREATE_ONLY_LINK_FAILS_CLOSED_NO_FALLBACK")

# Reconfirm that the published digest is not a prior stage digest when the
# exact staged bytes are overwritten after verification.
with TemporaryDirectory(prefix="furu-independent-stage-") as t:
    d=Path(t);paths=inputs(d);dest=paths[-1];real=a._publish_create_only
    def stage_mutated(stage,out):
        with stage.open("r+b") as f:
            head=f.read(1);f.seek(0);f.write(bytes([head[0]^1]))
        return real(stage,out)
    with patch.object(a,"_publish_create_only",side_effect=stage_mutated):reject(paths,ValueError)
    assert dest.exists() and not dest.read_bytes().startswith(b"PK")
    no_stage(d);rows.append("ACTUAL_STAGE_MUTATION_AFTER_HASH_HOLD_NO_RECEIPT_PRESERVES_TARGET")

# Explicit remaining limitation: an input can change after final recheck.
# The produced archive still has the original validated capture, never a
# mixed version. This proves snapshot semantics, not source simultaneity.
with TemporaryDirectory(prefix="furu-independent-late-source-") as t:
    d=Path(t);paths=inputs(d);_,r,_,dest=paths;old=r.read_bytes();new=b"N"*len(old)
    real=a._publish_create_only
    def late_source(stage,out):
        r.write_bytes(new);return real(stage,out)
    with patch.object(a,"_publish_create_only",side_effect=late_source):digest=run(paths)
    assert r.read_bytes()==new and digest==sha256(dest.read_bytes()).hexdigest()
    with ZipFile(dest) as z:assert z.read(r.name)==old
    no_stage(d);rows.append("LIMIT_VALIDATED_CAPTURE_RETAINED_WHEN_SOURCE_CHANGED_AFTER_FINAL_RECHECK")

print(json.dumps(rows,ensure_ascii=False,indent=2))
print("PASS: 8 independent expected outcomes + 1 explicit snapshot limitation; POSIX only")
