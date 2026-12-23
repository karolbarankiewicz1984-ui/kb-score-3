import csv
import io
import json
import socket
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone

from scripts import kb3_eng_count_preflight as eng


def samples():
    teams=[f"t_{i:06d}" for i in range(20)]
    names={team:f"Club {i:02d}" for i,team in enumerate(teams)}
    schedule=list(teams)
    rounds=[]
    for r in range(19):
        rounds.append([(schedule[i],schedule[-i-1]) if (r+i)%2==0 else
                       (schedule[-i-1],schedule[i]) for i in range(10)])
        schedule=[schedule[0],schedule[-1],*schedule[1:-1]]
    rounds += [[(a,h) for h,a in rnd] for rnd in rounds[:19]]
    cohort={"cohort_id":"ENG_HIST_2023_2026_RETRO_V1","match_count":1140,
            "research_only":True,"training_allowed":False,"matches":[]}
    all_rows=[]
    public={}
    fields={f:{"home":10,"away":9} for f in eng.LINES}
    fields["shots_on_target"]={"home":4,"away":3}
    for si,season in enumerate(eng.SEASONS):
        stream=io.StringIO()
        headers=["Div","Date","Time","HomeTeam","AwayTeam","FTHG","FTAG","FTR",
                 "HF","AF","HC","AC","HS","AS","HST","AST","B365H"]
        writer=csv.DictWriter(stream,fieldnames=headers)
        writer.writeheader()
        for ri,rnd in enumerate(rounds):
            for i,(h,a) in enumerate(rnd):
                mid=f"m_{si*380+ri*10+i:06d}"
                # Vary local calendar day across simultaneous slots, uniquely identifying teams.
                kickoff=datetime(2023+si,8,1,14,tzinfo=timezone.utc)+timedelta(days=ri*7+i//2,hours=i%2)
                identity={"match_id":mid,"season":season,"kickoff_utc":kickoff.isoformat(),
                          "home_team_id":h,"away_team_id":a}
                cohort["matches"].append(identity)
                row={"fixture":mid,"season":season,"identity":identity,"state":"observed",
                     "http_status":200,"observed_at_utc":"2026-12-19T23:00:00+00:00","fields":fields,
                     "source":"pitchapi_stats","stats_payload_sha256":"a"*64}
                if ri==0 and i==0:
                    row.update(source="reused_shots_diagnostic",diagnostic_run_id=50547124795)
                    del row["stats_payload_sha256"]
                all_rows.append(row)
                dt=kickoff.astimezone(eng.LONDON)
                csvrow={"Div":"E0","Date":dt.strftime("%d/%m/%Y"),"Time":dt.strftime("%H:%M"),
                        "HomeTeam":names[h],"AwayTeam":names[a],"FTHG":1,"FTAG":0,"FTR":"H",
                        "B365H":"deliberately ignored"}
                for f,(hk,ak) in eng.CSV_FIELDS.items():
                    csvrow[hk]=fields[f]["home"]
                    csvrow[ak]=fields[f]["away"]
                writer.writerow(csvrow)
        public[season]=stream.getvalue().encode()
    cohort_raw=json.dumps(cohort).encode()
    receipt={"schema":"eng-historical-full-counts-v1","cohort_sha256":eng.sha(cohort_raw),
             "research_only":True,"training_allowed":False,"native_all_period":True,
             "ninety_minute_independent_evidence":False,"expected_matches":1140,"observed_matches":1140,
             "complete_all_four":1140,"reused_complete":3,"additional_attempts":1137,
             "batches_received":list(range(6)),"complete_both_sides_by_field":dict.fromkeys(eng.LINES,1140),
             "rows":all_rows}
    return cohort_raw,json.dumps(receipt).encode(),public


class EngPreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cohort,cls.counts,cls.public=samples()

    def setUp(self):
        for mod,field,value in [(eng,"COHORT_SHA",eng.sha(self.cohort)),(eng,"COUNTS_SHA",eng.sha(self.counts)),
                                (socket,"getaddrinfo",None)]:
            p=patch.object(mod,field,value) if value is not None else patch.object(mod,field,side_effect=AssertionError("NETWORK FORBIDDEN"))
            p.start()
            self.addCleanup(p.stop)

    def test_all_1140(self):
        r=eng.preflight(self.cohort,self.counts,self.public)
        self.assertEqual(r["native_matches"],1140)
        self.assertEqual(r["exact_public_schedule_matches"],1140)
        self.assertEqual(r["complete_public_agreement_all_four"],1140)
        self.assertEqual(r["public_agreement_candidate_fields"],list(eng.LINES))
        self.assertEqual(r["formal_market_candidate_fields"],[])
        self.assertFalse(r["training_allowed"])
        self.assertFalse(r["ninety_minute_independent_evidence"])
        self.assertEqual(sum(p["targets"] for p in r["phases"].values()),1140)
        self.assertEqual(r["provider_api_calls"],0)
        self.assertFalse(r["benchmark_executed"])

    def test_hash_mismatch(self):
        with self.assertRaisesRegex(ValueError,"OWNER_INPUT_SHA_MISMATCH"):
            eng.preflight(self.cohort,self.counts+b" ",self.public)

    def test_reference_conflict_and_no_value_substitution(self):
        public=dict(self.public)
        lines=public[eng.SEASONS[1]].decode().splitlines()
        cols=lines[0].split(",")
        cells=lines[1].split(",")
        cells[cols.index("HF")]="99"
        lines[1]=",".join(cells)
        public[eng.SEASONS[1]]=("\n".join(lines)+"\n").encode()
        r=eng.preflight(self.cohort,self.counts,public)
        self.assertEqual(r["complete_public_agreement_by_field"]["fouls"],1139)
        self.assertEqual(r["complete_public_agreement_by_field"]["corners"],1140)
        self.assertEqual(r["external_reference"][eng.SEASONS[1]]["fields"]["fouls"]["COUNT_CONFLICT"],1)
        self.assertLess(r["phases"]["TRAIN"]["fields"]["fouls"]["public_value_agreement"]["last15"],
                        r["phases"]["TRAIN"]["fields"]["fouls"]["native_index"]["last15"])

    def test_reference_time_conflict(self):
        public=dict(self.public)
        lines=public[eng.SEASONS[1]].decode().splitlines()
        cells=lines[1].split(",")
        cells[2]="01:01"
        lines[1]=",".join(cells)
        public[eng.SEASONS[1]]=("\n".join(lines)+"\n").encode()
        r=eng.preflight(self.cohort,self.counts,public)
        self.assertEqual(r["exact_public_schedule_matches"],1139)
        self.assertEqual(r["complete_public_agreement_all_four"],1139)

    def test_protected_season_rejected(self):
        public=dict(self.public)
        public[eng.SEASONS[2]]=public[eng.SEASONS[2]].replace(b"/2025,",b"/2026,",1)
        with self.assertRaisesRegex(ValueError,"PUBLIC_CSV_SEASON_MISMATCH"):
            eng.preflight(self.cohort,self.counts,public)

    def test_duplicate_reference_rejected(self):
        public=dict(self.public)
        lines=public[eng.SEASONS[0]].decode().splitlines()
        lines[2]=lines[1]
        public[eng.SEASONS[0]]=("\n".join(lines)+"\n").encode()
        with self.assertRaisesRegex(ValueError,"SEASON_ROUND_ROBIN_INCOMPLETE"):
            eng.preflight(self.cohort,self.counts,public)

    def test_exact_five_hour_boundary_is_excluded(self):
        t=datetime(2024,8,1,tzinfo=timezone.utc)
        rows={}
        for i in range(4):
            rows[str(i)]={"mid":str(i),"h":"h","a":"a","season":"2024-25","kickoff":t+timedelta(days=i)}
        rows["4"]={"mid":"4","h":"h","a":"a","season":"2024-25","kickoff":t+timedelta(days=4)}
        rows["5"]={"mid":"5","h":"h","a":"a","season":"2024-25","kickoff":t+timedelta(days=4,hours=5)}
        obs={mid:dict.fromkeys(eng.LINES,(1,1)) for mid in rows}
        r,_,_=eng.window_report(rows,obs,set(rows),obs)
        self.assertEqual(r["TRAIN"]["fields"]["fouls"]["native_index"]["last5"],0)

    def test_native_training_flag_never_promoted(self):
        modified=json.loads(self.counts)
        modified["training_allowed"]=True
        tampered=json.dumps(modified).encode()
        with patch.object(eng,"COUNTS_SHA",eng.sha(tampered)):
            with self.assertRaisesRegex(ValueError,"OWNER_RECEIPT_INVALID"):
                eng.preflight(self.cohort,tampered,self.public)

    def test_missing_native_rows_rejected_even_with_new_pin(self):
        modified=json.loads(self.counts)
        modified["rows"].pop()
        tampered=json.dumps(modified).encode()
        with patch.object(eng,"COUNTS_SHA",eng.sha(tampered)):
            with self.assertRaisesRegex(ValueError,"OBSERVATION_PROVENANCE_COUNT_INVALID"):
                eng.preflight(self.cohort,tampered,self.public)


if __name__=="__main__":
    unittest.main()
