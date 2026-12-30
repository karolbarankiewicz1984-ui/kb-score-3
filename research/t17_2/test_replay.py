import unittest
if __package__:
    from .replay import utc, timedelta, qualify, first_packets, market, price_ok
else:
    from replay import utc, timedelta, qualify, first_packets, market, price_ok

class TestReplay(unittest.TestCase):
    def setUp(self):
        self.t=utc("2026-12-01T10:00:00Z")
        self.min=timedelta(minutes=1)
        self.times=[self.t+i*self.min for i in (0,1,2,3,200)]
        self.q=dict(market_id="1010",market_type="totals",handicap=2.5,
                    outcome_name="Over",outcome_id="1010",period="fulltime",
                    player_prop=False,bookmaker="superbet.pl",odds=1.20,
                    changed_at_utc=self.t.isoformat(),bookmaker_outcome_id="x")

    def test_order(self):
        for index,value in [(1,None),(1,self.t-self.min),(2,self.t),(3,self.t)]:
            times=self.times.copy()
            times[index]=value
            self.assertEqual(qualify(*times,15),'order')

    def test_boundary(self):
        self.assertEqual(qualify(*self.times,2),'pass')
        self.assertEqual(qualify(*self.times,1),'stale')
        self.times[-1]=self.t+94*self.min
        self.assertEqual(qualify(*self.times,15),'cutoff')

    def test_price(self):
        self.assertTrue(price_ok(self.q,self.t))
        for delta in [dict(odds=1.19),dict(odds="NaN"),dict(bookmaker_outcome_id=None),
                      dict(changed_at_utc=(self.t+self.min).isoformat())]:
            self.assertFalse(price_ok(self.q|delta,self.t))

    def test_market(self):
        self.assertEqual(market(self.q),('totals',2.5,'Over'))
        for delta in [dict(bookmaker="other"),dict(period="1H"),dict(handicap=3.5),
                      dict(outcome_name="Under"),dict(player_prop=True),dict(outcome_id="0")]:
            self.assertIsNone(market(self.q|delta))

    def test_no_cherry_picking(self):
        a=dict(run="1",fixture="a",times=self.times,host=self.times[3],selections=[1.2])
        b=a|dict(run="2",host=a['host']+self.min,selections=[5.0],
                 times=self.times[:3]+[a['host']+self.min,self.times[-1]])
        self.assertEqual(first_packets([b,a],15)[0],{'a':a})
        self.assertEqual(first_packets([a,b],15)[0],{'a':a})

    def test_naive(self):
        with self.assertRaises(ValueError):
            utc("2026-12-01T10:00:00")

