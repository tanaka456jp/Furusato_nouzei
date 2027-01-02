"""Collect verbatim license texts from the Windows reader's pinned build environment."""

import argparse
import csv
import hashlib
import io
import re
import sys
from importlib.metadata import distribution
from pathlib import Path, PurePosixPath

RUNTIME_WHEELS = ("pypdfium2", "Pillow", "pytesseract", "packaging")
NOTICE_NAME = "THIRD_PARTY_NOTICES.txt"
NOTICE_LIMIT = 4_000_000

def notice_matches_source(path, head, expected_sha256):
    """Check the separate notice's exact producer HEAD and bounded bytes.

    This is release artifact consistency, not legal sufficiency or proof of
    independent provenance. Hash and header must describe the same content.
    """
    if (not isinstance(head, str) or re.fullmatch(r"[0-9a-f]{40}", head) is None
        or not isinstance(expected_sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None
        or expected_sha256 == "0" * 64):
        return False
    path = Path(path)
    try:
        if path.is_symlink() or not path.is_file():
            return False
        with path.open("rb") as source:
            data = source.read(NOTICE_LIMIT + 1)
        if not 0 < len(data) <= NOTICE_LIMIT:
            return False
        text = data.decode("utf-8")
        # The producer declares one source HEAD. A second complete HEAD
        # assertion, even with matching digest or a repeated same value, makes
        # the archived document ambiguous. Do not interpret license prose
        # containing ordinary non-assertion mentions as a producer header.
        headers = [line for line in text.splitlines()
                   if re.fullmatch(r"Source HEAD: [0-9a-fA-F]{40}", line)]
        return (text.startswith(f"FurusatoDocumentReader.exe third-party notices\nSource HEAD: {head}\n")
                and headers == [f"Source HEAD: {head}"]
                and hashlib.sha256(data).hexdigest() == expected_sha256)
    except (OSError, UnicodeError):
        return False


# The bundled closed-name table is our transformed public-reference data;
# no full address, recipient data, or runtime lookup is used as a source.
MUNICIPALITY_DATA_NOTICE = """Municipality name reference data (modified by this project)

出典：政府統計の総合窓口（e-Stat）「市区町村を探す」
https://www.e-stat.go.jp/municipalities/cities/areacode
Reference dates: 2026-01-01 and 2026-12-26; acquired 2026-12-26 JST.
Terms: https://www.e-stat.go.jp/terms-of-use

出典：総務省「全国地方公共団体コード」
https://www.soumu.go.jp/denshijiti/code.html
https://www.soumu.go.jp/main_content/000925835.xlsx
Workbook reference date: 2024-01-01 (令和6年1月1日);
acquired 2026-12-26 JST; used for code/name cross-check only.

出典：デジタル庁「アドレス・ベース・レジストリ 市区町村マスター」
https://dataset.address-br.digital.go.jp/
https://data.address-br.digital.go.jp/mt_city/mt_city_all.csv.zip
Edition: Last-Modified 2026-12-17 01:29:32 GMT; acquired 2026-12-26 JST.
Terms: https://www.digital.go.jp/policies/base_registry_address_tos

The bundled lookup table was extracted, cross-checked, and transformed by
this project into a closed municipality-name mapping. The table is not an
official government master, government endorsement, residence certification,
or determination of tax eligibility. Only public municipality names are used."""


def license_text(path):
    # The distribution inventory is not evidence that its files exist.
    # A missing/empty declared license cannot produce a complete notice.
    if not path.is_file():
        raise ValueError("READER_LICENSE_FILE_MISSING")
    with path.open("rb") as license_file:
        raw = license_file.read(NOTICE_LIMIT + 1)
    if len(raw) > NOTICE_LIMIT:
        raise ValueError("READER_THIRD_PARTY_NOTICES_TOO_LARGE")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    if not text.replace('\ufeff', '').strip():
        raise ValueError("READER_LICENSE_FILE_EMPTY")
    return text


def declared_license_entries(wheel, name):
    # Distribution.files may filter missing on-disk entries. Use the wheel's
    # declared RECORD inventory instead so missing license files cannot vanish.
    inventory = wheel.read_text("RECORD")
    if not inventory or len(inventory) > NOTICE_LIMIT:
        raise ValueError("READER_WHEEL_RECORD_INVALID:" + name)
    entries = []
    seen = set()
    try:
        for row in csv.reader(io.StringIO(inventory), strict=True):
            if len(row) != 3 or not row[0] or "\\" in row[0]:
                raise ValueError("READER_WHEEL_RECORD_INVALID:" + name)
            raw = row[0]
            part = PurePosixPath(raw)
            if not (any(segment.endswith(".dist-info") for segment in part.parts)
                    and ("licenses" in part.parts or part.name.lower().startswith(
                        ("license", "notice", "copying")))):
                continue
            # Installed scripts may legitimately use relative paths elsewhere
            # in RECORD. License entries must identify a canonical wheel file.
            if (part.is_absolute() or ".." in part.parts or str(part) != raw
                    or any(c == ":" or ord(c) < 32 or ord(c) == 127 for c in raw)
                    or raw in seen):
                raise ValueError("READER_WHEEL_RECORD_INVALID:" + name)
            seen.add(raw)
            entries.append(part)
    except csv.Error:
        raise ValueError("READER_WHEEL_RECORD_INVALID:" + name) from None
    return sorted(entries)


def build_notice(head, output):
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    sections = [f"FurusatoDocumentReader.exe third-party notices\nSource HEAD: {head}\n",
                f"CPython {sys.version.split()[0]}\n\n" +
                license_text(python_license)]
    for name in RUNTIME_WHEELS:
        wheel = distribution(name)
        entries = declared_license_entries(wheel, name)
        if not entries or name == "pypdfium2" and not any("BUILD_LICENSES" in e.parts for e in entries):
            raise ValueError("READER_WHEEL_LICENSES_MISSING:" + name)
        sections.append(f"{name} {wheel.version}")
        for entry in entries:
            path = wheel.locate_file(entry)
            relative = "/".join(entry.parts[1:])
            sections.append(f"--- {relative} ---\n" + license_text(path))
    sections.append(MUNICIPALITY_DATA_NOTICE)
    payload = ("\n\n".join(sections) + "\n").encode("utf-8")
    if len(payload) > NOTICE_LIMIT:
        raise ValueError("READER_THIRD_PARTY_NOTICES_TOO_LARGE")
    with output.open("xb") as notice:
        notice.write(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--head", required=True)
    parser.add_argument("--output", type=Path, required=True)
    a = parser.parse_args()
    build_notice(a.head, a.output)
    print("READER_THIRD_PARTY_NOTICES_WRITTEN")


if __name__ == "__main__":
    main()
