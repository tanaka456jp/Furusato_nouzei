"""Prepare a private, synthetic button test, never start Excel or reader."""
import hashlib, json, os, sys
from pathlib import Path
from shutil import copyfile

HEAD = "07f22f215a4db2b2f896ab4735379b98203efaec"
FILES = {
    "Furusato_nouzei.xlsm": "8bbd4974314ffe2048d792efbae4d8faf7a9a2aeec37763dcaeeebb1d6c011f5",
    "FurusatoDocumentReader.exe": "10dac232e8918d73788f250a78a3960c3c0775bf3d17801a4918f799560ad864",
    "THIRD_PARTY_NOTICES.txt": "6b74e84b3487c7cdca6e696da20f0fa66948159d8314093b42feb9a915ab0aa7",
    "SYNTHETIC_BUTTON_2026.pdf": "f0521b8e99fe6f532f187d1cdea704686b2339a3ca366f96be391aabc61b0b7a",
}
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def require(condition, code):
    if not condition:
        raise ValueError(code)
def safe_dir(p):
    if p.exists():
        require(p.is_dir() and not p.is_symlink() and
                not (getattr(p.stat(), "st_file_attributes", 0) & 0x400),
                "UNSAFE_LOCAL_STAGING_DIRECTORY")
    else:
        p.mkdir()
def main():
    require(os.name == "nt" and os.environ.get("RUNNER_NAME") == "PC1-Furusato-Excel"
            and os.environ.get("GITHUB_REPOSITORY") == "tanaka456jp/Furusato_nouzei"
            and os.environ.get("GITHUB_REF") == "refs/heads/qa/excel-v41836-final-display-20261208",
            "PC1_SCOPE_REQUIRED")
    root = Path(sys.argv[1]).resolve()
    temp = Path(os.environ["RUNNER_TEMP"]).resolve()
    require(root.parent == temp and root.name == "furusato-button-"+os.environ["GITHUB_RUN_ID"]+"-"+os.environ["GITHUB_RUN_ATTEMPT"],
            "ISOLATED_INPUT_REQUIRED")
    sources = {
        "Furusato_nouzei.xlsm": root/"excel"/"review"/"Furusato_nouzei.xlsm",
        "FurusatoDocumentReader.exe": root/"reader"/"dist"/"FurusatoDocumentReader.exe",
        "THIRD_PARTY_NOTICES.txt": root/"reader"/"THIRD_PARTY_NOTICES.txt",
        "SYNTHETIC_BUTTON_2026.pdf": root/"fixture"/"SYNTHETIC_BUTTON_2026.pdf",
    }
    for name, path in sources.items():
        require(path.is_file() and digest(path)==FILES[name], "STAGING_INPUT_HASH_MISMATCH")
    local = Path(os.environ["LOCALAPPDATA"])
    require(local.is_absolute() and local.is_dir(), "LOCALAPPDATA_UNAVAILABLE")
    base = local/"FurusatoQAEvidence"
    safe_dir(base)
    dest = base/"ButtonTest-v4.18.36"
    require(not dest.exists(), "BUTTON_STAGE_EXISTS_NO_OVERWRITE")
    safe_dir(dest)
    for name, path in sources.items():
        copyfile(path, dest/name)
        require(digest(dest/name)==FILES[name], "STAGING_COPY_HASH_MISMATCH")
    (dest/"00_取込試験.txt").write_text(
        "合成データ専用・正式納品前の試験です。未署名のVBAとEXEを含みます。\n"
        "1. 同じフォルダのFurusato_nouzei.xlsmを通常のExcelで開きます。\n"
        "2. 保護設定は変更しません。組織の通常ルールの範囲で操作してください。\n"
        "3. 操作画面の「源泉票を取込」を押し、このフォルダのSYNTHETIC_BUTTON_2026.pdfを指定します。\n"
        "4. 画面に2026年、給与5,000,000円、源泉税0円、社会保険料1,000,000円が表示され、確定額が保留されることを確認します。\n"
        "5. 読取確認ボタンや手入力はせず、Ctrl+Sでこの試験用ブックだけを保存し、閉じてください。\n"
        "個人情報・実原票は使わないでください。保護警告やエラーが出たら中止して報告してください。\n",
        encoding="utf-8-sig")
    receipt={"schema":"furusato-button-stage/v1","source_head":HEAD,
             "source_run":47765212125,"file_sha256":FILES,
             "operator_click":"NOT_TESTED","release_decision":"HOLD",
             "local_only":True}
    (dest/"stage_receipt.json").write_text(json.dumps(receipt,indent=2), encoding="utf-8")
    print("PRIVATE_BUTTON_STAGE_PASS_NO_EXE_OR_EXCEL_LAUNCHED")
if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError) as exc:
        print("PRIVATE_BUTTON_STAGE_HOLD",str(exc) if type(exc) is ValueError else type(exc).__name__)
        sys.exit(2)
