"""Offline unit tests. Synthetic rows only."""
import unittest
from research.t16_6 import audit_fixed_ensemble as a


class FixedWeights(unittest.TestCase):
    def setUp(self):
        self.p={a.M0:{"1":.5,"X":.2,"2":.3},a.ELO:{"1":.3,"X":.4,"2":.3},
                a.CAT:{"1":.4,"X":.3,"2":.3}}

    def test_exact_equal_rule(self):
        p=a.mix(self.p)
        self.assertAlmostEqual(p["1"],.4)
        self.assertAlmostEqual(p["X"],.3)
        self.assertAlmostEqual(p["2"],.3)
        self.assertAlmostEqual(sum(p.values()),1)
        self.assertEqual(self.p[a.M0]["1"],.5)
    def test_order_independent(self):
        self.assertEqual(a.mix(self.p),a.mix(dict(reversed(list(self.p.items())))))
    def test_missing_base(self):
        self.p.pop(a.CAT)
        with self.assertRaisesRegex(ValueError,"EXACT_THREE"):
            a.mix(self.p)
    def test_no_extra_calibrated_vote(self):
        self.p["M0_T07"]=self.p[a.M0]
        with self.assertRaisesRegex(ValueError,"EXACT_THREE"):
            a.mix(self.p)
    def test_nonfinite(self):
        self.p[a.ELO]["1"]=float("nan")
        with self.assertRaises(ValueError): a.mix(self.p)
    def test_invalid_simplex(self):
        self.p[a.CAT]["1"]=.8
        with self.assertRaises(ValueError): a.mix(self.p)
    def test_wrong_labels(self):
        self.p[a.CAT]={"1":.4,"draw":.2,"2":.4}
        with self.assertRaises(ValueError): a.mix(self.p)
    def test_duplicate_vectors_not_extra_evidence(self):
        g={"predictions":{e:{"p_1x2":self.p[a.M0]} for e in a.BASES}}
        with self.assertRaisesRegex(ValueError,"DUPLICATE_BASE"):
            a.diversity([g])
    def test_strict_metadata_exclusion(self):
        def row(fid,capture="2026-12-01T10:00:00Z",kick="2026-12-01T13:00:00Z",settled=1,proof=1):
            return {"id":fid,"captured_at_utc":capture,"kickoff_utc":kick,"settled":settled,"proof":proof}
        rows=[row("fit"),row("hold"),row("valid"),row("late",settled=0),
              row("unproved",proof=0),row("equal",capture="2026-11-23T02:47:33Z"),
              row("before",capture="2026-11-22T12:00:00Z")]
        self.assertEqual(a.strict_ids(rows,{"fit"},{"hold"},a.utc("2026-11-23T02:47:33Z")),["valid"])


