"""Private, explicitly initiated Soccer Data Pro R11d collector for UserLAnd."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import fcntl
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import time
from urllib.parse import urlencode

from scripts import kb3_soccer_data_schema as schema
from scripts.kb3_soccer_data_schema import Stop, integer, obj, require, rows

PRIVATE = Path.home() / "KB3/private"
DEFAULT_STORE = PRIVATE / "soccer-data"
KEY = PRIVATE / "soccer-data.key"
HOST = "api.soccer-data.co"
CAP_DAY, CAP_MINUTE, ACCEPTANCE_CAP = 800, 30, 50
MAX_BODY = 8 * 1024 * 1024
WINDOWS = {"day": 1000, "minute": 60}
QUOTA_HEADERS = {
    window: {field: prefix + "-" + field.capitalize() for field in ("limit", "remaining", "reset")}
    for window, prefix in (("minute", "X-RateLimit"), ("day", "X-Daily-Quota"))
}
STOP_HTTP = {401, 403, 429}
TRANSIENT_HTTP = {0, 500, 502, 503, 504}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def json_text(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def outside_repo(path):
    require(all(not ((parent / ".git").is_file() or (parent / ".git/HEAD").exists())
                for parent in (path, *path.parents)),
            "PRIVATE_PATH_REQUIRED")


def private_file(path):
    require(not path.is_symlink(), "PRIVATE_REGULAR_FILE_REQUIRED")
    outside_repo(path.resolve())
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and info.st_mode & 0o077 == 0, "PRIVATE_FILE_MODE_REQUIRED")
        content = stream.read(MAX_BODY + 1)
    require(len(content) <= MAX_BODY, "FILE_TOO_LARGE")
    return content, info.st_mtime


def secure_dir(path):
    require(not path.is_symlink(), "PRIVATE_DIRECTORY_REQUIRED")
    outside_repo(path.resolve())
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    verify_private_dir(path)


def verify_private_dir(path):
    require(not path.is_symlink(), "PRIVATE_DIRECTORY_REQUIRED")
    outside_repo(path.resolve())
    info = path.stat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and info.st_mode & 0o077 == 0, "PRIVATE_DIRECTORY_MODE_REQUIRED")


SQL = """
CREATE TABLE IF NOT EXISTS raw (sha TEXT PRIMARY KEY, body BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY, endpoint TEXT NOT NULL, started REAL NOT NULL,
    approval_sha TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY, endpoint TEXT NOT NULL, sha TEXT NOT NULL,
    raw_sha TEXT REFERENCES raw(sha), recorded_utc TEXT NOT NULL,
    observed_utc TEXT, file_mtime_utc TEXT, origin TEXT NOT NULL,
    status INTEGER, decision TEXT NOT NULL, request_id INTEGER UNIQUE REFERENCES attempts(id),
    quota TEXT, source_file TEXT, retry_not_before REAL
);
-- Keep old decisions while allowing the corrected parser to validate the same bytes.
DROP INDEX IF EXISTS legacy_receipt;
CREATE UNIQUE INDEX IF NOT EXISTS legacy_receipt_decision
    ON receipts(endpoint,sha,source_file,file_mtime_utc,decision) WHERE origin='LEGACY_LOCAL_FILE';
