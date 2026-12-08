"""Read only the staged synthetic workbook and its backup. Never launch macros."""
import hashlib
import json
import os
import posixpath
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile
from qa_pc1_stage_button_test import FILES, HEAD, require, digest

S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
def read_cells(path):
    with ZipFile(path) as z:
        require(z.testzip() is None, "BUTTON_WORKBOOK_CRC")
        strings = ET.fromstring(z.read("xl/sharedStrings.xml"))
        shared = ["".join(t.text or "" for t in si.iter(S+"t")) for si in strings]
        links = {x.attrib["Id"]: x.attrib["Target"] for x in
                 ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        sheets = {}
        for sh in ET.fromstring(z.read("xl/workbook.xml")).find(S+"sheets"):
            name = sh.attrib["name"]
            if name not in ("操作画面", "例外・分離課税"):
                continue
            target = links[sh.attrib[R+"id"]]
            target = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/"+target)
            cells = {}
            for c in ET.fromstring(z.read(target)).iter(S+"c"):
                value = c.findtext(S+"v")
                kind = c.get("t")
                if kind == "s" and value is not None:
                    value = shared[int(value)]
                elif kind == "inlineStr":
                    value = "".join(t.text or "" for t in c.iter(S+"t"))
                cells[c.attrib["r"]] = (value, c.findtext(S+"f"), kind)
            sheets[name] = cells
        return sheets, hashlib.sha256(z.read("xl/vbaProject.bin")).hexdigest()

def value(cells, ref):
    return cells.get(ref, (None,None,None))[0]
def empty(cells, ref):
    return value(cells, ref) in (None,"")

def main():
    require(os.name=="nt" and os.environ.get("RUNNER_NAME")=="PC1-Furusato-Excel"
            and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
            and os.environ.get("GITHUB_ACTOR")=="tanaka456jp"
            and os.environ.get("GITHUB_REPOSITORY")=="tanaka456jp/Furusato_nouzei"
            and os.environ.get("GITHUB_REF")=="refs/heads/qa/excel-v41836-final-display-20261208",
            "BUTTON_OWNER_MANUAL_SCOPE_REQUIRED")
    folder = Path(os.environ["LOCALAPPDATA"])/"FurusatoQAEvidence"/"ButtonTest-v4.18.36"
    for p in (folder, folder.parent):
        require(p.is_dir() and not p.is_symlink() and not (getattr(p.stat(),"st_file_attributes",0)&0x400), "BUTTON_LOCAL_SCOPE_INVALID")
    book = folder/"Furusato_nouzei.xlsm"
    for name, expected in FILES.items():
        p = folder/name
        require(p.is_file() and not p.is_symlink() and not (getattr(p.stat(),"st_file_attributes",0)&0x400), "BUTTON_INPUT_INVALID")
        if name != book.name or sys.argv[1]=="before":
            require(digest(p)==expected, "BUTTON_INPUT_HASH_CHANGED")
    receipt = json.loads((folder/"stage_receipt.json").read_text(encoding="utf-8"))
    require(receipt.get("source_head")==HEAD and receipt.get("file_sha256")==FILES
            and receipt.get("operator_click")=="NOT_TESTED", "BUTTON_STAGE_RECEIPT_INVALID")
    backup_dir = folder/"Furusato_backups"
    if sys.argv[1]=="before":
        require(not backup_dir.exists(), "BUTTON_REUSED_TRIAL_NO_OVERWRITE")
        require(not (folder/"~$Furusato_nouzei.xlsm").exists(), "BUTTON_BOOK_ALREADY_OPEN")
        data, vba = read_cells(book)
        home=data["操作画面"]
        require(all(empty(home,c) for c in ("B12","B15","B16")), "BUTTON_PREEXISTING_VALUES")
        with Path(sys.argv[2]).open("x",encoding="utf-8") as f:
            json.dump({"vba_sha256":vba,"formula_B8":home["B8"][1],"formula_D8":home["D8"][1]},f)
        print("BUTTON_PRISTINE_INPUT_PASS")
        return
    require(sys.argv[1]=="after", "BUTTON_INVALID_MODE")
    require(not (folder/"~$Furusato_nouzei.xlsm").exists(), "BUTTON_SAVE_AND_CLOSE_REQUIRED")
    require(digest(book)!=FILES[book.name], "BUTTON_WORKBOOK_NOT_SAVED")
    require(backup_dir.is_dir() and not backup_dir.is_symlink() and not (getattr(backup_dir.stat(),"st_file_attributes",0)&0x400), "BUTTON_BACKUP_MISSING")
    backups=list(backup_dir.glob("Furusato_nouzei_*.xlsm"))
    require(len(backups)==1 and not backups[0].is_symlink() and not (getattr(backups[0].stat(),"st_file_attributes",0)&0x400), "BUTTON_BACKUP_COUNT")
    before=json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    pre, pre_vba=read_cells(backups[0])
    post, post_vba=read_cells(book)
    home, extra=post["操作画面"],post["例外・分離課税"]
    require(pre_vba==post_vba==before["vba_sha256"], "BUTTON_VBA_CHANGED_OR_RESERIALIZED")
    require(all(empty(pre["操作画面"],c) for c in ("B12","B15","B16")), "BUTTON_BACKUP_NOT_PREIMPORT")
    require(all(value(home,k)==v for k,v in {"B4":"2026","B11":"2026","B12":"5000000","B15":"0","B16":"1000000","D33":"未確認","D51":"条例差・不明"}.items()), "BUTTON_IMPORTED_VALUES_MISMATCH")
    require(value(extra,"B19")=="ローカル・項目コード照合" and value(extra,"B20") in ("REQUIRES_REVIEW","READY_FOR_EXCEL_CROSSCHECK"), "BUTTON_IMPORT_STATUS_MISSING")
    require(all(empty(extra,k) for k in ("B45","B46","B47","B48","B49")), "BUTTON_REFERENCE_NOT_HELD")
    require(home["B8"][1]==before["formula_B8"] and home["D8"][1]==before["formula_D8"]
            and empty(home,"B8") and empty(home,"D8")
            and value(home,"B28") not in (None,"","正常"), "BUTTON_FINAL_LIMIT_NOT_HELD")
    result={"schema":"furusato-private-button-operator-check/v1","source_head":HEAD,
            "accepted_workbook_sha256":FILES[book.name],"accepted_reader_sha256":FILES["FurusatoDocumentReader.exe"],
            "fixture_sha256":FILES["SYNTHETIC_BUTTON_2026.pdf"],"operator_attestation":"LOCAL_YES_AFTER_OWNER_GATE",
            "readback":"PASS","preimport_backup":"PASS","final_amount_held":"PASS",
            "physical_click":"OPERATOR_ATTESTED_NOT_INDEPENDENTLY_OBSERVED",
            "run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":os.environ["GITHUB_RUN_ATTEMPT"],
            "public_release_authorized":False}
    with Path(sys.argv[3]).open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
    print("BUTTON_SAVED_STATE_READBACK_PASS_OPERATOR_ATTESTED")
if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,IndexError,ET.ParseError) as e:
        print("BUTTON_READBACK_HOLD",str(e) if type(e) is ValueError else type(e).__name__)
        sys.exit(2)
