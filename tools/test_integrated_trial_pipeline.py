"""Synthetic Linux-only staging, oracle-generation and bind smoke; no Excel/VBA."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile
from openpyxl import Workbook, load_workbook
import integrated_excel_review as review
from build_workbook import build, HOME, ENGINE, INPUT, RESIDENT

TOOLS = Path(__file__).resolve().parent
SOURCE_HEAD = "a" * 40
RUN = "44000000000"
BASE_ENV = {"GITHUB_SHA": SOURCE_HEAD, "GITHUB_RUN_ID": RUN}

def test_trial_pipeline():
    with TemporaryDirectory(prefix="furusato-dot-") as d:
        root = Path(d)
        for folder in ("workbook","tools","vba"):
            (root/folder).mkdir()
        # Construct minimal shape in memory; fixture contains no user or tax input.
        w = Workbook()
        w.active.title = HOME
        for name in (ENGINE,INPUT,RESIDENT,"追加人的控除","自動回帰テスト","設定・税率"):
            w.create_sheet(name)
        w[ENGINE]["F19"]="=0"
        w[ENGINE]["J44"]="=0"
        w[RESIDENT]["B15"]="=SUM(SUM(0))"
        w[RESIDENT]["B16"]="=0"
        w[RESIDENT]["B21"]="=0"
        w[RESIDENT]["B26"]="=0"
        w[RESIDENT]["B25"]="='"+ENGINE+"'!D15*0"
        baseline = root/"workbook/baseline.xlsx"
        w.save(baseline)
        w.close()
        original_bytes = baseline.read_bytes()
        (root/"tools/setup.ps1").write_text("# Synthetic copy marker; do not execute")
        (root/"vba/TaxLawUpdater.bas").write_text("' Synthetic marker; not VBA")
        normal = root/"ordinary.xlsx"
        staged = root/"integrated"
        build(baseline, normal)
        with patch.object(review, "ROOT", root):
            review.stage(staged)
        assert baseline.read_bytes() == original_bytes
        assert {p.name for p in staged.iterdir()} == {"README.txt","setup.ps1","TaxLawUpdater.bas","Furusato_nouzei.xlsx"}
        a=load_workbook(normal,read_only=True)
        b=load_workbook(staged/"Furusato_nouzei.xlsx",read_only=True)
        try:
            assert b.sheetnames == a.sheetnames + list(review.RESEARCH_SHEETS)
            assert a.active["A1"].value == review.BASE_TITLE
            assert b.active["A1"].value == review.BASE_TITLE+" "+review.MARKER
            for name in a.sheetnames:
                for index,(left,right) in enumerate(zip(a[name].values,b[name].values,strict=True)):
                    if name == HOME and index == 0:
                        assert left[1:] == right[1:]
                    else:
                        assert left == right, (name,index)
        finally:
            a.close()
            b.close()
        # Mock the packaging boundary. No Excel, COM, PowerShell or VBA is executed.
        xlsm=staged/"Furusato_nouzei.xlsm"
        shutil.copyfile(staged/"Furusato_nouzei.xlsx",xlsm)
        with ZipFile(xlsm,"a") as z:
            z.writestr("xl/vbaProject.bin", b"synthetic non-executable marker")
        f=root/"test-fixtures"
        subprocess.run([sys.executable,str(TOOLS/"prepare_direct_taxable_excel_qa.py"),str(f)],
                       check=True, env=os.environ | BASE_ENV | {"GITHUB_RUN_ATTEMPT":"2"})
        assert all(json.loads((f/name).read_text())["runAttempt"]=="2" for name in ("expected.json","salary-expected.json"))
        before=hashlib.sha256(xlsm.read_bytes()).hexdigest()
        try:
            with patch.dict(os.environ, BASE_ENV | {"GITHUB_RUN_ATTEMPT":"3"}):
                review.bind_fixtures(f,xlsm)
        except ValueError as e:
            assert "PROVENANCE" in str(e)
        else:
            raise AssertionError("Attempt 3 accepted data from attempt 2.")
        assert not list(f.glob("integrated-*.json"))
        with patch.dict(os.environ, BASE_ENV | {"GITHUB_RUN_ATTEMPT":"2"}):
            review.bind_fixtures(f,xlsm)
        for name in ("expected.json","salary-expected.json"):
            orig=json.loads((f/name).read_text())
            bound=json.loads((f/("integrated-"+name)).read_text())
            for k in orig.keys()-{"bookSha256"}:
                assert orig[k] == bound[k]
            assert bound["bookSha256"] == before and bound["release"] == "HOLD"
        assert hashlib.sha256(xlsm.read_bytes()).hexdigest()==before
    print("STAGE→GENERATED ORACLES→BIND: passes with non-customer placeholder and inert XLSM mock")


if __name__ == "__main__":
    test_trial_pipeline()
