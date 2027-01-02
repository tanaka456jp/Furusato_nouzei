"""Actual synthetic XLSM/PE/ZIP acquisition and local receipt binding; no live CI."""
import copy
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import publish_excel_release as publisher
import verify_release_display_matrix as display
from release_readiness import (BRANCH, REPOSITORY, RELEASE_PR, PC1, EXCEL_RELEASE_STEPS,
                               RELEASE_ARTIFACT, RELEASE_JOBS, RELEASE_ZIP, REQUIRED, REVIEWER_ROLES, SCHEMA)
import test_candidate_evidence_diagnostics as acquisition_fixture
HEAD = acquisition_fixture.HEAD
from test_display_review_capture_20270102 import PhysicalScopeFixture

MODES=("1920x1080@100","1366x768@150")


def digest(data):return hashlib.sha256(data).hexdigest()


def file_hash(path):return digest(path.read_bytes())


def meta():
    run={"id":1,"run_attempt":1,"head_sha":HEAD,"head_branch":BRANCH,
         "event":"workflow_dispatch","path":".github/workflows/workbook.yml",
         "status":"completed","conclusion":"success","repository":{"full_name":REPOSITORY},
         "head_repository":{"full_name":REPOSITORY},"actor":{"type":"User","login":"tanaka456jp"},
         "triggering_actor":{"type":"User","login":"tanaka456jp"},
         "pull_requests":[{"number":RELEASE_PR,"head":{"ref":BRANCH,"sha":HEAD,"repo":{"name":"Furusato_nouzei"}}}]}
    jobs=[{"id":100+i,"name":name,"run_id":1,"run_attempt":1,"head_sha":HEAD,
           "status":"completed","conclusion":"success"} for i,name in enumerate(RELEASE_JOBS)]
    excel=next(x for x in jobs if x["name"]=="excel")
    excel.update(runner_name=PC1,labels=["Windows","furusato-excel","self-hosted"],
                 steps=[{"number":i+1,"name":name,"status":"completed","conclusion":"success"}
                        for i,name in enumerate(EXCEL_RELEASE_STEPS)])
    artifacts={"total_count":1,"artifacts":[{"id":1000,"name":f"{RELEASE_ARTIFACT}_1-1",
                 "expired":False,"workflow_run":{"id":1,"head_sha":HEAD,"head_branch":BRANCH}}]}
    return [run,{"total_count":5,"jobs":jobs},artifacts]


def replace(path, raw):
    spare=path.with_name("synthetic-peer.tmp")
    spare.write_bytes(raw);os.replace(spare,path)


def acquire(root, scenario):
    # These physical package files are synthetic structural fixtures; never
    # start reader EXE or Excel. Only remote reads/download are mocked.
    src,build=acquisition_fixture.CandidateEvidenceDiagnostics().full_synthetic_candidate(root);expected=build()
    received=Path(root)/"synthetic-download";receipt=received/"candidate.json"
    source=src/"candidate.json";valid=source.read_bytes()
    if scenario=="bom":
        valid=bytes.fromhex("efbbbf")+valid;source.write_bytes(valid)
    if scenario=="provided_hash":
        obj=json.loads(valid);obj["candidate_receipt_sha256"]="c"*64
        valid=json.dumps(obj).encode();source.write_bytes(valid)
    if scenario=="oversize":
        source.write_bytes(b"x"*2_000_001)
    if scenario=="duplicate":
        source.write_bytes(b'{"run_id":99,'+valid[1:])
    def download(*args):
        assert args[:3]==("run","download",1)
        shutil.copytree(src,received)
        if scenario=="symlink":
            peer=Path(root)/"synthetic-link-source.json";peer.write_bytes(valid)
            receipt.unlink();receipt.symlink_to(peer)
    original_verify=publisher.verify_distribution
    def verify_and_replace(*args,**kwargs):
        verified=original_verify(*args,**kwargs)
        if scenario=="during_fail":replace(receipt,b'{"status":"FAIL"}')
        if scenario=="during_equivalent":replace(receipt,valid+b" ")
        return verified
    with patch.object(publisher,"approved_head"),patch.object(publisher,"api",side_effect=meta()),          patch.object(publisher,"gh",side_effect=download) as remote,          patch.object(publisher,"verify_distribution",side_effect=verify_and_replace):
        try:
            report=publisher.pull_verified_candidate(1,HEAD,received)
            status="PASS";category=None
        except ValueError as exc:
            report=None;status="HOLD";category=str(exc)
        remote.assert_called_once()
    if status=="HOLD":
        assert not (received/"release-report.json").exists()
        assert not (received/"SHA256SUMS.txt").exists()
    else:
        assert report["release_decision"]=="HOLD"
        assert report["archive_sha256"]==expected["archive_sha256"]
        assert (received/"release-report.json").exists()
    return status,category,report,received,valid


