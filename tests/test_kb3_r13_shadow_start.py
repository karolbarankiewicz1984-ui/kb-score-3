import unittest
from datetime import datetime, timezone, timedelta
from dataclasses import replace
from pathlib import Path
import tempfile
from scripts import kb3_r13_shadow_start as s
from scripts.kb3_r13_multileague_preflight import inspect_league
from src.kb3_p2_count_research import Market, probabilities, Observation, digest
from src.kb3_p2_source_contract import HostProof, Fixture

AT=datetime(2026,12,20,10,tzinfo=timezone.utc)
MARKET=Market(s.ORIGIN,"a"*64,"fouls","fouls","total","24.5","OVER",s.PERIOD)

def fit(model="poisson_last15",size=15):
    controls=["empirical","static_"+("negative_binomial" if "negative_binomial" in model else "poisson")]
    if size==15: controls.append(model.split("_last")[0]+"_last10")
    if "negative_binomial" in model: controls.append("poisson_last"+str(size))
    return {"candidate":model,"window":size,"controls":controls,"role_means":[12.,10.],
            "empirical_over":.4,"parameters":{"mean":22.,"negative_binomial_shape":5.,"negative_binomial_poisson_limit":False}}

def hist(n, home=(12,10), away=(10,12)):
    return [[{"for_against":x} for _ in range(n)] for x in (home,away)]

class ForecastTests(unittest.TestCase):
    def test_constant_rates_role_adjusted(self):
        f=fit();p=s.forecasts(f,hist(15),MARKET)
        rates=[12/11*(n*12+55)/(n+5)+10/11*(n*10+55)/(n+5) for n in (5,10,15)]
        expect=probabilities(MARKET,{**f["parameters"],"mean":sum(rates)/3},"poisson")
        self.assertAlmostEqual(p[f["candidate"]]["p_win"],expect["p_win"],places=14)
        self.assertEqual(p["empirical"]["p_win"],.4)
        self.assertEqual(p["static_poisson"],probabilities(MARKET,f["parameters"],"poisson"))
    def test_nb5_and_poisson_control(self):
        f=fit("negative_binomial_last5",5);p=s.forecasts(f,hist(5),MARKET)
        self.assertNotEqual(p["negative_binomial_last5"],p["poisson_last5"])
        self.assertEqual(set(p),{"negative_binomial_last5","poisson_last5","static_negative_binomial","empirical"})
    def test_nested_windows_change_rate(self):
        f=fit();h=hist(15)
        h[0][:5]=[{"for_against":[30,50]}]*5
        p=s.forecasts(f,h,MARKET)
        self.assertNotEqual(p["poisson_last15"],p["poisson_last10"])
    def test_missing_window_fails(self):
        with self.assertRaisesRegex(ValueError,"WINDOW"):s.forecasts(fit(),hist(14),MARKET)
    def test_zero_rate(self):
        f=fit();f["role_means"]=[0.,0.];f["parameters"]={"mean":0.,"negative_binomial_shape":None,"negative_binomial_poisson_limit":True}
        p=s.forecasts(f,hist(15),MARKET);self.assertEqual(p[f["candidate"]]["p_win"],0)

class HostTests(unittest.TestCase):
    def test_strict_external_cutoff(self):
        snapshot={"captured_at_utc":AT.isoformat(),"fixture":{"kickoff_utc":(AT+timedelta(hours=3)).isoformat()}}
        early=HostProof("ref",(AT+timedelta(minutes=30)).isoformat(),digest(snapshot))
        self.assertTrue(s.timely(snapshot,early))
        self.assertFalse(s.timely(snapshot,replace(early,created_at_utc=(AT+timedelta(hours=1)).isoformat())))
        self.assertFalse(s.timely(snapshot,replace(early,created_at_utc=(AT-timedelta(seconds=1)).isoformat())))
        self.assertFalse(s.timely(snapshot,replace(early,payload_sha256="0"*64)))
    def test_slot_ignores_changed_kickoff_but_not_field(self):
        row={"fixture":{"scope":"ESP","match_id":"x","kickoff_utc":"t"},"market":{"target":"fouls"}}
        changed={**row,"fixture":{**row["fixture"],"kickoff_utc":"new"}}
        self.assertEqual(s.slot(row),s.slot(changed))
        self.assertNotEqual(s.slot(row),s.slot({**row,"market":{"target":"corners"}}))
    def test_protocol_fixed_window(self):
        p=s.protocol({"train":{},"index":{}},"a"*40,AT)
        self.assertEqual(p["end_utc"],(AT+timedelta(weeks=16)).isoformat())
        self.assertEqual(p["review_utc"],(AT+timedelta(weeks=16,days=7)).isoformat())
        self.assertTrue(p["no_metrics_before_review"])
    def test_wrong_inputs_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x";p.write_text("{}")
            with self.assertRaisesRegex(ValueError,"INPUT_PIN"):s.load_input(p)

class ReadyTests(unittest.TestCase):
    def test_callback_exact_windows_and_only_if_complete(self):
        past=[Fixture("ESP",f"m_{i:06d}","t_000001","t_000002",(AT-timedelta(days=20-i)).isoformat(),"finished") for i in range(17)]
        target=replace(past[-1],match_id="m_000999",kickoff_utc=(AT+timedelta(days=1)).isoformat(),status="scheduled")
        called=[]
        kw=dict(at=AT,check_pair=lambda *_:None,on_ready=lambda f,field,model,windows,results:called.append((field,windows)))
        inspect_league("ESP",past+[target],[target],[Observation(x,None) for x in past],**kw)
        self.assertEqual(len(called),3)
        for _,windows in called:self.assertEqual(windows,[past[-15:],past[-15:]])
        called.clear()
        inspect_league("ESP",past+[target],[target],[Observation(x,None) for x in past[:-1]],**kw)
        self.assertFalse(called)

if __name__=="__main__":unittest.main()