CREATE TABLE IF NOT EXISTS checkpoints (
    endpoint TEXT PRIMARY KEY, receipt_id INTEGER NOT NULL REFERENCES receipts(id),
    normalized TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fixtures (
    match_id TEXT PRIMARY KEY, normalized TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS unavailable_stats (
    endpoint TEXT PRIMARY KEY, receipt_id INTEGER NOT NULL UNIQUE REFERENCES receipts(id),
    season TEXT NOT NULL, match_id TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS deferred_stats (
    endpoint TEXT PRIMARY KEY, match_id TEXT NOT NULL UNIQUE, season TEXT NOT NULL,
    first_request_id INTEGER NOT NULL UNIQUE REFERENCES attempts(id),
    notfound_request_id INTEGER NOT NULL UNIQUE REFERENCES attempts(id),
    reviewed REAL NOT NULL, reason TEXT NOT NULL
);
"""


@contextmanager
def archive(path, write=False):
    outside_repo(path.resolve())
    dbfile = path / "history.sqlite"
    require(not dbfile.is_symlink(), "PRIVATE_REGULAR_FILE_REQUIRED")
    if not write and not dbfile.exists():
        yield None
        return
    if not write:
        secure_dir(path)
        # Read-only readers see a consistent snapshot while a collector runs.
        db = sqlite3.connect(dbfile.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            db.execute("BEGIN")
            yield db
        finally:
            db.close()
        return
    secure_dir(path)
    lockfile = path / "collector.lock"
    lock = os.open(lockfile, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop("COLLECTOR_ALREADY_RUNNING") from None
        fd = os.open(dbfile, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        db = sqlite3.connect(dbfile)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript(SQL)
            for table in ("raw", "attempts", "receipts", "checkpoints", "fixtures", "settings", "unavailable_stats", "deferred_stats"):
                for action in ("UPDATE", "DELETE"):
                    db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action}
                               BEFORE {action} ON {table}
                               BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_HISTORY'); END""")
            yield db
        finally:
            db.close()
    finally:
        os.close(lock)


@dataclass(frozen=True)
class Request:
    kind: str
    season: str = ""
    season_id: str = ""
    match_id: str = ""
    page: int = 1
    per_page: int = 100

    @property
    def checkpoint_key(self):
        return self.endpoint

    @property
    def pilot_endpoint(self):
        require(self.kind == "list" and self.page == self.per_page == 1, "INVALID_PILOT_LIST")
        return "/v1/matches?" + urlencode({"season_id": self.season_id, "status": "finished",
                                            "per_page": 1})

    @property
    def endpoint(self):
        if self.kind == "coverage":
            return "/v1/coverage/leagues/" + schema.COMPETITION
        if self.kind == "list":
            query = urlencode({"competition_id": schema.COMPETITION, "season_id": self.season_id,
                               "status": "finished", "page": self.page, "per_page": self.per_page})
            return "/v1/matches?" + query
        path = "/v1/matches/" + self.match_id
        suffix = {"stats": "/stats", "details": "", "shotmap": "/shotmap", "lineups": "/lineups"}
        return path + suffix[self.kind]


def cached(db, request):
    if db is not None:
        row = db.execute("SELECT normalized FROM checkpoints WHERE endpoint=?",
                         (request.checkpoint_key,)).fetchone()
        if row:
            return json.loads(row[0])
    return None


def known_fixture(db, match_id):
    row = db.execute("SELECT normalized FROM fixtures WHERE match_id=?", (match_id,)).fetchone()
    return json.loads(row[0]) if row else None


def verified_body(db, request, raw, now, *, legacy=False):
    payload = obj(schema.decode(raw, exact=request.kind == "shotmap"))
    schema.check_private_payload(payload)
    if request.kind == "coverage":
        return schema.coverage(payload)
    data = payload.get("data")
    if request.kind == "list":
        meta = obj(payload.get("meta"))
        maximum = integer(meta.get("total_pages"), 0, 306)
        require(integer(meta.get("current_page", meta.get("page")), 1) == request.page,
                "PAGE_MISMATCH")
        if "per_page" in meta:
            require(integer(meta["per_page"], 1, 100) == request.per_page, "PAGE_SIZE_MISMATCH")
        matches = [schema.fixture(row, request.season, request.season_id, now)
                   for row in rows(data)]
        ids = {match["id"] for match in matches}
        require(len(ids) == len(matches) <= request.per_page, "DUPLICATE_OR_OVERSIZED_PAGE")
        require((maximum == 0 and not matches and request.page == 1)
                or (0 < request.page <= maximum and bool(matches)), "INCONSISTENT_PAGINATION")
        if request.page > 1:
            for page_no in range(1, request.page):
                prior = cached(db, Request("list", request.season, request.season_id,
                                           page=page_no, per_page=request.per_page))
                require(prior is not None and prior["total_pages"] == maximum,
                        "PAGINATION_CHANGED")
                require(ids.isdisjoint(prior["ids"]), "DUPLICATE_ACROSS_PAGES")
        for match in matches:
            known = known_fixture(db, match["id"])
            require(known is None or known == match, "CONFLICTING_FIXTURE")
        if request.per_page == 100:
            finished = cached(db, Request("coverage"))[request.season]["finished"]
            require(maximum == (finished + 99) // 100, "PAGINATION_COVERAGE_CONFLICT")
            require(len(matches) == min(100, finished - (request.page - 1) * 100),
                    "FINISHED_COUNT_CONFLICT")
        return {"total_pages": maximum, "ids": sorted(ids), "fixtures": matches}

    known = known_fixture(db, request.match_id)
    require(known is not None and known["season"] == request.season, "MATCH_NOT_IN_CHECKPOINT")
    if request.kind == "shotmap":
        return schema.shotmap(payload, known)
    item = obj(data)
    if request.kind == "details":
        details = schema.fixture(item, request.season, request.season_id, now)
        require(details == known, "DETAILS_IDENTITY_CONFLICT")
        return {"fixture": details}

    match_id_supplied = verify_subresource_identity(payload, item, known, request)
    if request.kind == "stats":
        require(request.match_id not in deferred_stats_ids(db), "DEFERRED_STATS_REVIEW_REQUIRED")
        values = schema.stats(item)
        if not match_id_supplied and legacy:
            # The R11c filename binds a subresource without an echo to its
            # paired list and details. A free-standing legacy file cannot do so.
            require(cached(db, Request("details", match_id=request.match_id)) is not None,
                    "STATS_ID_OR_PILOT_DETAILS_REQUIRED")
        return values
    return schema.lineups(item, known)


def verify_subresource_identity(payload, item, known, request):
    parents = [payload, item]
    event_objects = [obj(parent["event"]) for parent in parents if "event" in parent]
    match_ids = [parent["match_id"] for parent in (*parents, *event_objects) if "match_id" in parent]
    match_ids.extend(event["id"] for event in event_objects if "id" in event)
    for match_id in match_ids:
        require(schema.native(match_id, "match") == request.match_id, "RESPONSE_MATCH_ID_MISMATCH")
    for parent in (*parents, *event_objects):
        if "competition_id" in parent:
            require(parent["competition_id"] == schema.COMPETITION, "OUTSIDE_POL_SCOPE")
        if "season_id" in parent:
            require(parent["season_id"] == request.season_id, "OUTSIDE_APPROVED_SCOPE")
        for side in schema.SIDES:
            field = side + "_team_id"
            if field in parent:
                require(parent[field] == known[side], "SUBRESOURCE_TEAM_ID_MISMATCH")
    return bool(match_ids)


def unavailable_table_exists(db):
    return db is not None and db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='unavailable_stats'"
    ).fetchone() is not None


def unavailable_stats_ids(db, season=None):
    if not unavailable_table_exists(db):
        return set()
    if season is None:
        return {row[0] for row in db.execute("SELECT match_id FROM unavailable_stats")}
    return {row[0] for row in db.execute("SELECT match_id FROM unavailable_stats WHERE season=?", (season,))}


def deferred_stats_ids(db, season=None):
    if db is None or db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='deferred_stats'"
    ).fetchone() is None:
        return set()
    if season is None:
        return {row[0] for row in db.execute("SELECT match_id FROM deferred_stats")}
    return {row[0] for row in db.execute("SELECT match_id FROM deferred_stats WHERE season=?", (season,))}


def phase_done_status(db, phase):
    if phase == "stats" and deferred_stats_ids(db):
        return "PHASE_COMPLETE_WITH_DEFERRED_STATS"
    return "PHASE_COMPLETE"


def verified_missing_stats(db, request, raw, quota):
    """Classify only the documented explicit absence; never create a stats row."""
    try:
        payload = obj(schema.decode(raw))
        schema.check_private_payload(payload)
        error = obj(payload.get("error"))
        require(type(error.get("status_code")) is int and error["status_code"] == 404,
                "HTTP_ERROR_STATUS_MISMATCH")
        code = error.get("code")
        if code == "NOT_FOUND":
            return "HTTP_404_NOT_FOUND"
        if code != "STATS_NOT_AVAILABLE":
            return "HTTP_404"
        catalog = cached(db, Request("coverage"))
        known = known_fixture(db, request.match_id)
        require(request.kind == "stats" and request.season in schema.BASE_SEASONS
                and known is not None and known["season"] == request.season
                and catalog is not None and request.season in catalog
                and catalog[request.season]["id"] == request.season_id
                and cached(db, request) is None and quota is not None,
                "STATS_ABSENCE_UNVERIFIED")
        item = catalog[request.season]
        absent = unavailable_stats_ids(db, request.season)
        require(request.match_id not in absent and request.match_id not in deferred_stats_ids(db)
                and len(absent) < item["finished"] - item["team_stats"],
                "STATS_ABSENCE_COVERAGE_CONFLICT")
        return "STATS_NOT_AVAILABLE"
    except Stop as exc:
        # Fixed diagnostic, no raw message or provider data in logs.
        return str(exc)


def record(db, request, raw, now, status, *, attempt=None, quota=None, file_mtime=None,
           allow_body=True, validation_time=None, source_file=None, retry_not_before=None,
           source_endpoint=None, validation_error=None, validate=None):
    """Commit receipts and successful checkpoints together after a reserved attempt."""
    sha = digest(raw)
    origin = "LEGACY_LOCAL_FILE" if attempt is None else "LIVE_GET"
    decision = "ACCEPTED"
    normalized = None
    retain = False
    if validation_error is not None:
        decision = validation_error
    elif status == 200 and allow_body:
        try:
            observed = now if validation_time is None else validation_time
            if validate is None:
                normalized = verified_body(db, request, raw, observed, legacy=attempt is None)
            else:
                normalized = validate(db, request, raw, observed)
            retain = True
            existing = db.execute(
                """SELECT r.sha FROM checkpoints c JOIN receipts r ON r.id=c.receipt_id
                   WHERE c.endpoint=?""", (request.checkpoint_key,)).fetchone()
            if existing and existing[0] != sha:
                decision = "CONFLICTING_RESPONSE"
            if request.kind == "shotmap":
                decision = normalized["decision"]
        except Stop as exc:
            decision = str(exc)
    elif not allow_body:
        decision = "RESPONSE_BODY_WITHHELD"
    elif status == 404 and attempt is not None and request.kind == "stats" and validate is None:
        decision = verified_missing_stats(db, request, raw, quota)
    else:
        decision = "HTTP_" + str(status)
    with db:
        if retain:
            db.execute("INSERT OR IGNORE INTO raw VALUES (?,?)", (sha, raw))
        receipt = db.execute(
            """INSERT OR IGNORE INTO receipts
               (endpoint,sha,raw_sha,recorded_utc,observed_utc,file_mtime_utc,origin,
                status,decision,request_id,quota,source_file,retry_not_before)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (source_endpoint or request.checkpoint_key, sha, sha if retain else None, schema.stamp(now),
             schema.stamp(now) if attempt is not None and status else None,
             schema.stamp(file_mtime) if file_mtime is not None else None, origin,
             status if attempt is not None else None, decision, attempt,
             json_text(quota) if quota is not None else None, source_file, retry_not_before))
        if decision == "STATS_NOT_AVAILABLE" and receipt.rowcount:
            db.execute("INSERT INTO unavailable_stats VALUES (?,?,?,?)",
                       (request.endpoint, receipt.lastrowid, request.season, request.match_id))
        if decision == "ACCEPTED" and receipt.rowcount:
            db.execute("INSERT OR IGNORE INTO checkpoints VALUES (?,?,?)",
                       (request.checkpoint_key, receipt.lastrowid, json_text(normalized)))
            if request.kind == "list":
                for match in normalized["fixtures"]:
                    db.execute("INSERT OR IGNORE INTO fixtures VALUES (?,?)",
                               (match["id"], json_text(match)))
    return decision


def import_entry(db, directory, entry, now, *, pilot=False):
    entry = obj(entry)
    filename = entry.get("file")
    require(isinstance(filename, str)
            and re.fullmatch(r"(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-][a-zA-Z0-9_.-]*\.json", filename),
            "INVALID_LEGACY_FILENAME")
    path = directory / filename
    require(path.resolve().is_relative_to(directory.resolve()), "PRIVATE_PATH_REQUIRED")
    kind = entry.get("kind")
    if kind == "coverage":
        request = Request(kind)
    else:
        label = entry.get("season")
        seasons = cached(db, Request("coverage")) or {}
        require(isinstance(label, str) and label in seasons, "MISSING_APPROVED_SEASON")
        season_id = seasons[label]["id"]
        if kind == "list":
            size = integer(entry.get("per_page", 1), 1, 100)
            page = integer(entry.get("page", 1), 1, 306)
            require(label != schema.SHARED_SEASON or (size == 1 and page == 1),
                    "SHARED_SEASON_SAMPLE_ONLY")
            request = Request(kind, label, season_id, page=page, per_page=size)
        else:
            require(kind in schema.STAGES, "INVALID_LEGACY_ENDPOINT")
            match_id = schema.native(entry.get("match_id"), "match")
            match = known_fixture(db, match_id)
            require(match is not None and match["season"] == label, "MATCH_NOT_IN_CHECKPOINT")
            request = Request(kind, label, season_id, match_id)
    payload, mtime = private_file(path)
    endpoint = request.pilot_endpoint if pilot and kind == "list" else None
    outcome = record(db, request, payload, now, 200, file_mtime=mtime,
                     validation_time=min(mtime, now), source_file=filename, source_endpoint=endpoint)
    return request, outcome


def import_legacy(db, manifest, now):
    """Import an explicit inventory for archives outside the R11b/R11c layout."""
    raw, _ = private_file(manifest)
    results = {}
    for entry in rows(schema.decode(raw)):
        _, outcome = import_entry(db, manifest.parent, entry, now)
        results[outcome] = results.get(outcome, 0) + 1
        if outcome != "ACCEPTED":
            break
    return results


PILOT_FILES = (("list", "list"), ("detail", "details"), ("stats", "stats"), ("lineups", "lineups"))


def pilot_inventory(directory):
    catalogs = sorted(directory.glob("soccer-coverage-*.json"))
    folders = sorted(path for path in directory.glob("soccer-pilot-*")
                     if path.is_dir() or path.is_symlink())
    packs = []
    for folder in folders:
        for label in (*schema.BASE_SEASONS, schema.SHARED_SEASON):
            prefix = label[2:4] + "-" + label[-2:]
            entries = []
            for suffix, kind in PILOT_FILES:
                path = folder / (prefix + "-" + suffix + ".json")
                entries.append({"file": path.relative_to(directory).as_posix(), "kind": kind,
                                "season": label, "found": path.exists() or path.is_symlink()})
            packs.append(entries)
    return catalogs, packs


def import_pilot(db, directory, now):
    """Discover the R11b/R11c inventory and derive each match ID from its saved list."""
    if directory.exists() or directory.is_symlink():
        verify_private_dir(directory)
    catalogs, packs = pilot_inventory(directory)
    quarantine = {}
    accepted = 0
    before = db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]

    def count(code):
        quarantine[code] = quarantine.get(code, 0) + 1

    def load(entry):
        nonlocal accepted
        try:
            request, outcome = import_entry(db, directory, entry, now, pilot=True)
        except Stop as exc:
            count(str(exc))
            return None
        except OSError:
            count("PILOT_FILE_UNREADABLE")
            return None
        if outcome != "ACCEPTED":
            count(outcome)
            return None
        accepted += 1
        return request

    for path in catalogs:
        load({"file": path.name, "kind": "coverage"})
    for entries in packs:
        match_id = None
        details_verified = False
        for entry in entries:
            if not entry["found"]:
                continue
            if entry["kind"] == "list":
                request = load(entry)
                if request:
                    ids = cached(db, request)["ids"]
                    if len(ids) == 1:
                        match_id = ids[0]
                    else:
                        count("PILOT_LIST_ONE_MATCH_REQUIRED")
            elif match_id is None:
                count("PILOT_LIST_REQUIRED")
            elif entry["kind"] == "details":
                details_verified = load({**entry, "match_id": match_id}) is not None
            elif details_verified:
                load({**entry, "match_id": match_id})
            else:
                count("PILOT_DETAILS_REQUIRED")

    found = sum(entry["found"] for entries in packs for entry in entries)
    missing = (len(packs) * len(PILOT_FILES) - found if packs else 12) + int(not catalogs)
    if missing:
        quarantine["PILOT_FILES_MISSING"] = missing
    after = db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]
    return {"coverage_files_found": len(catalogs), "pilot_files_found": found,
            "accepted_files": accepted, "new_receipts": after - before, "quarantine": quarantine}


def preview_pilot(directory, now):
    db = sqlite3.connect(":memory:")
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SQL)
        imports = import_pilot(db, directory, now)
        return {**plan(db), "pilot_import": imports}
    finally:
        db.close()


def season_state(db, label, item):
    fixture_ids = set()
    pages = 0
    total_pages = (item["finished"] + 99) // 100
    for page in range(1, total_pages + 1):
        result = cached(db, Request("list", label, item["id"], page=page))
        if result is None:
            break
        total_pages = result["total_pages"]
        fixture_ids.update(result["ids"])
        pages += 1
        if pages >= total_pages:
            break
    return pages, total_pages, fixture_ids


def plan(db):
    catalog = cached(db, Request("coverage")) or {}
    result = {"mode": "OFFLINE", "classification": "RETROSPECTIVE_RESEARCH",
              "formal_pit": False, "daily_cap": CAP_DAY, "rolling_minute_cap": CAP_MINUTE,
              "first_acceptance_cap": ACCEPTANCE_CAP, "seasons": {}}
    totals = dict.fromkeys(("list", *schema.STAGES), 0)
    known = [] if db is None else [json.loads(row[0]) for row in
                                   db.execute("SELECT normalized FROM fixtures")]
    for label in schema.BASE_SEASONS:
        if label not in catalog:
            continue
        item = catalog[label]
        pages, total_pages, ids = season_state(db, label, item)
        # Reuse known pilot matches even before bulk list pages have been collected.
        ids.update(match["id"] for match in known if match["season"] == label)
        remaining = {"list": total_pages - pages}
        absent = unavailable_stats_ids(db, label)
        deferred = deferred_stats_ids(db, label)
        require(not absent.intersection(deferred), "STATS_OUTCOME_CONFLICT")
        for kind in schema.STAGES:
            reused = sum(cached(db, Request(kind, match_id=mid)) is not None for mid in ids)
            remaining[kind] = item["finished"] - reused - (len(absent) + len(deferred)
                                                          if kind == "stats" else 0)
        for kind, count in remaining.items():
            totals[kind] += count
        result["seasons"][label] = {"finished": item["finished"],
                                    "declared_team_stats": item["team_stats"],
                                    "stats_unavailable": len(absent),
                                    "stats_deferred": len(deferred),
                                    "remaining_upper_bound": remaining}
    result["status"] = "READY" if catalog else "IMPORT_PRIVATE_COVERAGE_REQUIRED"
    if catalog:
        result["base_upper_bound"] = totals["list"] + totals["stats"]
        result["all_stages_upper_bound"] = sum(totals.values())
        result["local_days_at_cap_minimum"] = (sum(totals.values()) + CAP_DAY - 1) // CAP_DAY
    result["shared_season"] = "OFFLINE_IMPORTED_SAMPLE_ONLY"
    result["stats_unavailable"] = sum(item["stats_unavailable"] for item in result["seasons"].values())
    result["stats_deferred"] = sum(item["stats_deferred"] for item in result["seasons"].values())
    if catalog:
        result["base_upper_bound_including_deferred"] = result["base_upper_bound"] + result["stats_deferred"]
    if db is not None:
        result["lifetime_attempts"] = db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
        absence_filter = ("""AND NOT (r.decision='STATS_NOT_AVAILABLE' AND EXISTS (
                 SELECT 1 FROM unavailable_stats u WHERE u.receipt_id=r.id))"""
                          if unavailable_table_exists(db) else "")
        result["quarantine"] = dict(db.execute(
            f"""SELECT r.decision, COUNT(*) FROM receipts r
               WHERE r.decision!='ACCEPTED' AND r.decision NOT LIKE 'HTTP_%'
               {absence_filter}
               AND NOT EXISTS (
                 SELECT 1 FROM receipts newer
                 WHERE newer.origin='LEGACY_LOCAL_FILE' AND newer.id>r.id
                   AND newer.endpoint=r.endpoint AND newer.sha=r.sha
                   AND newer.source_file IS r.source_file AND newer.file_mtime_utc IS r.file_mtime_utc
                   AND newer.decision='ACCEPTED'
               ) GROUP BY r.decision"""))
    return result


def next_request(db, phase):
    catalog = cached(db, Request("coverage"))
    require(catalog is not None, "IMPORT_PRIVATE_COVERAGE_REQUIRED")
    pending = []
    matches = []
    for label in schema.BASE_SEASONS:
        item = catalog[label]
        pages, total, ids = season_state(db, label, item)
        if pages < total:
            pending.append(Request("list", label, item["id"], page=pages + 1))
        matches.extend((label, item["id"], mid) for mid in sorted(ids))
    if pending:
        require(phase == "stats", "FINISH_BASE_COLLECTION_FIRST")
        return pending[0]
    absent = unavailable_stats_ids(db)
    deferred = deferred_stats_ids(db)
    require(phase == "stats" or not deferred, "DEFERRED_STATS_REVIEW_REQUIRED")
    for stage in ("stats", "details", "lineups"):
        for label, season_id, mid in matches:
            request = Request(stage, label, season_id, mid)
            if stage == "stats" and mid in (absent | deferred):
                continue
            if cached(db, request) is None:
                if phase == stage:
                    return request
                raise Stop("FINISH_PREVIOUS_PHASE_FIRST")
        if stage == phase:
            return None
    return None


def day_window(epoch):
    now = datetime.fromtimestamp(epoch, timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp()), int((start + timedelta(days=1)).timestamp())


def quota_snapshot(value, observed):
    result = {}
    for window, maximum in WINDOWS.items():
        fields = obj(obj(value).get(window))
        limit = integer(fields.get("limit"), 1, maximum)
        remaining = integer(fields.get("remaining"), 0, limit)
        reset = integer(fields.get("reset"), 1, 4102444800)
        if window == "day":
            require(reset == day_window(observed)[1], "UNKNOWN_DAILY_RESET")
        else:
            # Provider reset arrives as integer epoch seconds, our observation
            # has fractional seconds. Allow only the ceiling of a 60s window,
            # retain the raw reset, and never accept an expired window.
            require(observed < reset <= math.ceil(observed + 60), "UNKNOWN_MINUTE_RESET")
        result[window] = {"limit": limit, "remaining": remaining, "reset": reset}
    return result


def response_quota(headers, observed):
    value = {}
    normalized = {}
    for name, header in headers:
        normalized.setdefault(name.lower(), []).append(header.strip())
    for window in WINDOWS:
        values = {}
        for field in ("limit", "remaining", "reset"):
            header = normalized.get(QUOTA_HEADERS[window][field].lower(), [])
            require(len(header) == 1 and re.fullmatch(r"[0-9]{1,10}", header[0]),
                    "UNKNOWN_RESPONSE_QUOTA")
            values[field] = int(header[0])
        value[window] = values
    return quota_snapshot(value, observed)


def approval_file(path, now):
    raw, _ = private_file(path)
    config = obj(schema.decode(raw))
    for field in ("terms_reviewed", "pro_account_verified", "exclusive_account_use",
                  "wire_contract_reviewed", "userland_offline_reviewed"):
        require(config.get(field) is True, "OWNER_REVIEW_REQUIRED")
    require(config.get("phase") in schema.STAGES, "INVALID_COLLECTION_PHASE")
    require(config["phase"] != "shotmap", "SHOTMAP_REGULATION_DEFINITION_UNVERIFIED")
    if config["phase"] != "stats":
        require(config.get("definitions_reviewed") is True, "FIELD_DEFINITIONS_REVIEW_REQUIRED")
    integer(config.get("max_attempts"), 1, ACCEPTANCE_CAP)
    if "initial_quota" in config:
        seed = obj(config["initial_quota"])
        observed = schema.utc(seed.get("observed_utc")).timestamp()
        require(observed <= now, "FUTURE_QUOTA_EVIDENCE")
        config["seed"] = (observed, quota_snapshot(seed, observed))
    return digest(raw), config


def available_quota(db, config, now):
    previous = db.execute(
        """SELECT a.started, r.quota, r.observed_utc, r.status, r.retry_not_before
           FROM attempts a LEFT JOIN receipts r ON r.request_id=a.id
           ORDER BY a.id DESC LIMIT 1""").fetchone()
    seed_time, seed = config.get("seed", (0, None))
    if previous:
        started, quota, observed, status, retry_not_before = previous
        require(now >= started, "CLOCK_MOVED_BACKWARDS")
        if quota:
            observed = schema.utc(observed).timestamp()
            require(now >= observed, "CLOCK_MOVED_BACKWARDS")
        boundary = observed if quota else started
        if status in STOP_HTTP and status != 429:
            require(config.get("account_issue_resolved") is True and seed_time > boundary,
                    "ACCOUNT_REVIEW_REQUIRED")
        if status == 429:
            require(config.get("account_issue_resolved") is True
                    and seed_time > boundary and now >= max(boundary + 60, retry_not_before or 0),
                    "ACCOUNT_REVIEW_REQUIRED")
        if seed_time > boundary:
            snapshot = seed
        else:
            snapshot = json.loads(quota) if quota and status not in STOP_HTTP else None
    else:
        snapshot = seed
    require(snapshot is not None, "PROVIDER_QUOTA_UNKNOWN")
    if (snapshot["minute"]["reset"] <= now
            and previous is not None and previous[1] is not None
            and config.get("fixed_minute_reset_reviewed") is True
            and snapshot["day"]["reset"] > now):
        elapsed_windows = int((now - snapshot["minute"]["reset"]) // 60) + 1
        snapshot["minute"]["reset"] += elapsed_windows * 60
        snapshot["minute"]["remaining"] = snapshot["minute"]["limit"]
    for item in snapshot.values():
        require(item["reset"] > now and item["remaining"] > 0, "PROVIDER_QUOTA_STOP")
    return snapshot


def has_table(db, name):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def reservation_count(db, start, end=None, *, include_start=False):
    """Count account-wide reservations across data requests and quota probes."""
    condition = "started>=?" if include_start else "started>?"
    bounds = (start,)
    if end is not None:
        condition += " AND started<?"
        bounds += (end,)
    tables = ("attempts", "auto_probes") if has_table(db, "auto_probes") else ("attempts",)
    return sum(db.execute(f"SELECT COUNT(*) FROM {table} WHERE {condition}", bounds)
               .fetchone()[0] for table in tables)


def require_local_capacity(db, now):
    start, end = day_window(now)
    require(reservation_count(db, start, end, include_start=True) < CAP_DAY,
            "LOCAL_DAILY_LIMIT")
    require(reservation_count(db, now - 60) < CAP_MINUTE, "LOCAL_MINUTE_LIMIT")


def reserve(db, request, approval_sha, config, now, *, on_reserve=None):
    require_local_capacity(db, now)
    first = db.execute("SELECT approval_sha FROM attempts ORDER BY id LIMIT 1").fetchone()
    if first and first[0] != approval_sha:
        require(config.get("first_pilot_reviewed") is True, "FIRST_PILOT_REVIEW_REQUIRED")
    if not first:
        require(config["phase"] == "stats", "FIRST_PILOT_STATS_ONLY")
    count = db.execute("SELECT COUNT(*) FROM attempts WHERE approval_sha=?",
                       (approval_sha,)).fetchone()[0]
    if count >= config["max_attempts"]:
        return None
    failures = db.execute(
        """SELECT a.id,a.started,r.status,r.decision,r.retry_not_before FROM attempts a
           LEFT JOIN receipts r ON r.request_id=a.id WHERE a.endpoint=? ORDER BY a.id""",
        (request.checkpoint_key,)).fetchall()
    reviewed_404 = False
    if failures:
        prior_id, started, status, decision, retry_not_before = failures[0]
        fresh = config.get("seed", (0, None))[0] > started
        transient = (status in TRANSIENT_HTTP and decision == "HTTP_" + str(status)
                     and config.get("retry_transient") is True)
        reconciled = (status is None or status in STOP_HTTP) and fresh and (
            config.get("interrupted_or_account_attempt_reviewed") is True)
        review_id = config.get("reviewed_stats_404_request_id")
        reviewed_404 = (request.kind == "stats" and status == 404 and decision == "HTTP_404"
                        and type(review_id) is int and review_id == prior_id
                        and config["max_attempts"] == 1 and fresh)
        require(len(failures) == 1 and (transient or reconciled or reviewed_404)
                and now >= max(started + 60, retry_not_before or 0),
                "REQUEST_REVIEW_REQUIRED")
    quarantined = db.execute(
        """SELECT 1 FROM receipts WHERE endpoint=? AND decision NOT IN
           ('ACCEPTED', 'HTTP_0', 'HTTP_500', 'HTTP_502', 'HTTP_503', 'HTTP_504',
            'HTTP_401', 'HTTP_403', 'HTTP_429')
            AND NOT (decision='HTTP_404' AND ?)""",
        (request.checkpoint_key, int(reviewed_404))).fetchone()
    require(quarantined is None, "REQUEST_QUARANTINED")
    quota = available_quota(db, config, now)
    with db:
        attempt = db.execute("INSERT INTO attempts(endpoint,started,approval_sha) VALUES (?,?,?)",
                             (request.checkpoint_key, now, approval_sha)).lastrowid
        if on_reserve is not None:
            on_reserve(attempt)
    return attempt, quota


def transport(endpoint, key):
    # No redirect handler, implicit retries or user-supplied host.
    connection = http.client.HTTPSConnection(HOST, timeout=20)
    try:
        connection.request("GET", endpoint, headers={"X-Api-Key": key, "Accept": "application/json"})
        response = connection.getresponse()
        raw = response.read(MAX_BODY + 1)
        return response.status, response.getheaders(), raw
    except (OSError, http.client.HTTPException):
        return 0, [], b""
    finally:
        connection.close()


def retry_deadline(headers, now):
    deadlines = []
    for name, value in headers:
        if name.lower() != "retry-after":
            continue
        value = value.strip()
        if re.fullmatch(r"[0-9]{1,10}", value):
            deadlines.append(now + int(value))
        else:
            try:
                deadline = parsedate_to_datetime(value)
                if deadline.tzinfo is not None:
                    deadlines.append(deadline.timestamp())
            except (ValueError, OverflowError):
                continue
    return max(deadlines, default=None)


def account_key(db, *, bind=False):
    raw_key, _ = private_file(KEY)
    key = raw_key.strip()
    require(re.fullmatch(rb"[A-Za-z0-9_.-]{8,256}", key), "INVALID_KEY_FORMAT")
    key_sha = digest(key)
    if bind:
        with db:
            db.execute("INSERT OR IGNORE INTO settings VALUES ('key_sha',?)", (key_sha,))
    bound_key = db.execute("SELECT value FROM settings WHERE name='key_sha'").fetchone()
    require(bound_key == (key_sha,), "DIFFERENT_ACCOUNT_KEY")
    return key


def collect(db, path, *, send=transport, clock=time.time):
    approval_sha, config = approval_file(path, clock())
    return collect_batch(db, approval_sha, config, lambda: next_request(db, config["phase"]),
                         send=send, clock=clock)


def collect_batch(db, approval_sha, config, pick_request, *, send, clock,
                  key=None, on_reserve=None, strict_quota=False, validate=None,
                  before_reserve=None):
    """Use the same reservations, parser and receipts for a bounded request sequence."""
    request = pick_request()
    if request is None:
        return {"status": phase_done_status(db, config["phase"]), "attempts": 0}
    # Each reservation rechecks quota before sending.
    available_quota(db, config, clock())
    if key is None:
        key = account_key(db, bind=True)

    sent = 0
    while request is not None:
        now = clock()
        if before_reserve is not None:
            before_reserve(now)
        held = reserve(db, request, approval_sha, config, now, on_reserve=on_reserve)
        if held is None:
            return {"status": "APPROVAL_LIMIT_REACHED", "attempts": sent}
        attempt, prior = held
        status, headers, raw = send(request.endpoint, key.decode("ascii"))
        sent += 1
        now = clock()
        quota = None
        quota_error = None
        if status:
            try:
                quota = response_quota(headers, now)
                if strict_quota:
                    require(all(item["limit"] == WINDOWS[window]
                                and item["remaining"] < item["limit"]
                                for window, item in quota.items()), "INVALID_ACCOUNT_QUOTA")
                # Account usage can only decrease within the same quota window.
                for window, item in quota.items():
                    if item["reset"] == prior[window]["reset"]:
                        item["remaining"] = min(item["remaining"], prior[window]["remaining"] - 1)
            except Stop as exc:
                quota = None
                if strict_quota and status == 200:
                    quota_error = str(exc)
        allow_body = len(raw) <= MAX_BODY and key not in raw
        if allow_body and status == 200:
            try:
                allow_body = key.decode("ascii") not in json_text(schema.decode(raw))
            except Stop:
                pass  # The validator records a fixed JSON error without storing the body.
        outcome = record(db, request, raw, now, status, attempt=attempt, quota=quota,
                         allow_body=allow_body, retry_not_before=retry_deadline(headers, now),
                         validation_error=quota_error, validate=validate)
        if outcome not in ("ACCEPTED", "STATS_NOT_AVAILABLE"):
            return {"status": outcome, "attempts": sent}
        if quota is None or any(item["remaining"] == 0 for item in quota.values()):
            return {"status": "PROVIDER_QUOTA_STOP", "attempts": sent}
        request = pick_request()
    return {"status": phase_done_status(db, config["phase"]), "attempts": sent}


def body_at(db, request):
    row = db.execute(
        """SELECT raw.body, raw.sha FROM checkpoints c JOIN receipts r ON r.id=c.receipt_id
           JOIN raw ON raw.sha=r.raw_sha WHERE c.endpoint=?""", (request.endpoint,)).fetchone()
    require(row is not None, "RESEARCH_INPUT_MISSING")
    require(digest(row[0]) == row[1], "RAW_INTEGRITY_FAILURE")
    return obj(obj(schema.decode(row[0])).get("data"))


def compare(db, manifest, mapping, history_db=None):
    """Report only aggregate decisions, using the existing secondary-source gate."""
    from scripts.kb3_secondary_source_pilot import SCHEMA, MAX_SAMPLES, strict_match
    from scripts.kb3_history_readonly_quality_gate import audit

    require(db is not None, "IMPORT_PRIVATE_COVERAGE_REQUIRED")
    observed = {}
    if history_db is not None:
        from scripts.kb3_history_gain_first import prepare_source
        from src.kb3_historical_feature_quality import effective_stat

        audit(history_db)
        _, observations = prepare_source(history_db)
        observed = {(scope, str(mid)): value for (scope, mid), value in observations.items()}
    primary = obj(schema.decode(private_file(manifest)[0]))
    require(primary.get("schema") == SCHEMA, "PILOT_MANIFEST_REQUIRED")
    samples = rows(primary.get("samples"))
    require(len(samples) <= MAX_SAMPLES, "PILOT_MAX_30")
    review = obj(schema.decode(private_file(mapping)[0]))
    crosswalk = {}
    teams = set()
    for row in rows(review.get("teams")):
        row = obj(row)
        name = row.get("name")
        label = row.get("season")
        require(isinstance(name, str) and name and label in (*schema.BASE_SEASONS, schema.SHARED_SEASON),
                "INVALID_TEAM_REVIEW")
        key = ("POL", label, "SOCCER_DATA", name)
        native_id = schema.native(row.get("soccer_team_id"), "team")
        require(key not in crosswalk and (label, native_id) not in teams, "DUPLICATE_TEAM_REVIEW")
        teams.add((label, native_id))
        crosswalk[key] = row
    matches = {}
    seen = set()
    for row in rows(review.get("matches")):
        row = obj(row)
        mid = schema.native(row.get("soccer_match_id"), "match")
        pid = row.get("pitchapi_match_id")
        # Current PitchAPI fixtures use opaque m_ IDs. Preserve the historical
        # ASCII numeric manifest form without accepting arbitrary identifiers.
        require(isinstance(pid, str) and re.fullmatch(r"(?:m_[A-Za-z0-9]{1,48}|[0-9]{1,48})", pid)
                and pid not in matches and mid not in seen,
                "DUPLICATE_OR_INVALID_MATCH_REVIEW")
        require(row.get("verified") is True and isinstance(row.get("evidence_uri"), str)
                and row["evidence_uri"].strip(), "UNVERIFIED_MATCH_REVIEW")
        matches[pid] = mid
        seen.add(mid)

    outcomes = {}
    def count(code):
        outcomes[code] = outcomes.get(code, 0) + 1

    for row in samples:
        row = obj(row)
        if row.get("scope") != "POL" or row.get("season") not in (*schema.BASE_SEASONS,
                                                                schema.SHARED_SEASON):
            continue
        mid = matches.get(row.get("pitchapi_match_id"))
        if mid is None:
            count("REVIEWED_PAIR_MISSING")
            continue
        try:
            fixture = known_fixture(db, mid)
            require(fixture is not None, "RESEARCH_INPUT_MISSING")
            label = fixture["season"]
            details = body_at(db, Request("details", match_id=mid))
            values = cached(db, Request("stats", match_id=mid))
            score = schema.regulation_score(details)
            require(score == fixture.get("regulation"), "DETAILS_IDENTITY_CONFLICT")
            require(values is not None, "RESEARCH_INPUT_MISSING")
            secondary = {"scope": "POL", "season": label, "secondary_match_id": mid,
                         "source_name": "SOCCER_DATA", "source_uri": "https://" + HOST
                         + Request("details", match_id=mid).endpoint,
                         "kickoff_utc": fixture["kickoff_utc"],
                         "yellow_semantics": review.get("yellow_semantics"),
                         "license_reviewed_for_intended_use": review.get("license_reviewed")}
            for side in schema.SIDES:
                name = obj(details.get(side + "_team")).get("name")
                require(isinstance(name, str) and name.strip(), "TEAM_NAME_MISSING")
                team = crosswalk.get(("POL", label, "SOCCER_DATA", name))
                require(team is not None and team["soccer_team_id"] == fixture[side],
                        "REJECT_UNVERIFIED_PROVIDER_TEAM_ID")
                secondary[side + "_team_name"] = name
                secondary["fulltime_" + side + "_goals"] = integer(score.get(side), 0, 30)
                integer(row.get("fulltime_" + side + "_goals"), 0, 30)
                secondary["yellow_" + side] = values[side]["yellow_cards"]
            schema.utc(row.get("kickoff_utc"))
            decision = strict_match(row, secondary, crosswalk)
            count(decision)
            identity_verified = decision in (
                "MATCHED_RESEARCH_ONLY_NOT_ORIGINAL_HISTORICAL_PIT",
                "REJECT_YELLOW_SEMANTICS_UNCERTAIN", "REJECT_INVALID_YELLOW")
            if identity_verified:
                original = observed.get(("POL", row["pitchapi_match_id"]))
                if original is not None:
                    compare_fields(original, values, review, effective_stat, count,
                                   yellow_verified=decision.startswith("MATCHED_"))
        except Stop as exc:
            count(str(exc))
    return {"classification": "RETROSPECTIVE_RESEARCH", "formal_pit": False,
            "decisions": outcomes}



def compare_fields(original, secondary, review, effective_stat, count, *, yellow_verified):
    """Report counts only after field-by-field agreement on definitions."""
    definitions = obj(review.get("field_definition_evidence", {}))
    aliases = {"corner_kicks": "corners", "shots_on_target": "ShotsOnTarget"}
    for field in schema.FIELDS:
        evidence = definitions.get(field)
        if field == "expected_goals":
            count("XG_MODELS_SEPARATE")
            continue
        if ((field == "yellow_cards" and not yellow_verified)
                or not isinstance(evidence, str) or not evidence.strip()):
            count(field + "_DEFINITION_PENDING")
            continue
        for side in schema.SIDES:
            before = effective_stat(original, aliases.get(field, field), side)
            after = secondary[side][field]
            if before is None:
                outcome = "BOTH_MISSING" if after is None else "PITCHAPI_MISSING"
            elif after is None:
                outcome = "SOCCER_DATA_MISSING"
            else:
                outcome = "AGREES" if before == after else "DIFFERS"
            count(field + "_" + outcome)

def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    commands = parser.add_subparsers(dest="command")
    planning = commands.add_parser("plan")
    planning.add_argument("--from-private", type=Path, nargs="?", const=PRIVATE)
    legacy = commands.add_parser("import-legacy")
    legacy_inputs = legacy.add_mutually_exclusive_group()
    legacy_inputs.add_argument("--manifest", type=Path)
    legacy_inputs.add_argument("--from-private", type=Path, default=PRIVATE)
    live = commands.add_parser("collect")
    live.add_argument("--approval", type=Path)
    live.add_argument("--execute", action="store_true")
    comparison = commands.add_parser("compare")
    comparison.add_argument("--pilot-manifest", type=Path, required=True)
    comparison.add_argument("--crosswalk", type=Path, required=True)
    comparison.add_argument("--pitch-history", type=Path)
    args = parser.parse_args()
    store = args.store.expanduser()
    try:
        if args.command == "import-legacy":
            with archive(store, write=True) as db:
                if args.manifest is None:
                    imports = import_pilot(db, args.from_private.expanduser(), time.time())
                    result = {**plan(db), "pilot_import": imports}
                    failed = bool(imports["quarantine"])
                else:
                    imports = import_legacy(db, args.manifest.expanduser(), time.time())
                    result = {**plan(db), "imports": imports}
                    failed = any(code != "ACCEPTED" for code in imports)
            print(json_text(result))
            return int(failed)
        if args.command == "plan" and args.from_private is not None:
            report = preview_pilot(args.from_private.expanduser(), time.time())
        elif args.command == "compare":
            with archive(store) as db:
                report = compare(db, args.pilot_manifest, args.crosswalk, args.pitch_history)
        elif args.command == "collect" and args.execute:
            require(args.approval is not None, "EXPLICIT_APPROVAL_REQUIRED")
            with archive(store, write=True) as db:
                report = collect(db, args.approval)
            print(json_text(report))
            return int(report["status"] not in ("PHASE_COMPLETE", "PHASE_COMPLETE_WITH_DEFERRED_STATS", "APPROVAL_LIMIT_REACHED"))
        else:
            with archive(store) as db:
                report = plan(db)
        print(json_text(report))
        return 0
    except Stop as exc:
        print(json_text({"status": str(exc)}))
        return 1
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError):
        print(json_text({"status": "LOCAL_INPUT_OR_ARCHIVE_ERROR"}))
        return 1
    except KeyboardInterrupt:
        print(json_text({"status": "INTERRUPTED"}))
        return 130


if __name__ == "__main__":
    raise SystemExit(main())


