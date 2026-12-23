import unittest
from research.t15.kb3_t15_1_referee_inventory import shape,summarize,pair,SEASONS

def row(**kw):
    d=dict(id="m_x",home_team={"id":"t_h"},away_team={"id":"t_a"},
           time_utc="2025-08-01T12:00:00Z",status="finished",score_home=1,score_away=0)
    d.update(kw);return d

def rec(rows,scope="ESP"):
    return {"resource":"pitchapi:history:fixtures:"+scope+":2025/2026",
            "completed_at_utc":"2025-08-02T10:00:00Z","payload":{"matches":rows}}

class TestAudit(unittest.TestCase):
    def test_string_not_id(self):self.assertEqual(shape({"referee":"Name"}),"NAME_ONLY")
    def test_id(self):self.assertEqual(shape({"referee":{"id":"r_x","name":"Name"}}),"ID_FIELD")
    def test_conflict(self):self.assertEqual(shape({"referee_id":"a","referee":{"id":"b"}}),"CONFLICT")
    def test_missing(self):self.assertEqual(shape({}),"MISSING")
    def test_wrong_shape(self):self.assertEqual(shape({"referee_id":True}),"OTHER")
    def test_counts(self):
        c,m=summarize([rec([row(referee="Name")])],{"ESP":(None,None,1,None)})
        self.assertEqual(c["ESP","2025/2026"]["NAME_ONLY"],1)
        self.assertEqual(len(m),1)
    def test_future(self):
        future=row(id="m_y",time_utc="2025-08-03T12:00:00Z",status="not_started",
                   score_home=None,score_away=None,referee_id="r_x")
        c,_=summarize([rec([row(),future])],{"ESP":(None,None,1,None)})
        self.assertEqual(c["ESP","2025/2026"]["FUTURE_ID_FIELD"],1)
    def test_earn_no_read_eng(self):
        bad={"resource":"pitchapi:history:fixtures:ENG:2025/2026"}
        c,_=summarize([bad,rec([row()])],{"ESP":(None,None,1,None)})
        self.assertEqual(len(c),1)
    def test_duplicates(self):
        with self.assertRaises(ValueError):summarize([rec([row(),row()])],{"ESP":(None,None,2,None)})
    def test_missing_list(self):
        with self.assertRaises(ValueError):summarize([],{"ESP":(None,None,1,None)})
    def test_wrong_count(self):
        with self.assertRaises(ValueError):summarize([rec([row()])],{"ESP":(None,None,2,None)})
    def test_field(self):
        r={"key":"fouls","home":"0","away":"4"}
        self.assertTrue(pair([r],"fouls"))
        self.assertFalse(pair([r,r],"fouls"))
        self.assertFalse(pair([{"key":"fouls","home":None,"away":"4"}],"fouls"))
if __name__=="__main__":unittest.main()
