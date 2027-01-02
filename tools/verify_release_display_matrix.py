"""Verify the requested real Windows Excel modes using synthetic captures."""
import argparse
import hashlib
import json
import os
import stat
import re
import struct
import zlib
from pathlib import Path

from release_readiness import parse_evidence_json

MODES = ("1920x1080@100", "1920x1080@125", "1366x768@150")
EXPECTED_IMAGES = (
    "review_excel_window_sheet_only.png",
    "review_excel_window_lower_section.png",
    "review_excel_window_mortgage_and_projection.png",
    "review_excel_window_municipality.png",
)
COMMANDS = {
    "TaxLawUpdate": "A5", "NewCase": "A7", "SaveCase": "B7",
    "ShowDetails": "C7", "RecalculateCase": "D7", "ShowAdvanced": "B5",
    "ImportWithholding": "B3", "ReviewWithholding": "C3",
    "ImportWithholdingBatch": "D3",
    "ReturnHome": "A17", "PrintDetails": "B17", "ExportDetails": "C17",
    "ReturnFromAdvanced": "B2", "ClearBatchOverviewWithConfirm": "B4",
    "ExportAllBatchReferencePDFs": "K4",
}
VIEWPORTS = ((1, 12, "B4"), (12, 24, "B12"), (24, 39, "D33"), (42, 51, "D51"))
CHECKS = [
    "command_bounds", "command_captions", "no_command_overlap",
    "focus_and_scroll", "visible_content_bounds", "rendered_worksheet",
]


