"""Synthetic PDFium independent source-tax audit: count and all reads must use one image."""
import contextlib
import io
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import audit_withholding_reconciliation as audit
import withholding_reader as reader

class AuditSnapshot(unittest.TestCase):
    def setUp(self):
        import fitz
        self.fitz = fitz
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.folder = Path(td.name)
        self.pdf = self.folder / "source.pdf"
        self.other = self.folder / "peer.pdf"

    def document(self, tax_values):
        with self.fitz.open() as doc:
            for tax in tax_values:
                page = doc.new_page(width=595.28, height=841.89)
                page.insert_text((50,25), "令和８年分 給与所得の源泉徴収票", fontname="japan", fontsize=11)
                for i,(key,val) in enumerate((("G04","1440000"),("G05","700000"),
                        ("G06","1040000"),("G08",str(tax)),("G26","0"),("G46","1040000"))):
                    y=50+i*25
                    page.insert_text((50,y),key,fontsize=11)
                    page.insert_text((110,y),val,fontsize=11)
            return doc.tobytes(garbage=4,deflate=True)

    def run_audit(self, original, replacement, mode, all_pages=True):
        self.pdf.write_bytes(self.document(original))
        peer = self.document(replacement)
        count0, extract0 = reader.pdf_page_count, reader.extract
        counts, reads, snapshots = [], [], []
        def mutate():
            if mode == "remove_after_count":
                self.pdf.unlink()
            elif mode == "rewrite_after_first":
                self.pdf.write_bytes(peer)
            elif mode != "stable":
                self.other.write_bytes(peer)
                os.replace(self.other,self.pdf)
        def count(path, **kwargs):
            counts.append(path)
            snapshots.append(kwargs.get("pdf_snapshot"))
            n=count0(path,**kwargs)
            if mode.endswith("after_count"):
                mutate()
            return n
        def extract(path, **kwargs):
            reads.append(kwargs.get("page_number"))
            snapshots.append(kwargs.get("pdf_snapshot"))
            row=extract0(path,**kwargs)
            if len(reads)==1 and mode.endswith("after_first"):
                mutate()
            return row
        out=io.StringIO()
        argv=["audit", "--input",str(self.pdf)]+(["--all-pages"] if all_pages else ["--page","1"])
        with patch.object(reader,"pdf_page_count",side_effect=count),              patch.object(reader,"extract",side_effect=extract),              patch.object(sys,"argv",argv), contextlib.redirect_stdout(out):
            result=audit.main()
        self.assertEqual(len(counts),int(all_pages))
        self.assertEqual(reads,list(range(1,len(original)+1)) if all_pages else [1])
        if all_pages:
            self.assertIsNotNone(snapshots[0])
            self.assertTrue(all(s is snapshots[0] for s in snapshots))
        else:
            self.assertEqual(snapshots,[None])
        output=out.getvalue()
        expected=original if all_pages else original[:1]
        self.assertEqual(result,int(any(t!=0 for t in expected)))
        self.assertIn(f"SUMMARY={len(expected)} MATCH={expected.count(0)} NOT_COMPARABLE=0 MISMATCH={sum(t!=0 for t in expected)}",output)
        self.assertEqual(output.count("DONATION_LIMIT=NOT_VERIFIED"),len(expected))
        self.assertNotIn("1440000",output)
        self.assertNotIn("700000",output)
        if mode=="remove_after_count":
            self.assertFalse(self.pdf.exists())
        elif mode!="stable":
            self.assertEqual(self.pdf.read_bytes(),peer)
        self.assertFalse(self.other.exists())

    def test_stable_and_single_entry(self):
        for values in ((0,0),(0,1000),(1000,0),(1000,1000)):
            with self.subTest(values=values):
                self.run_audit(values,(0,0),"stable")
                self.run_audit(values,(0,0),"stable",all_pages=False)
    def test_no_false_match_or_false_mismatch_when_replaced(self):
        for mode in ("replace_after_count","replace_after_first","rewrite_after_first"):
            for original,replacement in (((0,1000),(0,0)),((0,0),(0,1000)),
                                         ((0,1000,1000),(0,0,0)),((0,0,0),(0,1000,1000))):
                with self.subTest(mode=mode,original=original):
                    self.run_audit(original,replacement,mode)
    def test_source_removed_after_count(self):
        for values in ((0,0),(0,1000)):
            with self.subTest(values=values):
                self.run_audit(values,(0,0),"remove_after_count")

if __name__=="__main__":
    unittest.main()
