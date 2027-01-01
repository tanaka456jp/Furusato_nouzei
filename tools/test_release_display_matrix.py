"""Synthetic display evidence matrix checks; never uses personal screenshots."""
import json
import hashlib
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from verify_release_display_matrix import (
    CHECKS, COMMANDS, EXPECTED_IMAGES, MODES, VIEWPORTS, inspect_display_matrix,
)


SHA = "a" * 64
HEAD = "b" * 40


def make_png(index, *, filters=(0,), rgba=False, actual_colors=8, alpha=255,
             broken=None, custom_idat=None):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    width, height = 500, 300
    channels = 4 if rgba else 3
    # Match the producer's fixed sampling grid. Genuine positive fixtures
    # have eight distinct sampled colors rather than one solid color and a
    # self-reported color_count=8.
    line = bytes(v for x in range(width)
                 for v in ((index, 2 + (x // 31) % actual_colors, 3, alpha)
                           if rgba else (index, 2 + (x // 31) % actual_colors, 3)))
    rows = bytearray()
    previous = bytes(len(line))
    for y in range(height):
        kind = filters[y % len(filters)]
        rows.append(kind)
        if kind == 0:
            rows.extend(line)
        else:
            for i, value in enumerate(line):
                left = line[i - channels] if i >= channels else 0
                above = previous[i]
                upper_left = previous[i - channels] if i >= channels else 0
                p = left + above - upper_left
                pa, pb, pc = abs(p - left), abs(p - above), abs(p - upper_left)
                prediction = (left if pa <= pb and pa <= pc else above if pb <= pc else upper_left)
                prediction = {1: left, 2: above, 3: (left + above) // 2, 4: prediction}.get(kind, 0)
                rows.append((value - prediction) & 255)
        previous = line
    encoded = zlib.compress(rows)
    if broken == "invalid_zlib":
        encoded = b"not-a-zlib-stream"
    elif broken == "truncated_zlib":
        encoded = encoded[:-1]
    elif broken == "extra_zlib":
        encoded += zlib.compress(b"extra")
    elif broken == "short_raster":
        encoded = zlib.compress(rows[:-1])
    elif broken == "long_raster":
        encoded = zlib.compress(rows + b"x")
    elif broken == "trailing_zlib":
        encoded += b"tail"
    if custom_idat is not None:
        encoded = custom_idat
    hdr = chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6 if rgba else 2, 0, 0, 0))
    data = chunk(b"IDAT", encoded)
    if broken == "split_idat":
        mid = len(encoded) // 2
        data = chunk(b"IDAT", encoded[:mid]) + chunk(b"IDAT", encoded[mid:])
    elif broken == "noncontiguous_idat":
        mid = len(encoded) // 2
        data = chunk(b"IDAT", encoded[:mid]) + chunk(b"tEXt", b"gap") + chunk(b"IDAT", encoded[mid:])
    elif broken == "duplicate_IHDR":
        data = hdr + data
    elif broken == "bad_end":
        return (bytes.fromhex("89504e470d0a1a0a") + hdr +
                chunk(b"tEXt", b"synthetic=" + b"x" * 180) +
                data + chunk(b"IEND", b"wrong"))
    return (bytes.fromhex("89504e470d0a1a0a") + hdr +
            chunk(b"tEXt", b"synthetic=" + b"x" * 180) +
            data + chunk(b"IEND", b""))


class DisplayMatrixContract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folders = []
        for mode in MODES:
            folder = self.root / mode.replace("@", "_")
            folder.mkdir()
            width, rest = mode.split("x")
            height, scale = rest.split("@")
            data = {
                "schema": "furusato-display-review/v2",
                "status": "MEASURED",
                "source_head": HEAD,
                "workbook_sha256": SHA,
                "mode": mode,
                "inside_workbook_link": "A2->A42",
                "excel_zoom_percent": 85,
                "failure_category": "",
                "display_observation": {
                    "display_mode_observed": True,
                    "display_mode_source": "EnumDisplaySettingsW",
                    "physical_resolution_verified": False,
                    "current_mode_pixels": [int(width), int(height)],
                    "observed_scale_percent": int(scale),
                    "excel_window_dpi": 96 * int(scale) // 100,
                },
                "commands": [
                    {"command": name, "anchor": anchor, "inside_anchor": True,
                     "expected_action": True, "font_points": 10, "spare_pixels": [9, 6]}
                    for name, anchor in COMMANDS.items()
                ],
                "worksheet_readback": [
                    {"first_row": top, "last_row": bottom + 1, "first_column": 1,
                     "column_count": 5, "focused_cell": cell}
                    for top, bottom, cell in VIEWPORTS
                ],
                "screenshots": [],
            }
            for index, name in enumerate(EXPECTED_IMAGES):
                png = make_png(index)
                (folder / name).write_bytes(png)
                data["screenshots"].append(
                    {"file": name, "sha256": hashlib.sha256(png).hexdigest(),
                     "pixels": [500, 300], "sampled_colors": 8}
                )
            (folder / "display_review.json").write_text(
                json.dumps(data), encoding="utf-8")
            self.folders.append(folder)

    def test_all_modes_and_target_specific_report(self):
        result = inspect_display_matrix(self.folders, SHA, HEAD)
        self.assertEqual(result["image_count"], len(EXPECTED_IMAGES) * len(MODES))
        self.assertEqual(result["verified_modes"], list(MODES))
        self.assertEqual(result["unverified_modes"], [])
        self.assertEqual(result["checks"], CHECKS)
        self.assertNotIn(str(self.root), str(result))
        target = inspect_display_matrix(self.folders[1:2], SHA, HEAD, MODES[1:2])
        self.assertEqual(target["verified_modes"], ["1920x1080@125"])
        self.assertEqual(target["unverified_modes"], ["1920x1080@100", "1366x768@150"])

    def test_missing_or_wrong_mode_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "DISTINCT"):
            inspect_display_matrix(self.folders[:2], SHA, HEAD)
        with self.assertRaisesRegex(ValueError, "MISSING_OR_DUPLICATE"):
            inspect_display_matrix(self.folders[:2] + self.folders[:1], SHA, HEAD)
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_DISPLAY"):
            inspect_display_matrix(self.folders, "b" * 64, HEAD)
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_DISPLAY"):
            inspect_display_matrix(self.folders, SHA, "c" * 40)

    def test_forged_dpi_and_clipped_content_are_rejected(self):
        folder = self.folders[0]
        file = folder / "display_review.json"
        value = json.loads(file.read_text())
        value["display_observation"]["excel_window_dpi"] = 120
        file.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, "DPI_MODE_CONTRADICTION"):
            inspect_display_matrix(self.folders, SHA, HEAD)
        value["display_observation"]["excel_window_dpi"] = 96
        value["worksheet_readback"][0]["last_row"] = VIEWPORTS[0][1]
        file.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, "WORKSHEET_VIEW_CLIPPED"):
            inspect_display_matrix(self.folders, SHA, HEAD)
        value["worksheet_readback"][0]["last_row"] = VIEWPORTS[0][1] + 1
        value["commands"][0]["spare_pixels"] = [5, 4]
        file.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, "COMMAND_CAPTION_NOT_READABLE"):
            inspect_display_matrix(self.folders, SHA, HEAD)

    def test_missing_or_fake_capture_is_rejected(self):
        path = self.folders[0] / EXPECTED_IMAGES[0]
        path.unlink()
        with self.assertRaisesRegex(ValueError, "SCREENSHOT_MISSING"):
            inspect_display_matrix(self.folders, SHA, HEAD)
        path.write_bytes(b"not-png" * 60)
        with self.assertRaisesRegex(ValueError, "SCREENSHOT_NOT_PNG"):
            inspect_display_matrix(self.folders, SHA, HEAD)
        path.write_bytes(make_png(9))
        with self.assertRaisesRegex(ValueError, "SCREENSHOT_HASH"):
            inspect_display_matrix(self.folders, SHA, HEAD)

    def test_png_payload_crc_corruption_is_rejected(self):
        path = self.folders[0] / EXPECTED_IMAGES[0]
        data = bytearray(path.read_bytes())
        # Modify a text-chunk byte without updating the PNG CRC.
        pos = data.index(b"synthetic=")
        data[pos] ^= 1
        path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "SCREENSHOT_PNG_CRC_MISMATCH"):
            inspect_display_matrix(self.folders, SHA, HEAD)

    def _replace_capture(self, data, reported_colors=8):
        folder = self.folders[0]
        path = folder / EXPECTED_IMAGES[0]
        path.write_bytes(data)
        receipt = folder / "display_review.json"
        value = json.loads(receipt.read_text())
        value["screenshots"][0]["sha256"] = hashlib.sha256(data).hexdigest()
        value["screenshots"][0]["sampled_colors"] = reported_colors
        receipt.write_text(json.dumps(value))

    def test_png_actual_color_count_and_visible_content(self):
        for actual in (1, 2, 7):
            with self.subTest(actual=actual):
                self._replace_capture(make_png(9, actual_colors=actual))
                with self.assertRaisesRegex(ValueError, "BLANK_OR_UNRENDERED_SCREENSHOT"):
                    inspect_display_matrix(self.folders[:1], SHA, HEAD, modes=MODES[:1])
        # Transparency cannot disguise a blank image with eight RGB values.
        self._replace_capture(make_png(9, rgba=True, alpha=0))
        with self.assertRaisesRegex(ValueError, "BLANK_OR_UNRENDERED_SCREENSHOT"):
            inspect_display_matrix(self.folders[:1], SHA, HEAD, modes=MODES[:1])
        self._replace_capture(make_png(9), reported_colors=9)
        with self.assertRaisesRegex(ValueError, "SAMPLED_COLOR_COUNT_MISMATCH"):
            inspect_display_matrix(self.folders[:1], SHA, HEAD, modes=MODES[:1])
        self._replace_capture(make_png(9, actual_colors=9), reported_colors=9)
        self.assertEqual(inspect_display_matrix(self.folders[:1], SHA, HEAD, modes=MODES[:1])["image_count"], 4)

    def test_png_pixel_stream_not_just_chunk_crc(self):
        for mode in ("invalid_zlib", "truncated_zlib", "extra_zlib",
                     "short_raster", "long_raster", "trailing_zlib",
                     "noncontiguous_idat", "duplicate_IHDR", "bad_end"):
            with self.subTest(mode=mode):
                self._replace_capture(make_png(9, broken=mode))
                with self.assertRaisesRegex(ValueError, "SCREENSHOT_PNG_"):
                    inspect_display_matrix(self.folders[:1], SHA, HEAD, modes=MODES[:1])
        self._replace_capture(make_png(9, filters=(5,)))
        with self.assertRaisesRegex(ValueError, "INVALID_PIXEL_FILTER"):
            inspect_display_matrix(self.folders[:1], SHA, HEAD, modes=MODES[:1])
        # A complete contiguous IDAT sequence remains admissible.
        self._replace_capture(make_png(9, broken="split_idat"))
        self.assertEqual(inspect_display_matrix(self.folders[:1], SHA, HEAD, modes=MODES[:1])["image_count"], 4)

    def test_png_real_filter_and_pixel_format_compatibility(self):
        for rgba in (False, True):
            for filters in ((0,), (1,), (2,), (3,), (4,), (0, 1, 2, 3, 4)):
                with self.subTest(rgba=rgba, filters=filters):
                    self._replace_capture(make_png(9, filters=filters, rgba=rgba))
                    self.assertEqual(inspect_display_matrix(self.folders[:1], SHA, HEAD, modes=MODES[:1])["image_count"], 4)

    def test_no_customer_names_or_filenames_from_private_input_emitted(self):
        report = inspect_display_matrix(self.folders, SHA, HEAD)
        self.assertEqual(set(report), {
            "schema", "status", "source_head", "workbook_sha256",
            "verified_modes", "unverified_modes", "image_count", "checks",
        })


if __name__ == "__main__":
    unittest.main(verbosity=2)
