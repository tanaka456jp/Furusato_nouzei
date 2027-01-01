"""Two-up native spouse box: malformed ink is not made valid by positive G13."""
import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from batch_manual_edit import INPUT_COLUMNS
from withholding_reader import extract

WARNING = "INVALID_spouse_eligibility_flag"
OTHER = "UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW"
# Value, has documented spouse amounts, expected new flag.
CASES = (
    ("A", True, True), (None, False, False),
    (None, True, False), ("?", True, True),
    ("1", True, False), ("01", True, True),
    ("０", True, False), ("不明", True, True),
    ("１", True, False), ("1 A", True, True),
    ("2", False, True), ("A", False, True),
    ("○", True, False), ("〇", True, False),
    ("0", True, False), ("A", True, True),
    ("A", True, True),  # unpaired terminal left slot
)

def synth(path, cases=CASES):
    import fitz
    with fitz.open() as doc:
        font = fitz.Font("cjk").buffer
        for i in range(0, len(cases), 2):
            page = doc.new_page(width=841.89, height=595.28)
            page.insert_font(fontname="JP", fontbuffer=font)
            for slot, (mark, spouse, _) in enumerate(cases[i:i+2]):
                offset = slot * 418.1
                def put(x, y, s, size=7, fontname="JP"):
                    page.insert_text((offset + x, y), s, fontsize=size, fontname=fontname)
                put(103.5,23,"令和８年分",13); put(192.2,23,"給与所得の源泉徴収票",13)
                put(106,98,"支払金額"); put(180,96,"給与所得控除後の金額",5)
                put(257,98,"所得控除の額の合計額",6); put(338.7,100,"源泉徴収税額")
                put(118.4,178.7,"社会保険料等の金額"); put(268,322,"基礎控除の額",3.8)
                put(63,259.5,"新生命保険料",4); put(135,259.5,"旧生命保険料",4)
                put(71,53,"東京都千代田区",9); put(260,89,"架空"+("甲","乙")[slot],11)
                for x,v in zip((125,198,270,355),("3200000","2160000","1730000" if spouse else "1350000",
                                                   "21900" if spouse else "41300")):
                    put(x,121,v,11,"helv")
                put(151,200,"310000",9,"helv"); put(299,328,"1040000",9,"helv")
                put(372,328,"0",9,"helv")
                if spouse:
                    put(105,169,"380000",9,"helv")
                    put(229,328,"500000",8,"helv")
                if mark:
                    put(40,169,mark,8,"helv" if mark.isascii() else "JP")
        doc.save(path,garbage=4,deflate=True)

def import_replay(path, out):
    reader = Path(__file__).with_name("withholding_reader.py")
    def call(src, dst, *args):
        subprocess.run([sys.executable,"-B",str(reader),"--input",str(src),"--output",str(dst),*args],
                       check=True, capture_output=True, timeout=60)
        with dst.open(encoding="utf-8-sig",newline="") as f:
            return list(csv.DictReader(f,delimiter="\t"))
    imported=call(path,out/"rows.tsv","--batch-bridge","--batch-target-year","2026")
    with (out/"edit.tsv").open("w",encoding="ascii",newline="") as f:
        w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",lineterminator="\n",extrasaction="ignore")
        w.writeheader(); w.writerows(imported)
    return imported,call(out/"edit.tsv",out/"replay.tsv","--batch-recalculate")

def require_pdf_runtime():
    # Match the existing reader suite: absent PDF dependencies are reported
    # as SKIP, never as a successful synthetic PDF execution.
    try:
        import pypdfium2
        import fitz
    except ImportError as exc:
        raise unittest.SkipTest("PDF runtime or independent fixture writer omitted") from exc


class PrintedSpouseFlag(unittest.TestCase):
    def test_panel_local_binary_or_native_mark(self):
        require_pdf_runtime()
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            path=d/"spouses.pdf"; synth(path)
            imported,replayed=import_replay(path,d)
            self.assertEqual((len(imported),len(replayed)),(len(CASES),len(CASES)))
            for i,((mark,spouse,malformed),row,edit) in enumerate(zip(CASES,imported,replayed),1):
                with self.subTest(i=i,mark=mark,spouse=spouse):
                    actual=extract(path,page_number=i)
                    self.assertEqual(WARNING in actual["warnings"],malformed)
                    self.assertNotIn("spouse_eligibility_flag",actual["fields"])
                    self.assertEqual(actual["fields"].get("spouse_deduction_reference"),380000 if spouse else None)
                    self.assertEqual(actual["fields"].get("spouse_income_reference"),500000 if spouse else None)
                    if malformed:
                        for result in (row,edit):
                            self.assertEqual((result["STATUS"],result["REFERENCE_LIMIT"]),("HOLD",""))
                        if not spouse: self.assertIn(OTHER,actual["warnings"])
                    elif not spouse:
                        for result in (row,edit): self.assertEqual(result["REFERENCE_LIMIT"],"34000")
if __name__ == "__main__": unittest.main()
