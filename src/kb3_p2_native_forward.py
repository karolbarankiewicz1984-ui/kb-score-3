"""A8/A9 native PitchAPI research adapter; never a bookmaker approval.

Reuse count math and the existing append-only CountLedger. The supplied proof
resolver MUST come from independently verified host bytes, not a local clock or
self-generated hash. No collector, odds, operator settlement, or live activation.
"""
from dataclasses import asdict, dataclass
from contextlib import closing
from datetime import timedelta
import json
import math
import re

from scripts.kb3_p2_host_cohort import HOST
from scripts.kb3_p2_period_evidence import FIELDS
from scripts.kb3_p2_source_value_review import pair
from src.kb3_p2_source_contract import (
    Fixture, Source, SCOPES, fixture_check, native_periods, source_check, Count,
)
from src.kb3_p2_count_research import (
    Research, Market, Observation, MIN_LEAD, MATURITY, MODELS, MODEL_VERSION,
    checked_fixture, digest, fixture_identity, probabilities, require, line_number, outcome,
    unavailable,
)
from src.kb3_p2_count_ledger import CountLedger
from src.kb3_pit_ledger import as_utc
from src.kb3_step14_m1_math_calibration import fit_temperature, evaluate_calibrated_holdout

ORIGIN = "PITCHAPI_NATIVE_RESEARCH"
PERIOD = "NATIVE_ALL_TWO_HALVES"
FIT_SCHEMA = "kb3-p2-native-retro-fit-v1"


@dataclass(frozen=True)
class NativeDefinition:
    model_pin: str
    native_field: str
    period: str = PERIOD
    operator_approved: bool = False


def checked_report(report):
    require(report.get("schema") == FIT_SCHEMA
            and report.get("source") == "PITCHAPI_NATIVE_COUNTS"
            and report.get("owner_policy") == "2026-12-03"
            and report.get("research_only") is True
            and report.get("retrospective_only") is True
            and all(report.get(k) is False for k in ("bookmaker_compatibility_proven",
                "historical_pit_proven","settlement_eligible"))
            and report.get("odds") is None and report.get("roi") is None
            and re.fullmatch(r"[a-f0-9]{64}",report.get("cohort_sha256","")),
            "NATIVE_A7_REPORT_REQUIRED")
    split = report["split_counts"]
    require(set(split)=={"RETRO_TRAIN","RETRO_VALIDATION","RETRO_EVALUATION"}
            and all(type(n) is int and n>0 for n in split.values())
            and sum(split.values())==7329, "NATIVE_A7_COHORT_COUNT_DRIFT")
    fits = {}
    for row in report["fits"]:
        key = (row["scope"],row["native_field"])
        p = row["parameters"]
        mean, shape = p["mean"],p["negative_binomial_shape"]
        require(key[0] in SCOPES and key[1] in FIELDS and key not in fits
                and row["side"]=="total"
                and type(row["train_n"]) is int and 2<=row["train_n"]<=split["RETRO_TRAIN"]
                and type(mean) in (int,float) and math.isfinite(mean) and 0<=mean<=999_999_999
                and (shape is None or (type(shape) in (int,float) and math.isfinite(shape)
                     and shape>0 and mean>0))
                and p["negative_binomial_poisson_limit"] is (shape is None),
                "NATIVE_A7_FIT_INVALID")
        fits[key] = row
    require(bool(fits), "NATIVE_A7_FITS_EMPTY")
    return fits


