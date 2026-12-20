"""Use CLI with scratch synthetic documents only; no original business files."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import withholding_reader as reader

FIXTURE=b'{"schema":"furusato-withholding/v1","year":2025,"fields":{"salary_gross":5000000,"income_tax_withheld":0,"social_insurance":700000}}'
CLI=Path(reader.__file__)

def run(src,out,bridge=None):
    cmd=[sys.executable,"-B",str(CLI),"--input",str(src),"--output",str(out)]
    if bridge is not None:
        cmd+=["--bridge",str(bridge)]
    return subprocess.run(cmd,text=True,capture_output=True,check=False,timeout=10)

class OriginalProtection(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src=self.root/"original.json"
        self.src.write_bytes(FIXTURE)
        self.out=self.root/"report.json"
        self.bridge=self.root/"bridge.tsv"

    def assertRejected(self,r):
        self.assertEqual((r.returncode,r.stdout,r.stderr.strip()),(2,"","READ_ERROR_ValueError"))
        self.assertEqual(self.src.read_bytes(),FIXTURE)

    def test_same_literal_input_and_output_is_rejected(self):
        self.assertRejected(run(self.src,self.src))
        self.assertFalse(self.bridge.exists())

    def test_same_input_as_bridge_is_rejected_before_creating_other_output(self):
        self.assertRejected(run(self.src,self.out,self.src))
        self.assertFalse(self.out.exists())

    def test_same_two_outputs_are_rejected_before_creating_either(self):
        self.assertRejected(run(self.src,self.out,self.out))
        self.assertFalse(self.out.exists())

    def test_normalized_aliases_rejected(self):
        (self.root/"sub").mkdir()
        aliased=self.root/"sub"/".."/self.src.name
        self.assertRejected(run(self.src,aliased,self.bridge))
        self.assertFalse(self.bridge.exists())

    def test_hard_link_to_input_is_rejected(self):
        link=self.root/"hard.json"
        os.link(self.src,link)
        self.assertRejected(run(self.src,link,self.bridge))
        self.assertFalse(self.bridge.exists())

    def test_symbolic_link_to_input_is_rejected(self):
        link=self.root/"symlink.json"
        try:
            link.symlink_to(self.src)
        except OSError as exc:
            if os.name=="nt" and getattr(exc,"winerror",None)==1314:
                self.skipTest("Windows symbolic-link privilege unavailable")
            raise
        self.assertRejected(run(self.src,link,self.bridge))
        self.assertFalse(self.bridge.exists())

    def test_distinct_targets_publish_same_report_shapes_normally(self):
        r=run(self.src,self.out,self.bridge)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(self.src.read_bytes(),FIXTURE)
        self.assertEqual(json.loads(self.out.read_text())["fields"]["salary_gross"],5000000)
        self.assertIn("salary_gross\t5000000",self.bridge.read_text())

if __name__=="__main__":
    unittest.main()
