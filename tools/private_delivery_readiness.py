"""Owner-approved private v4.18.36 delivery scope (2026-12-08).

Separate from the frozen accepted product HEAD and public publisher. No release
or security-setting operation. Additional display modes are optional, not PASS.
The exact-run five-job evidence is still required, as is the final real button
test; the hosted reader fixture cannot satisfy that test.
"""
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
from release_readiness import require, validate_github, parse_evidence_json

HEAD = "07f22f215a4db2b2f896ab4735379b98203efaec"
RUN = 47765212125
BOOK = "8bbd4974314ffe2048d792efbae4d8faf7a9a2aeec37763dcaeeebb1d6c011f5"
READER = "10dac232e8918d73788f250a78a3960c3c0775bf3d17801a4918f799560ad864"
NOTICE = "6b74e84b3487c7cdca6e696da20f0fa66948159d8314093b42feb9a915ab0aa7"
REVIEW_ZIP = "f21b827254a698318a90ebf889e7457eb9411f4277054e55c7debaa8206cb520"
REQUIRED = ("exact_ci_five_jobs", "accepted_binary_integrity", "tax_and_excel_acceptance",
            "reader_cli_acceptance", "direct_import_button_operation")
OPTIONAL_DISPLAY_MODES = ("1920x1080@100", "1366x768@150")
def assess(run, jobs, package, functional, reader, button_fixture, review_archive, reader_archive, excel_archive):
    # Archives are read directly; metadata cannot substitute for actual bytes.
    from hashlib import sha256
    digest = lambda data: sha256(data).hexdigest()
    require(digest(review_archive) == REVIEW_ZIP, "PRIVATE_REVIEW_ARCHIVE_CHANGED")
    with ZipFile(BytesIO(review_archive)) as z:
        require(z.testzip() is None and len(z.infolist()) == 4 and
                set(z.namelist()) == {"Furusato_nouzei.xlsm", "FurusatoDocumentReader.exe",
                                    "README.txt", "NOT_FOR_PUBLIC_RELEASE.txt"},
                "PRIVATE_REVIEW_ZIP_MEMBERS_INVALID")
        require(digest(z.read("Furusato_nouzei.xlsm")) == BOOK and
                digest(z.read("FurusatoDocumentReader.exe")) == READER,
                "PRIVATE_REVIEW_BINARY_CHANGED")
    with ZipFile(BytesIO(reader_archive)) as z:
        require(z.testzip() is None and
                digest(z.read("dist/FurusatoDocumentReader.exe")) == READER and
                digest(z.read("THIRD_PARTY_NOTICES.txt")) == NOTICE and
                parse_evidence_json(z.read("reader_build.json").decode("utf-8-sig")) == reader,
                "PRIVATE_READER_ARTIFACT_CHANGED")
    with ZipFile(BytesIO(excel_archive)) as z:
        require(z.testzip() is None and
                digest(z.read("review/Furusato_nouzei.xlsm")) == BOOK and
                parse_evidence_json(z.read("excel_acceptance.json").decode("utf-8-sig")) == functional,
                "PRIVATE_EXCEL_ARTIFACT_CHANGED")
        signing = parse_evidence_json(z.read("release_signing.json").decode("utf-8-sig"))
        require(signing.get("head_sha") == HEAD and signing.get("signing_state") == "UNSIGNED"
                and signing.get("source_workbook_sha256") == BOOK,
                "PRIVATE_UNSIGNED_VBA_PROVENANCE_MISSING")
    # Live GitHub metadata is validated by the unchanged accepted release gate.
    validate_github(run, jobs, HEAD, RUN)
    require(package.get("head_sha") == HEAD and
            package.get("ready_to_use_review_sha256") == REVIEW_ZIP and
            package.get("accepted_workbook_sha256") == BOOK and
            package.get("reader_sha256") == READER and
            package.get("package_class") == "SYNTHETIC_CI_REVIEW_ONLY" and
            package.get("release_decision") == "HOLD", "PRIVATE_WRONG_ACCEPTED_REVIEW")
    require(functional.get("schema") == "furusato-excel-acceptance/v1" and
            functional.get("status") == "PASS" and
            functional.get("workbook_sha256", "").lower() == BOOK,
            "PRIVATE_EXCEL_ACCEPTANCE_MISSING")
    require(reader.get("schema") == "furusato-reader-build/v1" and
            reader.get("head_sha") == HEAD and reader.get("run_id") == RUN and
            reader.get("exe_sha256") == READER and
            reader.get("third_party_notices_sha256") == NOTICE and
            reader.get("windows_cli_accepted") is True and
            reader.get("exe_authenticode") == "UNSIGNED", "PRIVATE_READER_ACCEPTANCE_MISSING")
    require(button_fixture.get("schema") == "furusato-button-fixture-preflight/v1" and
            button_fixture.get("source_head") == HEAD and
            button_fixture.get("accepted_reader_sha256") == READER and
            button_fixture.get("reader_exe_bridge") == "PASS" and
            button_fixture.get("physical_button_click") == "NOT_TESTED",
            "PRIVATE_BUTTON_FIXTURE_PREPARATION_MISSING")
    # Do not accept typed or fabricated click evidence; a separately reviewed
    # operator-backed real click receipt will be needed to extend this gate.
    return {"schema": "furusato-private-delivery-scope/v1",
            "source_head": HEAD, "accepted_run": RUN,
            "scope": "PRIVATE_SELF_USE_ONLY",
            "checks": {k: ("PENDING" if k == "direct_import_button_operation" else "PASS")
                       for k in REQUIRED},
            "display_requirements": {"additional_modes": "OPTIONAL_NOT_TESTED",
                                     "modes": list(OPTIONAL_DISPLAY_MODES),
                                     "capability_inventory": "NOT_REQUIRED",
                                     "baseline_125_percent": "ALREADY_INCLUDED_IN_ACCEPTED_CI"},
            "blockers": ["DIRECT_IMPORT_BUTTON_OPERATION_NOT_TESTED"],
            "release_decision": "HOLD", "public_release_authorized": False,
            "signature_disclosure": "UNSIGNED"}