class NativeResearch(Research):
    """Separate evidence contract, same host resolver, no operational definitions."""
    def __init__(self, report, *, report_reference, resolve_proof):
        self.origin = ORIGIN
        self.resolve_proof = resolve_proof
        self.report = json.loads(json.dumps(report, allow_nan=False))
        self.fits = checked_report(self.report)
        self.model_pin = digest(self.report)
        self.report_reference = report_reference

    def definition(self, market):
        require(market.operator==ORIGIN and market.market_version==self.model_pin
                and market.target in FIELDS and market.market_id==market.target
                and market.side=="total" and market.period==PERIOD
                and market.selection=="OVER" and line_number(market.line)%1!=0,
                "NATIVE_RESEARCH_LINE_OR_IDENTITY_INVALID")
        return NativeDefinition(self.model_pin,market.target)

    def market(self, field, line):
        # Caller supplies a research threshold; it is NOT a Superbet offer.
        return Market(ORIGIN,self.model_pin,field,field,"total",line,"OVER",PERIOD)

    def model_at(self, at):
        require(digest(self.report)==self.model_pin and self.fits==checked_report(self.report),
                "NATIVE_A7_REPORT_CHANGED")
        proof=self.host(self.report_reference,self.model_pin,
                        earliest=as_utc(HOST["created_at_utc"]),latest=at)
        require(proof is not None, "NATIVE_A7_HOST_PROOF_REQUIRED")
        return proof

    def observed_count(self, definition, market, observation, as_of):
        count = self.observed_pair(market, observation, as_of)
        if count.status != "PASS":
            return count
        value = sum(count.value)
        if value > 999_999_999:
            return Count("QUARANTINE", None, "NATIVE_RESULT_COUNT_BOUND")
        return Count("PASS", value, "NATIVE_STATISTIC_ONLY")

    def observed_pair(self, market, observation, as_of):
        """Apply the same native source contract to home/away history."""
        self.definition(market)
        fixture,source=observation.fixture,observation.source
        error=fixture_check(fixture)
        if error:
            return error
        data,error=source_check(source,fixture,None)
        if error:
            return error
        observed=as_utc(source.observed_at_utc)
        if observed<as_utc(fixture.kickoff_utc)+MATURITY or observed>=as_of:
            return Count("UNKNOWN",None,"NATIVE_RESULT_NOT_MATURE_OR_AVAILABLE")
        if source.host is None or self.host(source.host.reference,source.payload_sha256,
                earliest=observed,latest=as_of)!=source.host:
            return Count("UNKNOWN",None,"NATIVE_RESULT_HOST_UNVERIFIED")
        periods,error=native_periods(data)
        if error:
            return error
        if sorted(p["period"] for p in periods)!=["All","FirstHalf","SecondHalf"]:
            return Count("UNKNOWN",None,"NATIVE_RESULT_PERIODS_NOT_EXACT")
        by_label={p["period"]:p for p in periods}
        def exact_halves(field):
            all_count, first, second = (pair(by_label[label], field)
                                        for label in ("All", "FirstHalf", "SecondHalf"))
            if (any(item[0] is None for item in (all_count, first, second))
                    or all_count[2] != first[2] or all_count[2] != second[2]):
                return Count("UNKNOWN", None, "NATIVE_RESULT_FIELD_OR_FORMAT_UNAVAILABLE")
            if all_count[0] != tuple(x + y for x, y in zip(first[0], second[0])):
                return Count("QUARANTINE", None, "NATIVE_RESULT_HALVES_DISAGREE")
            return Count("PASS", all_count[0], "NATIVE_STATISTIC_ONLY")

        count = exact_halves(market.target)
        if count.status != "PASS":
            return count
        if market.target in ("ShotsOnTarget", "total_shots"):
            other_field = "total_shots" if market.target == "ShotsOnTarget" else "ShotsOnTarget"
            other = exact_halves(other_field)
            if other.status == "QUARANTINE":
                return other
            if other.status == "PASS":
                shots, on_target = ((count.value, other.value) if market.target == "total_shots"
                                    else (other.value, count.value))
                if any(on > total for on, total in zip(on_target, shots)):
                    return Count("QUARANTINE", None, "NATIVE_RESULT_SHOTS_INCONSISTENT")
        return count

    def verify_schedule(self, fixture, reference, at):
        checked_fixture(fixture)
        require(fixture.status=="scheduled","NATIVE_SCHEDULE_REQUIRED")
        proof=self.resolve_proof(reference) if self.resolve_proof else None
        require(proof is not None and self.host(reference,digest(asdict(fixture)),
                earliest=at-timedelta(days=7),latest=at)==proof,
                "NATIVE_SCHEDULE_HOST_PROOF_REQUIRED")
        return proof

    def freeze(self, fixture, field, line, *, captured_at_utc, code_sha, schedule_reference):
        captured=as_utc(captured_at_utc)
        require(captured<as_utc(fixture.kickoff_utc)-MIN_LEAD,"COUNT_FREEZE_AT_OR_AFTER_CUTOFF")
        require(isinstance(code_sha,str) and re.fullmatch(r"[a-f0-9]{40}",code_sha),"PINNED_CODE_SHA_REQUIRED")
        model=self.model_at(captured)
        schedule=self.verify_schedule(fixture,schedule_reference,captured)
        market=self.market(field,line)
        definition=self.definition(market)
        fit=self.fits.get((fixture.scope,field))
        if fit is None:
            return unavailable("NATIVE_A7_FIT_UNAVAILABLE")
        params=json.loads(json.dumps(fit["parameters"],allow_nan=False))
        candidate={"schema":"kb3-p2-count-freeze-v1","research_only":True,"origin":ORIGIN,
                   "fixture":fixture_identity(fixture),"market":asdict(market),"model_version":MODEL_VERSION,
                   "captured_at_utc":captured_at_utc,"code_sha":code_sha,
                   "definition_sha256":digest(asdict(definition)),
                   "training_input_sha256":self.report["cohort_sha256"],
                   "training_unique_matches":fit["train_n"],"parameters":params,
                   "model_host":asdict(model),"schedule_host":asdict(schedule),
                   "probabilities":{m:probabilities(market,params,m) for m in MODELS},
                   "bookmaker_compatibility_proven":False,"odds":None}
        return {"value":{**candidate,"freeze_sha256":digest(candidate)},"reason":None,"research_only":True}


