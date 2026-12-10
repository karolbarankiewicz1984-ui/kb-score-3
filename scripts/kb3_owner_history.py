"""Private, read-only display projection of the already verified M0 settlement snapshot."""
from datetime import timedelta
import math
from scripts.kb3_settle_snapshot import MODEL, need, sha, utc

LABELS = ("1", "X", "2")

def settlement_review(receipt):
    readiness = receipt.get("calibration_readiness")
    if not readiness or not readiness.get("pooled_scores"):
        return None
    fields = ("fit_minimum", "holdout_minimum", "missing_to_fit",
              "missing_post_fit_holdout", "post_fit_newly_created_settled_verified",
              "calibrator_exists", "holdout_review_exists", "gate16")
    return {"as_of":receipt["run_utc"], "model":readiness["model"],
            "readiness":{k:readiness[k] for k in fields},
            "overall":readiness["pooled_scores"], "leagues":readiness["per_league_scores"]}

def pending_history(forecasts, observed, receipt):
    """Project explicit pending decisions from the exact selected M0 receipt."""
    rows = []
    seen = set()
    for decision in receipt.get("settlement_decisions", []):
        pin = decision.get("forecast_id")
        if pin not in forecasts or pin in observed:
            continue
        f = forecasts[pin]
        reason = decision.get("reason")
        if not isinstance(reason, str) or reason.startswith("SETTLED"):
            continue
        need(pin not in seen and decision.get("native_match_id") == f["provider_match_id"]
             and decision.get("league") == f["league_country"], "PENDING_IDENTITY_DRIFT")
        seen.add(pin)
        rows.append({"fixture":f["provider_match_id"],"league":f["league_country"],
                     "home":f["home_team_id"],"away":f["away_team_id"],"kickoff":f["kickoff_utc"],
                     "reason":reason})
    return {"as_of":receipt["run_utc"],"count":receipt["not_yet_settled"],
            "rows":sorted(rows,key=lambda row:(row["kickoff"],str(row["fixture"])),reverse=True)}

def history(forecasts, observed, proofs, provenance, at):
    now = utc(at)
    rows = []
    seen = set()
    for fid, o in observed.items():
        f = forecasts[fid]
        proof = proofs[fid]
        p = o["p"]
        key = (f["league_country"], f["provider_match_id"])
        need(key not in seen and o["fid"] == fid == f["forecast_sha256"]
             == sha({k:v for k,v in f.items() if k != "forecast_sha256"})
             and f["model_version"] == MODEL and f["phase"] == "EARLY"
             and o["league"] == key[0] and o["kick"] == f["kickoff_utc"]
             and o["captured"] == f["generated_at_utc"] and p == f["p_1x2"],
             "HISTORY_IDENTITY_DRIFT")
        need(set(p) == set(LABELS) and all(type(v) in (float,int) and math.isfinite(v)
             and 0 <= v <= 1 for v in p.values()) and abs(sum(p.values())-1)<1e-8,
             "HISTORY_PROBABILITY_DRIFT")
        home, away = o["score"]
        need(all(type(v) is int and 0 <= v <= 30 for v in (home,away))
             and o["y"] == ("1" if home>away else "2" if home<away else "X")
             and utc(o["captured"]) <= utc(proof["host"]) <= utc(o["kick"])-timedelta(minutes=90)
             and utc(o["kick"])+timedelta(hours=3) <= utc(o["settled"]) <= now,
             "HISTORY_RESULT_OR_CLOCK_DRIFT")
        pick = max(LABELS,key=p.get)
        seen.add(key)
        rows.append({"fixture":key[1],"league":key[0],"home":f["home_team_id"],
                     "away":f["away_team_id"],"kickoff":o["kick"],"generated_at":o["captured"],
                     "settled_at":o["settled"],"host_at":proof["host"],"model":MODEL,
                     "market":"1X2_90MIN","selection":pick,"probability":p[pick],
                     "p_1x2":p,"outcome":o["y"],"score_home":home,"score_away":away,
                     "correct":pick==o["y"],"forecast_sha256":fid,
                     "settlement_sha256":o["settlement"],"evidence":"HOST_VERIFIED"})
    rows.sort(key=lambda r:(r["kickoff"],r["fixture"]),reverse=True)
    return {"schema":"kb3-owner-history-v1","scope":"M0_EIGHT_LEAGUE_VERIFIED_SETTLED_1X2",
            "source_receipt":provenance["receipt_path"],"updated":at,
            "row_count":len(rows),"rows":rows}
