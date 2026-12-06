from collections import defaultdict
from datetime import datetime, timezone
import unittest
from scripts.kb3_owner_native_team_map import extract

class NativeMapTest(unittest.TestCase):
    def test_exact_names_and_stats_identity(self):
        names=defaultdict(set); finished=set(); stats=set()
        stamp="2026-12-06T09:00:00Z"
        match={"id":"m1","home_team":{"id":"a","name":"Home"},"away_team":{"id":"b","name":"Away"},"time_utc":"2026-12-05T10:00:00Z","status":"finished"}
        rec={"resource":"pitchapi:step17xg:fixtures:POL:2026/2027","completed_at_utc":stamp,"payload":{"matches":[match]}}
        host=datetime(2026,12,6,10,tzinfo=timezone.utc)
        extract([rec,{"resource":"pitchapi:step17xg:stats:m1","completed_at_utc":stamp}],host,names,finished,stats)
        self.assertEqual(names[("POL","a")],{"Home"})
        self.assertEqual(stats,{"m1"})
        self.assertEqual(len(finished),1)
        match["home_team"]["name"]="Different"
        extract([rec],host,names,finished,stats)
        self.assertEqual(len(names[("POL","a")]),2)
        del match["away_team"]["name"]
        fresh=defaultdict(set)
        extract([rec],host,fresh,set(),set())
        self.assertNotIn(("POL","b"),fresh)
        with self.assertRaisesRegex(ValueError,"SOURCE_AFTER_HOST"):
            extract([rec],datetime(2026,12,5,tzinfo=timezone.utc),fresh,set(),set())