class NativeLedger(CountLedger):
    """Use an exclusive local DB; existing operator DB rejects different origin."""
    def __init__(self,path,research):
        require(isinstance(research,NativeResearch),"NATIVE_RESEARCH_REQUIRED")
        super().__init__(path,research)

    def probabilities_match(self, stored, expected):
        """Check portable numeric roundoff, not a replacement for exact hash/host proof."""
        if type(stored) is not dict or set(stored) != set(MODELS):
            return False
        for model in MODELS:
            row = stored[model]
            if type(row) is not dict or set(row) != {"p_win", "p_loss", "p_push"}:
                return False
            if any(type(v) not in (int, float) or not math.isfinite(v)
                   or not 0 <= v <= 1 for v in row.values()):
                return False
            if not math.isclose(math.fsum(row.values()), 1.0, rel_tol=0, abs_tol=1e-12):
                return False
            # Native research uses half-integer lines; push is mathematically zero.
            if row["p_push"] != 0:
                return False
            if any(not math.isclose(v, expected[model][k],
                                    rel_tol=1e-12, abs_tol=1e-12)
                   for k, v in row.items()):
                return False
        return True

    def verify_freeze(self,snapshot,reference):
        fixture,market,definition,proof=super().verify_freeze(snapshot,reference)
        captured=as_utc(snapshot["captured_at_utc"])
        require(snapshot["model_host"]==asdict(self.research.model_at(captured))
                and snapshot["schedule_host"]==asdict(self.research.verify_schedule(
                    fixture,snapshot["schedule_host"]["reference"],captured)),
                "NATIVE_FREEZE_MODEL_OR_SCHEDULE_DRIFT")
        fit=self.research.fits.get((fixture.scope,market.target))
        require(fit is not None and snapshot["parameters"]==fit["parameters"]
                and snapshot["training_unique_matches"]==fit["train_n"]
                and snapshot["training_input_sha256"]==self.research.report["cohort_sha256"]
                and snapshot["bookmaker_compatibility_proven"] is False
                and snapshot["odds"] is None,"NATIVE_FREEZE_FIT_DRIFT")
        return fixture,market,definition,proof

    def append_settlement(self,freeze_sha256,*,result,evaluated_at_utc):
        require(result is None or isinstance(result,Observation),"NATIVE_ONLY_NO_OPERATOR_VOID")
        return super().append_settlement(freeze_sha256,result=result,evaluated_at_utc=evaluated_at_utc)

    def calibration(self, *, scope, field, line, model, cutoff_utc, review_utc):
        """Review candidate, not auto-activation; fixed group, 100/50 distinct matches."""
        require(model in MODELS and scope in SCOPES,"NATIVE_CALIBRATION_GROUP_INVALID")
        market=self.research.market(field,line)
        self.research.definition(market)
        cutoff,review=as_utc(cutoff_utc),as_utc(review_utc)
        require(cutoff<review,"NATIVE_CALIBRATION_CLOCK_INVALID")
        train,evaluation=[],[]
        seen=set()
        with closing(self.connect()) as db:
            rows=db.execute("SELECT f.body,f.host,s.body FROM freezes f JOIN settlements s ON f.sha256=s.freeze_sha256")
            for raw,host_raw,settled_raw in rows:
                f,h,s=map(json.loads,(raw,host_raw,settled_raw))
                if f["market"]!=asdict(market) or f["fixture"]["scope"]!=scope:
                    continue
                fixture,_,_,proof=self.verify_freeze(f,h["reference"])
                require(asdict(proof)==h and s["settlement_sha256"]==digest({k:v for k,v in s.items()
                        if k!="settlement_sha256"}) and s["freeze_sha256"]==f["freeze_sha256"]
                        and s["fixture"]==f["fixture"] and s["market"]==f["market"]
                        and s["origin"]==ORIGIN and s["outcome"] in ("WIN","LOSS"),
                        "NATIVE_CALIBRATION_SETTLEMENT_DRIFT")
                settled=as_utc(s["settled_at_utc"])
                observed=as_utc(s["result_observed_at_utc"])
                verified=self.research.host(s["result_host"]["reference"],s["source_sha256"],
                                            earliest=observed,latest=settled)
                require(verified is not None and asdict(verified)==s["result_host"]
                        and observed>=as_utc(fixture.kickoff_utc)+MATURITY
                        and type(s["count"]) is int and s["count"]>=0
                        and outcome(market,s["count"])==s["outcome"],
                        "NATIVE_CALIBRATION_RESULT_HOST_DRIFT")
                require(fixture.match_id not in seen,"NATIVE_CALIBRATION_DUPLICATE_MATCH")
                seen.add(fixture.match_id)
                p=f["probabilities"][model]
                item=(f["freeze_sha256"],{"1":p["p_win"],"X":p["p_push"],"2":p["p_loss"]},
                      "1" if s["outcome"]=="WIN" else "2")
                kickoff=as_utc(fixture.kickoff_utc)
                if kickoff<cutoff and settled<cutoff:
                    train.append(item)
                elif kickoff>=cutoff and as_utc(f["captured_at_utc"])>=cutoff and settled<review:
                    evaluation.append(item)
        base={"research_only":True,"auto_activation":False,"bookmaker_compatibility_proven":False,
              "roi":None,"model_pin":self.research.model_pin,"scope":scope,"field":field,
              "line":line,"model":model,"calibration_cutoff_utc":cutoff_utc,"review_utc":review_utc,
              "train_unique_matches":len(train),"evaluation_unique_matches":len(evaluation)}
        if len(train)<100 or len(evaluation)<50:
            return {**base,"value":None,"reason":"NATIVE_CALIBRATION_INSUFFICIENT_INDEPENDENT_MATCHES"}
        train.sort(); evaluation.sort()
        fit=fit_temperature([x[1] for x in train],[x[2] for x in train],min_rows=100)
        metrics=evaluate_calibrated_holdout([x[1] for x in evaluation],[x[2] for x in evaluation],fit)
        return {**base,"value":{"candidate":fit,"later_review":metrics,
                               "fit_members_sha256":digest([x[0] for x in train]),
                               "evaluation_members_sha256":digest([x[0] for x in evaluation])},
                "reason":None}
