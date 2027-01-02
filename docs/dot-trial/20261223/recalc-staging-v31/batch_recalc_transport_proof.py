"""Research backend for the fixed v2 reader: no file, UI, tax or publication APIs.
The subprocess pump is POSIX-only and must run off the host UI thread. No CLI.
"""
from dataclasses import dataclass
import hashlib
import io
import os
import re
import secrets
import selectors
import signal
import struct
import subprocess
import time
import threading

REQUEST_HEADER = b"PAGE\tRECIPIENT_NAME_HEX\tEDIT_SOURCE_YEAR\tEDIT_TARGET_YEAR\tEDIT_MUNI_CLASS\tEDIT_FORMAT\tEDIT_WARNINGS\tEDIT_SALARY_GROSS\tEDIT_SALARY_REFERENCE\tEDIT_INCOME_TAX_WITHHELD\tEDIT_SOCIAL_INSURANCE\tEDIT_LIFE_NEW\tEDIT_LIFE_OLD\tEDIT_MEDICAL_CARE\tEDIT_ANNUITY_NEW\tEDIT_ANNUITY_OLD\tEDIT_EARTHQUAKE_DEDUCTION_REFERENCE\tEDIT_OLD_LONG_PREMIUM_REFERENCE\tEDIT_SPOUSE_DEDUCTION_REFERENCE\tEDIT_SPOUSE_INCOME_REFERENCE\tEDIT_SPOUSE_ELIGIBILITY_FLAG\tEDIT_UNDER16_COUNT\tEDIT_SPECIAL_RELATIVE_COUNT\tEDIT_SPECIAL_RELATIVE_DEDUCTION_REFERENCE\tEDIT_INCOME_ADJUSTMENT\tEDIT_MORTGAGE_CREDIT\tEDIT_MORTGAGE_POSSIBLE_CREDIT\tEDIT_MORTGAGE_OCCUPANCY_YEAR\tEDIT_MORTGAGE_CLAIM_COUNT\tEDIT_DEPENDENT_GENERAL_COUNT\tEDIT_DEPENDENT_SPECIAL_COUNT\tEDIT_DEPENDENT_ELDERLY_COUNT\tEDIT_DEPENDENT_COHABITING_ELDERLY_COUNT\tEDIT_UNDER23_LIFE_ELIGIBLE_FLAG\tEDIT_TRIAL_DONATION"
RESPONSE_HEADER = b"PAGE\tYEAR\tSALARY_GROSS\tSALARY_INCOME\tTOTAL_DEDUCTIONS\tSOURCE_TAX\tSOCIAL_INSURANCE\tREFERENCE_LIMIT\tSTATUS\tREASON\tR_SOURCE_YEAR\tR_SOURCE_BASIC\tR_RESIDENT_DEDUCTIONS\tR_RESIDENT_TAXABLE\tR_RESIDENT_LEVY\tR_SPECIAL_RATIO_PPM\tR_SPECIAL_CAP\tR_MODEL_LOCALITY\tRECIPIENT_NAME_HEX\tFILING_LIMIT\tEDIT_SOURCE_YEAR\tEDIT_TARGET_YEAR\tEDIT_MUNI_CLASS\tEDIT_FORMAT\tEDIT_WARNINGS\tEDIT_SALARY_GROSS\tEDIT_SALARY_REFERENCE\tEDIT_INCOME_TAX_WITHHELD\tEDIT_SOCIAL_INSURANCE\tEDIT_LIFE_NEW\tEDIT_LIFE_OLD\tEDIT_MEDICAL_CARE\tEDIT_ANNUITY_NEW\tEDIT_ANNUITY_OLD\tEDIT_EARTHQUAKE_DEDUCTION_REFERENCE\tEDIT_OLD_LONG_PREMIUM_REFERENCE\tEDIT_SPOUSE_DEDUCTION_REFERENCE\tEDIT_SPOUSE_INCOME_REFERENCE\tEDIT_SPOUSE_ELIGIBILITY_FLAG\tEDIT_UNDER16_COUNT\tEDIT_SPECIAL_RELATIVE_COUNT\tEDIT_SPECIAL_RELATIVE_DEDUCTION_REFERENCE\tEDIT_INCOME_ADJUSTMENT\tEDIT_MORTGAGE_CREDIT\tEDIT_MORTGAGE_POSSIBLE_CREDIT\tEDIT_MORTGAGE_OCCUPANCY_YEAR\tEDIT_MORTGAGE_CLAIM_COUNT\tEDIT_DEPENDENT_GENERAL_COUNT\tEDIT_DEPENDENT_SPECIAL_COUNT\tEDIT_DEPENDENT_ELDERLY_COUNT\tEDIT_DEPENDENT_COHABITING_ELDERLY_COUNT\tEDIT_UNDER23_LIFE_ELIGIBLE_FLAG\tEDIT_TRIAL_DONATION\tFILING_TRIAL_DONATION\tFILING_TRIAL_BURDEN"
MAX_IN = 300_000
MAX_OUT = 128_000
MAX_ERR = 8192
HEADER = struct.Struct("!4s16sQ32sI32s")
class Hold(ValueError):
    """Messages contain codes only, never source rows, payloads or stderr."""
