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
    def full_synthetic_candidate(self, root, *, reader_changes=None, runner_changes=None):
        """Physical artificial XLSM/PE structures; no executable is ever run."""
        from io import BytesIO
        from random import Random
        import struct
        from xml.etree import ElementTree as ET
        from zipfile import ZipFile, ZIP_STORED
        from test_excel_release_candidate import workbook_bytes
        from test_automated_excel_release import BOOK, runner_records
        import package_ready_to_use_review as packaging
        report,targets,excel,out,run=self.fixture(root)
        book=excel/'private-workbook.xlsm'
        with ZipFile(BytesIO(workbook_bytes())) as source, ZipFile(book,'w',ZIP_STORED) as target:
            for name in source.namelist():
                data=source.read(name)
                if name=='[Content_Types].xml':
                    types=ET.fromstring(data)
                    for child in types:
                        if child.get('PartName')=='/xl/workbook.xml':
                            child.set('ContentType','application/vnd.ms-excel.sheet.macroEnabled.main+xml')
                    ET.SubElement(types,packaging.CONTENT_TYPES+'Override',
                                  PartName='/xl/vbaProject.bin',ContentType=packaging.VBA_CONTENT_TYPE)
                    data=ET.tostring(types,encoding='utf-8')
                elif name=='xl/_rels/workbook.xml.rels':
                    rels=ET.fromstring(data)
                    ET.SubElement(rels,packaging.RELATIONSHIPS+'Relationship',Id='synthetic-vba',
                        Type=packaging.VBA_RELATIONSHIP,Target='vbaProject.bin')
                    data=ET.tostring(rels,encoding='utf-8')
                target.writestr(name,data)
            target.writestr('xl/vbaProject.bin',bytes.fromhex('D0CF11E0A1B11AE1')+b'synthetic'*200)
            target.writestr('padding.bin',Random(314159).randbytes(105000))
        # Only a minimal synthetic PE header shape, with no executable code,
        # accepted by the existing package parser. Not Windows CLI evidence.
        reader=report.with_name('private-reader.exe')
        image=bytearray(24000)
        image[:2]=b'MZ'
        struct.pack_into('<I',image,0x3c,0x80)
        image[0x80:0x84]=b'PE\0\0'
        struct.pack_into('<H',image,0x80+20,224)
        struct.pack_into('<H',image,0x80+24,0x10b)
        struct.pack_into('<I',image,0x80+24+96-4,16)
        reader.write_bytes(image)
        rd=json.loads(report.read_text());rd['exe_sha256']=sha(reader)
        rd.update(reader_changes or {});report.write_text(json.dumps(rd))
        digest=sha(book)
        values=json.loads(json.dumps(runner_records()).replace(BOOK,digest).replace(BOOK.upper(),digest.upper()))
        values[0].update(run_id=1,run_attempt=1)
        values[0].update(runner_changes or {})
        for p,val in zip(targets,values):
            p.write_text(json.dumps(val))
        return out,run

    def test_actual_candidate_requires_typed_run_and_reader_receipt(self):
        matrices=(('reader','run_id'),('reader','run_attempt'),
                  ('runner','run_id'),('runner','run_attempt'),
                  ('reader','windows_cli_accepted'))
        # Physically build one valid artificial ZIP control; malformed numeric
        # counter and status evidence must stop before any output directory.
        with TemporaryDirectory() as root:
            out,run=self.full_synthetic_candidate(root)
            receipt=run()
            self.assertEqual(receipt['release_decision'],'AWAITING_LIVE_GITHUB_VERIFICATION')
            self.assertEqual(type(receipt['run_id']),int)
            self.assertTrue((out/'candidate.json').is_file())
        for source,field in matrices:
            variants=(1,1.0,False,'true',None) if field=='windows_cli_accepted' else (True,1.0,False,'1',None)
            for value in variants:
                with self.subTest(source=source,field=field,value=value), TemporaryDirectory() as root:
                    options={'reader_changes' if source=='reader' else 'runner_changes':{field:value}}
                    out,run=self.full_synthetic_candidate(root,**options)
                    expected=('READER_BUILD_OR_AUTHENTICODE_EVIDENCE_MISMATCH' if source=='reader'
                              else 'EXCEL_RUNNER_WRONG_RUN_ATTEMPT')
                    with self.assertRaisesRegex(ValueError,expected):run()
                    self.assertFalse(out.exists())

    def test_candidate_receipt_keeps_exact_integer_counter_identity(self):
        from release_readiness import validate_candidate_report,read_evidence
        with TemporaryDirectory() as root:
            out,run=self.full_synthetic_candidate(root)
            correct=run()
            path=out/'candidate.json'
            self.assertEqual(validate_candidate_report(read_evidence(path),HEAD,1,1),correct)
            for key in ('run_id','run_attempt'):
                for value in (True,1.0,False,'1',None):
                    with self.subTest(key=key,value=value):
                        path.write_text(json.dumps(dict(correct,**{key:value})))
                        with self.assertRaisesRegex(ValueError,"CI_CANDIDATE_WRONG_BUILD_OR_INCOMPLETE"):
                            validate_candidate_report(read_evidence(path),HEAD,1,1)

    def test_live_run_and_job_identity_requires_integer_json(self):
        from release_readiness import (BRANCH,REPOSITORY,RELEASE_PR,PC1,EXCEL_RELEASE_STEPS,
                                       read_evidence,validate_github)
        import copy
        run={"id":1,"run_attempt":1,"head_sha":HEAD,"head_branch":BRANCH,
             "event":"workflow_dispatch","path":".github/workflows/workbook.yml",
             "status":"completed","conclusion":"success",
             "repository":{"full_name":REPOSITORY},"head_repository":{"full_name":REPOSITORY},
             "actor":{"type":"User","login":"tanaka456jp"},
             "triggering_actor":{"type":"User","login":"tanaka456jp"},
             "pull_requests":[{"number":RELEASE_PR,"head":{"ref":BRANCH,"sha":HEAD,
                                "repo":{"name":"Furusato_nouzei"}}}]}
        jobs=[{"id":100+i,"name":name,"run_id":1,"run_attempt":1,"head_sha":HEAD,
               "status":"completed","conclusion":"success"} for i,name in enumerate(RELEASE_JOBS)]
        excel=next(job for job in jobs if job['name']=='excel')
        excel.update(runner_name=PC1,labels=["Windows","furusato-excel","self-hosted"],
                     steps=[{"number":i+1,"name":name,"status":"completed","conclusion":"success"}
                            for i,name in enumerate(EXCEL_RELEASE_STEPS)])
        with TemporaryDirectory() as root:
            path=Path(root)/'synthetic_live_run.json'
            path.write_text(json.dumps(run))
            self.assertEqual(len(validate_github(read_evidence(path),jobs,HEAD,1)),5)
            for field in ('id','run_attempt'):
                for value in (True,1.0,False,'1',None):
                    with self.subTest(run_field=field,value=value):
                        path.write_text(json.dumps(dict(run,**{field:value})))
                        with self.assertRaises(ValueError):
                            validate_github(read_evidence(path),jobs,HEAD,1)
            for field in ('run_id','run_attempt'):
                for value in (True,1.0,False,'1',None):
                    with self.subTest(job_field=field,value=value):
                        copy_jobs=copy.deepcopy(jobs);copy_jobs[0][field]=value
                        jobs_path=Path(root)/'synthetic_jobs.json'
                        jobs_path.write_text(json.dumps({"jobs":copy_jobs}))
                        with self.assertRaises(ValueError):
                            validate_github(run,read_evidence(jobs_path)["jobs"],HEAD,1)

if __name__=='__main__':unittest.main()
