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

    def test_notice_must_match_source_before_smoke_reader_boundary(self):
        from types import SimpleNamespace
        from collect_reader_notices import NOTICE_NAME,NOTICE_LIMIT
        import smoke_excel_release as smoke
        # The artificial PE has no code. Only the subprocess boundary is
        # simulated, explicitly not an actual Windows execution or approval.
        def reader(argv,**kwargs):
            Path(argv[argv.index("--output")+1]).write_text(json.dumps({
                "status":"READY_FOR_EXCEL_CROSSCHECK","fields":{"salary_gross":7000000}}))
            return SimpleNamespace(returncode=0)
        for mode in ('valid','missing','empty','bad_digest','wrong_head_same_digest',
                     'bad_header_same_digest','invalid_utf8_same_digest','oversized','directory',
                     'second_head_same_digest','repeated_head_same_digest','valid_body_mentions'):
            with self.subTest(mode=mode), TemporaryDirectory() as root:
                out,run=self.full_synthetic_candidate(root);receipt=run()
                notice=out/NOTICE_NAME
                if mode=='missing':notice.unlink()
                elif mode=='empty':notice.write_bytes(b"")
                elif mode=='bad_digest':notice.write_bytes(notice.read_bytes()+b"changed")
                elif mode=='wrong_head_same_digest':
                    notice.write_bytes(notice.read_bytes().replace(HEAD.encode(),b'b'*40))
                elif mode=='bad_header_same_digest':
                    notice.write_bytes(b"another notice\nSource HEAD: "+HEAD.encode()+b"\n")
                elif mode=='invalid_utf8_same_digest':
                    notice.write_bytes(notice.read_bytes()+b"\xff")
                elif mode=='oversized':
                    with notice.open('wb') as f:f.truncate(NOTICE_LIMIT+1)
                elif mode=='directory':notice.unlink();notice.mkdir()
                if mode=='second_head_same_digest':
                    notice.write_bytes(notice.read_bytes()+b'\nLicense\r\nSource HEAD: '+b'b'*40+b'\r\n')
                elif mode=='repeated_head_same_digest':
                    notice.write_bytes(notice.read_bytes()+b'\nFurusatoDocumentReader.exe third-party notices\nSource HEAD: '+HEAD.encode()+b'\n')
                elif mode=='valid_body_mentions':
                    notice.write_bytes(notice.read_bytes()+b'\nLicense text discussing Source HEAD: metadata.\n')
                if mode in ('wrong_head_same_digest','bad_header_same_digest','invalid_utf8_same_digest',
                            'second_head_same_digest','repeated_head_same_digest','valid_body_mentions'):
                    receipt['third_party_notices_sha256']=sha(notice)
                    (out/'candidate.json').write_text(json.dumps(receipt))
                archive_bytes=(out/'candidate.json').read_bytes()
                with patch.object(smoke.subprocess,"run",side_effect=reader) as invoke:
                    if mode in ('valid','valid_body_mentions'):
                        smoke.smoke(out)
                        invoke.assert_called_once()
                    else:
                        with self.assertRaisesRegex(ValueError,"RELEASE_SMOKE_THIRD_PARTY_NOTICES_MISMATCH"):
                            smoke.smoke(out)
                        invoke.assert_not_called()
                self.assertEqual((out/'candidate.json').read_bytes(),archive_bytes)

    def test_notice_source_binding_in_candidate_acquisition(self):
        from collect_reader_notices import NOTICE_NAME,NOTICE_LIMIT
        from release_readiness import (BRANCH,REPOSITORY,RELEASE_PR,PC1,EXCEL_RELEASE_STEPS,
                                       RELEASE_ARTIFACT)
        import shutil
        import publish_excel_release as publication
        run_meta={"id":1,"run_attempt":1,"head_sha":HEAD,"head_branch":BRANCH,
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
        artifact={"total_count":1,"artifacts":[{"id":1000,"name":f"{RELEASE_ARTIFACT}_1-1",
                   "expired":False,"workflow_run":{"id":1,"head_sha":HEAD,"head_branch":BRANCH}}]}
        for mode in ('valid','wrong_head_same_digest','bad_header_same_digest',
                     'invalid_utf8_same_digest','bad_digest','empty','oversized',
                     'second_head_same_digest','repeated_head_same_digest','valid_body_mentions'):
            with self.subTest(mode=mode), TemporaryDirectory() as root:
                out,run=self.full_synthetic_candidate(root);receipt=run()
                notice=out/NOTICE_NAME
                if mode=='wrong_head_same_digest':
                    notice.write_bytes(notice.read_bytes().replace(HEAD.encode(),b'b'*40))
                elif mode=='bad_header_same_digest':
                    notice.write_bytes(b"another notice\nSource HEAD: "+HEAD.encode()+b"\n")
                elif mode=='invalid_utf8_same_digest':notice.write_bytes(notice.read_bytes()+b"\xff")
                elif mode=='bad_digest':notice.write_bytes(notice.read_bytes()+b"changed")
                elif mode=='empty':notice.write_bytes(b"")
                elif mode=='oversized':
                    with notice.open('wb') as f:f.truncate(NOTICE_LIMIT+1)
                if mode=='second_head_same_digest':
                    notice.write_bytes(notice.read_bytes()+b'\nLicense\r\nSource HEAD: '+b'b'*40+b'\r\n')
                elif mode=='repeated_head_same_digest':
                    notice.write_bytes(notice.read_bytes()+b'\nFurusatoDocumentReader.exe third-party notices\nSource HEAD: '+HEAD.encode()+b'\n')
                elif mode=='valid_body_mentions':
                    notice.write_bytes(notice.read_bytes()+b'\nLicense text discussing Source HEAD: metadata.\n')
                if mode in ('wrong_head_same_digest','bad_header_same_digest','invalid_utf8_same_digest',
                            'second_head_same_digest','repeated_head_same_digest','valid_body_mentions'):
                    receipt['third_party_notices_sha256']=sha(notice)
                    (out/'candidate.json').write_text(json.dumps(receipt))
                received=Path(root)/"mock-download"
                def download(*args):
                    self.assertEqual(args[:3],("run","download",1))
                    shutil.copytree(out,received)
                with patch.object(publication,"approved_head"), \
                     patch.object(publication,"api",side_effect=[run_meta,{"total_count":5,"jobs":jobs},artifact]), \
                     patch.object(publication,"gh",side_effect=download) as gh:
                    if mode in ('valid','valid_body_mentions'):
                        verified=publication.pull_verified_candidate(1,HEAD,received)
                        self.assertEqual(verified['release_decision'],'HOLD')
                        self.assertTrue((received/'release-report.json').is_file())
                    else:
                        with self.assertRaisesRegex(ValueError,"GITHUB_CANDIDATE_THIRD_PARTY_NOTICES_MISMATCH"):
                            publication.pull_verified_candidate(1,HEAD,received)
                        self.assertFalse((received/'release-report.json').exists())
                        self.assertFalse((received/'SHA256SUMS.txt').exists())
                    gh.assert_called_once()

    def test_notice_preflight_at_publication_boundary(self):
        import publish_excel_release as publication
        from collect_reader_notices import NOTICE_NAME
        from release_readiness import RELEASE_ZIP
        # Publication approval is mocked only to isolate the local file
        # gate. The very next step raises a sentinel; no external side
        # effect, no actual approval, and no real publish can occur.
        for mode in ('valid','wrong_head_same_digest','bad_header_same_digest','bad_digest',
                     'second_head_same_digest','repeated_head_same_digest','valid_body_mentions'):
            with self.subTest(mode=mode),TemporaryDirectory() as root:
                out,run=self.full_synthetic_candidate(root);receipt=run()
                notice=out/NOTICE_NAME
                if mode=='wrong_head_same_digest':
                    notice.write_bytes(notice.read_bytes().replace(HEAD.encode(),b'b'*40))
                elif mode=='bad_header_same_digest':
                    notice.write_bytes(b"another notice\nSource HEAD: "+HEAD.encode()+b"\n")
                elif mode=='bad_digest':notice.write_bytes(notice.read_bytes()+b"changed")
                if mode=='second_head_same_digest':
                    notice.write_bytes(notice.read_bytes()+b'\nLicense\r\nSource HEAD: '+b'b'*40+b'\r\n')
                elif mode=='repeated_head_same_digest':
                    notice.write_bytes(notice.read_bytes()+b'\nFurusatoDocumentReader.exe third-party notices\nSource HEAD: '+HEAD.encode()+b'\n')
                elif mode=='valid_body_mentions':
                    notice.write_bytes(notice.read_bytes()+b'\nLicense text discussing Source HEAD: metadata.\n')
                if mode in ('wrong_head_same_digest','bad_header_same_digest',
                            'second_head_same_digest','repeated_head_same_digest','valid_body_mentions'):
                    receipt['third_party_notices_sha256']=sha(notice)
                (out/'SHA256SUMS.txt').write_text(
                    f'{receipt["archive_sha256"]}  {RELEASE_ZIP}\n'
                    f'{receipt["third_party_notices_sha256"]}  {NOTICE_NAME}\n',encoding='ascii')
                with patch.object(publication,"require_publication_clearance") as clearance, \
                     patch.object(publication,"approved_head",side_effect=RuntimeError("synthetic cutoff")) as boundary, \
                     patch.object(publication,"gh") as gh,patch.object(publication,"api") as api:
                    if mode in ('valid','valid_body_mentions'):
                        with self.assertRaisesRegex(RuntimeError,"synthetic cutoff"):
                            publication.publish(out,receipt)
                        boundary.assert_called_once()
                    else:
                        with self.assertRaisesRegex(ValueError,"APPROVED_ZIP_OR_CHECKSUM_CHANGED"):
                            publication.publish(out,receipt)
                        boundary.assert_not_called()
                    clearance.assert_called_once()
                    gh.assert_not_called();api.assert_not_called()

if __name__=='__main__':unittest.main()
