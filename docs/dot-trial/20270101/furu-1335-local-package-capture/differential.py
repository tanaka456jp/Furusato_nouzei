"""Exact base/candidate actual synthetic file regression; no real signed assets."""
from pathlib import Path
from unittest.mock import patch
import importlib.util,sys,tempfile,os
from zipfile import ZipFile
ROOT=Path(__file__).parent
variant=sys.argv[1]
sys.path.insert(0,str(ROOT/variant/"tools"))
from test_release_candidate_branding import make_xlsm,VER,HEAD
from make_excel_release_readme import render
import assemble_excel_candidate_local as assembler

def inputs(root):
    book=root/"Furusato_nouzei.xlsm";reader=root/"FurusatoDocumentReader.exe"
    readme=root/"README.txt";target=root/"candidate.zip"
    book.write_bytes(make_xlsm());reader.write_bytes(b"synthetic-exe-no-signature"*500)
    readme.write_bytes(render(VER,HEAD))
    return book,reader,readme,target
mixed=holds=0
for member in ("workbook","reader","readme"):
    with tempfile.TemporaryDirectory(prefix="furu-release-differential-") as t:
        d=Path(t);book,reader,readme,target=inputs(d)
        changed={"workbook":book,"reader":reader,"readme":readme}[member]
        replacement={"workbook":make_xlsm("ふるさと納税 寄附限度額試算    v4.18.35"),
                     "reader":b"synthetic-alternate-reader"*500,"readme":render(VER,"b"*40)}[member]
        captured=changed.read_bytes()
        real=assembler.verify_release_readme
        def after(*args,**kwargs):
            result=real(*args,**kwargs)
            peer=d/"synthetic-replacement";peer.write_bytes(replacement);os.replace(peer,changed)
            return result
        with patch.object(assembler,"verify_release_readme",side_effect=after):
            try:assembler.assemble(book,reader,readme,target,VER,HEAD)
            except ValueError:
                assert not target.exists();holds+=1
            else:
                with ZipFile(target) as z:
                    assert z.read(changed.name)==replacement!=captured
                mixed+=1
        assert changed.read_bytes()==replacement
print(variant,"source replacement: mixed candidate",mixed,"HOLD/no local archive",holds)
assert (mixed,holds)==((3,0) if variant=="base" else (0,3))
with tempfile.TemporaryDirectory(prefix="furu-release-collision-") as t:
    d=Path(t);book,reader,readme,target=inputs(d)
    if variant=="base":
        real=assembler.ZipFile
        def collision(file,mode="r",*a,**kw):
            if Path(file)==target and mode=="x":
                target.write_bytes(b"synthetic peer")
            return real(file,mode,*a,**kw)
        context=patch.object(assembler,"ZipFile",side_effect=collision)
    else:
        real=assembler._publish_create_only
        def collision(stage,dest):
            dest.write_bytes(b"synthetic peer")
            return real(stage,dest)
        context=patch.object(assembler,"_publish_create_only",side_effect=collision)
    with context:
        try:assembler.assemble(book,reader,readme,target,VER,HEAD)
        except OSError:pass
        else:raise AssertionError("collision not rejected")
    kept=target.exists()
    if kept:assert target.read_bytes()==b"synthetic peer"
    assert kept==(variant!="base")
    print(variant,"late exclusive create: peer preserved",kept)
