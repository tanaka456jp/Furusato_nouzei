"""Physical artificial signing receipt consistency, NOT cryptographic attestation."""
import copy
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_STORED

import package_ready_to_use_review as packaging
import publish_excel_release as publication
import smoke_excel_release as smoke
from release_readiness import (BRANCH, REPOSITORY, RELEASE_PR, PC1,
                               EXCEL_RELEASE_STEPS, RELEASE_ARTIFACT, RELEASE_JOBS,
                               RELEASE_ZIP, read_evidence, validate_candidate_report)
from test_candidate_evidence_diagnostics import HEAD, sha
import test_candidate_evidence_diagnostics as fixture


def build(root, signed):
    """Real ZIP and receipt generation; dummy VBA structure, no signed code."""
    out, run = fixture.CandidateEvidenceDiagnostics().full_synthetic_candidate(root)
    if signed:
        excel = Path(root) / "private-excel"
        book = excel / "private-workbook.xlsm"
        source = book.read_bytes()
        source_sha = hashlib.sha256(source).hexdigest()
        sig_name = "xl/vbaProjectSignature.bin"
        with ZipFile(io.BytesIO(source)) as original, ZipFile(book, 'w', ZIP_STORED) as target:
            vba_hash = hashlib.sha256(original.read("xl/vbaProject.bin")).hexdigest()
            for name in original.namelist():
                data = original.read(name)
                if name == "[Content_Types].xml":
                    types = ET.fromstring(data)
                    ET.SubElement(types, packaging.CONTENT_TYPES + "Override",
                                  PartName="/" + sig_name,
                                  ContentType=packaging.VBA_CONTENT_TYPE + "Signature")
                    data = ET.tostring(types, encoding="utf-8")
                target.writestr(name, data)
            target.writestr(sig_name, b"synthetic-not-cryptographic" * 20)
            links = ET.Element(packaging.RELATIONSHIPS + "Relationships")
            ET.SubElement(links, packaging.RELATIONSHIPS + "Relationship",
                          Id="synthetic-signature", Target="vbaProjectSignature.bin",
                          Type=packaging.VBA_RELATIONSHIP + "Signature")
            target.writestr("xl/_rels/vbaProject.bin.rels", ET.tostring(links, encoding="utf-8"))
        final = sha(book)
        assert source_sha != final
        # Test only the receipt linkage. Existing packaging parser checks the
        # declared signature shape, and real Office SIP remains required.
        for path in Path(root).glob('private-*/**/*.json'):
            data = path.read_text().replace(source_sha, final).replace(source_sha.upper(), final.upper())
            path.write_text(data)
        original_compile = excel / "compile_source.json"
        compile_data = json.loads(original_compile.read_text())
        compile_data['workbook_sha256'] = source_sha
        original_compile.write_text(json.dumps(compile_data))
        before = excel / "excel_before_signing.json"
        before.write_text(json.dumps({'schema':'furusato-excel-acceptance/v1','status':'PASS',
                                      'workbook_sha256':source_sha}))
        signing = excel / "release_signing.json"
        signed_evidence = dict(json.loads(signing.read_text()),
            signing_state='SIGNED', availability='AVAILABLE', source_workbook_sha256=source_sha,
            signed_workbook_sha256=final, accepted_vba_project_sha256=vba_hash,
            signed_vba_project_sha256=vba_hash, signing_certificate_eku='CODE_SIGNING',
            office_vba_signed_property='OFFICE_RECOGNIZED_SIGNED_PROJECT',
            certificate_thumbprint_matched=True, signtool_verified=True, certificate_chain_verified=True,
            timestamp_verified=True, test_only=False, release_approved=False)
        signing.write_text(json.dumps(signed_evidence))
        # Preserve immutable synthetic original as independent fixture evidence.
        (Path(root) / 'before-signing.xlsm').write_bytes(source)
    result = run()
    return out, result


def mock_api_records():
    run_meta = {"id":1,"run_attempt":1,"head_sha":HEAD,"head_branch":BRANCH,
                "event":"workflow_dispatch","path":".github/workflows/workbook.yml",
                "status":"completed","conclusion":"success",
                "repository":{"full_name":REPOSITORY},"head_repository":{"full_name":REPOSITORY},
                "actor":{"type":"User","login":"tanaka456jp"},"triggering_actor":{"type":"User","login":"tanaka456jp"},
                "pull_requests":[{"number":RELEASE_PR,"head":{"ref":BRANCH,"sha":HEAD,
                                  "repo":{"name":"Furusato_nouzei"}}}]}
    jobs = [{"id":100+i,"name":name,"run_id":1,"run_attempt":1,"head_sha":HEAD,
             "status":"completed","conclusion":"success"} for i,name in enumerate(RELEASE_JOBS)]
    next(job for job in jobs if job['name']=='excel').update(
        runner_name=PC1,labels=['Windows','furusato-excel','self-hosted'],
        steps=[{'number':i+1,'name':name,'status':'completed','conclusion':'success'}
               for i,name in enumerate(EXCEL_RELEASE_STEPS)])
    artifact = {"total_count":1,"artifacts":[{"id":1000,"name":f"{RELEASE_ARTIFACT}_1-1",
                "expired":False,"workflow_run":{"id":1,"head_sha":HEAD,"head_branch":BRANCH}}]}
    return [run_meta, {'total_count':5,'jobs':jobs}, artifact]


