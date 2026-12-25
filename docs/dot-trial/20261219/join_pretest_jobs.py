"""Detached read-only join of a PRE-PARITY report with one Actions attempt.

The caller must independently observe both inputs and confirm the job listing
is complete; field matching is not proof of provenance or Excel acceptance.
Never reads the workbook, sends API requests or changes any workflow.
"""
import argparse
import json
from pathlib import Path
import re

RAW_SCHEMA = "furusato-integrated-pretest-runner/v1"
JOINED_SCHEMA = "furusato-integrated-pretest-identity/v1"
ROLE = "INTEGRATED_REVIEW_ONLY"
PHASE = "BEFORE_PARITY"
REPOSITORY = "tanaka456jp/Furusato_nouzei"
WORKFLOW = ".github/workflows/workbook.yml"
WORKFLOW_ID = 407692843
WORKFLOW_NAME = "Workbook checks"
LOGICAL_JOB = "excel"  # Existing job uses the key as its display name.
RUNNER_NAME = "PC1-Furusato-Excel"
STEP = "Integrated candidate XLSM synthetic parity (REVIEW HOLD only)"
CAPTURE_STEPS = (
    ("prepare", "Prepare integrated candidate and capture pre-parity evidence (REVIEW HOLD only)"),
    ("upload", "Preserve integrated pre-parity receipt before Excel comparison (REVIEW HOLD only)"),
    ("readback", "Read back preserved pre-parity receipt (REVIEW HOLD only)"),
    ("parity", STEP),
)
ENTERED = (("in_progress", None), ("completed", "success"),
           ("completed", "failure"), ("completed", "timed_out"))
RECOGNIZED = ENTERED + (("queued", None), ("pending", None), ("completed", "skipped"),
                        ("completed", "cancelled"))
RAW_FIELDS = {"schema", "phase", "workbook_role", "source_head", "run_id",
              "run_attempt", "job_key", "workbook_sha256", "repository", "workflow"}
