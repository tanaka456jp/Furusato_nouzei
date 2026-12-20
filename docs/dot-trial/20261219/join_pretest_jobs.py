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


def join_pretest(raw, run, observed_jobs, *, source_head, run_id, run_attempt):
    """Return the existing witness format; refuse ambiguity and missing fields."""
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
    steps = job.get("steps")
    if (type(steps) is not list or any(type(s) is not dict or type(s.get("number")) is not int
                                      or s["number"] <= 0 for s in steps)
            or len({s["number"] for s in steps}) != len(steps)
            or sum(s.get("name") == STEP for s in steps) != 1):
        raise ValueError("MISSING_OR_AMBIGUOUS_PARITY_STEP")
    step = next(s for s in steps if s.get("name") == STEP)
    state = step.get("status"), step.get("conclusion")
    if "conclusion" not in step or state not in (("in_progress", None), ("completed", "success"),
                                               ("completed", "failure"), ("completed", "timed_out")):
        raise ValueError("PARITY_STEP_NOT_OBSERVED_EXECUTING")
    return {"schema": JOINED_SCHEMA, "phase": PHASE, "workbook_role": ROLE,
            "source_head": source_head, "run_id": run_id, "run_attempt": run_attempt,
            "job_id": job["id"], "workbook_sha256": raw["workbook_sha256"]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runner_pretest", type=Path)
    p.add_argument("attempt_run", type=Path)
    p.add_argument("observed_attempt_jobs", type=Path,
                   help="independent read receipt with URL, HTTP status, Link-next flag, and body")
    p.add_argument("--head", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--attempt", required=True)
    a = p.parse_args()
    try:
        result = join_pretest(load(a.runner_pretest), load(a.attempt_run), load(a.observed_attempt_jobs),
                              source_head=a.head, run_id=a.run, run_attempt=a.attempt)
    except (OSError, ValueError) as error:
        p.exit(2, "HOLD: " + (str(error) if str(error).isupper() and " " not in str(error)
                              else "INVALID_OR_UNAVAILABLE_INPUT") + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
