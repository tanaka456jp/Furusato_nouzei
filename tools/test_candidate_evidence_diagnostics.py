"""Actual physical synthetic candidate inputs: fixed evidence role, no private path or output."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import hashlib,json,unittest
import prepare_official_excel_release as prepare
from release_readiness import RELEASE_JOBS

HEAD='a'*40
NAMES=('release_runner.json','excel_acceptance.json','compile_source.json','compile_final.json',
       'display_acceptance.json','audit.json','vbaupdater_bridge.json','vbaupdater_push.json',
       'excel_gas_41_comparison.json','release_signing.json')
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

class CandidateEvidenceDiagnostics(unittest.TestCase):
    def fixture(self, root):
        root=Path(root)
        excel, display, pdf, read = [root / k for k in ('private-excel','private-display','private-pdf','private-reader')]
        for p in (excel,display,pdf,read):p.mkdir()
        book=excel/'private-workbook.xlsm';book.write_bytes(b'synthetic workbook')
        reader=read/'private-reader.exe';reader.write_bytes(b'synthetic reader')
        notice=read/'THIRD_PARTY_NOTICES.txt';notice.write_text(f'FurusatoDocumentReader.exe third-party notices\nSource HEAD: {HEAD}\n')
        report=read/'private-report.json'
        report.write_text(json.dumps({"schema":"furusato-reader-build/v1","head_sha":HEAD,"run_id":1,"run_attempt":1,
              "exe_sha256":sha(reader),"exe_authenticode":"UNSIGNED","windows_cli_accepted":True,"pdf_backend":"pypdfium2",
              "third_party_notices_sha256":sha(notice)}))
        targets=[folder/name for folder,name in zip((excel,excel,excel,excel,display,pdf,excel,excel,excel,excel),NAMES)]
        for p in targets:p.write_text('{}')
        out=root/'private-output'
        def run():
            return prepare.build_automated_candidate(HEAD,1,1,{job:"success" for job in RELEASE_JOBS if job!="ready_to_use_review"},
                       book,reader,excel,display,pdf,report,out)
        return report,targets,excel,out,run
    def test_missing_empty_oversized_role_and_no_candidate_output(self):
        for idx,name in enumerate(('reader_build.json',*NAMES)):
            for mode in ('missing','empty','oversized','directory'):
                with self.subTest(name=name,mode=mode), TemporaryDirectory(prefix="private-fixture-") as d:
                    report,targets,_,out,run=self.fixture(d)
                    p=[report,*targets][idx]
                    p.unlink()
                    if mode=='empty':p.write_bytes(b'')
                    elif mode=='oversized':
                        with p.open('wb') as f:f.truncate(2_000_001)
                    elif mode=='directory':p.mkdir()
                    with self.assertRaises(ValueError) as err:run()
                    self.assertEqual(str(err.exception),"RELEASE_EVIDENCE_FILE_MISSING_OR_OVERSIZED:"+name)
                    self.assertNotIn(d,str(err.exception))
                    self.assertFalse(out.exists())
    def test_pre_signing_receipt_only_after_signed_validation(self):
        with TemporaryDirectory() as d:
            report,targets,excel,out,run=self.fixture(d)
            targets[0].write_text('{"run_id":1,"run_attempt":1}')
            with patch('release_readiness.validate_runner',return_value={"signing_state":"SIGNED","source_workbook_sha256":"b"*64}):
                with self.assertRaisesRegex(ValueError,"^RELEASE_EVIDENCE_FILE_MISSING_OR_OVERSIZED:excel_before_signing.json$"):run()
            self.assertFalse(out.exists())
    def test_valid_and_other_invalid_payloads_unchanged(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'private-file.json';p.write_text('{"status":"PASS"}')
            self.assertEqual(prepare._candidate_evidence(p,'compile_source.json'),{'status':'PASS'})
            p.write_text('{"status":"PASS","status":"FAIL"}')
            with self.assertRaisesRegex(ValueError,"^DUPLICATE_RELEASE_EVIDENCE_JSON_KEY$"):prepare._candidate_evidence(p,'compile_source.json')
            p.write_text('[]')
            with self.assertRaisesRegex(ValueError,"^RELEASE_EVIDENCE_OBJECT_REQUIRED$"):prepare._candidate_evidence(p,'compile_source.json')
            with patch('release_readiness.read_evidence',side_effect=PermissionError('private absolute path')):
                with self.assertRaisesRegex(ValueError,"^RELEASE_EVIDENCE_IO_ERROR:compile_source.json$"):prepare._candidate_evidence(p,'compile_source.json')
if __name__=='__main__':unittest.main()
