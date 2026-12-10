"""Separate Step17 8-league native observed xG as-of research, no training."""
import json,os
from datetime import datetime,timezone
from src.kb3_step17_xg_capture import run,ARCHIVE,DB,MAX_CALLS
from src.kb3_step16_m0_720_eight_forward import Research720Error
def main():
    now=datetime.now(timezone.utc)
    admitted = os.getenv("KB3_STEP17_ADMITTED_UTC_DAY")
    if os.getenv("GITHUB_ACTIONS") == "true" and admitted != now.date().isoformat():
        raise SystemExit("STEP17_UTC_DAY_NOT_RESERVED")
    if (ARCHIVE/now.date().isoformat()/"XG_READINESS_RECEIPT.json").is_file():
        print("STEP17_XG_RESEARCH_ALREADY_CAPTURED_TODAY")
        return
    secret=os.getenv("PITCHAPI_API_KEY","")
    if not secret:raise SystemExit("EXISTING_PITCHAPI_SECRET_NOT_CONFIGURED")
    from pitchapi import PitchAPI
    try:
        enabled = os.getenv("KB3_STEP17_SETTLEMENT_ENABLED", "") == "true"
        batch = os.getenv("KB3_STEP17_SETTLEMENT_BATCH", "") if enabled else ""
        budget = None
        if enabled:
            reserved = os.getenv("KB3_STEP17_SETTLEMENT_CALL_BUDGET", "")
            if reserved not in {str(n) for n in range(17, MAX_CALLS + 1)}:
                raise Research720Error("SETTLEMENT_REQUIRES_APPROVED_STEP17_BUDGET")
            budget = int(reserved)
        # The SDK defaults to two hidden retries per request, including on 429.
        # Let the capture's accounting and the durable queue govern retries.
        with PitchAPI(api_key=secret, max_retries=0) as client:
            result = run(client=client, now=now, settlement_batch=batch,
                         settlement_budget=budget, reservation_day=admitted)
    except Research720Error as exc:
        print('STEP17_NATIVE_XG_FAILED',json.dumps({
            'error_code':str(exc)[:160],
            'capture_detail':getattr(exc,'capture_detail',None),
            'model_unchanged':True,'official_fit_increment':0},sort_keys=True))
        raise SystemExit(3)
    public={k:result[k] for k in (
        "schema","network_calls","hard_limit_calls","leagues",
        "settlement_priority","prior_matches_selected","new_shots_stats_xg_verified",
        "cumulative_verified_xg_matches","future_form5_coverage",
        "training_ready","trained_xg_catboost_exists","gate17","report_sha256")}
    print("STEP17_XG_REAL_OBSERVED_SHADOW",json.dumps(public,sort_keys=True))
if __name__=="__main__":main()
