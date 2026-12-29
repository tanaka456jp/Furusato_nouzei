"""Private-data-free CI acceptance receipt. Not legal tax or release approval.

This script executes only after all four prerequisite jobs succeed. It matches
the selected exact-head review ZIP to the packaged XLSM/reader/README checksums.
Never uses the taxpayer's actual source data. Always reports release HOLD.
"""
import argparse
import hashlib
import json
import re
import stat
import struct
from tempfile import TemporaryFile
from pathlib import Path
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

JOBS = ("static", "windows_compat", "excel", "document_reader")
MEMBERS = (
    "Furusato_nouzei.xlsm",
    "FurusatoDocumentReader.exe",
    "README.txt",
    "NOT_FOR_PUBLIC_RELEASE.txt",
)
ARCHIVE_LIMIT = 120_000_000
SHA = re.compile(r"[0-9a-f]{64}\Z")
HEAD = re.compile(r"[0-9a-f]{40}\Z")


def digest_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as reader:
        for chunk in iter(lambda: reader.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def digest_member(zipped, name):
    h = hashlib.sha256()
    with zipped.open(name) as reader:
        for chunk in iter(lambda: reader.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def regular_review_member(info):
    # Review archives are file bundles, not links or special filesystem
    # objects. A matching content hash alone says nothing about extraction
    # semantics on another machine. Keep DOS/unspecified regular metadata.
    kind = stat.S_IFMT((info.external_attr >> 16) & 0xffff)
    return (not info.is_dir() and not info.flag_bits & 1
            and not info.external_attr & 0x0410
            and kind in (0, stat.S_IFREG)
            and info.orig_filename == info.filename
            and info.compress_type in (ZIP_STORED, ZIP_DEFLATED))


def local_header_matches(snapshot, info, next_offset):
    # ZipFile's normal reader uses central metadata for decompression. Do
    # not validate a bundle whose local header tells another extractor a
    # different method, flags, CRC or declared byte count. The normal
    # seekable ZIP producer does not need ZIP64 sentinels at these limits.
    snapshot.seek(info.header_offset)
    header = snapshot.read(30)
    if len(header) != 30:
        return False
    signature, _, flags, method, _, _, crc, packed, size, name_len, extra_len = struct.unpack(
        "<4s5H3I2H", header)
    if (signature != b"PK\x03\x04" or flags != info.flag_bits
            or method != info.compress_type):
        return False
    expected = (info.CRC, info.compress_size, info.file_size)
    actual = (crc, packed, size)
    if flags & 0x8:
        # A streaming writer can leave these three fields zero when the
        # actual CRC and sizes are written in the data descriptor.
        if not all(value in (0, target) for value, target in zip(actual, expected)):
            return False
        # The descriptor is a second integrity statement, not a substitute
        # for central-directory checks. Its location follows the exact local
        # filename/extra lengths and the central compressed length. Review
        # bundles use ordinary 32-bit ZIP descriptors (signed or unsigned),
        # with no inter-member padding. Validate the entire descriptor, even
        # though Python's member reader verifies CRC from central metadata.
        descriptor_start = info.header_offset + 30 + name_len + extra_len + info.compress_size
        length = next_offset - descriptor_start
        if length not in (12,16):
            return False
        snapshot.seek(descriptor_start)
        descriptor = snapshot.read(length)
        if length == 16:
            if descriptor[:4] != b"PK\x07\x08":
                return False
            descriptor = descriptor[4:]
        return len(descriptor) == 12 and struct.unpack("<III", descriptor) == expected
    return actual == expected


def evaluate(head_sha, run_id, jobs, review, archive):
    if not isinstance(head_sha, str) or not HEAD.fullmatch(head_sha):
        raise ValueError("INVALID_HEAD_SHA")
    if type(run_id) is not int or run_id <= 0:
        raise ValueError("INVALID_RUN_ID")
    if not isinstance(jobs, dict) or set(jobs) != set(JOBS) or any(
            jobs[key] != "success" for key in JOBS):
        raise ValueError("PREREQUISITE_CI_JOB_NOT_SUCCESS")
    if not isinstance(review, dict) or (
            review.get("schema") != "furusato-ready-to-use-review/v1"
            or review.get("head_sha") != head_sha
            or review.get("package_class") != "SYNTHETIC_CI_REVIEW_ONLY"
            or review.get("release_decision") != "HOLD"
            or review.get("signing_state") != "NOT_VERIFIED"):
        raise ValueError("REVIEW_EVIDENCE_PROVENANCE_INVALID")
    checksums = {
        "Furusato_nouzei.xlsm": review.get("accepted_workbook_sha256"),
        "FurusatoDocumentReader.exe": review.get("reader_sha256"),
        "README.txt": review.get("review_readme_sha256"),
    }
    reported_zip = review.get("ready_to_use_review_sha256")
    if any(not isinstance(value, str) or SHA.fullmatch(value) is None
           for value in (reported_zip, *checksums.values())):
        raise ValueError("INVALID_REVIEW_DIGEST")
    path = Path(archive)
    if not path.is_file():
        raise ValueError("INVALID_REVIEW_ZIP_SIZE")
    # The outer digest and the member checks must describe the same bytes.
    # Bound the staged copy even if the file size changes while being read.
    with TemporaryFile() as snapshot:
        digest = hashlib.sha256()
        copied = 0
        # Release the source before inspecting the immutable copy, including on Windows.
        with path.open("rb") as original:
            for chunk in iter(lambda: original.read(1024 * 1024), b""):
                copied += len(chunk)
                if copied > ARCHIVE_LIMIT:
                    raise ValueError("INVALID_REVIEW_ZIP_SIZE")
                digest.update(chunk)
                snapshot.write(chunk)
        if not copied:
            raise ValueError("INVALID_REVIEW_ZIP_SIZE")
        actual_zip = digest.hexdigest()
        if actual_zip != reported_zip:
            raise ValueError("REVIEW_ZIP_SHA256_MISMATCH")
        snapshot.seek(0)
        try:
            with ZipFile(snapshot) as zipped:
                info = zipped.infolist()
                if (len(info) != len(MEMBERS)
                        or set(item.filename for item in info) != set(MEMBERS)
                        or any(not regular_review_member(item) or item.file_size > 120_000_000
                               for item in info)
                        or sum(item.file_size for item in info) > 150_000_000):
                    raise ValueError("REVIEW_ZIP_MEMBERS_INVALID")
                offsets = sorted(item.header_offset for item in info)
                if len(set(offsets)) != len(offsets):
                    raise ValueError("REVIEW_ZIP_LOCAL_HEADER_MISMATCH")
                next_offsets = dict(zip(offsets, offsets[1:] + [zipped.start_dir]))
                if any(not local_header_matches(snapshot, item, next_offsets[item.header_offset]) for item in info):
                    raise ValueError("REVIEW_ZIP_LOCAL_HEADER_MISMATCH")
                if zipped.testzip() is not None:
                    raise ValueError("REVIEW_ZIP_CRC_FAILURE")
                for member, expected in checksums.items():
                    if digest_member(zipped, member) != expected:
                        raise ValueError("REVIEW_MEMBER_SHA256_MISMATCH")
                marker = zipped.read("NOT_FOR_PUBLIC_RELEASE.txt")
                if b"NOT FOR PUBLIC DISTRIBUTION" not in marker:
                    raise ValueError("REVIEW_ZIP_MARKER_MISSING")
                readme = zipped.read("README.txt")
                if (not readme.startswith(
                        "# 次期版 ReadyToUse 実機検証用".encode("utf-8"))
                        or head_sha.encode("ascii") not in readme
                        or "正式配布HOLD".encode("utf-8") not in readme):
                    raise ValueError("REVIEW_README_MISLEADING")
        except BadZipFile as error:
            raise ValueError("INVALID_REVIEW_ZIP_FORMAT") from error
    return {
        "schema": "furusato-ci-acceptance/v1",
        "head_sha": head_sha,
        "run_id": run_id,
        "prerequisite_jobs": dict(jobs),
        "ci_exact_head_gate": "PASS",
        "review_zip_sha256": actual_zip,
        "accepted_workbook_sha256": checksums["Furusato_nouzei.xlsm"],
        "reader_sha256": checksums["FurusatoDocumentReader.exe"],
        "review_readme_sha256": checksums["README.txt"],
        "review_only": True,
        "physical_and_tax_review": "NOT_VERIFIED",
        "macro_and_executable_signature": "NOT_VERIFIED",
        "release_decision": "HOLD",
    }


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_REVIEW_JSON_FIELD")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--head-sha", required=True)
    parser.add_argument("--run-id", required=True, type=int)
    for key in JOBS:
        parser.add_argument("--" + key.replace("_", "-"), required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.resolve() in (
            args.review.resolve(), args.archive.resolve()):
        raise ValueError("REFUSE_TO_OVERWRITE_CI_EVIDENCE")
    review = json.loads(args.review.read_text(encoding="utf-8-sig"),
                        object_pairs_hook=unique_json_object)
    jobs = {key: getattr(args, key) for key in JOBS}
    outcome = evaluate(args.head_sha, args.run_id, jobs, review, args.archive)
    with args.output.open("x", encoding="utf-8") as result:
        json.dump(outcome, result, ensure_ascii=False, indent=2)
        result.write("\n")
    print("CI_EXACT_HEAD_REVIEW_GATE_PASS_RELEASE_HOLD")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