def halt(code):
    raise Hold(code)
def digest(body):
    return hashlib.sha256(body).digest()

def table(body, header, eol, bound):
    if type(body) is not bytes or not 0 < len(body) <= bound or not body.endswith(eol):
        halt("SIZE_OR_TERMINATOR")
    lines = body[:-len(eol)].split(eol, 102)
    if not 2 <= len(lines) <= 101 or lines[0] != header:
        halt("HEADER_OR_COUNT")
    n = header.count(b"\t") + 1
    rows = []
    for i, line in enumerate(lines[1:], 1):
        # Bound unexpected bytes before splitting; quotes/CR/NUL may not make
        # extra CSV records. The actual reader applies the domain validators.
        if not re.fullmatch(rb"[A-Z0-9a-z_|\t]*", line):
            halt("UNEXPECTED_BYTE")
        fields = line.split(b"\t", n)
        if len(fields) != n or fields[0] != str(i).encode("ascii"):
            halt("FIELDS_OR_PAGE")
        rows.append(tuple(fields))
    return tuple(rows)

@dataclass(frozen=True)
class Ticket:
    nonce: bytes
    revision: int
    body: bytes
    rows: tuple
    @classmethod
    def from_edit(cls, revision, body):
        if type(revision) is not int or not 0 <= revision < 2**64:
            halt("REVISION")
        rows = table(body, REQUEST_HEADER, b"\r\n", MAX_IN)
        return cls(secrets.token_bytes(16), revision, body, rows)

def frame(kind, nonce, revision, request_digest, body):
    return HEADER.pack(kind, nonce, revision, request_digest, len(body), digest(body)) + body

def unpack(data, expected_kind, cap):
    if type(data) is not bytes or not HEADER.size < len(data) <= HEADER.size + cap:
        halt("FRAME_SIZE")
    kind, nonce, rev, rd, length, bd = HEADER.unpack_from(data)
    body = data[HEADER.size:]
    if kind != expected_kind or length != len(body) or digest(body) != bd:
        halt("FRAME_INVALID")
    return nonce, rev, rd, body

def request(ticket):
    return frame(b"FQ03", ticket.nonce, ticket.revision, digest(ticket.body), ticket.body)

def reader_endpoint(source, sink):
    """Inside a future paired reader only. No existing executable is modified."""
    from batch_manual_edit import recalculate_stdio
    data = source.read(HEADER.size + MAX_IN + 1)
    nonce, rev, rd, inp = unpack(data, b"FQ03", MAX_IN)
    if digest(inp) != rd:
        halt("REQUEST_IDENTITY")
    table(inp, REQUEST_HEADER, b"\r\n", MAX_IN)
    reply = io.BytesIO()
    recalculate_stdio(io.BytesIO(inp), reply)  # Existing tax/field validation, unchanged.
    body = reply.getvalue()
    table(body, RESPONSE_HEADER, b"\n", MAX_OUT)
    buf = frame(b"FR03", nonce, rev, rd, body)
    if sink.write(buf) != len(buf):
        halt("SHORT_WRITE")
    sink.flush()

def verify_reply(ticket, data):
    nonce, rev, rd, body = unpack(data, b"FR03", MAX_OUT)
    if (nonce, rev, rd) != (ticket.nonce, ticket.revision, digest(ticket.body)):
        halt("WRONG_REQUEST")
    rows = table(body, RESPONSE_HEADER, b"\n", MAX_OUT)
    if len(rows) != len(ticket.rows):
        halt("COUNT")
    for out, inp in zip(rows, ticket.rows, strict=True):
        if (out[0], out[18], *out[20:53]) != inp:
            halt("EDITOR_CHANGED")
    # Not a tax verdict or commit authorization. Caller must run the existing
    # complete candidate parser and current-revision check, then stage summary only.
    return body

