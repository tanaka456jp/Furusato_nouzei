"""Check the complete Windows review ZIP without executing its contents.

Only verifies file structure, CRC and SHA256. An unsigned ZIP/EXE is NOT
authorized for public release; the report is therefore unconditionally HOLD.
No uploaded taxpayer files are read or included in evidence.
"""
import argparse
import hashlib
import json
import os
import re
import stat
import tempfile
import zipfile
from pathlib import Path

SCHEMA = "furusato-distribution-integrity/v1"
REQUIRED = frozenset({
    "Furusato_nouzei.xlsx",
    "START_SETUP.cmd",
    "setup.ps1",
    "TaxLawUpdater.bas",
    "README.txt",
    "FurusatoDocumentReader.exe",
})
MAX_PACKAGE_BYTES = 250 * 1024 * 1024
MAX_ENTRY_BYTES = 120 * 1024 * 1024


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _file_state(info):
    # atime may change on our own reads. The other metadata is a rejection
    # signal, not a guarantee against hostile writes or path replacement.
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _require_same_file(path, source, initial):
    try:
        same = (_file_state(os.fstat(source.fileno())) == initial and
                _file_state(path.stat()) == initial)
    except OSError:
        same = False
    if not same:
        raise ValueError("PACKAGE_CHANGED_DURING_INSPECTION")


def inspect_package(path, expected_sha256=None):
    path = Path(path)
    try:
        selected = path.stat()
    except OSError:
        raise ValueError("INVALID_PACKAGE_SIZE_OR_PATH") from None
    if not stat.S_ISREG(selected.st_mode) or not 0 < selected.st_size <= MAX_PACKAGE_BYTES:
        raise ValueError("INVALID_PACKAGE_SIZE_OR_PATH")
    if expected_sha256 is not None and (
        not isinstance(expected_sha256, str) or
        re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None
    ):
        raise ValueError("INVALID_EXPECTED_SHA256")
    initial = _file_state(selected)
    # Capture the exact bounded input once. A ZIP parsed from the filename
    # after hashing it could refer to different bytes. A private local
    # spool avoids loading a maximum-sized review package into RAM.
    with path.open("rb") as source, tempfile.SpooledTemporaryFile(
            max_size=8 * 1024 * 1024, mode="w+b") as captured:
        _require_same_file(path, source, initial)
        h = hashlib.sha256()
        remaining = selected.st_size
        while remaining:
            block = source.read(min(1024 * 1024, remaining))
            if not block:
                raise ValueError("PACKAGE_CHANGED_DURING_INSPECTION")
            if captured.write(block) != len(block):
                raise ValueError("PACKAGE_CAPTURE_INCOMPLETE")
            remaining -= len(block)
            h.update(block)
        if source.read(1):
            raise ValueError("PACKAGE_CHANGED_DURING_INSPECTION")
        _require_same_file(path, source, initial)
        digest = h.hexdigest()
        if expected_sha256 is not None and digest != expected_sha256:
            raise ValueError("PACKAGE_SHA256_MISMATCH")
        captured.seek(0)
        with zipfile.ZipFile(captured) as archive:
            entries = archive.infolist()
            names = [item.filename for item in entries]
            if len(entries) != len(REQUIRED) or len(set(names)) != len(names):
                raise ValueError("ZIP_MISSING_EXTRA_OR_DUPLICATE_ENTRY")
            if set(names) != REQUIRED:
                raise ValueError("ZIP_UNEXPECTED_FILE_SET")
            if any(
                item.is_dir() or item.flag_bits & 1 or
                stat.S_IFMT((item.external_attr >> 16) & 0xFFFF) == stat.S_IFLNK or
                item.file_size < 1 or item.file_size > MAX_ENTRY_BYTES or
                (item.compress_size == 0 and item.file_size > 0) or
                (item.compress_size > 0 and item.file_size > item.compress_size * 1000)
                for item in entries
            ):
                raise ValueError("ZIP_UNSAFE_ENTRY")
            if archive.testzip() is not None:
                raise ValueError("ZIP_CRC_INVALID")
            file_digests = {}
            for name in sorted(REQUIRED):
                member = archive.getinfo(name)
                digest_member = hashlib.sha256()
                size = 0
                with archive.open(member) as handle:
                    for block in iter(lambda: handle.read(1024 * 1024), b""):
                        size += len(block)
                        digest_member.update(block)
                if size != member.file_size:
                    raise ValueError("ZIP_EXTRACTED_SIZE_MISMATCH")
                file_digests[name] = digest_member.hexdigest()
        # A detected change also holds when the private snapshot was
        # internally consistent: don't certify the currently named file.
        _require_same_file(path, source, initial)
    return {
        "schema": SCHEMA,
        "release_decision": "HOLD",
        "archive_integrity": "STRUCTURE_CRC_AND_SHA256_VERIFIED",
        "archive_sha256": digest,
        "member_sha256": file_digests,
        "authenticode": "NOT_VERIFIED_BY_THIS_TOOL",
        "operator_release_approval": "NOT_PROVIDED",
        "note": "Archive integrity is not code signing, human tax approval or authorization to distribute.",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("--expected-sha256")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = inspect_package(args.package, args.expected_sha256)
    if args.output:
        # Evidence emission must never replace the verified ZIP, a linked
        # name, a previously verified receipt, or a late-arriving peer.
        try:
            with args.output.open("x", encoding="utf-8") as target:
                target.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        except FileExistsError:
            raise ValueError("REFUSE_TO_OVERWRITE_EXISTING_INTEGRITY_OUTPUT") from None
    print("DISTRIBUTION_INTEGRITY_CHECKED_RELEASE_HOLD")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
