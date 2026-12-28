"""Excel export stage, synthetic namespace/FS checks. Does NOT execute VBA or Excel."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import re
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest


def proc(name):
    text = os.environ.get("FURUSATO_STAGE_VBA")
    if text is None:
        text = (Path(__file__).resolve().parents[1] / "vba/TaxLawUpdater.bas").read_text("utf-8")
    m = re.search(r"^(?:Private|Public) (?:Function|Sub) " + name + r"\(.*?^End (?:Sub|Function)$", text, re.M | re.S)
    return m.group()


def legacy_exhaustion(directory, suffix):
    """Faithful fixed-second candidate enumeration and failed-path cleanup."""
    for i in range(1, 1001):
        temporary = directory / ("_furusato_%s_stamp_%d.%s" % ("case" if suffix=="xlsm" else "pdf", i, suffix))
        if not temporary.is_file():
            return
    temporary.unlink()  # old VBA Failed => DeleteFile last candidate


def guarded_model(folder, ext, stage_name, event):
    """POSIX filesystem analogy. Publication link/unlink represents no-overwrite move, not NTFS certification."""
    stage = None
    cleanup_leaf = None
    dest = folder / ("target." + ext)
    proposed = folder / stage_name
    try:
        if dest.exists():
            return "HOLD"
        proposed.mkdir()
        stage = proposed
        leaf = stage / ("result." + ext)
        if event == "unexpected-peer":
            (stage / "unrecognised").write_bytes(b"unrelated")
        if event == "pre-write-peer":
            leaf.write_bytes(b"other-party")
        if event == "pre-write-error" or leaf.exists():
            return "HOLD"
        cleanup_leaf = leaf
        leaf.write_bytes(b"partial" if event == "partial" else b"new-file")
        if event == "partial":
            return "HOLD"
        if event == "destination-race":
            dest.write_bytes(b"late-peer")
        os.link(leaf, dest)
        leaf.unlink()
        cleanup_leaf = None
        return "published"
    except FileExistsError:
        return "HOLD"
    finally:
        if stage is not None:
            if cleanup_leaf is not None and cleanup_leaf.exists():
                cleanup_leaf.unlink()
            try:
                stage.rmdir()
            except OSError:
                pass  # nonempty / denied is not permission to recurse


class StageContract(unittest.TestCase):
    def test_source_pins_ownership_boundary(self):
        claim, release = proc("ClaimExportStage"), proc("ReleaseExportStage")
        self.assertIn("MkDir proposed\n    ClaimExportStage = proposed", claim)
        self.assertNotIn("Resume Next", claim)
        self.assertIn("If Len(stage) = 0 Then Exit Sub", release)
        self.assertIn("RmDir stage", release)
        self.assertNotIn("DeleteFolder", release)
        for name, ext, minimum in [("SaveCaseToFile", "xlsm", 20000), ("ExportDetailsToFile", "pdf", 500)]:
            body = proc(name)
            dest = body.index("destination = fso.GetAbsolutePathName(destination)")
            acquire = body.index("stage = ClaimExportStage(fso, folder)")
            self.assertLess(dest, acquire)
            self.assertLess(body.index("fso.FolderExists(destination)"), acquire)
            self.assertLess(acquire, body.index('leaf = fso.BuildPath(stage, "result.' + ext + '")'))
            self.assertNotIn("For i = 1 To 1000", body)
            self.assertIn("fso.GetFile(temporary).Size < " + str(minimum), body)
            self.assertIn("fso.MoveFile temporary, destination\n    temporary = vbNullString", body)
            self.assertEqual(body.count("temporary = leaf"), body.count("If fso.FileExists(leaf) Or fso.FolderExists(leaf)"))
            self.assertIn("If Not fso Is Nothing Then ReleaseExportStage fso, stage, temporary", body)

    def test_old_1000th_is_lost_new_preserves_all(self):
        for ext, stem in (("xlsm", "case"), ("pdf", "pdf")):
            with self.subTest(ext=ext), TemporaryDirectory() as tmp:
                base = Path(tmp)
                files = [base / f"_furusato_{stem}_stamp_{n}.{ext}" for n in range(1, 1001)]
                for i, f in enumerate(files):
                    f.write_bytes(str(i).encode())
                legacy_exhaustion(base, ext)
                self.assertFalse(files[-1].exists())
                files[-1].write_bytes(b"999")
                self.assertEqual(guarded_model(base, ext, "private.tmp", "success"), "published")
                self.assertTrue(all(f.read_bytes() == str(i).encode() for i, f in enumerate(files)))
                self.assertFalse((base / "private.tmp").exists())

    def test_races_failures_and_unknowns(self):
        for ext in ("xlsm", "pdf"):
            for event in ("success", "preexisting-dir", "preexisting-file", "pre-write-error",
                          "pre-write-peer", "partial", "destination-race", "unexpected-peer"):
                with self.subTest(ext=ext, event=event), TemporaryDirectory() as tmp:
                    base = Path(tmp)
                    s = base / "private.tmp"
                    if event == "preexisting-dir":
                        s.mkdir()
                        (s / ("result." + ext)).write_bytes(b"preexisting")
                    if event == "preexisting-file":
                        s.write_bytes(b"preexisting")
                    outcome = guarded_model(base, ext, s.name, event)
                    dest = base / ("target." + ext)
                    self.assertEqual(outcome == "published", event in ("success", "unexpected-peer"))
                    if event in ("success", "unexpected-peer"):
                        self.assertEqual(dest.read_bytes(), b"new-file")
                    elif event == "destination-race":
                        self.assertEqual(dest.read_bytes(), b"late-peer")
                    else:
                        self.assertFalse(dest.exists())
                    if event == "preexisting-dir":
                        self.assertEqual((s / ("result." + ext)).read_bytes(), b"preexisting")
                    elif event == "preexisting-file":
                        self.assertEqual(s.read_bytes(), b"preexisting")
                    elif event == "pre-write-peer":
                        self.assertEqual((s / ("result." + ext)).read_bytes(), b"other-party")
                    elif event == "unexpected-peer":
                        self.assertEqual((s / "unrecognised").read_bytes(), b"unrelated")
                    else:
                        self.assertFalse(s.exists())

    def test_same_proposal_has_one_owner(self):
        with TemporaryDirectory() as tmp:
            same = Path(tmp) / "same.tmp"
            barrier = Barrier(2)
            def acquire(marker):
                barrier.wait()
                try:
                    same.mkdir()
                except FileExistsError:
                    return False
                (same / "result").write_bytes(marker)
                return True
            with ThreadPoolExecutor(2) as pool:
                winners = list(pool.map(acquire, (b"A", b"B")))
            self.assertEqual(winners.count(True), 1)
            self.assertEqual((same / "result").read_bytes(), (b"A", b"B")[winners.index(True)])


if __name__ == "__main__":
    unittest.main()