def _pump_for_posix_proof(argv, payload, budget=2.0, cancelled=lambda: False):
    """Only a trusted synthetic or verified paired worker. Never user-selected argv.
    POSIX proof, not a Windows backend. Public launch/version verification and
    Excel UI callbacks deliberately not supplied. Never log stderr or payload.
    """
    if os.name != "posix" or not 0 < budget <= 8 or len(payload) > HEADER.size + MAX_IN:
        halt("UNSUPPORTED")
    deadline = time.monotonic() + budget
    if cancelled():
        halt("CANCELLED")
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, shell=False, close_fds=True,
                            start_new_session=True, bufsize=0)
    stream = (proc.stdin, proc.stdout, proc.stderr)
    done = False
    try:
        off, err, out = 0, 0, bytearray()
        with selectors.DefaultSelector() as sel:
            for i, pipe in enumerate(stream):
                os.set_blocking(pipe.fileno(), False)
                sel.register(pipe, selectors.EVENT_WRITE if i == 0 else selectors.EVENT_READ, i)
            while sel.get_map():
                left = deadline - time.monotonic()
                if left <= 0 or cancelled():
                    halt("CANCELLED_OR_TIMEOUT")
                for k, _ in sel.select(min(left, .025)):
                    pipe, channel = k.fileobj, k.data
                    try:
                        if channel == 0:
                            n = os.write(pipe.fileno(), payload[off:off+4096])
                            if n == 0:
                                halt("SHORT_INPUT")
                            off += n
                            if off < len(payload):
                                continue
                        else:
                            chunk = os.read(pipe.fileno(), 4096)
                            if chunk:
                                if channel == 1:
                                    if len(out)+len(chunk) > HEADER.size + MAX_OUT:
                                        halt("STDOUT_LIMIT")
                                    out.extend(chunk)
                                else:
                                    err += len(chunk)
                                    if err > MAX_ERR:
                                        halt("STDERR_LIMIT")
                                continue
                    except BlockingIOError:
                        continue
                    except BrokenPipeError:
                        halt("SHORT_INPUT")
                    sel.unregister(pipe)
                    pipe.close()
        if err or off != len(payload):
            halt("STDERR_OR_INCOMPLETE")
        # Keep the leader unreaped until after group cleanup, to prevent reuse
        # of its pid. Windows requires a Job Object, not this implementation.
        while True:
            if cancelled() or time.monotonic() >= deadline:
                halt("CANCELLED_OR_TIMEOUT")
            w = os.waitid(os.P_PID, proc.pid, os.WEXITED|os.WNOHANG|os.WNOWAIT)
            if w is not None:
                if w.si_code != os.CLD_EXITED or w.si_status != 0:
                    halt("EXIT")
                break
            time.sleep(min(.005, max(0, deadline-time.monotonic())))
        done = True
    finally:
        try:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        finally:
            for pipe in stream:
                pipe.close()
            try:
                proc.wait(timeout=.30)
            except subprocess.TimeoutExpired:
                halt("TEARDOWN_UNCONFIRMED")
    if done:
        return bytes(out)

def _canonical_number(raw, optional=False):
    if optional and not raw:
        return None
    if not re.fullmatch(rb"(0|[1-9][0-9]{0,12})", raw):
        halt("NUMBER")
    n = int(raw)
    if n > 10**12:
        halt("NUMBER")
    return n

def checked_rows(rows):
    """Mirror existing host restrictions and reuse unchanged producer validation.
    No trust is inferred from matching identity alone. No replacement of formulas or edits.
    """
    from bulk_salary_only import render_batch_bridge
    keys = RESPONSE_HEADER.decode("ascii").split("\t")
    dicts = []
    texts = {8,9,17,18,22,23,24}
    for out in rows:
        hold = out[8] == b"HOLD"
        if not hold and out[8] != b"PROVISIONAL":
            halt("STATUS")
        if not re.fullmatch(rb"[A-Z_]{1,64}", out[9]):
            halt("REASON")
        first = out[9] == b"EDIT_FIRST_YEAR_FILING_ONLY"
        if out[1] not in (b"", b"2025", b"2026") or (not hold and not out[1]):
            halt("YEAR")
        if out[22] not in (b"",b"STANDARD",b"DESIGNATED",b"SPECIAL",b"UNCERTAIN"):
            halt("MUNICIPALITY")
        if out[23] not in (b"",b"PDF_TEXT",b"PDF_PAGE_SELECTED",b"STRUCTURED_JSON",b"STRUCTURED_TEXT",b"TEXT_LABELS"):
            halt("SOURCE")
        if not re.fullmatch(rb"[A-Z0-9_|]{0,250}", out[24]):
            halt("WARNINGS")
        row = {}
        for i, (key, val) in enumerate(zip(keys, out, strict=True)):
            if i in texts:
                row[key] = val.decode("ascii")
            else:
                optional = (i >= 19 or (hold and 1 <= i <= 16) or (first and i == 7))
                n = _canonical_number(val, optional)
                row[key] = n if n is not None else ""
        if not hold and row["R_SPECIAL_CAP"] * 5 != row["R_RESIDENT_LEVY"]:
            halt("HOST_TRACE")
        if first and (out[20] != out[1] or out[21] != out[1] or not out[19]):
            halt("HOST_FILING")
        dicts.append(row)
    try:
        canonical = render_batch_bridge(dicts).encode("ascii")
    except (ValueError, OverflowError, TypeError):
        raise Hold("DOMAIN_VALIDATION") from None
    return canonical


