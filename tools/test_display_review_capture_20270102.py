"""Regression using actual synthetic PNG/JSON and the private-scope gate only.

No real CI, Windows, user evidence, release approval, or network/publishing.
"""
import hashlib
import json
import os
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import publish_excel_release as publisher
import verify_release_display_matrix as verifier
import test_release_display_matrix as display_fixture
from record_ci_acceptance import digest_file
from release_readiness import REQUIRED, REVIEWER_ROLES, RELEASE_ZIP, SCHEMA

MODES = ("1920x1080@100", "1366x768@150")
HEAD, BOOK = display_fixture.HEAD, display_fixture.SHA


def digest(data):
    return hashlib.sha256(data).hexdigest()


def make_png(index):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))
    width, height = 500, 300
    row = bytes(value for x in range(width) for value in (index, 2 + (x // 31) % 8, 3))
    rows = (b"\0" + row) * height
    return (bytes.fromhex("89504e470d0a1a0a") +
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
            chunk(b"tEXt", b"synthetic=" + b"x" * 180) +
            chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class PhysicalScopeFixture:
    def __init__(self):
        # Reuse existing lane-specific command, viewport and link fixture,
        # but generate independently visible, distinct PNG pixels on all lanes.
        self.fixture = display_fixture.DisplayMatrixContract()
        self.fixture.setUp()
        self.folders = [self.fixture.folders[0], self.fixture.folders[2]]
        self.root = self.fixture.root
        self.candidate = self.root / "candidate"
        self.candidate.mkdir()
        (self.candidate / "candidate.json").write_bytes(b'{"synthetic":"ci-receipt"}')
        (self.candidate / RELEASE_ZIP).write_bytes(b"synthetic candidate bytes for scope-gate only")
        for mode_index, folder in enumerate(self.folders):
            source = folder / "display_review.json"
            data = json.loads(source.read_text(encoding="utf-8"))
            for i, record in enumerate(data["screenshots"]):
                image = make_png(mode_index * 4 + i + 1)
                (folder / record["file"]).write_bytes(image)
                record["sha256"] = digest(image)
                record["sampled_colors"] = 8
            source.write_bytes(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        self.originals = {folder: (folder / "display_review.json").read_bytes() for folder in self.folders}

    def close(self):
        self.fixture.doCleanups()

    def report(self):
        return {
            "candidate_verified": True, "display_modes": ["1920x1080@125"],
            "unverified_display_modes": list(MODES), "head_sha": HEAD,
            "workbook_sha256": BOOK, "archive_sha256": digest_file(self.candidate / RELEASE_ZIP),
            "candidate_receipt_sha256": digest_file(self.candidate / "candidate.json"),
        }

    def manifest(self, *, folders=None, overrides=None):
        folders = self.folders if folders is None else folders
        expected = {
            "ci_exact_commit": digest_file(self.candidate / "candidate.json"),
            "screen_1920x1080_125pct": digest_file(self.candidate / "candidate.json"),
            "distribution_integrity_and_sha256": digest_file(self.candidate / RELEASE_ZIP),
            "screen_1920x1080_100pct": digest_file(folders[0] / "display_review.json"),
            "screen_1366x768_150pct": digest_file(folders[1] / "display_review.json"),
        }
        expected.update(overrides or {})
        return {"schema": SCHEMA, "head_sha": HEAD, "checks": {
            gate: {"status": "REVIEWED", "sha256": expected[gate],
                   "reviewer_role": REVIEWER_ROLES[gate][0], "head_sha": HEAD}
            for gate in REQUIRED
        }}

    def apply(self, report, manifest, folders=None):
        folders = self.folders if folders is None else folders
        return publisher.apply_private_display_and_scope(
            report, folders[0], folders[1], manifest, self.candidate)

    @staticmethod
    def replace(path, data):
        spare = path.with_name("synthetic-replacement.tmp")
        spare.write_bytes(data)
        os.replace(spare, path)


class DisplayReviewCaptureRegression(unittest.TestCase):
    def setUp(self):
        self.fx = PhysicalScopeFixture()
        self.addCleanup(self.fx.close)

    def test_normal_mode_receipts_bound_and_bom_supported(self):
        for i, folder in enumerate(self.fx.folders):
            if i == 1:
                source = folder / "display_review.json"
                source.write_bytes(bytes.fromhex("efbbbf") + source.read_bytes())
        report = self.fx.report()
        manifest = self.fx.manifest()
        result = self.fx.apply(report, manifest)
        self.assertEqual(result["display_review_sha256"], {
            mode: digest_file(folder / "display_review.json")
            for mode, folder in zip(MODES, self.fx.folders)
        })
        self.assertEqual(report["unverified_display_modes"], [])
        self.assertTrue(report["private_manifest_v6_checked"])

    def test_post_measurement_replacement_cannot_be_bound_as_observed(self):
        for index, folder in enumerate(self.fx.folders):
            gate = ("screen_1920x1080_100pct", "screen_1366x768_150pct")[index]
            source = folder / "display_review.json"
            old = self.fx.originals[folder]
            for changed in (b'{"status":"FAIL"}', old+b" "):
                with self.subTest(mode=MODES[index], data=changed[:24]):
                    source.write_bytes(old)
                    manifest = self.fx.manifest(overrides={gate: digest(changed)})
                    report = self.fx.report()
                    before = dict(report)
                    def measure_and_replace(*args, **kwargs):
                        result = verifier.inspect_display_matrix(*args, **kwargs)
                        self.fx.replace(source, changed)
                        return result
                    with patch.object(publisher, "inspect_display_matrix", side_effect=measure_and_replace):
                        with self.assertRaisesRegex(ValueError, "MANIFEST_HASH_NOT_BOUND"):
                            self.fx.apply(report, manifest)
                    self.assertEqual(report, before)
                    self.assertEqual(source.read_bytes(), changed)
            source.write_bytes(old)

    def test_swapped_mode_folders_are_not_manifest_role_aliases(self):
        folders = list(reversed(self.fx.folders))
        report = self.fx.report()
        before = dict(report)
        manifest = self.fx.manifest(folders=folders)
        with self.assertRaisesRegex(ValueError, "MANIFEST_HASH_NOT_BOUND"):
            self.fx.apply(report, manifest, folders=folders)
        self.assertEqual(report, before)

    def test_duplicate_or_nonfinite_display_receipt_rejected(self):
        for folder in self.fx.folders:
            source = folder / "display_review.json"
            good = self.fx.originals[folder]
            malformed = (
                good.replace(b'"status":"MEASURED"', b'"status":"FAIL","status":"MEASURED"', 1),
                good.replace(b'"status":"MEASURED"', b'"status":"MEASURED","status":"MEASURED"', 1),
                good.replace(b'"display_mode_observed":true', b'"display_mode_observed":false,"display_mode_observed":true', 1),
                good[:-1] + b',"unrelated":NaN}',
                good[:-1] + b',"unrelated":Infinity}',
            )
            for raw in malformed:
                with self.subTest(mode=folder.name, receipt=raw[:32]):
                    self.assertNotEqual(raw, good)
                    source.write_bytes(raw)
                    report = self.fx.report()
                    before = dict(report)
                    manifest = self.fx.manifest()
                    with self.assertRaisesRegex(ValueError, "INVALID_DISPLAY_EVIDENCE_JSON"):
                        self.fx.apply(report, manifest)
                    self.assertEqual(report, before)
            source.write_bytes(good)

    def test_selected_receipt_replacement_before_open_is_rejected(self):
        path = self.fx.folders[0] / "display_review.json"
        old = path.read_bytes()
        updated = old.replace(b'"status":"MEASURED"', b'"status":"REJECTED"', 1)
        self.assertEqual(len(old), len(updated))
        open_original = os.open
        changed = False
        def open_with_replacement(name, flags, *args, **kwargs):
            nonlocal changed
            if Path(name) == path and not changed:
                changed = True
                self.fx.replace(path, updated)
            return open_original(name, flags, *args, **kwargs)
        with patch.object(verifier.os, "open", side_effect=open_with_replacement):
            with self.assertRaisesRegex(ValueError, "DISPLAY_EVIDENCE_JSON_CHANGED"):
                verifier.capture_display_review(path)
        self.assertTrue(changed)

    def test_missing_empty_oversize_and_symlink_receipt_hold(self):
        path = self.fx.folders[0] / "display_review.json"
        good = path.read_bytes()
        path.unlink()
        with self.assertRaisesRegex(ValueError, "DISPLAY_EVIDENCE_JSON_MISSING"):
            verifier.capture_display_review(path)
        for size in (0, 20001):
            path.write_bytes(b"x" * size)
            with self.assertRaisesRegex(ValueError, "DISPLAY_EVIDENCE_JSON_MISSING"):
                verifier.capture_display_review(path)
        path.unlink()
        linked = path.with_name("synthetic-peer.json")
        linked.write_bytes(good)
        try:
            path.symlink_to(linked)
        except (OSError, NotImplementedError):
            # Windows hosts may not have symbolic-link creation permission.
            # Do not report an unexecuted link check as a test pass.
            self.skipTest("symbolic-link creation unavailable on this host")
        with self.assertRaisesRegex(ValueError, "DISPLAY_EVIDENCE_JSON_MISSING"):
            verifier.capture_display_review(path)
        self.assertEqual(linked.read_bytes(), good)


if __name__ == "__main__":
    unittest.main(verbosity=2)
