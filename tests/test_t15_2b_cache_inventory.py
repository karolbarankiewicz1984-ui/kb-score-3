from contextlib import closing
import sqlite3
import unittest
from unittest.mock import patch
import kb3_t15_2b_cache_inventory as b


class InventoryTests(unittest.TestCase):
    def test_scoped_ids(self):
        self.assertEqual(len(b.COMPETITIONS),7)
        self.assertEqual(len(set(b.COMPETITIONS.values())),7)
        self.assertNotIn("ENG",b.COMPETITIONS)
    def test_map(self):
        cid=b.COMPETITIONS["ESP"]
        p={"data":{"id":cid,"seasons":[{"year":"23/24","id":"season_abc"},
                                        {"year":"26/27","id":"season_def"}]}}
        self.assertEqual(b.season_map(p,cid),{"2023/2024":"season_abc"})
        with self.assertRaises(b.schema.Stop): b.season_map(p,b.COMPETITIONS["ITA"])
    def test_conflict(self):
        cid=b.COMPETITIONS["ESP"]
        p={"data":{"id":cid,"seasons":[{"year":"23/24","id":"season_abc"},
                                        {"year":"24/25","id":"season_abc"}]}}
        with self.assertRaises(b.schema.Stop): b.season_map(p,cid)
    def test_endpoints(self):
        cid=b.COMPETITIONS["ESP"]
        other="competition_foreign"
        with closing(sqlite3.connect(":memory:")) as db:
            for t in ("attempts","receipts","checkpoints"):
                db.execute("CREATE TABLE "+t+"(endpoint TEXT)")
                for e in (f"/v1/matches?competition_id={cid}&season_id=season_a",
                          "/v1/matches?season_id=season_a&per_page=1",
                          f"/v1/matches?competition_id={other}&season_id=season_a",
                          f"/v1/matches?competition_id={cid}x",
                          f"/v1/matches?competition_id={cid}&season_id=season_b"):
                    db.execute("INSERT INTO "+t+" VALUES(?)",(e,))
                self.assertEqual(b.scoped_list_count(db,t,cid,{"season_a"}),2)
                self.assertEqual(b.scoped_list_count(db,t,cid,set()),2)
    def test_empty(self):
        with closing(sqlite3.connect(":memory:")) as db:
            for t in ("attempts","receipts","checkpoints"):
                db.execute("CREATE TABLE "+t+"(endpoint TEXT)")
            with patch.object(b,"receipt",return_value=None):
                out=b.inventory(db)
            self.assertEqual(len(out),7)
            self.assertTrue(all(v==(0,)*7 for v in out.values()))


if __name__=="__main__": unittest.main()