def _reconcile_individual_rows(ticket, rows, expired):
    """Transport attribution, NOT an independent tax computation. Reuse fixed
    evaluator separately on each submitted source instead of trusting batch order.
    Always run in the bounded off-UI verifier process in a production design.
    """
    from batch_manual_edit import recalculate_stdio
    for row, original in zip(rows, ticket.rows, strict=True):
        if expired():
            halt("VERIFY_CANCELLED_OR_TIMEOUT")
        single = REQUEST_HEADER + b"\r\n" + b"\t".join((b"1",) + original[1:]) + b"\r\n"
        result = io.BytesIO()
        try:
            count = recalculate_stdio(io.BytesIO(single), result)
        except (ValueError, TypeError, OverflowError):
            raise Hold("SOURCE_RECHECK_FAILED") from None
        ref = table(result.getvalue(), RESPONSE_HEADER, b"\n", MAX_OUT)
        if count != 1 or len(ref) != 1 or row != (original[0],) + ref[0][1:]:
            halt("SOURCE_ROW_MISMATCH")
    if expired():
        halt("VERIFY_CANCELLED_OR_TIMEOUT")

class StageGate:
    """Workbook-scoped, ephemeral, synthetic staging only. No publish API.
    Host binds this object to one workbook's lifetime. stage is off-UI; take
    is short and takes a live source revision and immutable editor snapshot.
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._pending = self._ready = None
        self._checking = self._closed = False
    def begin(self, revision, body):
        with self._lock:
            if self._closed or self._pending is not None:
                halt("CLOSED_OR_BUSY")
            self._pending = Ticket.from_edit(revision, body)
            return self._pending
    def close(self):
        with self._lock:
            self._closed = True
            self._pending = self._ready = None
            self._checking = False
    def discard(self, ticket):
        with self._lock:
            if self._pending is ticket:
                self._pending = self._ready = None
                self._checking = False
    def stage(self, ticket, wire, *, budget=4.0):
        with self._lock:
            if self._closed or self._pending is not ticket or self._ready is not None or self._checking:
                halt("NOT_PENDING")
            self._checking = True
        try:
            if not 0 < budget <= 8:
                halt("VERIFY_BUDGET")
            end = time.monotonic() + budget
            def expired():
                if time.monotonic() >= end:
                    return True
                with self._lock:
                    return self._pending is not ticket or self._closed
            body = verify_reply(ticket, wire)
            rows = table(body, RESPONSE_HEADER, b"\n", MAX_OUT)
            if checked_rows(rows) != body:
                halt("NONCANONICAL_REPLY")
            _reconcile_individual_rows(ticket, rows, expired)
            staged = tuple(out[:18] + (out[19],) + out[53:] for out in rows)
            with self._lock:
                if self._pending is not ticket or self._closed or time.monotonic() >= end:
                    halt("NO_LONGER_CURRENT")
                self._ready = staged
                self._checking = False
        except BaseException:
            self.discard(ticket)
            raise
    def take(self, ticket, current_revision, current_body):
        """The genuine host must sample current revision+inputs immediately
        before take and apply with an atomic rollback; no Excel write here."""
        with self._lock:
            if self._pending is not ticket or self._closed or self._ready is None:
                halt("NOT_READY")
            result = self._ready
            self._pending = self._ready = None
            if type(current_revision) is not int or type(current_body) is not bytes or current_revision != ticket.revision or current_body != ticket.body:
                halt("STALE_WORKBOOK")
            return result

