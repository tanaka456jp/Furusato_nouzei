"""Static wiring and independent policy model; Excel runtime test remains mandatory."""
import re
import unittest
from pathlib import Path

VBA = (Path(__file__).resolve().parent.parent / "vba/TaxLawUpdater.bas").read_text(encoding="utf-8")

def proc(name):
    return re.search(r"^(?:Private |Public )?(?:Sub|Function) " + name + r"\b.*?^End (?:Sub|Function)",
                     VBA, re.S | re.M).group()

def allowed(marker, snapshots, pages, editor_pages, formats, warnings, row):
    """Independent, assumed cell values only. No Excel emulation."""
    if marker is None:
        return snapshots[row] in ("", "SRC1|" + warnings[row])
    if not re.fullmatch(r"SRC2_BATCH\|(?:[1-9]|[1-9][0-9]|100)", marker):
        return False
    n = int(marker.split("|")[1])
    if pages != list(range(1, n + 1)) or editor_pages != pages or len(snapshots) != n:
        return False
    return snapshots[row] == f"SRC2|{row + 1}|{formats[row]}|{warnings[row]}"

class SourceOrigin(unittest.TestCase):
    def test_wiring_before_mutation(self):
        writer = proc("WriteBatchEditorInputFile")
        self.assertLess(writer.index("CheckBatchSourcePopulation summary, editor, total"),
                        writer.index("CreateTextFile(outputPath"))
        self.assertEqual(writer.count("BatchEditedValue(editor.Cells(index + 5, 6), 4)"), 2)
        loader = proc("LoadBatchFromTsv")
        fence = loader.index("CheckBatchSourcePopulation target, editor, expectedCount")
        self.assertLess(fence, loader.index("target.Unprotect"))
        self.assertLess(loader.index("CheckBatchSourceSnapshot target,", fence), loader.index("target.Unprotect"))
        self.assertIn('target.Range("X4").Value2 = "SRC2_BATCH|" & CStr(rows.Count)', loader)
        self.assertIn('BatchSourceSnapshotV2(index, CStr(record(24)), CStr(record(25)))', loader)
        self.assertIn('target.Range("X4").Value2 = oldSourceMarker', loader)
        self.assertIn('oldSourceMarker = target.Range("X4").Value2', loader)
        single = proc("LoadBatchPersonForSimulation")
        self.assertIn("CheckBatchSourcePopulation overview, editor, 0", single)
        self.assertIn("BatchSourceMetadataForEdit(overview, r, raw(4), raw(5))", single)
        self.assertIn('.Range("X4").ClearContents', proc("ClearBatchOverview"))
        self.assertIn('.Range("X4")', proc("BatchCopyContainsPersonData"))
        self.assertIn("HasFormula", proc("BatchSourceCountV2"))
        self.assertIn("HasFormula", proc("CheckBatchSourceSnapshot"))
        self.assertIn("CheckBatchEditorIdentity", proc("CheckBatchSourcePopulation"))
        self.assertIn("Else", proc("CheckBatchSourcePopulation"))

    def test_new_bounded_rows_and_legacy(self):
        for total in (1, 2, 5, 100):
            p = list(range(1, total + 1))
            f = ["PDF_PAGE_SELECTED"] * total
            w = ["SAFE" if i % 2 else "INVALID_EDITOR_REVIEW" for i in p]
            s = [f"SRC2|{i}|{k}|{v}" for i, k, v in zip(p, f, w)]
            m = f"SRC2_BATCH|{total}"
            for i in range(total):
                self.assertTrue(allowed(m, s, p, p, f, w, i))
                self.assertFalse(allowed(m, s, p, p, f, [""] * total, i))
                self.assertFalse(allowed(m, s, p, p, ["STRUCTURED_JSON"] * total, w, i))
                self.assertFalse(allowed(None, s, p, p, f, w, i))
                erased = list(s); erased[i] = ""
                self.assertFalse(allowed(m, erased, p, p, f, w, i))
                if total > 1:
                    self.assertFalse(allowed(m, s[:-1], p[:-1], p[:-1], f[:-1], w[:-1], 0))
                    j = (i + 1) % total
                    swap = list(s); swap[i] = s[j]
                    warn = list(w); warn[i] = w[j]
                    self.assertFalse(allowed(m, swap, p, p, f, warn, i))
                    self.assertFalse(allowed(m, s, list(reversed(p)), p, f, w, i))
                self.assertTrue(allowed(None, ["SRC1|" + x for x in w], p, p, f, w, i))
                self.assertTrue(allowed(None, [""] * total, p, p, f, w, i))
            for bad in ("SRC2_BATCH|0", "SRC2_BATCH|01", "SRC2_BATCH|101", "SRC1", "SRC2_BATCH|1|2"):
                self.assertFalse(allowed(bad, s, p, p, f, w, 0))

if __name__ == "__main__":
    unittest.main()