SHA = re.compile(r"[0-9a-f]{40}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"[1-9][0-9]{0,15}\Z")


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("DUPLICATE_JSON_KEY")
        obj[k] = v
    return obj


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def _bound_excel_job(raw, run, observed_jobs, *, source_head, run_id, run_attempt):
    """Validate the request, raw receipt and independent attempt/job identity."""
    if not all(type(v) is str and p.fullmatch(v) for v, p in (
        (source_head, SHA), (run_id, ID), (run_attempt, ID),
    )):
        raise ValueError("INVALID_EXPECTED_IDENTITY")
    prs = run.get("pull_requests") if type(run) is dict else None
    if (type(run) is not dict or type(run.get("id")) is not int or run["id"] != int(run_id)
            or type(run.get("run_attempt")) is not int or run["run_attempt"] != int(run_attempt)
            or run.get("head_sha") != source_head or run.get("event") != "pull_request"
            or type(run.get("workflow_id")) is not int or run.get("workflow_id") != WORKFLOW_ID or run.get("path") != WORKFLOW
            or type(run.get("repository")) is not dict
            or run["repository"].get("full_name") != REPOSITORY
            or type(prs) is not list or len(prs) != 1 or type(prs[0]) is not dict
            or type(prs[0].get("number")) is not int or prs[0].get("number") != 9 or type(prs[0].get("head")) is not dict
            or prs[0]["head"].get("sha") != source_head):
        raise ValueError("UNEXPECTED_REPOSITORY_WORKFLOW_OR_PR_ATTEMPT")
    if (type(raw) is not dict or set(raw) != RAW_FIELDS
            or raw["schema"] != RAW_SCHEMA or raw["phase"] != PHASE
            or raw["workbook_role"] != ROLE or raw["job_key"] != LOGICAL_JOB
            or raw["repository"] != REPOSITORY or raw["workflow"] != WORKFLOW
            or not all(type(raw[k]) is str and raw[k] == v
                       for k, v in (("source_head", source_head), ("run_id", run_id), ("run_attempt", run_attempt)))
            or type(raw["workbook_sha256"]) is not str
            or not DIGEST.fullmatch(raw["workbook_sha256"])):
        raise ValueError("INVALID_RUNNER_PRETEST_FIELDS")
    url = (f"https://api.github.com/repos/{REPOSITORY}/actions/runs/{run_id}"
           f"/attempts/{run_attempt}/jobs?page=1&per_page=100")
    if (type(observed_jobs) is not dict
            or set(observed_jobs) != {"url", "status", "has_next", "body"}
            or observed_jobs["url"] != url or type(observed_jobs["status"]) is not int
            or observed_jobs["status"] != 200 or observed_jobs["has_next"] is not False):
        raise ValueError("UNVERIFIED_ATTEMPT_JOBS_OBSERVATION")
    listing = observed_jobs["body"]
    rows = listing.get("jobs") if type(listing) is dict else None
    count = listing.get("total_count") if type(listing) is dict else None
    if (type(count) is not int or not 1 <= count <= 100
            or type(rows) is not list or len(rows) != count):
        raise ValueError("INCOMPLETE_OR_OVERSIZE_JOB_LIST")
    if (any(type(j) is not dict or type(j.get("id")) is not int or j["id"] <= 0
            or type(j.get("run_id")) is not int or j["run_id"] != int(run_id)
            or type(j.get("run_attempt")) is not int or j["run_attempt"] != int(run_attempt)
            or type(j.get("name")) is not str for j in rows)
            or len({j["id"] for j in rows}) != count):
        raise ValueError("INVALID_JOB_LIST_IDENTITY")
    candidates = [j for j in rows if j["name"] == LOGICAL_JOB]
    if len(candidates) != 1:
        raise ValueError("MISSING_OR_AMBIGUOUS_EXCEL_JOB")
    job = candidates[0]
    if job.get("head_sha") != source_head or job.get("runner_name") != RUNNER_NAME or job.get("workflow_name") != WORKFLOW_NAME:
        raise ValueError("JOB_SHA_OR_RUNNER_MISMATCH")
    return job


def _valid_step_numbers(steps):
    return (type(steps) is list and
            all(type(s) is dict and type(s.get("number")) is int and s["number"] > 0 for s in steps)
            and len({s["number"] for s in steps}) == len(steps))


def join_pretest(raw, run, observed_jobs, *, source_head, run_id, run_attempt):
    """Return the existing witness format; refuse ambiguity and missing fields."""
    job = _bound_excel_job(raw, run, observed_jobs, source_head=source_head,
                          run_id=run_id, run_attempt=run_attempt)
    steps = job.get("steps")
    if not _valid_step_numbers(steps) or sum(s.get("name") == STEP for s in steps) != 1:
        raise ValueError("MISSING_OR_AMBIGUOUS_PARITY_STEP")
    step = next(s for s in steps if s.get("name") == STEP)
    state = step.get("status"), step.get("conclusion")
    if "conclusion" not in step or state not in ENTERED:
        raise ValueError("PARITY_STEP_NOT_OBSERVED_EXECUTING")
    return {"schema": JOINED_SCHEMA, "phase": PHASE, "workbook_role": ROLE,
            "source_head": source_head, "run_id": run_id, "run_attempt": run_attempt,
            "job_id": job["id"], "workbook_sha256": raw["workbook_sha256"]}


def diagnose_capture(raw, run, observed_jobs, *, source_head, run_id, run_attempt):
    """Describe R2 step metadata without creating a parity-linked witness."""
    job = _bound_excel_job(raw, run, observed_jobs, source_head=source_head,
                          run_id=run_id, run_attempt=run_attempt)
    steps = job.get("steps")
    if not _valid_step_numbers(steps):
        raise ValueError("MISSING_OR_AMBIGUOUS_CAPTURE_STEP")
    diagnostics = {}
    previous = 0
    prereqs_succeeded = True
    for role, name in CAPTURE_STEPS:
        hits = [s for s in steps if s.get("name") == name]
        if len(hits) != 1 or hits[0]["number"] <= previous:
            raise ValueError("MISSING_AMBIGUOUS_OR_OUT_OF_ORDER_CAPTURE_STEP")
        step = hits[0]
        previous = step["number"]
        state = step.get("status"), step.get("conclusion")
        if "conclusion" not in step or state not in RECOGNIZED:
            raise ValueError("UNRECOGNIZED_CAPTURE_STEP_STATE")
        if state in ENTERED and not prereqs_succeeded:
            raise ValueError("CAPTURE_STEP_PREREQUISITE_CONTRADICTION")
        diagnostics[role] = {"status": state[0], "conclusion": state[1],
                             "execution_observed_in_metadata": state in ENTERED}
        prereqs_succeeded = prereqs_succeeded and state == ("completed", "success")
    return {"classification": "CAPTURE_STEP_DIAGNOSTIC_ONLY", "gate": "HOLD",
            "source_head": source_head, "run_id": run_id, "run_attempt": run_attempt,
            "job_id": job["id"], "steps": diagnostics,
            "observation_authenticity": "NOT_VERIFIED",
            "artifact_presence_and_authenticity": "NOT_VERIFIED",
            "excel_acceptance": "NOT_VERIFIED", "release_allowed": False}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runner_pretest", type=Path)
    p.add_argument("attempt_run", type=Path)
    p.add_argument("observed_attempt_jobs", type=Path,
                   help="independent read receipt with URL, HTTP status, Link-next flag, and body")
    p.add_argument("--head", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--attempt", required=True)
    p.add_argument("--capture-diagnostic", action="store_true",
                   help="describe R2 capture/upload/readback metadata without a parity witness")
    a = p.parse_args()
    operation = diagnose_capture if a.capture_diagnostic else join_pretest
    try:
        result = operation(load(a.runner_pretest), load(a.attempt_run), load(a.observed_attempt_jobs),
                              source_head=a.head, run_id=a.run, run_attempt=a.attempt)
    except (OSError, ValueError) as error:
        p.exit(2, "HOLD: " + (str(error) if str(error).isupper() and " " not in str(error)
                              else "INVALID_OR_UNAVAILABLE_INPUT") + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