def scope_case(root, scenario, *, old=False):
    status,category,report,received,valid=acquire(root,"valid")
    assert status=="PASS",(status,category)
    fx=PhysicalScopeFixture()
    try:
        for folder in fx.folders:
            receipt=folder/"display_review.json"
            data=json.loads(receipt.read_bytes())
            data["source_head"]=HEAD
            data["workbook_sha256"]=report["workbook_sha256"]
            receipt.write_text(json.dumps(data),encoding="utf-8")
        path=received/"candidate.json";before=copy.deepcopy(report)
        changed=b'{"status":"FAIL","head_sha":"not-the-verified-source"}'
        expected=file_hash(path)
        if scenario=="after_fail":
            replace(path,changed);expected=digest(changed)
        if scenario=="after_equivalent":
            replace(path,valid+b" ");expected=digest(valid+b" ")
        if scenario=="after_fail_manifest_original":
            replace(path,changed)
        if scenario=="during_display":
            expected=digest(changed)
        if scenario=="missing_anchor":
            report.pop("candidate_receipt_sha256",None);before=copy.deepcopy(report)
        if scenario=="invalid_anchor":
            report["candidate_receipt_sha256"]="f"*64;before=copy.deepcopy(report)
        hashes={"ci_exact_commit":expected,
                "screen_1920x1080_125pct":expected,
                "screen_1920x1080_100pct":file_hash(fx.folders[0]/"display_review.json"),
                "screen_1366x768_150pct":file_hash(fx.folders[1]/"display_review.json"),
                "distribution_integrity_and_sha256":file_hash(received/RELEASE_ZIP)}
        manifest={"schema":SCHEMA,"head_sha":HEAD,"checks":{
            gate:{"status":"REVIEWED","sha256":hashes[gate],"reviewer_role":REVIEWER_ROLES[gate][0],"head_sha":HEAD}
            for gate in REQUIRED}}
        def measure(*args,**kwargs):
            summary=display.inspect_display_matrix(*args,**kwargs)
            if scenario=="during_display":replace(path,changed)
            return summary
        with patch.object(publisher,"inspect_display_matrix",side_effect=measure):
            try:
                publisher.apply_private_display_and_scope(report,*fx.folders,manifest,received)
                outcome="PASS";reason=None
            except ValueError as exc:
                outcome="HOLD";reason=str(exc)
        if outcome=="HOLD":assert report==before
        else:assert report["private_manifest_v6_checked"] and report["unverified_display_modes"]==[]
        return outcome,reason
    finally:fx.close()


ACQUIRE_CASES=("valid","bom","provided_hash","during_fail","during_equivalent","duplicate","oversize")
SCOPE_CASES=("normal","after_fail","after_equivalent","after_fail_manifest_original","during_display","missing_anchor","invalid_anchor")


class CiCandidateReceiptCapture(unittest.TestCase):
    def test_actual_acquisition_exact_bytes(self):
        for scenario in ACQUIRE_CASES:
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as td:
                status,category,report,received,valid=acquire(td,scenario)
                if scenario in ("valid","bom","provided_hash"):
                    self.assertEqual(status,"PASS")
                    self.assertEqual(report["candidate_receipt_sha256"],digest(valid))
                    self.assertEqual(json.loads((received/"release-report.json").read_text())["candidate_receipt_sha256"],digest(valid))
                else:self.assertEqual(status,"HOLD",category)
    def test_exact_ci_receipt_owns_both_manifest_roles(self):
        for scenario in SCOPE_CASES:
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as td:
                outcome,reason=scope_case(td,scenario)
                self.assertEqual(outcome,"PASS" if scenario=="normal" else "HOLD",reason)
    def test_linked_receipt_capture_refused(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"synthetic-receipt.json";peer=Path(td)/"synthetic-peer.json"
            peer.write_bytes(b'{"synthetic":"receipt"}')
            try:path.symlink_to(peer)
            except (OSError,NotImplementedError):self.skipTest("link creation unavailable")
            with self.assertRaises(ValueError):publisher.capture_ci_candidate_receipt(path)
            self.assertEqual(peer.read_bytes(),b'{"synthetic":"receipt"}')


if __name__=="__main__":unittest.main(verbosity=2)
