import json
import unittest
from scripts.kb3_p2_host_cohort import Cohort, EQUAL, HALVES, HOST, bind, chronological_groups
from scripts.kb3_p2_period_evidence import FIELDS


def row(field, match="m_123456", **kw):
    return {"field":field,"scope":"POL","match_id":match,"home_id":"t_123456","away_id":"t_123457",
            "kickoff_utc":"2025-11-01T12:00:00Z","observed_at_utc":"2026-11-25T10:00:00Z",
            "archive":"synthetic","ciphertext_sha256":"a"*64,"payload_sha256":"b"*64,
            "home":2,"away":3,"format":["integer"],"approval":False,**kw}


class HostCohortTests(unittest.TestCase):
    def test_exact_four_fields_with_pinned_time_no_approval(self):
        c=Cohort()
        for f in FIELDS:
            c.observe(row(f), EQUAL, HALVES)
        rows,bad=c.finish()
        self.assertEqual(len(rows),1)
        self.assertFalse(bad)
        self.assertFalse(rows[0]["approval"])
        self.assertEqual(rows[0]["host"]["created_at_utc"],HOST["created_at_utc"])
        self.assertEqual(rows[0]["host"]["payload_sha256"],"b"*64)
        self.assertEqual(set(rows[0]["values"]),set(FIELDS))

    def test_extra_period_missing_or_mixed_source_excluded(self):
        for mode in ("extra","missing","mixed","late"):
            c=Cohort()
            for i,f in enumerate(FIELDS):
                if mode=="missing" and i==0: continue
                r=row(f)
                if mode=="mixed" and i==0: r["payload_sha256"]="c"*64
                if mode=="late": r["observed_at_utc"]="2026-11-26T00:00:00Z"
                c.observe(r,"NOT_EXACTLY_TWO_DISTINCT_OTHER_PERIODS" if mode=="extra" and i==0 else EQUAL,HALVES)
            rows,bad=c.finish()
            self.assertEqual(rows,[])
            self.assertEqual(sum(bad.values()),1)

    def test_duplicate_field_rejected(self):
        c=Cohort()
        c.observe(row(FIELDS[0]),EQUAL,HALVES)
        with self.assertRaisesRegex(ValueError,"DUPLICATE_COHORT_FIELD"):
            c.observe(row(FIELDS[0]),EQUAL,HALVES)

    def test_simultaneous_kickoffs_never_cross_splits(self):
        rows=[row(FIELDS[0],match=f"m_{i:06d}",kickoff_utc=f"2025-11-{1+i//3:02d}T12:00:00Z") for i in range(20)]
        parts=list(chronological_groups(rows).values())
        self.assertEqual(sum(map(len,parts)),20)
        time_sets=[{r["kickoff_utc"] for r in p} for p in parts]
        for i,a in enumerate(time_sets):
            for b in time_sets[i+1:]: self.assertFalse(a & b)
        self.assertEqual(len({r["match_id"] for p in parts for r in p}),20)

    def test_host_time_not_backdated(self):
        with self.assertRaisesRegex(ValueError,"OBSERVATION_AFTER_ARCHIVE_HOST"):
            bind(row(FIELDS[0],observed_at_utc="2026-11-25T12:48:13Z"))
