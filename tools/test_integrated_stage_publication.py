"""Check staging safety using inert, temporary files (not Excel or VBA)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import integrated_excel_review as review


class IntegratedStagePublication(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        for path in ("workbook/baseline.xlsx", "tools/setup.ps1", "vba/TaxLawUpdater.bas"):
            file = self.root / path
            file.parent.mkdir(exist_ok=True)
            file.write_bytes(b"inert synthetic")
        self.destination = self.root / "kit"
        root_patch = patch.object(review, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)

    def test_failed_build_keeps_named_destination_absent(self):
        def fail(_, output, **kwargs):
            output.write_bytes(b"incomplete")
            raise ValueError("synthetic build error")
        with patch("build_workbook.build", side_effect=fail):
            with self.assertRaisesRegex(ValueError, "synthetic build error"):
                review.stage(self.destination)
        self.assertFalse(self.destination.exists())

    def test_missing_helper_keeps_named_destination_absent(self):
        (self.root / "tools/setup.ps1").unlink()
        def inert(_, output, **kwargs):
            output.write_bytes(b"marked as synthetic")
        with patch("build_workbook.build", side_effect=inert):
            with self.assertRaises(FileNotFoundError):
                review.stage(self.destination)
        self.assertFalse(self.destination.exists())

    def test_existing_destination_is_held_before_build(self):
        self.destination.mkdir()
        marker = self.destination / "existing.txt"
        marker.write_bytes(b"untouched")
        with patch("build_workbook.build") as build:
            with self.assertRaises(FileExistsError):
                review.stage(self.destination)
            build.assert_not_called()
        self.assertEqual(list(self.destination.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"untouched")

    def test_failed_publication_removes_only_own_files(self):
        link = review.os.link
        def fail(source, target):
            if target.name == "setup.ps1":
                (target.parent / "independent.txt").write_bytes(b"keep")
                raise OSError("simulated storage failure")
            link(source, target)
        def inert(_, output, **kwargs):
            output.write_bytes(b"marked as synthetic")
        with patch("build_workbook.build", side_effect=inert), patch.object(review.os, "link", side_effect=fail):
            with self.assertRaisesRegex(OSError, "simulated storage failure"):
                review.stage(self.destination)
        self.assertEqual([p.name for p in self.destination.iterdir()], ["independent.txt"])
        self.assertFalse((self.destination / "README.txt").exists())


if __name__ == "__main__":
    unittest.main()