ARTIFACTS = {
    "review": (16038282490, "4c8ec4ad8a745f404269bbcf9fd05a3d6a78ddcf5c625a76a961e008319348e3"),
    "reader": (16036060935, "af37b2e1015fe20f8ad235ace30c628b0a2c51335b05bc527eaea191f03c386d"),
    "excel": (16038127709, "f06b294c0fae21c5fc3e7181afdb66f0730f3068e44dc44e3bad26f11988f444"),
    "fixture": (16128243733, "0464b2550b6cf1cf685555ec61c6e888be46e49b1b2c808dbbe34c16bb3e14ca"),
}

def fetch_api(path, limit=80_000_000):
    # Send the ephemeral read-only Actions token only to api.github.com.
    # Redirected artifact URLs are signed and do not need that token.
    class NoForwardAuth(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            new = super().redirect_request(req, fp, code, msg, headers, newurl)
            if new is not None:
                new.remove_header("Authorization")
            return new
    require(os.environ.get("GITHUB_REPOSITORY") == "tanaka456jp/Furusato_nouzei",
            "PRIVATE_REPOSITORY_SCOPE_REQUIRED")
    token = os.environ.get("GH_TOKEN")
    require(bool(token), "PRIVATE_READ_TOKEN_REQUIRED")
    url = "https://api.github.com/repos/tanaka456jp/Furusato_nouzei/" + path
    req = urllib.request.Request(url, headers={"Accept":"application/vnd.github+json",
                                  "User-Agent":"Furusato-Private-QA",
                                  "X-GitHub-Api-Version":"2022-11-28"})
    req.add_unredirected_header("Authorization", "Bearer " + token)
    with urllib.request.build_opener(NoForwardAuth()).open(req, timeout=60) as res:
        data = res.read(limit + 1)
    require(len(data) <= limit, "PRIVATE_DOWNLOAD_OVERSIZE")
    return data

def main():
    require(len(sys.argv) == 2, "PRIVATE_OUTPUT_REQUIRED")
    output = Path(sys.argv[1])
    require(not output.exists(), "PRIVATE_OUTPUT_ALREADY_EXISTS")
    run = parse_evidence_json(fetch_api(f"actions/runs/{RUN}").decode("utf-8"))
    attempt = run.get("run_attempt")
    require(attempt == 1, "PRIVATE_WRONG_RUN_ATTEMPT")
    jobs = parse_evidence_json(fetch_api(
        f"actions/runs/{RUN}/attempts/{attempt}/jobs?per_page=100").decode("utf-8"))["jobs"]
    archives = {}
    for key, (artifact, expected) in ARTIFACTS.items():
        metadata = parse_evidence_json(fetch_api(f"actions/artifacts/{artifact}").decode("utf-8"))
        expected_run = 47973830983 if key == "fixture" else RUN
        expected_head = "16288527b5b0867ef07904646b6d8599acbde188" if key == "fixture" else HEAD
        require(metadata.get("id") == artifact and metadata.get("expired") is False
                and metadata.get("digest") == "sha256:" + expected
                and metadata.get("workflow_run", {}).get("id") == expected_run
                and metadata.get("workflow_run", {}).get("head_sha") == expected_head,
                "PRIVATE_ARTIFACT_METADATA_MISMATCH")
        raw = fetch_api(f"actions/artifacts/{artifact}/zip")
        require(hashlib.sha256(raw).hexdigest() == expected, "PRIVATE_ARTIFACT_DIGEST_MISMATCH")
        archives[key] = raw
    def get_json(z, name):
        return parse_evidence_json(z.read(name).decode("utf-8-sig"))
    with ZipFile(BytesIO(archives["review"])) as review, ZipFile(BytesIO(archives["reader"])) as reader, ZipFile(BytesIO(archives["excel"])) as excel, ZipFile(BytesIO(archives["fixture"])) as fixture:
        require(review.testzip() is None and fixture.testzip() is None, "PRIVATE_OUTER_ZIP_CRC")
        p = get_json(review, "ready_to_use_review_hold.json")
        f = get_json(excel, "excel_acceptance.json")
        r = get_json(reader, "reader_build.json")
        b = get_json(fixture, "fixture_receipt.json")
        require(hashlib.sha256(fixture.read("SYNTHETIC_BUTTON_2026.pdf")).hexdigest()
                == b.get("fixture_sha256"), "PRIVATE_FIXTURE_HASH_CHANGED")
        inner = review.read("Furusato_nouzei_ReadyToUse_REVIEW_HOLD.zip")
        args = (run,jobs,p,f,r,b,inner,archives["reader"],archives["excel"])
        report = assess(*args)
        # Actual artifact-based negative regressions: no private screenshots,
        # failure on altered archive, stale HEAD, failed job, fake click result.
        def must_refuse(args):
            try:
                assess(*args)
            except ValueError:
                return
            raise AssertionError("PRIVATE_NEGATIVE_REGRESSION_ACCEPTED")
        for index, replacement in (
            (6, inner+b"tamper"),
            (2, dict(p, head_sha="a"*40)),
            (1, [dict(j, conclusion="failure") if j["name"]=="excel" else j for j in jobs]),
            (5, dict(b, physical_button_click="PASS")),
            (4, dict(r, third_party_notices_sha256="a"*64)),
        ):
            mutated = list(args)
            mutated[index] = replacement
            must_refuse(mutated)
        require(report["blockers"] == ["DIRECT_IMPORT_BUTTON_OPERATION_NOT_TESTED"]
                and report["release_decision"] == "HOLD"
                and report["public_release_authorized"] is False,
                "PRIVATE_SCOPE_REGRESSION")
        report["negative_regressions_passed"] = 5
    with output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print("PRIVATE_SCOPE_RECHECK_PASS_DIRECT_BUTTON_PENDING")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        # Do not print signed URLs or any credentials.
        print("PRIVATE_SCOPE_HOLD", str(exc) if type(exc) is ValueError else type(exc).__name__)
        sys.exit(2)