def _png_sampled_colors(width, height, channels, idat):
    # This is the producer's System.Drawing.Bitmap screenshot format: 8-bit
    # RGB/RGBA, non-interlaced. Decode the exact bounded IDAT data; valid CRCs
    # alone do not establish that there is a readable or nonblank bitmap.
    stride = width * channels
    expected = (stride + 1) * height
    try:
        inflater = zlib.decompressobj()
        rows = inflater.decompress(idat, expected + 1)
    except zlib.error:
        raise ValueError("SCREENSHOT_PNG_INVALID_PIXEL_DATA") from None
    if (len(rows) != expected or not inflater.eof or inflater.unconsumed_tail
            or inflater.unused_data):
        raise ValueError("SCREENSHOT_PNG_INVALID_PIXEL_DATA")

    def paeth(left, above, upper_left):
        p = left + above - upper_left
        pa, pb, pc = abs(p - left), abs(p - above), abs(p - upper_left)
        return left if pa <= pb and pa <= pc else above if pb <= pc else upper_left

    previous = bytearray(stride)
    sampled = set()
    visible = set()
    for y in range(height):
        offset = y * (stride + 1)
        kind = rows[offset]
        row = bytearray(rows[offset + 1:offset + 1 + stride])
        if kind == 1:
            for i in range(channels, stride):
                row[i] = (row[i] + row[i - channels]) & 255
        elif kind == 2:
            row = bytearray((x + upper) & 255 for x, upper in zip(row, previous))
        elif kind == 3:
            for i in range(stride):
                left = row[i - channels] if i >= channels else 0
                row[i] = (row[i] + (left + previous[i]) // 2) & 255
        elif kind == 4:
            for i in range(stride):
                left = row[i - channels] if i >= channels else 0
                upper_left = previous[i - channels] if i >= channels else 0
                row[i] = (row[i] + paeth(left, previous[i], upper_left)) & 255
        elif kind != 0:
            raise ValueError("SCREENSHOT_PNG_INVALID_PIXEL_FILTER")
        # Reproduce the capture's fixed GetPixel(x,y).ToArgb() sampling grid.
        if y >= 5 and (y - 5) % 23 == 0:
            for x in range(5, width, 31):
                i = x * channels
                rgb = tuple(row[i:i + 3])
                alpha = row[i + 3] if channels == 4 else 255
                sampled.add((*rgb, alpha))
                # Completely transparent RGB variations or alpha-only labels
                # must not make an otherwise blank rendered screenshot pass.
                visible.add(tuple((value * alpha + 255 * (255 - alpha) + 127) // 255
                                  for value in rgb))
        previous = row
    if len(sampled) < 8 or len(visible) < 8:
        raise ValueError("BLANK_OR_UNRENDERED_SCREENSHOT")
    return len(sampled)


def _safe_png(folder, name):
    if type(name) is not str or name not in EXPECTED_IMAGES:
        raise ValueError("UNEXPECTED_SCREENSHOT_NAME")
    path = folder / name
    if path.is_symlink() or not path.is_file() or not 100 < path.stat().st_size < 25_000_000:
        raise ValueError("SCREENSHOT_MISSING_OR_UNSAFE")
    # Parse and hash the same bounded captured bytes, never a later pathname
    # reopen after the CRC/decompression checks.
    with path.open("rb") as f:
        raw = f.read(25_000_001)
    if not 100 < len(raw) < 25_000_000:
        raise ValueError("SCREENSHOT_MISSING_OR_UNSAFE")
    if raw[:8] != bytes.fromhex("89504e470d0a1a0a"):
        raise ValueError("SCREENSHOT_NOT_PNG")
    pos = 8
    saw_header = saw_idat = saw_end = saw_palette = False
    closed_idat = False
    idat = bytearray()
    while pos < len(raw):
        if len(raw) - pos < 12:
            raise ValueError("SCREENSHOT_PNG_TRUNCATED")
        chunk_len = struct.unpack_from(">I", raw, pos)[0]
        if chunk_len > 25_000_000:
            raise ValueError("SCREENSHOT_PNG_CHUNK_TOO_LARGE")
        end = pos + 12 + chunk_len
        if end > len(raw):
            raise ValueError("SCREENSHOT_PNG_TRUNCATED")
        kind = raw[pos + 4:pos + 8]
        data = raw[pos + 8:end - 4]
        crc_expected = struct.unpack_from(">I", raw, end - 4)[0]
        if zlib.crc32(kind + data) & 0xFFFFFFFF != crc_expected:
            raise ValueError("SCREENSHOT_PNG_CRC_MISMATCH")
        if not re.fullmatch(rb"[A-Za-z]{2}[A-Z][A-Za-z]", kind):
            raise ValueError("SCREENSHOT_PNG_INVALID_CHUNK")
        if not saw_header:
            if kind != b"IHDR" or chunk_len != 13:
                raise ValueError("SCREENSHOT_NOT_PNG")
            width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", data)
            if not 400 <= width <= 6000 or not 240 <= height <= 4000:
                raise ValueError("SCREENSHOT_DIMENSIONS_OUT_OF_SCOPE")
            if depth != 8 or color not in (2, 6) or (compression, filtering, interlace) != (0, 0, 0):
                raise ValueError("SCREENSHOT_PNG_UNSUPPORTED_PIXEL_FORMAT")
            channels = 3 if color == 2 else 4
            saw_header = True
        elif kind == b"IHDR":
            raise ValueError("SCREENSHOT_PNG_DUPLICATE_HEADER")
        elif kind == b"IDAT":
            if closed_idat:
                raise ValueError("SCREENSHOT_PNG_NONCONTIGUOUS_IDAT")
            idat.extend(data)
            saw_idat = True
        elif kind == b"IEND":
            if chunk_len != 0 or end != len(raw):
                raise ValueError("SCREENSHOT_PNG_INCOMPLETE")
            saw_end = True
            break
        else:
            if saw_idat:
                closed_idat = True
            if kind == b"PLTE":
                if saw_palette or saw_idat or not 3 <= chunk_len <= 768 or chunk_len % 3:
                    raise ValueError("SCREENSHOT_PNG_INVALID_PALETTE")
                saw_palette = True
            elif kind in (b"tRNS", b"acTL", b"fcTL", b"fdAT") or 65 <= kind[0] <= 90:
                raise ValueError("SCREENSHOT_PNG_UNSUPPORTED_PIXEL_FORMAT")
        pos = end
    if not (saw_header and saw_idat and saw_end):
        raise ValueError("SCREENSHOT_PNG_INCOMPLETE")
    sampled_colors = _png_sampled_colors(width, height, channels, idat)
    return [width, height], hashlib.sha256(raw).hexdigest(), sampled_colors


def _measurements_pass(data):
    commands = data.get("commands")
    if not isinstance(commands, list) or len(commands) != len(COMMANDS):
        raise ValueError("INCOMPLETE_COMMAND_SET")
    seen = set()
    for measurement in commands:
        if not isinstance(measurement, dict):
            raise ValueError("INVALID_COMMAND_MEASUREMENT")
        name = measurement.get("command")
        if (type(name) is not str or name not in COMMANDS or name in seen or
                measurement.get("anchor") != COMMANDS[name] or
                measurement.get("inside_anchor") is not True or
                measurement.get("expected_action") is not True or
                type(measurement.get("font_points")) not in (int, float) or
                not 8 <= measurement["font_points"] <= 36):
            raise ValueError("INVALID_COMMAND_MEASUREMENT")
        spare = measurement.get("spare_pixels")
        if (not isinstance(spare, list) or len(spare) != 2 or
                any(type(value) is not int for value in spare) or
                not 6 <= spare[0] <= 6000 or not 4 <= spare[1] <= 4000):
            raise ValueError("COMMAND_CAPTION_NOT_READABLE")
        seen.add(name)
    views = data.get("worksheet_readback")
    if not isinstance(views, list) or len(views) != len(VIEWPORTS):
        raise ValueError("INCOMPLETE_WORKSHEET_VIEWS")
    for view, (top, bottom, cell) in zip(views, VIEWPORTS):
        if (not isinstance(view, dict) or view.get("focused_cell") != cell or
                view.get("first_row") != top or view.get("first_column") != 1 or
                type(view.get("last_row")) is not int or
                not bottom < view["last_row"] <= 1048576 or
                type(view.get("column_count")) is not int or
                not 5 <= view["column_count"] <= 16384):
            raise ValueError("WORKSHEET_VIEW_CLIPPED_OR_NOT_FOCUSED")


MAX_DISPLAY_RECEIPT_BYTES = 20_000


def capture_display_review(path):
    """Bound and fingerprint the exact receipt bytes used for display checks."""
    path = Path(path)
    def state(info):
        return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
                info.st_mtime_ns, info.st_ctime_ns)
    try:
        selected = path.lstat()
        if (not stat.S_ISREG(selected.st_mode) or
                not 0 < selected.st_size <= MAX_DISPLAY_RECEIPT_BYTES):
            raise ValueError("DISPLAY_EVIDENCE_JSON_MISSING")
        flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0) |
                 getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(os.open(path, flags), "rb") as handle:
            if state(os.fstat(handle.fileno())) != state(selected):
                raise ValueError("DISPLAY_EVIDENCE_JSON_CHANGED")
            raw = handle.read(MAX_DISPLAY_RECEIPT_BYTES + 1)
            if (len(raw) != selected.st_size or
                    state(os.fstat(handle.fileno())) != state(selected) or
                    state(path.lstat()) != state(selected)):
                raise ValueError("DISPLAY_EVIDENCE_JSON_CHANGED")
        return raw
    except OSError:
        raise ValueError("DISPLAY_EVIDENCE_JSON_MISSING") from None


