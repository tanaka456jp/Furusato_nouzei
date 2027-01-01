"""Offline tests for the packaged notice: actual generator, synthetic licenses."""

import csv
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import collect_reader_notices as notices


class ReaderNoticeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / notices.NOTICE_NAME
        pyroot = self.root / "cpython"
        pyroot.mkdir()
        (pyroot / "LICENSE.txt").write_bytes(b"\xef\xbb\xbfPYTHON LICENSE")
        self.wheels = {}
        self.licensed_entries = {}
        for name in notices.RUNTIME_WHEELS:
            wheelroot = self.root / name
            version = "9.8.7"
            top = Path(f"{name}-{version}.dist-info")
            entries = {
                top / "licenses" / "LICENSE": f"{name} copyright".encode(),
                top / "NOTICE.txt": b"NOTICE cp1252 \x96 example",
                top / "METADATA": b"UNRELATED METADATA",
                Path("package") / "LICENSE.txt": b"UNRELATED PACKAGE LICENSE",
            }
            if name == "pypdfium2":
                entries[top / "licenses" / "BUILD_LICENSES" / "LICENSE"] = b"PDFIUM BUILD LICENSE"
            for entry, raw in entries.items():
                path = wheelroot / entry
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            self.licensed_entries[name] = list(entries)
            self.wheels[name] = SimpleNamespace(
                files=list(entries), version=version,
                locate_file=lambda entry, root=wheelroot: root / entry,
            )
            wheel = self.wheels[name]
            def record_text(filename, wheel=wheel):
                if filename != "RECORD":
                    return None
                record = io.StringIO()
                csv.writer(record).writerows((x.as_posix(), "", "") for x in wheel.files)
                return record.getvalue()
            wheel.read_text = record_text
        self.head = "a" * 40
        dist = patch.object(notices, "distribution", side_effect=self.wheels.__getitem__)
        self.dist = dist.start()
        self.addCleanup(dist.stop)
        prefix = patch.object(notices.sys, "base_prefix", str(pyroot))
        prefix.start()
        self.addCleanup(prefix.stop)

    def generate(self, output=None):
        notices.build_notice(self.head, output or self.output)

    def test_prior_wheel_notices_and_public_source_terms_are_preserved(self):
        self.generate()
        content = self.output.read_bytes().decode("utf-8")
        self.assertIn(f"Source HEAD: {self.head}", content)
        self.assertIn("CPython ", content)
        self.assertEqual(content.count("PYTHON LICENSE"), 1)
        for name in notices.RUNTIME_WHEELS:
            self.assertIn(f"{name} 9.8.7", content)
            self.assertIn(f"{name} copyright", content)
        self.assertEqual(content.count("NOTICE cp1252 – example"), len(notices.RUNTIME_WHEELS))
        self.assertIn("PDFIUM BUILD LICENSE", content)
        self.assertNotIn("UNRELATED", content)
        self.assertNotIn("\ufeff", content)
        self.assertEqual(content.count("Municipality name reference data"), 1)
        for expected in (
            "政府統計の総合窓口（e-Stat）「市区町村を探す」",
            "https://www.e-stat.go.jp/municipalities/cities/areacode",
            "2026-01-01 and 2026-12-26",
            "https://www.e-stat.go.jp/terms-of-use",
            "総務省「全国地方公共団体コード」",
            "https://www.soumu.go.jp/denshijiti/code.html",
            "https://www.soumu.go.jp/main_content/000925835.xlsx",
            "2024-01-01 (令和6年1月1日)",
            "デジタル庁「アドレス・ベース・レジストリ 市区町村マスター」",
            "https://dataset.address-br.digital.go.jp/",
            "https://data.address-br.digital.go.jp/mt_city/mt_city_all.csv.zip",
            "Last-Modified 2026-12-17 01:29:32 GMT",
            "https://www.digital.go.jp/policies/base_registry_address_tos",
            "2026-12-26 JST",
            "transformed by",
            "not an\nofficial government master",
            "or determination of tax eligibility",
        ):
            self.assertIn(expected, content)
        self.assertEqual(content.count("acquired 2026-12-26 JST"), 3)

    def test_refuses_overwrite_even_if_generation_would_be_valid(self):
        self.output.write_bytes(b"EXISTING")
        with self.assertRaises(FileExistsError):
            self.generate()
        self.assertEqual(self.output.read_bytes(), b"EXISTING")

    def test_actual_utf8_byte_limit_includes_public_attribution(self):
        self.generate()
        payload = self.output.read_bytes()
        exact = self.root / "exact.txt"
        over = self.root / "over.txt"
        with patch.object(notices, "NOTICE_LIMIT", len(payload)):
            self.generate(exact)
        self.assertEqual(exact.read_bytes(), payload)
        with patch.object(notices, "NOTICE_LIMIT", len(payload)-1):
            with self.assertRaisesRegex(ValueError, "READER_THIRD_PARTY_NOTICES_TOO_LARGE"):
                self.generate(over)
        self.assertFalse(over.exists())

    def test_missing_wheel_licenses_does_not_create_output(self):
        self.wheels["Pillow"].files = [Path("Pillow-9.8.7.dist-info/METADATA")]
        with self.assertRaisesRegex(ValueError, "READER_WHEEL_LICENSES_MISSING:Pillow"):
            self.generate()
        self.assertFalse(self.output.exists())

    def test_missing_pdfium_build_license_does_not_create_output(self):
        wheel = self.wheels["pypdfium2"]
        wheel.files = [entry for entry in wheel.files if "BUILD_LICENSES" not in entry.parts]
        with self.assertRaisesRegex(ValueError, "READER_WHEEL_LICENSES_MISSING:pypdfium2"):
            self.generate()
        self.assertFalse(self.output.exists())

if __name__ == "__main__":
    unittest.main()
