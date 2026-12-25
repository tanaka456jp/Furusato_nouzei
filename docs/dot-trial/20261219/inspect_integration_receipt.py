"""Read-only inspection of a synthetic Excel integration receipt, never release."""
import argparse
import json
from math import isfinite
from pathlib import Path
import re

HEX = re.compile(r"[0-9a-f]{64}\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
ID = re.compile(r"[1-9][0-9]*\Z")
FIXED = {"schema":"furusato-integrated-review-acceptance/v1",
         "runner":"PC1-Furusato-Excel", "synthetic_only":True, "macros_enabled":False,
         "workbook_unchanged":True, "salary_housing_parity":"PASS",
         "direct_taxable_parity":"PASS", "reader_exe_executed":False,
         "release_decision":"HOLD"}
MATCH = ("source_head", "workbook_sha256", "run_id", "run_attempt")
STEP = "Integrated candidate XLSM synthetic parity (REVIEW HOLD only)"
PRETEST_NOT_PROVIDED = object()
PRETEST_FIELDS = {"schema", "phase", "workbook_role", "source_head", "run_id", "run_attempt", "job_id", "workbook_sha256"}


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate receipt key")
        obj[key] = value
    return obj


def parse(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def inspect(evidence, receipt=None, pretest=PRETEST_NOT_PROVIDED, *, require_pretest=False):
    result = {"synthetic_excel_step":"NOT_VERIFIED", "gate":"HOLD",
              "release":"HOLD", "reader_exe":"NOT_VERIFIED",
              "artifact_authenticity":"NOT_VERIFIED"}
    if type(evidence) is not dict or not all(
        type(evidence.get(k)) is str and pattern.fullmatch(evidence[k])
        for k, pattern in (("source_head", SHA), ("run_id", ID), ("run_attempt", ID))
    ):
        return result | {"reason":"INVALID_OBSERVED_IDENTITY"}
    job_id = evidence.get("job_id")
    if type(job_id) is not int or job_id <= 0:
        return result | {"reason":"INVALID_OBSERVED_JOB_IDENTITY"}
    steps = evidence.get("observed_steps")
    if (type(steps) is not list or len(steps) != 1 or type(steps[0]) is not dict
            or steps[0].get("name") != STEP):
        return result | {"reason":"MISSING_OR_AMBIGUOUS_STEP"}
    conclusion = steps[0].get("conclusion")
    allowed = ("success","failure","cancelled","skipped","timed_out")
    if steps[0].get("status") != "completed" or conclusion not in allowed:
        return result | {"reason":"STEP_NOT_TERMINAL"}
    result["synthetic_excel_step"] = {"success":"SUCCESS","failure":"FAILURE",
                                      "cancelled":"CANCELLED","skipped":"SKIPPED",
                                      "timed_out":"TIMED_OUT"}[conclusion]
    if conclusion != "success":
        return result | {"reason":"OBSERVED_STEP_NOT_SUCCESSFUL"}
    if evidence.get("job_status") != "completed":
        return result | {"reason":"OBSERVED_JOB_NOT_COMPLETED"}
    if require_pretest and evidence.get("job_conclusion") != "success":
        # A known job failure is evidence; missing supplemental proof cannot
        # replace it with a less informative input error.
        return result | {"reason":"OBSERVED_JOB_NOT_SUCCESSFUL"}
    # Legacy inspections never claim release and may omit an old witness.
    # New exact-candidate paths can refuse synthetic receipt matching outright
    # unless a separate pre-parity witness was supplied.
    if require_pretest and pretest is PRETEST_NOT_PROVIDED:
        return result | {"reason":"REQUIRED_PRETEST_NOT_PROVIDED",
                         "pretest_identity":"NOT_OBSERVED"}
    if pretest is not PRETEST_NOT_PROVIDED:
        witness_issue = _pretest_reason(evidence, pretest)
        if witness_issue is not None:
            return result | {"reason":witness_issue}
        # Only the separately supplied pre-test witness can supply a missing digest.
        # This validates field agreement, not the origin of caller-supplied files.
        evidence = evidence | {"workbook_sha256":pretest["workbook_sha256"]}
        result["pretest_identity"] = "FIELDS_MATCH_ONLY"
    if evidence.get("job_conclusion") != "success":
        # Keep the overall job on HOLD. A receipt from an earlier successful
        # synthetic step is separately observable on the deliberately halted PR route.
        if evidence.get("job_conclusion") == "failure" and _receipt_reason(evidence, receipt) is None:
            result["earlier_step_receipt"] = "SYNTHETIC_FIELDS_MATCH_ONLY"
        return result | {"reason":"OBSERVED_JOB_NOT_SUCCESSFUL"}
    receipt_issue = _receipt_reason(evidence, receipt)
    if receipt_issue is not None:
        return result | {"reason":receipt_issue}
    return result | {"reason":"SYNTHETIC_RECEIPT_MATCH_ONLY", "receipt_scope":"SYNTHETIC_ONLY"}


def _pretest_reason(evidence, witness):
    if (type(witness) is not dict or set(witness) != PRETEST_FIELDS
            or witness["schema"] != "furusato-integrated-pretest-identity/v1"
            or witness["phase"] != "BEFORE_PARITY"
            or witness["workbook_role"] != "INTEGRATED_REVIEW_ONLY"
            or type(witness["workbook_sha256"]) is not str
            or not HEX.fullmatch(witness["workbook_sha256"])):
        return "INVALID_PRETEST_IDENTITY"
    for key in ("source_head", "run_id", "run_attempt", "job_id"):
        if type(witness[key]) is not type(evidence[key]) or witness[key] != evidence[key]:
            return "PRETEST_IDENTITY_MISMATCH"
    if evidence.get("workbook_sha256") not in (None, witness["workbook_sha256"]):
        return "PRETEST_DIGEST_CONFLICT"
    return None


def _receipt_reason(evidence, receipt):
    if type(receipt) is not dict:
        return "MISSING_RECEIPT"
    if not (type(evidence.get("workbook_sha256")) is str and HEX.fullmatch(evidence["workbook_sha256"])):
        return "EXPECTED_WORKBOOK_HASH_UNVERIFIED"
    if set(receipt) != set(FIXED) | set(MATCH) | {"elapsed_seconds"}:
        return "RECEIPT_FIELDS_MISMATCH"
    if any(type(receipt[k]) is not str or receipt[k] != evidence[k] for k in MATCH):
        return "RECEIPT_IDENTITY_MISMATCH"
    if any(type(receipt[k]) is not type(v) or receipt[k] != v for k,v in FIXED.items()):
        return "RECEIPT_SCOPE_MISMATCH"
    elapsed = receipt["elapsed_seconds"]
    if (type(elapsed) not in (float,int) or not 0 <= elapsed <= 86400 or not isfinite(elapsed)):
        return "INVALID_RECEIPT_DURATION"
    return None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence",type=Path)
    parser.add_argument("--receipt",type=Path)
    parser.add_argument("--pretest",type=Path,help="separately acquired pre-parity identity metadata")
    parser.add_argument("--require-pretest", action="store_true",
                        help="require a separate pre-parity witness for synthetic receipt matching")
    args = parser.parse_args()
    try:
        evidence = parse(args.evidence)
        observation = inspect(evidence)
        if args.require_pretest and observation["reason"] in (
                "OBSERVED_STEP_NOT_SUCCESSFUL", "OBSERVED_JOB_NOT_SUCCESSFUL"):
            result = observation
        else:
            result = inspect(evidence, parse(args.receipt) if args.receipt else None,
                             parse(args.pretest) if args.pretest else PRETEST_NOT_PROVIDED,
                             require_pretest=args.require_pretest)
    except (ValueError, OSError, RecursionError):
        print(json.dumps({"reason": "EVIDENCE_INPUT_UNREADABLE_OR_MALFORMED",
                          "gate": "HOLD", "release": "HOLD", "reader_exe": "NOT_VERIFIED",
                          "artifact_authenticity": "NOT_VERIFIED"}))
        raise SystemExit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.require_pretest and result["reason"] != "SYNTHETIC_RECEIPT_MATCH_ONLY":
        raise SystemExit(3)
