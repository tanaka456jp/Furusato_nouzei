"""Owner-approved private v4.18.36 delivery scope (2026-12-08).

Separate from the frozen accepted product HEAD and public publisher. No release
or security-setting operation. Additional display modes are optional, not PASS.
The exact-run five-job evidence is still required, as is the final real button
test; the hosted reader fixture cannot satisfy that test.
"""
import hashlib
import json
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