class Proofs(unittest.TestCase):
    def setUp(self):
        self.b={"fid":"", "league":"BEL","native":"match","kick":"2026-12-01T13:00:00Z",
                "capture":"2026-12-01T10:00:00Z"}
        self.f={"model_version":a.MODEL,"params_sha256":a.PINS[a.M0],"manifest_sha256":a.M0_MANIFEST,
                "feature_sha256":"a"*64,"source_chain_sha256":"b"*64,"p_1x2":{"1":.4,"X":.3,"2":.3}}
        self.f["forecast_sha256"]=a.sha(self.f); self.b["fid"]=self.f["forecast_sha256"]
        self.parent={"forecast_id":self.b["fid"],"original_forecast_sha256":self.b["fid"],"model":a.MODEL,
                     "source":a.PARENT_SOURCE,"github_event_id":"actions-artifact:1",
                     "github_server_event_utc":"2026-12-01T10:15:00Z","audit_utc":"2026-12-02T10:00:00Z"}
        self.parent["proof_id"]=a.sha(self.parent);self.b["proof"]=self.parent["proof_id"]
        self.payload={"league_country":"BEL","provider_match_id":"match","kickoff_utc":self.b["kick"],
                      "frozen_at_utc":self.b["capture"],"phase":"EARLY","horizon":"EARLY_90MIN_OR_MORE",
                      "source_m0_forecast_sha256":self.b["fid"],"engine":a.CAT,
                      "model_version":a.VERSIONS[a.CAT],"model_bytes_sha256":a.PINS[a.CAT],
                      "feature_sha256":self.f["feature_sha256"],"source_chain_sha256":self.f["source_chain_sha256"],
                      "target_result_used":False,"production_approved":False,"p_1x2":{"1":.5,"X":.3,"2":.2}}
        self.payload["challenger_sha256"]=a.sha(self.payload)
        self.c={"engine":a.CAT,"model_version":a.VERSIONS[a.CAT],"model_bytes_sha256":a.PINS[a.CAT],
                "challenger_sha256":self.payload["challenger_sha256"],"league":"BEL","provider_match_id":"match",
                "kickoff_utc":self.b["kick"],"frozen_at_utc":self.b["capture"],
                "source_m0_forecast_sha256":self.b["fid"],"feature_sha256":self.f["feature_sha256"],
                "source_sha256":self.f["source_chain_sha256"]}
        self.cp={"challenger_sha256":self.c["challenger_sha256"],"source_m0_forecast_sha256":self.b["fid"],
                 "model_version":a.VERSIONS[a.CAT],"attestation_source":a.CHILD_SOURCE,"github_artifact_id":"1",
                 "github_server_artifact_created_utc":self.parent["github_server_event_utc"],
                 "audited_at_utc":"2026-12-02T10:00:00Z"}
        self.cp["proof_sha256"]=a.sha(self.cp)
    def verify(self):
        return a.verify_child(self.b,self.f,self.parent,self.c,self.cp,self.payload,a.utc(a.AS_OF))
    def repin(self):
        self.payload.pop("challenger_sha256")
        self.payload["challenger_sha256"]=a.sha(self.payload)
        self.c["challenger_sha256"]=self.cp["challenger_sha256"]=self.payload["challenger_sha256"]
        self.cp.pop("proof_sha256")
        self.cp["proof_sha256"]=a.sha(self.cp)
    def test_valid(self):
        self.assertEqual(self.verify(),self.payload["p_1x2"])
        self.assertEqual(a.verify_parent(self.b,self.f,self.parent),self.f["p_1x2"])
    def test_parent_tamper(self):
        self.parent["github_event_id"]="actions-artifact:2"
        with self.assertRaisesRegex(ValueError,"PARENT_PROOF_HASH"):
            a.verify_parent(self.b,self.f,self.parent)
    def test_child_payload_tamper(self):
        self.payload["p_1x2"]["1"]=.4
        with self.assertRaisesRegex(ValueError,"CHILD_FORECAST_SHA"): self.verify()
    def test_wrong_version(self):
        self.c["model_version"]="other"
        with self.assertRaisesRegex(ValueError,"CHILD_REGISTRY_PIN"): self.verify()
    def test_repin_wrong_fixture(self):
        self.payload["provider_match_id"]="other";self.repin()
        with self.assertRaisesRegex(ValueError,"CHILD_IDENTITY_CLOCK"): self.verify()
    def test_repin_wrong_features(self):
        self.payload["feature_sha256"]="c"*64;self.repin()
        with self.assertRaisesRegex(ValueError,"CHILD_PARENT_FEATURE"): self.verify()
    def test_repin_target_leak(self):
        self.payload["target_result_used"]=True;self.repin()
        with self.assertRaisesRegex(ValueError,"CHILD_PARENT_FEATURE"): self.verify()
    def test_proof_tamper(self):
        self.cp["github_artifact_id"]="2"
        with self.assertRaisesRegex(ValueError,"CHILD_PROOF_HASH"): self.verify()
    def test_host_mismatch_even_if_repinned(self):
        self.cp["github_artifact_id"]="2";self.repin()
        with self.assertRaisesRegex(ValueError,"CHILD_HOST_CLOCK"): self.verify()
    def test_late_host_even_if_repinned(self):
        self.cp["github_server_artifact_created_utc"]=self.parent["github_server_event_utc"]="2026-12-01T12:00:00Z"
        self.repin()
        with self.assertRaisesRegex(ValueError,"CHILD_HOST_CLOCK"): self.verify()
    def test_future_audit_even_if_repinned(self):
        self.cp["audited_at_utc"]="2027-01-01T10:00:00Z";self.repin()
        with self.assertRaisesRegex(ValueError,"CHILD_HOST_CLOCK"): self.verify()


if __name__=="__main__":
    unittest.main()