def reader(argv, **kwargs):
    Path(argv[argv.index("--output")+1]).write_text(json.dumps({
        "status":"READY_FOR_EXCEL_CROSSCHECK","fields":{"salary_gross":7000000}}))
    return SimpleNamespace(returncode=0)


def variants(report, signed):
    """Rows are independent physical candidate JSON; archive unchanged."""
    rows = [('normal', {}, True), ('irrelevant', {'diagnostic':'more metadata'}, True),
            ('availability_conflict', {'signing_availability':
                 'SIGNING_NOT_CONFIGURED' if signed else 'AVAILABLE'}, False),
            ('availability_empty', {'signing_availability':''}, False),
            ('availability_null', {'signing_availability':None}, False),
            ('availability_object', {'signing_availability':{}}, False),
            ('source_distinct', {'source_workbook_sha256':'c'*64}, False),
            ('source_null', {'source_workbook_sha256':None}, False),
            ('source_uppercase', {'source_workbook_sha256':report['source_workbook_sha256'].upper()}, False),
            ('source_all_zeros', {'source_workbook_sha256':'0'*64}, False),
            ('nested_missing', {'signing_evidence':None}, False),
            ('nested_availability_conflict', {'signing_evidence':dict(report['signing_evidence'],
                 availability='SIGNING_NOT_CONFIGURED' if signed else 'AVAILABLE')}, False),
            ('nested_source_distinct', {'signing_evidence':dict(report['signing_evidence'],source_workbook_sha256='d'*64)}, False)]
    if not signed:
        # Same accepted UNSIGNED reason category in the package verifier, but
        # the summary and nested receipt disagree on the particular reason.
        rows.append(('different_valid_fallback_reason', {'signing_evidence':dict(report['signing_evidence'],
                    availability='X86_SIGNTOOL_NOT_FOUND')}, False))
    return rows


class CandidateSigningSummary(unittest.TestCase):
    def test_physical_signed_and_unsigned_candidate_consistency(self):
        for signed in (False, True):
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp)
                bundle, report=build(root,signed)
                receipt=bundle/'candidate.json'
                archive=bundle/RELEASE_ZIP
                original_archive=sha(archive)
                for name, updates, expected in variants(report,signed):
                    with self.subTest(signed=signed, variant=name):
                        receipt.write_text(json.dumps(dict(copy.deepcopy(report),**updates)))
                        original_receipt=sha(receipt)
                        # All consumers invoke the real shared validator.
                        if expected:
                            validate_candidate_report(read_evidence(receipt),HEAD,1,1)
                        else:
                            with self.assertRaisesRegex(ValueError,'CANDIDATE_SIGNING_SUMMARY_MISMATCH'):
                                validate_candidate_report(read_evidence(receipt),HEAD,1,1)
                        with patch.object(smoke.subprocess,'run',side_effect=reader) as call:
                            if expected:
                                smoke.smoke(bundle)
                                call.assert_called_once()
                            else:
                                with self.assertRaisesRegex(ValueError,'CANDIDATE_SIGNING_SUMMARY_MISMATCH'):
                                    smoke.smoke(bundle)
                                call.assert_not_called()
                        received=root/('download-'+name)
                        def download(*args):
                            self.assertEqual(args[:3],('run','download',1))
                            shutil.copytree(bundle,received)
                        with patch.object(publication,'approved_head'), \
                             patch.object(publication,'api',side_effect=mock_api_records()), \
                             patch.object(publication,'gh',side_effect=download) as gh:
                            if expected:
                                accepted=publication.pull_verified_candidate(1,HEAD,received)
                                self.assertEqual(accepted['release_decision'],'HOLD')
                                self.assertTrue((received/'release-report.json').is_file())
                            else:
                                with self.assertRaisesRegex(ValueError,'CANDIDATE_SIGNING_SUMMARY_MISMATCH'):
                                    publication.pull_verified_candidate(1,HEAD,received)
                                self.assertFalse((received/'release-report.json').exists())
                                self.assertFalse((received/'SHA256SUMS.txt').exists())
                            gh.assert_called_once()
                        self.assertEqual(sha(archive),original_archive)
                        self.assertEqual(sha(receipt),original_receipt)

if __name__=='__main__':unittest.main()
