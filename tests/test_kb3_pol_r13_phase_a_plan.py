from datetime import datetime,timezone
from hashlib import sha256
import json
from urllib.parse import urlparse,parse_qs
import unittest
from scripts import kb3_pol_r13_phase_a_plan as p
from scripts import kb3_pol_r13_contract as c

AT = "2026-12-23T09:00:00Z"
NOW = "2026-12-23T09:00:01Z"
EPOCH=int(datetime.fromisoformat(AT.replace("Z","+00:00")).timestamp())
RESET=int(datetime(2026,12,24,tzinfo=timezone.utc).timestamp())
HEADERS=[("X-Daily-Quota-Limit","1000"),("X-Daily-Quota-Remaining","999"),
         ("X-Daily-Quota-Reset",str(RESET)),("X-RateLimit-Limit","60"),
         ("X-RateLimit-Remaining","59"),("X-RateLimit-Reset",str(EPOCH+60))]


def row(mid="match_example", kickoff="2027-02-01T12:00:00Z",**kw):
    d=dict(id=mid,competition_id=c.COMPETITION,season_id=p.SEASON,stage="regular",
           status="scheduled",utc_date=kickoff,home_team={"id":"team_home"},
           away_team={"id":"team_away"},score=None)
    d.update(kw)
    return d


class TestPhaseA(unittest.TestCase):
    def probe(self,**kw):
        args=dict(status=200,headers=HEADERS,observed_utc=AT,as_of=NOW,
                  day=1,minute=1,pending_attempts=0,pending_probes=0)
        args.update(kw)
        return p.check_probe(**args)

    def listing(self,rows=None,meta=None,**kw):
        rows=[row()] if rows is None else rows
        meta=dict(page=1,per_page=100,total=len(rows),total_pages=1) if meta is None else meta
        raw=json.dumps({"data":rows,"meta":meta}).encode()
        args=dict(raw=raw,expected_sha=sha256(raw).hexdigest(),status=200,
                  headers=[("X-Cache","MISS")],observed_utc=AT,as_of=NOW)
        args.update(kw)
        return p.classify_listing(**args)

    def reject(self,code,fn,**kw):
        with self.assertRaisesRegex(c.Rejected,"^"+code+"$"):
            fn(**kw)

    def test_exact_plan(self):
        plan=p.plan()
        self.assertEqual((plan["authorized_attempts"],plan["max_proposed_attempts"]),(0,2))
        q=parse_qs(urlparse(plan["list_path"]).query)
        self.assertEqual(q["season_id"],[p.SEASON])
        self.assertEqual(q["date_to"],["2027-02-28"])
        self.assertEqual(q["status"],["scheduled"])
        self.assertEqual(q["stage"],["regular"])
        self.assertFalse(plan["retry"])
        self.assertFalse(plan["pagination"])

    def test_probe_valid(self):
        self.assertEqual(self.probe()["day"]["remaining"],999)

    def test_probe_http_stop(self):
        for status in (401,403,429,503):
            self.reject("PROBE_HTTP_STOP",self.probe,status=status)

    def test_local_cap(self):
        self.reject("LOCAL_CAPACITY_STOP",self.probe,day=800)
        self.reject("LOCAL_CAPACITY_STOP",self.probe,minute=30)

    def test_probe_not_counted(self):
        self.reject("PROBE_RESERVATION_NOT_COUNTED",self.probe,day=0,minute=0)

    def test_pending(self):
        self.reject("LOCAL_UNRESOLVED_RESERVATION",self.probe,pending_probes=1)

    def test_quota_missing(self):
        self.reject("HEADER_MISSING_OR_DUPLICATED",self.probe,headers=HEADERS[:-1])

    def test_quota_duplicate(self):
        self.reject("HEADER_MISSING_OR_DUPLICATED",self.probe,headers=HEADERS+[HEADERS[-1]])

    def test_quota_empty(self):
        h=[(k,"0" if k.endswith("Remaining") else v) for k,v in HEADERS]
        self.reject("PROVIDER_QUOTA_STOP",self.probe,headers=h)

    def test_quota_expired(self):
        self.reject("PROVIDER_QUOTA_STOP",self.probe,as_of="2026-12-23T09:01:00Z")

    def test_plan_expiry(self):
        self.reject("PLAN_EXPIRED_OR_NOT_STARTED",self.probe,as_of="2026-12-24T00:00:00Z")

    def test_list_valid(self):
        self.assertEqual(self.listing()["candidate"].fixture.match_id,"match_example")

    def test_list_empty(self):
        self.assertEqual(self.listing([])["status"],"WAIT_NO_ELIGIBLE_FIXTURE")

    def test_list_stale_or_hit(self):
        for cache in ("STALE","HIT"):
            self.reject("LIST_FRESHNESS_UNVERIFIED",self.listing,headers=[("X-Cache",cache)])

    def test_list_no_extra_page(self):
        self.reject("LIST_PAGINATION_UNVERIFIED",self.listing,
                    meta=dict(page=1,per_page=100,total=101,total_pages=2))

    def test_list_order(self):
        self.reject("LIST_ORDER_UNVERIFIED",self.listing,
                    rows=[row("match_z"),row("match_a")])

    def test_list_wrong_stage(self):
        self.reject("OUTSIDE_REGULAR_STAGE",self.listing,rows=[row(stage="playoff")])

    def test_list_wrong_scope(self):
        self.reject("OUTSIDE_POL_SCOPE",self.listing,rows=[row(season_id="season_other")])

    def test_list_duplicate(self):
        self.reject("DUPLICATE_FIXTURE",self.listing,rows=[row(),row()])

    def test_list_late_cutoff(self):
        self.assertEqual(self.listing([row(kickoff="2026-12-23T10:00:00Z")])["status"],
                         "WAIT_NO_ELIGIBLE_FIXTURE")

    def test_list_wrong_hash(self):
        self.reject("RECEIPT_SHA_MISMATCH",self.listing,expected_sha="0"*64)

if __name__=="__main__":
    unittest.main()
