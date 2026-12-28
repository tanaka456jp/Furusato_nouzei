"""Mixed batch import / manual edit publication regression.

Only synthetic PDF and TSV, real child CLI processes and filesystem. Fault
scheduling pauses fsync after a complete stage; it does not replace link,
rename, replace, process exit status or readback. Windows native NOT_RUN.
"""
from __future__ import annotations

import csv
import io
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import pymupdf
import withholding_reader as reader
import batch_manual_edit as editor
from bulk_salary_only import pack_editor_source

CHILD = r"""
import os, runpy, sys, time
from pathlib import Path
script, stage, other, release, wait_release = sys.argv[1:6]
stage, other, release = Path(stage), Path(other), Path(release)
args = sys.argv[6:]
fsync=os.fsync
def wait_for(path):
    end=time.monotonic()+30
    while not path.is_file():
        if time.monotonic()>end: raise RuntimeError("synthetic barrier timeout")
        time.sleep(.01)
def sync(fd):
    fsync(fd)
    stage.touch(exist_ok=False)
    wait_for(other)
    if wait_release=="1": wait_for(release)
os.fsync=sync
sys.argv=[script,*args]
runpy.run_path(script,run_name="__main__")
"""

class MixedBatchCliPublish(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.pdf=self.root/"synthetic.pdf"
        with pymupdf.open() as doc:
            doc.new_page()
            doc.save(self.pdf)
        self.edit=self.root/"edit.tsv"
        record={"year":2026,"format":"PDF_TEXT","warnings":[],
                "municipality_hint":{"class":"STANDARD"},
                "fields":{"salary_gross":7000000,"salary_reference":5200000,
                          "social_insurance":1000000,"income_tax_withheld":284300}}
        with self.edit.open("x",encoding="ascii",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=editor.INPUT_COLUMNS,delimiter="\t",lineterminator="\n")
            writer.writeheader()
            writer.writerow({"PAGE":1,"RECIPIENT_NAME_HEX":"",**pack_editor_source(record,2026)})
        self.originals=(self.pdf.read_bytes(),self.edit.read_bytes())
        self.dest=self.root/"same.tsv"
        self.tool=Path(reader.__file__).resolve()
        self.env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1")
        self.env["PYTHONPATH"]=str(self.tool.parent)+(os.pathsep+self.env["PYTHONPATH"] if self.env.get("PYTHONPATH") else "")

    def args(self,role,path):
        if role=="import":
            return ["--input",str(self.pdf),"--output",str(path),"--batch-bridge","--batch-target-year","2026"]
        return ["--input",str(self.edit),"--output",str(path),"--batch-recalculate"]

    def invoke(self,role,path):
        return subprocess.run([sys.executable,"-B",str(self.tool),*self.args(role,path)],
                              env=self.env,capture_output=True,text=True,timeout=30)

    def clean(self):
        self.assertEqual((self.pdf.read_bytes(),self.edit.read_bytes()),self.originals)
        self.assertFalse(list(self.root.glob(".furusato_batch_*")))

    def control(self,role):
        path=self.root/("control-"+role+".tsv")
        result=self.invoke(role,path)
        self.assertEqual(result.returncode,0,result.stderr)
        return path.read_bytes()

    def test_existing_output_is_not_replaced_by_batch_import(self):
        old=self.control("edit")
        self.dest.write_bytes(old)
        result=self.invoke("import",self.dest)
        self.assertEqual((result.returncode,result.stdout,result.stderr),
                         (2,"","READ_ERROR_FileExistsError\n"))
        self.assertEqual(self.dest.read_bytes(),old)
        self.clean()

    def test_dangling_destination_is_not_followed(self):
        if os.name=="nt":
            self.skipTest("symlink creation requires native Windows policy")
        other=self.root/"never-created"
        self.dest.symlink_to(other)
        out=self.invoke("import",self.dest)
        self.assertEqual(out.returncode,2)
        self.assertTrue(self.dest.is_symlink())
        self.assertFalse(other.exists())
        self.clean()

    def race(self,first):
        controls={kind:self.control(kind) for kind in ("import","edit")}
        self.assertNotEqual(controls["import"],controls["edit"])
        stages={kind:self.root/(kind+".staged") for kind in controls}
        release=self.root/"release"
        processes={}
        try:
            for kind,other in (("import","edit"),("edit","import")):
                cmd=[sys.executable,"-B","-c",CHILD,str(self.tool),str(stages[kind]),
                     str(stages[other]),str(release),"0" if kind==first else "1",*self.args(kind,self.dest)]
                processes[kind]=subprocess.Popen(cmd,env=self.env,stdout=subprocess.PIPE,
                                                stderr=subprocess.PIPE,text=True)
            second="import" if first=="edit" else "edit"
            _,first_err=processes[first].communicate(timeout=40)
            self.assertEqual(processes[first].returncode,0,first_err)
            self.assertTrue(all(stage.exists() for stage in stages.values()))
            self.assertEqual(self.dest.read_bytes(),controls[first])
            release.touch(exist_ok=False)
            out,err=processes[second].communicate(timeout=40)
            self.assertEqual((processes[second].returncode,out), (2,""), err)
            self.assertIn("READ_ERROR_",err)
            self.assertEqual(self.dest.read_bytes(),controls[first])
        finally:
            for proc in processes.values():
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate()
        self.clean()

    def test_manual_edit_first_mixed_race(self):
        self.race("edit")

    def test_batch_import_first_mixed_race(self):
        self.race("import")

if __name__=="__main__":
    unittest.main(verbosity=2)
