"""Verify an exact synthetic manual QA tree; never deploy, fetch user files or credentials."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath

SHA = "b43b1302c2c3212e68312dc624aff6bc3c2bbcce"
RUN = "49473602813"
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def check(root):
    root = root.resolve(strict=True)
    manifest = root / "QA_SITE_MANIFEST.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["schema"] == "furusato-remote-manual-synthetic-qa/v1"
    assert data["sourceBuildSha"] == SHA and str(data["sourceRunId"]) == RUN
    assert data["syntheticOnly"] is True and data["release"] == "HOLD"
    names = set()
    maximum = 0
    total = 0
    for entry in data["files"]:
        name = entry["path"]
        p = PurePosixPath(name)
        assert p.as_posix() == name and not p.is_absolute() and ".." not in p.parts
        assert "\\" not in name and name not in names and name != manifest.name
        f = root.joinpath(*p.parts)
        assert f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(root)
        size = f.stat().st_size
        assert size == entry["size"] and digest(f) == entry["sha256"]
        names.add(name)
        maximum = max(maximum, size)
        total += size
    assert not any(p.is_symlink() for p in root.rglob("*"))
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    assert actual == names | {manifest.name}
    assert len([n for n in names if n.startswith("__qa/qa-fixtures/")]) == 37
    assert "__qa/manual.js" in names and "__qa/mobile-auto.js" not in names
    assert not any(n.startswith(("functions/", "_worker.js", "api/")) for n in names)
    assert len(actual) <= 1000 and max(maximum, manifest.stat().st_size) <= 25*1024*1024
    headers = (root / "_headers").read_text(encoding="utf-8").strip().splitlines()
    assert headers[0] == "/*"
    expected = dict(line.strip().split(": ", 1) for line in headers[1:])
    vercel = json.loads((root / "vercel.json").read_text(encoding="utf-8"))
    other = {h["key"]: h["value"] for h in vercel["headers"][0]["headers"]}
    assert expected == other
    assert len(expected) == 7 and expected["Cache-Control"] == "no-store"
    assert "noindex" in expected["X-Robots-Tag"]
    assert "frame-ancestors 'none'" in expected["Content-Security-Policy"]
    return dict(schema="furusato-preview-portability/v1", sourceBuildSha=SHA,
                sourceRunId=RUN, manifestSha256=digest(manifest), manifestEntries=len(names),
                totalFiles=len(actual), maximumAssetBytes=maximum,
                manifestAssetBytes=total, fixtureCount=37, staticHeaderParity=True,
                documentedDragDropSizeLimitsPass=True, syntheticOnly=True,
                deployed=False, accountEligibilityVerified=False, release="HOLD")

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--receipt", required=True, type=Path)
    a=p.parse_args()
    receipt=check(a.root)
    a.receipt.write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(receipt))
