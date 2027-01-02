"""CLI receipt output is exclusive; actual local synthetic ZIP, no release authority."""
import contextlib, hashlib, io, json, os, sys, unittest, zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import verify_distribution_integrity as integrity

class OutputSafety(unittest.TestCase):
    def setUp(self):
        td=TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name);self.package=self.root/'synthetic.zip'
        with zipfile.ZipFile(self.package,'w',zipfile.ZIP_DEFLATED) as archive:
            for name in integrity.REQUIRED:
                archive.writestr(name,b'MZsynthetic' if name.endswith('.exe') else b'synthetic')
        self.original=self.package.read_bytes()
        self.digest=hashlib.sha256(self.original).hexdigest()
        self.output=self.root/'receipt.json'
    def cli(self,out=None):
        a=['verify_distribution_integrity',str(self.package),'--expected-sha256',self.digest]
        if out is not None:a+=['--output',str(out)]
        with patch.object(sys,'argv',a),contextlib.redirect_stdout(io.StringIO()):return integrity.main()
    def test_normal_output_and_no_output(self):
        self.assertEqual(self.cli(),0);self.assertEqual(self.cli(self.output),0)
        r=json.loads(self.output.read_text());self.assertEqual(r['archive_sha256'],self.digest)
        self.assertEqual(r['release_decision'],'HOLD');self.assertEqual(self.package.read_bytes(),self.original)
    def test_source_and_existing_receipt_preserved(self):
        for out in (self.package,self.output):
            with self.subTest(out=out):
                if out==self.output:out.write_bytes(b'older-peer')
                original=out.read_bytes()
                with self.assertRaisesRegex(ValueError,'^REFUSE_TO_OVERWRITE_EXISTING_INTEGRITY_OUTPUT$'):self.cli(out)
                self.assertEqual(out.read_bytes(),original)
                self.assertEqual(self.package.read_bytes(),self.original)
    @unittest.skipUnless(hasattr(os,'link') and hasattr(os,'symlink'),'link APIs unavailable')
    def test_alias_and_dangling_links_rejected(self):
        target=self.root/'must-not-create'
        for kind in ('hard','sym','dangling'):
            with self.subTest(kind=kind):
                if kind=='hard':
                    try:os.link(self.package,self.output)
                    except OSError:self.skipTest('hardlink unavailable')
                else:
                    try:self.output.symlink_to(target if kind=='dangling' else self.package)
                    except OSError:self.skipTest('symlink unavailable')
                with self.assertRaisesRegex(ValueError,'^REFUSE_TO_OVERWRITE_EXISTING_INTEGRITY_OUTPUT$'):self.cli(self.output)
                self.assertEqual(self.package.read_bytes(),self.original)
                self.assertFalse(target.exists());self.output.unlink()
    def test_late_peer_during_open_not_overwritten(self):
        orig=Path.open
        def open_with_peer(path,*args,**kw):
            if path==self.output and not path.exists():
                with orig(path,'xb') as f:f.write(b'late-peer')
            return orig(path,*args,**kw)
        with patch.object(Path,'open',open_with_peer):
            with self.assertRaisesRegex(ValueError,'^REFUSE_TO_OVERWRITE_EXISTING_INTEGRITY_OUTPUT$'):self.cli(self.output)
        self.assertEqual(self.output.read_bytes(),b'late-peer')
        self.assertEqual(self.package.read_bytes(),self.original)
    def test_invalid_input_does_not_create_output(self):
        self.package.write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'PACKAGE_SHA256_MISMATCH'):self.cli(self.output)
        self.assertFalse(self.output.exists())
if __name__=='__main__':unittest.main()