def inspect_display_matrix(folders, workbook_sha256, source_head, modes=MODES, *,
                           include_private_review_hashes=False):
    if (type(workbook_sha256) is not str or
            re.fullmatch(r"[0-9a-f]{64}", workbook_sha256) is None or
            type(source_head) is not str or
            re.fullmatch(r"[0-9a-f]{40}", source_head) is None):
        raise ValueError("INVALID_WORKBOOK_OR_HEAD")
    if (not modes or any(mode not in MODES for mode in modes) or
            len(set(modes)) != len(modes) or len(folders) != len(modes)):
        raise ValueError("DISTINCT_MODE_FOLDERS_REQUIRED")
    observed = {}
    review_hashes = {}
    for path in folders:
        folder = Path(path)
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError("UNSAFE_DISPLAY_EVIDENCE_FOLDER")
        raw = capture_display_review(folder / "display_review.json")
        try:
            data = parse_evidence_json(raw.decode("utf-8-sig"))
        except (UnicodeError, ValueError):
            raise ValueError("INVALID_DISPLAY_EVIDENCE_JSON") from None
        if (not isinstance(data, dict) or
                data.get("schema") != "furusato-display-review/v2" or
                data.get("status") != "MEASURED" or
                data.get("source_head") != source_head or
                data.get("workbook_sha256") != workbook_sha256 or
                data.get("excel_zoom_percent") != 85 or
                data.get("inside_workbook_link") != "A2->A42" or
                data.get("failure_category") != ""):
            raise ValueError("UNVERIFIED_DISPLAY_OR_WRONG_BUILD")
        obs = data.get("display_observation")
        if (not isinstance(obs, dict) or
                obs.get("display_mode_observed") is not True or
                obs.get("display_mode_source") != "EnumDisplaySettingsW" or
                obs.get("physical_resolution_verified") is not False):
            raise ValueError("UNVERIFIED_DISPLAY_MODE")
        mode = data.get("mode")
        if mode not in modes or mode in observed:
            raise ValueError("MISSING_OR_DUPLICATE_DISPLAY_MODE")
        width, height = (int(x) for x in mode.split("@")[0].split("x"))
        scale = int(mode.split("@")[1])
        if (obs.get("current_mode_pixels") != [width, height] or
                obs.get("observed_scale_percent") != scale or
                obs.get("excel_window_dpi") != 96 * scale // 100):
            raise ValueError("DPI_MODE_CONTRADICTION")
        _measurements_pass(data)
        images = data.get("screenshots")
        if not isinstance(images, list) or len(images) != len(EXPECTED_IMAGES):
            raise ValueError("INCOMPLETE_SCREENSHOT_SET")
        hashes = set()
        for name, record in zip(EXPECTED_IMAGES, images):
            if (not isinstance(record, dict) or record.get("file") != name or
                    type(record.get("sampled_colors")) is not int or
                    record["sampled_colors"] < 8):
                raise ValueError("BLANK_OR_UNBOUND_SCREENSHOT")
            pixels, sha, actual_colors = _safe_png(folder, name)
            if record["sampled_colors"] != actual_colors:
                raise ValueError("SCREENSHOT_SAMPLED_COLOR_COUNT_MISMATCH")
            if record.get("pixels") != pixels or record.get("sha256") != sha or sha in hashes:
                raise ValueError("SCREENSHOT_HASH_OR_DIMENSIONS_MISMATCH")
            hashes.add(sha)
        observed[mode] = len(EXPECTED_IMAGES)
        # Bind the receipt which was actually parsed, not a later pathname
        # reopen after screenshots or a different file's digest.
        review_hashes[mode] = hashlib.sha256(raw).hexdigest()
    if set(observed) != set(modes):
        raise ValueError("DISPLAY_MODE_MATRIX_INCOMPLETE")
    result = {
        "schema": "furusato-excel-display-acceptance/v2",
        "status": "PASS",
        "source_head": source_head,
        "workbook_sha256": workbook_sha256,
        "verified_modes": [mode for mode in MODES if mode in observed],
        "unverified_modes": [mode for mode in MODES if mode not in observed],
        "image_count": sum(observed.values()),
        "checks": CHECKS,
    }
    # Keep the existing CI/public evidence schema and privacy boundary. Only
    # the local publisher's in-process scope check needs these receipt hashes.
    if include_private_review_hashes:
        result["display_review_sha256"] = review_hashes
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workbook-sha256", required=True)
    p.add_argument("--source-head", required=True)
    p.add_argument("--folders", type=Path, nargs="+", required=True)
    p.add_argument("--modes", choices=MODES, nargs="+", default=MODES)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    try:
        result = inspect_display_matrix(
            args.folders, args.workbook_sha256, args.source_head, args.modes)
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(result, output, indent=2)
    except (OSError, ValueError) as exc:
        category = str(exc) if isinstance(exc, ValueError) else "DISPLAY_EVIDENCE_IO_ERROR"
        print(f"DISPLAY_MATRIX_HOLD: {category}")
        return 2
    print("DISPLAY_MATRIX_PASS: " + ", ".join(result["verified_modes"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
