"""Compare all extracted VBA source modules, without running Office or macros."""
import hashlib
import json
import os
import sys
from pathlib import Path
from zipfile import ZipFile
from qa_pc1_stage_button_test import FILES, HEAD, digest, require
from qa_pc1_verify_button_result import read_cells, value, empty

def safe_file(p):
    require(p.is_file() and not p.is_symlink() and
            not (getattr(p.stat(),"st_file_attributes",0)&0x400), "UNSAFE_INPUT_FILE")
def safe_directory(p):
    require(p.is_dir() and not p.is_symlink() and
            not (getattr(p.stat(),"st_file_attributes",0)&0x400), "UNSAFE_INPUT_DIRECTORY")

def modules(path):
    # oletools is isolated in the QA job, never installed into the system.
    from oletools.olevba import VBA_Parser
    with ZipFile(path) as z:
        require(z.testzip() is None and "xl/vbaProject.bin" in z.namelist(),
                "INVALID_VBA_WORKBOOK")
        binary=z.read("xl/vbaProject.bin")
    parser=VBA_Parser("vbaProject.bin",data=binary,relaxed=False)
    try:
        require(parser.detect_vba_macros(),"VBA_MODULES_MISSING")
        extracted={}
        for _,stream,name,source in parser.extract_macros():
            require(isinstance(source,str) and isinstance(stream,str) and isinstance(name,str),
                    "VBA_EXTRACTION_INCOMPLETE")
            key=(stream.casefold(),name.casefold())
            require(key not in extracted,"DUPLICATE_VBA_MODULE")
            # Only normalize line endings; retain comments, attributes and whitespace.
            normalized=source.replace("\r\n","\n").replace("\r","\n")
            extracted[key]=hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        require(len(extracted)>=2 and any("taxlawupdater" in k[1] for k in extracted)
                and any("thisworkbook" in k[1] for k in extracted),"EXPECTED_VBA_MODULES_MISSING")
        return extracted
    finally:
        parser.close()

def run():
    mode=sys.argv[1]
    original=Path(sys.argv[2])
    safe_file(original)
    require(digest(original)==FILES["Furusato_nouzei.xlsm"],"ACCEPTED_WORKBOOK_HASH_MISMATCH")
    expected=modules(original)
    if mode=="preflight":
        print("EXACT_ACCEPTED_VBA_EXTRACTION_PASS_MODULES="+str(len(expected)))
        return
    require(mode=="compare" and os.name=="nt" and
            os.environ.get("RUNNER_NAME")=="PC1-Furusato-Excel" and
            os.environ.get("GITHUB_REPOSITORY")=="tanaka456jp/Furusato_nouzei" and
            os.environ.get("GITHUB_REF")=="refs/heads/qa/excel-v41836-final-display-20261208",
            "PC1_SCOPE_REQUIRED")
    folder=Path(os.environ["LOCALAPPDATA"])/"FurusatoQAEvidence"/"ButtonTest-v4.18.36"
    safe_directory(folder.parent)
    safe_directory(folder)
    saved=folder/"Furusato_nouzei.xlsm"
    safe_file(saved)
    require(not (folder/"~$Furusato_nouzei.xlsm").exists(),"BOOK_OPEN")
    stage=folder/"stage_receipt.json"
    safe_file(stage)
    receipt=json.loads(stage.read_text(encoding="utf-8"))
    require(receipt.get("source_head")==HEAD and receipt.get("file_sha256")==FILES,
            "STAGE_IDENTITY_MISMATCH")
    for name,sha in FILES.items():
        if name==saved.name:continue
        p=folder/name
        safe_file(p)
        require(digest(p)==sha,"STAGED_INPUT_CHANGED")
    backupdir=folder/"Furusato_backups"
    safe_directory(backupdir)
    backups=list(backupdir.glob("Furusato_nouzei_*.xlsm"))
    require(len(backups)==1,"BACKUP_COUNT_MISMATCH")
    backup=backups[0]
    safe_file(backup)
    before,prior_bin=read_cells(backup)
    after,post_bin=read_cells(saved)
    home,extra=after["操作画面"],after["例外・分離課税"]
    orig,_=read_cells(original)
    require(all(empty(before["操作画面"],c) for c in ("B12","B15","B16")),
            "BACKUP_NOT_BLANK")
    require(all(value(home,c)==v for c,v in {"B4":"2026","B11":"2026","B12":"5000000","B15":"0","B16":"1000000","D33":"未確認","D51":"条例差・不明"}.items()),
            "IMPORT_VALUES_CHANGED")
    require(value(extra,"B19")=="ローカル・項目コード照合" and
            value(extra,"B20") in ("REQUIRES_REVIEW","READY_FOR_EXCEL_CROSSCHECK"),
            "IMPORT_MARKERS_CHANGED")
    require(all(empty(extra,c) for c in ("B45","B46","B47","B48","B49")) and
            empty(home,"B8") and empty(home,"D8") and
            all(home[c][1]==orig["操作画面"][c][1] for c in ("B8","D8")),
            "LIMIT_HOLD_OR_FORMULAS_CHANGED")
    previous=modules(backup)
    current=modules(saved)
    require(expected==previous,"BACKUP_VBA_SOURCE_DIFFERS")
    require(expected==current,"SAVED_VBA_SOURCE_DIFFERS")
    result={"schema":"furusato-private-button-vba-source-check/v1",
            "source_head":HEAD,"accepted_workbook_sha256":FILES[saved.name],
            "accepted_reader_sha256":FILES["FurusatoDocumentReader.exe"],
            "fixture_sha256":FILES["SYNTHETIC_BUTTON_2026.pdf"],
            "modules_compared":len(expected),"all_vba_source_modules":"MATCH",
            "binary_equal_backup_saved":prior_bin==post_bin,
            "saved_values":"PASS","preimport_backup":"PASS","final_amount_held":"PASS",
            "formula_identity":"PASS","operator_confirmation":"TIMEOUT_SEPARATE_READBACK",
            "run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":os.environ["GITHUB_RUN_ATTEMPT"],
            "release_decision":"HOLD","public_release_authorized":False}
    with Path(sys.argv[3]).open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print("VBA_SOURCE_MATCH_ALL_MODULES="+str(len(expected)))
    print("BUTTON_SAVED_STATE_RECHECK_PASS_NO_EXCEL_OR_EXE_LAUNCH")

if __name__=="__main__":
    try:run()
    except Exception as e:
        # Never emit workbook contents, source code or local file paths.
        print("VBA_SOURCE_CHECK_HOLD",str(e) if type(e) is ValueError and str(e).isupper() else type(e).__name__)
        sys.exit(2)
