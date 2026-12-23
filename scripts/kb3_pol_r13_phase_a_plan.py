"""POL phase A: frozen dry-run request plan and offline response contract.

No transport, permission grant, storage, key access, quota reservation,
workflow or forecast. A real executor must independently implement/account
for durable reservations and trustworthy timestamps before use.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from urllib.parse import urlencode

from scripts import kb3_pol_r13_contract as c

SEASON = "season_kzv4964z789z"  # accepted history receipt, owner 23 Dec 09:38 CET
PLAN_DATE = "2026-12-23"
VALID_START = "2026-12-23T00:00:00Z"
VALID_END = "2026-12-24T00:00:00Z"
WINDOW_START = "2026-12-23T00:00:00Z"
WINDOW_END = "2027-03-01T00:00:00Z"
DATE_TO = "2027-02-28"
PROBE = "/v1/competitions?per_page=1"
PAGE_SIZE = 100
MAX_PHASE_A_ATTEMPTS = 2
DAY_CAP, MINUTE_CAP = 800, 30


def need(ok, code):
    if not ok:
        raise c.Rejected(code)


def plan():
    return {
        "mode": "DRY_RUN_ONLY",
        "authorized_attempts": 0,
        "max_proposed_attempts": MAX_PHASE_A_ATTEMPTS,
        "valid_start_utc": VALID_START,
        "valid_end_exclusive_utc": VALID_END,
        "probe_path": PROBE,
        "list_path": "/v1/matches?" + urlencode({
            "competition_id": c.COMPETITION, "season_id": SEASON,
            "status": "scheduled", "stage": "regular", "date_from": PLAN_DATE,
            "date_to": DATE_TO, "utc_offset": "+00:00", "sort": "utc_date",
            "page": 1, "per_page": PAGE_SIZE,
        }),
        "retry": False,
        "pagination": False,
        "forecast_or_settlement": False,
    }


def plan_time(at):
    t = c.utc(at)
    need(c.utc(VALID_START) <= t < c.utc(VALID_END), "PLAN_EXPIRED_OR_NOT_STARTED")
    return t


def check_local(day, minute, pending_attempts, pending_probes, *, required):
    for value in (day, minute, pending_attempts, pending_probes):
        need(type(value) is int and value >= 0, "INVALID_LOCAL_LEDGER_COUNTS")
    need(pending_attempts == pending_probes == 0, "LOCAL_UNRESOLVED_RESERVATION")
    need(day + required <= DAY_CAP and minute + required <= MINUTE_CAP,
         "LOCAL_CAPACITY_STOP")


def header_value(headers, name):
    values = [value.strip() for key,value in headers if key.lower() == name.lower()
              and isinstance(value,str)]
    need(len(values) == 1, "HEADER_MISSING_OR_DUPLICATED")
    return values[0]


def check_probe(*, status, headers, observed_utc, as_of, day, minute,
                pending_attempts, pending_probes):
    """Pure check of synthetic/offline input; does not itself reserve or send."""
    at, now = plan_time(observed_utc), plan_time(as_of)
    need(at <= now, "PROBE_OBSERVATION_IN_FUTURE")
    need(type(status) is int and status == 200, "PROBE_HTTP_STOP")
    # day/minute counts are after the probe reservation and receipt.
    check_local(day, minute, pending_attempts, pending_probes, required=1)
    need(day >= 1 and minute >= 1, "PROBE_RESERVATION_NOT_COUNTED")
    quotas = {}
    next_day = int((at.replace(hour=0,minute=0,second=0,microsecond=0)
                    + timedelta(days=1)).timestamp())
    for name,prefix,maximum in (("day","X-Daily-Quota",1000),
                                ("minute","X-RateLimit",60)):
        values = {}
        for field in ("limit","remaining","reset"):
            raw = header_value(headers, prefix+"-"+field)
            need(raw.isascii() and raw.isdecimal(), "INVALID_QUOTA_HEADER")
            values[field] = int(raw)
        limit, remaining, reset = values["limit"],values["remaining"],values["reset"]
        need(1 <= limit <= maximum and 0 <= remaining <= limit, "INVALID_QUOTA_HEADER")
        need(reset > now.timestamp() and remaining > 0, "PROVIDER_QUOTA_STOP")
        if name == "day":
            need(reset == next_day, "UNKNOWN_DAILY_RESET")
        else:
            need(at.timestamp() < reset <= at.timestamp()+61, "UNKNOWN_MINUTE_RESET")
        quotas[name] = values
    return quotas


def classify_listing(*, raw, expected_sha, status, headers, observed_utc, as_of):
    """Check one complete page and select one deterministic candidate.

    The cache policy is deliberately stricter than normal provider reads:
    only explicit MISS; HIT/STALE/missing are not treated as fresh evidence.
    Candidate selection does not freeze a probability or attest source truth.
    """
    at, now = plan_time(observed_utc), plan_time(as_of)
    need(at <= now, "LIST_OBSERVATION_IN_FUTURE")
    need(type(status) is int and status == 200, "LIST_HTTP_STOP")
    need(header_value(headers, "X-Cache") == "MISS", "LIST_FRESHNESS_UNVERIFIED")
    need(isinstance(raw,bytes) and sha256(raw).hexdigest() == expected_sha, "RECEIPT_SHA_MISMATCH")
    payload = c.decode(raw)
    rows, meta = payload.get("data"), payload.get("meta")
    need(isinstance(rows,list) and isinstance(meta,dict), "LIST_SHAPE_INVALID")
    need(all(type(meta.get(name)) is int for name in ("page","per_page","total","total_pages")),
         "LIST_PAGINATION_UNVERIFIED")
    need(meta["page"] == 1 and meta["per_page"] == PAGE_SIZE
         and meta["total"] == len(rows) <= PAGE_SIZE
         and (meta["total_pages"] == 1 or (not rows and meta["total_pages"] == 0)),
         "LIST_PAGINATION_UNVERIFIED")
    fixtures = [c.fixture(row, SEASON) for row in rows]
    need(all(row.get("stage") == "regular" for row in rows), "REGULAR_STAGE_UNVERIFIED")
    keys = [(f.kickoff,f.match_id) for f in fixtures]
    need(keys == sorted(keys), "LIST_ORDER_UNVERIFIED")
    receipt = c.Receipt(raw, expected_sha, observed_utc, "list", status, True)
    try:
        candidate = c.select_candidate(receipt,SEASON,WINDOW_START,WINDOW_END,as_of)
    except c.Rejected as exc:
        if str(exc) != "NO_ELIGIBLE_FIXTURE":
            raise
        return {"status":"WAIT_NO_ELIGIBLE_FIXTURE","candidate":None}
    # A candidate whose cutoff elapsed during processing is not usable.
    if now > candidate.fixture.cutoff:
        return {"status":"WAIT_CUTOFF_PASSED","candidate":None}
    return {"status":"CANDIDATE_DISCOVERY_ONLY","candidate":candidate}


if __name__ == "__main__":
    import json
    print(json.dumps(plan(),indent=2))
