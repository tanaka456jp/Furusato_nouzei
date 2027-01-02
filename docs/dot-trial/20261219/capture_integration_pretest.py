"""Detached pre-parity capture for a staged PR #9 XLSM; never starts Excel.

Local bytes and context only. This is not independent proof of when/where a
workflow ran; bind it afterwards to separately observed Actions job metadata.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import zipfile
from zlib import error as zip_inflate_error

from join_pretest_jobs import ID, LOGICAL_JOB, PHASE, RAW_SCHEMA, REPOSITORY, ROLE, RUNNER_NAME, SHA, WORKFLOW

MAX_BOOK = 128 * 1024 * 1024
RECEIPT = "integration_pretest_runner_receipt.json"
REQUIRED_PARTS = {"[Content_Types].xml", "xl/workbook.xml", "xl/vbaProject.bin"}
MAX_REQUIRED_PART = 25 * 1024 * 1024


def require(ok, code):
    if not ok:
        raise ValueError(code)


def signature(st):
    return st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def check_required_parts(package):
    """Read only bounded required entries to verify ZIP integrity, not VBA/XML semantics."""
    names = package.namelist()
    require(len(names) <= 4096 and len(names) == len(set(names))
            and REQUIRED_PARTS <= set(names), "PRETEST_XLSM_PACKAGE_HOLD")
    for name in sorted(REQUIRED_PARTS):
        entry = package.getinfo(name)
        require(not entry.is_dir() and 0 < entry.file_size <= MAX_REQUIRED_PART
                and not entry.flag_bits & 1 and entry.compress_type in (
                    zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), "PRETEST_XLSM_PART_HOLD")
        count = 0
        try:
            with package.open(entry) as source:
                while chunk := source.read(64 * 1024):
                    count += len(chunk)
                    require(count <= entry.file_size, "PRETEST_XLSM_PART_HOLD")
        except (zipfile.BadZipFile, EOFError, NotImplementedError, RuntimeError, zip_inflate_error):
            raise ValueError("PRETEST_XLSM_PART_HOLD") from None
        require(count == entry.file_size, "PRETEST_XLSM_PART_HOLD")


def regular_stable_book_hash(book):
    before = book.lstat()
    require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= MAX_BOOK, "PRETEST_XLSM_NOT_REGULAR_OR_BOUNDED")
    count = 0
    digest = hashlib.sha256()
    with book.open("rb") as stream:
        require(signature(os.fstat(stream.fileno())) == signature(before), "PRETEST_BOOK_CHANGED_HOLD")
        with zipfile.ZipFile(stream) as package:
            check_required_parts(package)
        stream.seek(0)
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            count += len(chunk)
            require(count <= before.st_size, "PRETEST_BOOK_CHANGED_HOLD")
            digest.update(chunk)
        require(count == before.st_size
                and signature(os.fstat(stream.fileno())) == signature(before)
                and signature(book.lstat()) == signature(before), "PRETEST_BOOK_CHANGED_HOLD")
    return digest.hexdigest(), signature(before)


def capture(temp, env, *, checked_out_head, expected_head):
    require(type(checked_out_head) is str and SHA.fullmatch(checked_out_head)
            and checked_out_head == expected_head, "PRETEST_CHECKOUT_MISMATCH")
    for variable, expected in (
        ("GITHUB_REPOSITORY", REPOSITORY), ("GITHUB_EVENT_NAME", "pull_request"),
        ("GITHUB_REF", "refs/pull/9/merge"), ("GITHUB_JOB", LOGICAL_JOB),
        ("GITHUB_WORKFLOW", "Workbook checks"), ("RUNNER_NAME", RUNNER_NAME),
    ):
        require(env.get(variable) == expected, "PRETEST_UNEXPECTED_RUNNER_CONTEXT")
    run, attempt = env.get("GITHUB_RUN_ID"), env.get("GITHUB_RUN_ATTEMPT")
    require(all(type(v) is str and ID.fullmatch(v) for v in (run, attempt)), "PRETEST_BAD_RUN_ATTEMPT")
    temp = Path(temp).resolve(strict=True)
    work = temp / f"furusato-{run}-{attempt}"
    stage = work / "integration-review-only"
    require(all(p.is_dir() and not p.is_symlink() and p.resolve() == p for p in (work, stage)),
            "PRETEST_STAGING_LOCATION_HOLD")
    book = stage / "Furusato_nouzei.xlsm"
    out = work / RECEIPT
    require(not out.exists() and not out.is_symlink(), "PRETEST_RECEIPT_ALREADY_EXISTS")
    digest, captured_signature = regular_stable_book_hash(book)
    row = {"schema": RAW_SCHEMA, "phase": PHASE, "workbook_role": ROLE,
           "source_head": checked_out_head, "run_id": run, "run_attempt": attempt,
           "job_key": LOGICAL_JOB, "workbook_sha256": digest,
           "repository": REPOSITORY, "workflow": WORKFLOW}
    with tempfile.TemporaryDirectory(prefix=".pretest-", dir=work) as staging:
        verified = Path(staging) / "receipt.json"
        with verified.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(row, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        # No fallback that might overwrite or expose partial evidence.
        require(signature(book.lstat()) == captured_signature, "PRETEST_BOOK_CHANGED_HOLD")
        os.link(verified, out)
    return row


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--expected-head", required=True)
    cli.add_argument("--checked-out-head", required=True)
    args = cli.parse_args()
    try:
        capture(os.environ["RUNNER_TEMP"], os.environ,
                checked_out_head=args.checked_out_head, expected_head=args.expected_head)
    except (KeyError, ValueError, OSError, zipfile.BadZipFile):
        print("INTEGRATION_PRETEST_CAPTURE_HOLD")
        return 2
    print("INTEGRATION_PRETEST_CAPTURED_LOCAL_HASH_ONLY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
