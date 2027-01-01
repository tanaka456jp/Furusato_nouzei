"""Assemble an immutable pre-publication candidate from already-signed inputs.

Does NOT sign binaries or publish a release. Signature and private tax/display
reviews must be separately verified before any release or physical print.
"""
import argparse
import hashlib
import os
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from release_candidate_branding import verify_workbook_labels, verify_release_readme


def digest(content):
    return hashlib.sha256(content).hexdigest()


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns, stat.S_IFMT(info.st_mode))


def _capture(path, lower, upper):
    """Bounded bytes from one handle; reject observed name/identity changes."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or not before.st_ino:
        raise ValueError("INVALID_RELEASE_MEMBER_PATH")
    if not lower <= before.st_size <= upper:
        raise ValueError("INVALID_RELEASE_MEMBER_SIZE")
    with path.open("rb") as src:
        opened = _stamp(os.fstat(src.fileno()))
        if opened != _stamp(before):
            raise ValueError("RELEASE_INPUT_CHANGED_DURING_CAPTURE")
        content = src.read(upper + 1)
        if (len(content) != before.st_size or
                _stamp(os.fstat(src.fileno())) != opened):
            raise ValueError("RELEASE_INPUT_CHANGED_DURING_CAPTURE")
    if _stamp(path.lstat()) != opened:
        raise ValueError("RELEASE_INPUT_CHANGED_DURING_CAPTURE")
    return content, opened


def _archive_pin(path, upper, expected_members=None):
    """Hash the actual bounded archive once; do not resolve a different file."""
    before = path.lstat()
    if (not stat.S_ISREG(before.st_mode) or not before.st_ino or
            not 0 < before.st_size <= upper):
        raise ValueError("CANDIDATE_ARCHIVE_PATH_OR_SIZE_INVALID")
    h = hashlib.sha256()
    with path.open("rb") as src:
        opened = _stamp(os.fstat(src.fileno()))
        if opened != _stamp(before):
            raise ValueError("CANDIDATE_ARCHIVE_CHANGED_DURING_HASH")
        if expected_members is not None:
            with ZipFile(src) as z:
                if z.namelist() != [name for name, _ in expected_members]:
                    raise ValueError("RELEASE_PACKAGE_CRC_OR_CONTENT_INVALID")
                if any(z.getinfo(name).file_size != len(item)
                       for name, item in expected_members):
                    raise ValueError("RELEASE_PACKAGE_MEMBER_HASH_MISMATCH")
                if z.testzip() is not None:
                    raise ValueError("RELEASE_PACKAGE_CRC_OR_CONTENT_INVALID")
                for name, item in expected_members:
                    member_hash = hashlib.sha256()
                    with z.open(name) as member:
                        for block in iter(lambda: member.read(1 << 20), b""):
                            member_hash.update(block)
                    if (z.getinfo(name).file_size != len(item) or
                            member_hash.hexdigest() != digest(item)):
                        raise ValueError("RELEASE_PACKAGE_MEMBER_HASH_MISMATCH")
            src.seek(0)
        remaining = before.st_size
        while remaining:
            block = src.read(min(1 << 20, remaining))
            if not block:
                raise ValueError("CANDIDATE_ARCHIVE_CHANGED_DURING_HASH")
            h.update(block)
            remaining -= len(block)
        if src.read(1) or _stamp(os.fstat(src.fileno())) != opened:
            raise ValueError("CANDIDATE_ARCHIVE_CHANGED_DURING_HASH")
    if _stamp(path.lstat()) != opened:
        raise ValueError("CANDIDATE_ARCHIVE_CHANGED_DURING_HASH")
    return h.hexdigest(), opened[:3]


def _same_inputs(paths, sizes, captures):
    for path, bounds, expected in zip(paths, sizes, captures):
        if _capture(path, *bounds) != expected:
            raise ValueError("RELEASE_INPUT_CHANGED_BEFORE_PUBLICATION")


def _publish_create_only(stage, dest):
    # stage is in an owned directory on the same volume. Windows rename
    # refuses an existing destination; POSIX rename would overwrite it, so
    # use a create-only hardlink there. Unsupported filesystems fail closed.
    if os.name == "nt":
        os.rename(stage, dest)
    else:
        os.link(stage, dest)


def assemble(book, reader, readme, target, version, head_sha):
    paths = [Path(p) for p in (book, reader, readme)]
    dest = Path(target)
    root = Path(__file__).resolve().parents[1]
    actual = dest.resolve()
    if actual == root or root in actual.parents:
        raise ValueError("CANDIDATE_MUST_BE_OUTSIDE_PUBLIC_REPO")
    if (dest.exists() or dest.is_symlink() or
            len({p.resolve() for p in paths + [dest]}) != 4):
        raise ValueError("CANDIDATE_OVERWRITE_OR_COLLISION")
    names = ["Furusato_nouzei.xlsm", "FurusatoDocumentReader.exe", "README.txt"]
    if [p.name for p in paths] != names:
        raise ValueError("WRONG_RELEASE_MEMBER_NAMES")
    sizes = [(100000, 100000000), (10000, 120000000), (1, 1048576)]
    captures = [_capture(path, *bounds) for path, bounds in zip(paths, sizes)]
    if len({item[1][:2] for item in captures}) != len(captures):
        raise ValueError("CANDIDATE_OVERWRITE_OR_COLLISION")
    content = [item[0] for item in captures]
    verify_workbook_labels(content[0], version)
    verify_release_readme(content[2], version, head_sha)

    # Build and verify privately before making the target name visible. A
    # create-only collision must never cause deletion of that target by us.
    dest = actual
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.parent.resolve() != dest.parent:
        raise ValueError("CANDIDATE_OUTPUT_PARENT_CHANGED")
    upper = sum(len(item) for item in content) + (2 << 20)
    with TemporaryDirectory(prefix=".furusato-candidate-", dir=dest.parent) as work:
        stage = Path(work) / "candidate.zip"
        with ZipFile(stage, "x", ZIP_DEFLATED, compresslevel=6) as z:
            for name, item in zip(names, content):
                z.writestr(name, item)
        verified = _archive_pin(stage, upper, list(zip(names, content)))
        # Preserve the old intent to check inputs have not changed, but do
        # not validate one version and archive a differently reopened name.
        _same_inputs(paths, sizes, captures)
        if dest.parent.resolve() != dest.parent:
            raise ValueError("CANDIDATE_OUTPUT_PARENT_CHANGED")
        _publish_create_only(stage, dest)
        if _archive_pin(dest, upper) != verified:
            # Outcome uncertain: leave the destination untouched for inspection.
            raise ValueError("CANDIDATE_OUTPUT_CHANGED_AFTER_PUBLICATION")
        return verified[0]


def main():
    ap = argparse.ArgumentParser()
    for name in ("book", "reader", "readme", "target"):
        ap.add_argument("--" + name, required=True, type=Path)
    ap.add_argument("--version", required=True)
    ap.add_argument("--head", required=True)
    a = ap.parse_args()
    h = assemble(a.book, a.reader, a.readme, a.target, a.version, a.head)
    print("CANDIDATE_ARCHIVE_SHA256=" + h + " RELEASE_HOLD_SIGNATURE_AND_HUMAN_REVIEWS_NOT_VERIFIED")


if __name__ == "__main__":
    main()
