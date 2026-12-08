"""Read-only diagnostic for the staged synthetic button workbook after a timed-out dialog."""
import os
import sys
from pathlib import Path
from qa_pc1_verify_button_result import read_cells, value, empty
from qa_pc1_stage_button_test import FILES, digest, require, HEAD
import json
def main():
    require(os.name=="nt" and os.environ.get("RUNNER_NAME")=="PC1-Furusato-Excel"
            and os.environ.get("GITHUB_REPOSITORY")=="tanaka456jp/Furusato_nouzei"
            and os.environ.get("GITHUB_REF")=="refs/heads/qa/excel-v41836-final-display-20261208",
            "PC1_SCOPE_REQUIRED")
    folder=Path(os.environ["LOCALAPPDATA"])/"FurusatoQAEvidence"/"ButtonTest-v4.18.36"
    for p in (folder.parent,folder):
        require(p.is_dir() and not p.is_symlink() and not(getattr(p.stat(),"st_file_attributes",0)&0x400),"UNSAFE_DIRECTORY")
    book=folder/"Furusato_nouzei.xlsm"
    require(book.is_file() and not book.is_symlink() and not(getattr(book.stat(),"st_file_attributes",0)&0x400),"UNSAFE_BOOK")
    stage=json.loads((folder/"stage_receipt.json").read_text(encoding="utf-8"))
    require(stage.get("source_head")==HEAD and stage.get("file_sha256")==FILES,"STAGE_IDENTITY_MISMATCH")
    for name,sha in FILES.items():
        if name==book.name:continue
        p=folder/name
        require(p.is_file() and not p.is_symlink() and not(getattr(p.stat(),"st_file_attributes",0)&0x400) and digest(p)==sha,"STAGED_INPUT_CHANGED")
    opened=(folder/"~$Furusato_nouzei.xlsm").exists()
    print("BUTTON_BOOK_LOCK_PRESENT="+str(opened))
    require(not opened,"BOOK_OPEN_NO_READ")
    changed=digest(book)!=FILES[book.name]
    print("BUTTON_BOOK_BYTES_CHANGED="+str(changed))
    cells,vba=read_cells(book)
    home,extra=cells["操作画面"],cells["例外・分離課税"]
    expected={"B4":"2026","B11":"2026","B12":"5000000","B15":"0","B16":"1000000","D33":"未確認","D51":"条例差・不明"}
    for ref,want in expected.items():
        print("EXPECTED_"+ref+"_MATCH="+str(value(home,ref)==want))
    print("IMPORT_SOURCE_MARKER_MATCH="+str(value(extra,"B19")=="ローカル・項目コード照合"))
    print("IMPORT_STATUS_MATCH="+str(value(extra,"B20") in ("REQUIRES_REVIEW","READY_FOR_EXCEL_CROSSCHECK")))
    print("REFERENCE_HELD="+str(all(empty(extra,k) for k in ("B45","B46","B47","B48","B49"))))
    print("FINAL_AMOUNT_BLANK="+str(empty(home,"B8") and empty(home,"D8")))
    backup=folder/"Furusato_backups"
    if backup.exists():
        require(backup.is_dir() and not backup.is_symlink() and not(getattr(backup.stat(),"st_file_attributes",0)&0x400),"UNSAFE_BACKUP_DIRECTORY")
        files=list(backup.glob("Furusato_nouzei_*.xlsm"))
        print("BACKUP_COUNT="+str(len(files)))
        if len(files)==1:
            p=files[0]
            require(not p.is_symlink() and not(getattr(p.stat(),"st_file_attributes",0)&0x400),"UNSAFE_BACKUP")
            pre,pre_vba=read_cells(p)
            print("BACKUP_PREIMPORT_BLANK="+str(all(empty(pre["操作画面"],c) for c in ("B12","B15","B16"))))
            print("BACKUP_VBA_MATCH="+str(pre_vba==vba))
    else:print("BACKUP_COUNT=0")
    print("READ_ONLY_DIAGNOSTIC_COMPLETE_NOT_OPERATOR_GATE_ACCEPTANCE")
if __name__=="__main__":
    try:main()
    except (OSError,ValueError,KeyError) as e:
        print("DIAGNOSTIC_HOLD",str(e) if type(e) is ValueError else type(e).__name__)
        sys.exit(2)
