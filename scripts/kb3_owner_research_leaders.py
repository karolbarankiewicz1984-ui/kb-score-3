"""T16.10: display existing original research freezes, not a model or writer.
Local owner trust boundary: read saved proof cache and exact host archive bytes.
No network, secrets, outcome scoring, training, or production nomination.
"""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import fcntl
import io
import json
import math
import re
import sqlite3
import zipfile

from scripts.kb3_owner_ui_bundle import private_path
from src.kb3_pit_ledger import as_utc, canonical, hexdigest

R13_PIN = "4d2d8cbd932591b21059e48af3301858ca3a75d9bdf6ce822306dc17387319d8"
R13_CODE = "b2445f21a5bdbf63a5b24a5b0751ebe84bb0d5d1"
R13_ORIGIN = "PITCHAPI_MULTILEAGUE_R13_SHADOW"
LEADERS = {
    ("ESP","fouls","24.5"): "poisson_last15",
    ("ESP","total_shots","24.5"): "poisson_last15",
    ("ESP","ShotsOnTarget","8.5"): "poisson_last15",
    ("GER","fouls","24.5"): "negative_binomial_last15",
    ("GER","total_shots","24.5"): "poisson_last15",
    ("FRA","fouls","24.5"): "poisson_last15",
    ("FRA","corners","9.5"): "negative_binomial_last5",
    ("ITA","fouls","24.5"): "poisson_last15",
}
SCOPES = frozenset("BEL ESP FRA GER ITA NED POL TUR".split())
M0 = "M0_ELO_POISSON_RESEARCH_720TRAIN_V1"
CAT = "KB3_STEP17_CATBOOST_M1R_BASE_TRAIN720_NOXG_V1"
M0_PIN = "55310f0e1dd3842e6d876069ef21b1380901b3a6cc6884cf6ec6ea351a5812d1"
M0_MANIFEST = "add298d85ec2957f657bf6a6765cc093b284119bb2f45e001278bfd0c90da8bb"
CAT_PIN = "07af285ff9dd45fa13dd54fd5e805270aff469434955cce998b601875f8fdab8"
REVIEW = as_utc("2026-11-23T02:47:33.184434Z")
MAX_FILE = 2*1024*1024


def need(ok):
    if not ok:
        raise ValueError("LEADER_EVIDENCE_INCONSISTENT")


def digest(value):
    return hexdigest(canonical(value))


def without(obj,key):
    return {k:v for k,v in obj.items() if k!=key}


def bounded(root,path,limit=MAX_FILE):
    p=private_path(root/path)
    need(p.is_relative_to(root))
    with p.open("rb") as f:
        raw=f.read(limit+1)
    need(len(raw)<=limit)
    return raw


def unique_object(items):
    result={}
    for k,v in items:
        need(k not in result)
        result[k]=v
    return result


def decode(raw):
    return json.loads(raw,object_pairs_hook=unique_object,
                      parse_constant=lambda _: need(False))


def probability(p,labels):
    need(isinstance(p,dict) and set(p)==set(labels)
         and all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=1 for v in p.values())
         and abs(math.fsum(p.values())-1)<=1e-9)
    return {k:p[k] for k in labels}


def identity(league,fixture,home,away,kick):
    need(league in SCOPES and all(isinstance(v,str) and 0<len(v)<=180 for v in (fixture,home,away))
         and home!=away)
    return {"league":league,"fixture":fixture,"home":home,"away":away,
            "kickoff":as_utc(kick).isoformat()}


def host_proof(root,proof,pin,archives):
    ref=proof["reference"]
    m=re.fullmatch(r"github-native-commitment:([1-9][0-9]*):([0-9a-f]{64})",ref)
    need(m and m[2]==pin==proof["payload_sha256"])
    saved=decode(bounded(root,Path("proofs")/(digest(ref)+".json")))
    need(saved["proof"]==proof and saved["sha256"]==digest(proof))
    aid=int(m[1])
    if aid not in archives:
        raw=bounded(root,Path("host-archives")/f"{aid}.zip")
        meta=decode(bounded(root,Path("host-archives")/f"{aid}.json"))
        need(meta["artifact_id"]==aid and meta["artifact_sha256"]==hexdigest(raw))
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            need(z.namelist()==["commitments.json"] and z.getinfo("commitments.json").file_size<=MAX_FILE)
            pins=decode(z.read("commitments.json"))
        need(isinstance(pins,list) and all(isinstance(v,str) and re.fullmatch("[a-f0-9]{64}",v) for v in pins))
        archives[aid]=(meta,pins)
    meta,pins=archives[aid]
    need(pin in pins and as_utc(meta["host_created_at_utc"])==as_utc(proof["created_at_utc"]))
    return as_utc(proof["created_at_utc"])


def r13_rows(state,at):
    root=private_path(state)
    lock_path=private_path(root/"lock")
    need(lock_path.is_relative_to(root))
    with lock_path.open("rb") as lock:
        fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
        manifest=decode(bounded(root,Path("protocol.json")))
        need(digest(manifest)==R13_PIN and manifest["code_sha"]==R13_CODE
             and manifest["origin"]==R13_ORIGIN and manifest["research_only"] is True)
        start,end=map(as_utc,(manifest["start_utc"],manifest["end_utc"]))
        archives={}
        rows=[]
        files=sorted((root/"frozen").glob("*.json"))
        need(len(files)<=20000)
        for f in files:
            obj=decode(bounded(root,Path("frozen")/f.name))
            b=obj["snapshot"]; pin=obj["snapshot_sha256"]
            x,m=b["fixture"],b["market"]
            ident=identity(x["scope"],x["match_id"],x["home_id"],x["away_id"],x["kickoff_utc"])
            k=(ident["league"],m["target"],m["line"])
            candidate=LEADERS.get(k)
            need(candidate is not None and b["schema"]=="kb3-r13-shadow-freeze-v1"
                 and b["research_only"] is True and b["odds"] is None and b["code_sha"]==R13_CODE
                 and pin==digest(b) and f.stem==digest([x["scope"],x["match_id"],m["target"]]))
            fit=manifest["train"][x["scope"]][m["target"]]
            need(fit["candidate"]==candidate and fit["line"]==k[2]
                 and b["train_ids_sha256"]==fit["train_ids_sha256"]
                 and m=={"operator":R13_ORIGIN,"market_version":R13_PIN,"market_id":k[1],
                         "target":k[1],"side":"total","line":k[2],"selection":"OVER",
                         "period":"NATIVE_ALL_TWO_HALVES"})
            protocol_host=host_proof(root,b["protocol_host"],R13_PIN,archives)
            host=host_proof(root,obj["host"],pin,archives)
            captured,source,kick=map(as_utc,(b["captured_at_utc"],b["source_as_of_utc"],x["kickoff_utc"]))
            need(protocol_host<start<=source<=captured<=host<=at
                 and host<kick-timedelta(hours=2) and start<=kick<end)
            p=probability(b["probabilities"][candidate],("p_win","p_loss","p_push"))
            need(p["p_push"]==0 and set(b["probabilities"])=={candidate,*fit["controls"]})
            # Read only actual persisted settlement existence and identity. No score extraction.
            settled=False
            try:
                saved=decode(bounded(root,Path("settled")/f.name))
            except FileNotFoundError:
                pass
            else:
                body=saved["body"]
                need(saved["sha256"]==digest(body) and body["schema"]=="kb3-r13-shadow-settlement-v1"
                     and body["snapshot_sha256"]==pin and body["protocol_sha256"]==R13_PIN
                     and body["fixture"]==x and body["market"]==m and body["research_only"] is True
                     and kick+timedelta(hours=3)<=as_utc(body["settled_at_utc"])<=at)
                settled=True
            rows.append({**ident,"market":k[1],"line":k[2],"model":candidate,
                         "probabilities":p,"freeze_sha256":pin,"host_at":host.isoformat(),
                         "generated_at":captured.isoformat(),"settled":settled})
        return rows


def cat_rows(path,at):
    # This is an immutable archive copy, not the live writable producer DB.
    p=private_path(path)
    if not p.exists(): raise FileNotFoundError(p)
    need(p.is_file() and not p.with_name(p.name+"-wal").exists())
    with closing(sqlite3.connect(p.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        need(db.execute("PRAGMA quick_check").fetchall()[0][0]=="ok")
        # Membership metadata only: exclude original FIT and protected HOLDOUT before row reads.
        fit_rows=db.execute("SELECT payload_json FROM m0720_calibrators").fetchall()
        hold_rows=db.execute("SELECT payload_json FROM m0720_holdout_reviews").fetchall()
        need(len(fit_rows)==len(hold_rows)==1)
        fit,hold=decode(fit_rows[0][0]),decode(hold_rows[0][0])
        need(digest(fit)=="cb9f836130bd08241f9aa41c06438278d72320df0e6be55ea8eb570c77fee6c2"
             and digest(hold)=="1848541813f14d0c8bf1064d61c37f3d01ae9af6c7cf0b6402e39a4c11544e55")
        protected=set(fit["training_forecast_ids"])|set(hold["holdout_forecast_ids"])
        need(len(protected)==150)
        # No settlement labels. Scope guard before reading rows.
        # Only later original captures (strict post-review), never older candidates.
        ids=db.execute("""SELECT f.id,f.captured_at_utc,f.kickoff_utc
            FROM forecasts f JOIN step17_frozen_challengers c ON c.source_m0_forecast_sha256=f.id
            JOIN step17_challenger_host_proofs cp ON cp.challenger_sha256=c.challenger_sha256
            JOIN m0720_github_push_proofs pp ON pp.forecast_id=f.id
            WHERE f.model=? AND c.engine='CATBOOST_NO_XG' ORDER BY f.id""",(M0,)).fetchall()
        keep=[r["id"] for r in ids if r["id"] not in protected and as_utc(r["captured_at_utc"])>REVIEW and as_utc(r["kickoff_utc"])>REVIEW]
        need(len(keep)==len(set(keep))<=20000)
        rows=[]; seen=set()
        for fid in keep:
            f=dict(db.execute("SELECT * FROM forecasts WHERE id=?",(fid,)).fetchone())
            c=dict(db.execute("SELECT * FROM step17_frozen_challengers WHERE source_m0_forecast_sha256=? AND engine='CATBOOST_NO_XG'",(fid,)).fetchone())
            pp=dict(db.execute("SELECT * FROM m0720_github_push_proofs WHERE forecast_id=?",(fid,)).fetchone())
            cp=dict(db.execute("SELECT * FROM step17_challenger_host_proofs WHERE challenger_sha256=?",(c["challenger_sha256"],)).fetchone())
            a,b=decode(f["payload_json"]),decode(c["payload_json"])
            ident=identity(a["league_country"],a["provider_match_id"],a["home_team_id"],a["away_team_id"],a["kickoff_utc"])
            need(fid==a["forecast_sha256"]==digest(without(a,"forecast_sha256"))
                 and a["params_sha256"]==M0_PIN and a["manifest_sha256"]==M0_MANIFEST
                 and a["model_version"]==f["model"]==M0 and a["phase"]=="EARLY"
                 and (f["league"],f["native_match_id"],f["kickoff_utc"],f["captured_at_utc"])==
                 (a["league_country"],a["provider_match_id"],a["kickoff_utc"],a["generated_at_utc"]))
            need(c["challenger_sha256"]==b["challenger_sha256"]==digest(without(b,"challenger_sha256"))
                 and c["model_version"]==b["model_version"]==CAT and c["model_bytes_sha256"]==b["model_bytes_sha256"]==CAT_PIN
                 and b["source_m0_forecast_sha256"]==fid and b["engine"]=="CATBOOST_NO_XG"
                 and b["target_result_used"] is b["production_approved"] is False
                 and b["feature_sha256"]==a["feature_sha256"] and b["source_chain_sha256"]==a["source_chain_sha256"]
                 and (b["league_country"],b["provider_match_id"],b["kickoff_utc"],b["frozen_at_utc"],b["phase"],b["horizon"])==
                 (a["league_country"],a["provider_match_id"],a["kickoff_utc"],a["generated_at_utc"],"EARLY","EARLY_90MIN_OR_MORE"))
            need(pp["proof_id"]==digest(without(pp,"proof_id")) and pp["forecast_id"]==pp["original_forecast_sha256"]==fid
                 and pp["source"]=="GITHUB_SERVER_ACTIONS_ARTIFACT_PLUS_EXACT_DB_BYTES"
                 and cp["proof_sha256"]==digest(without(cp,"proof_sha256"))
                 and cp["challenger_sha256"]==c["challenger_sha256"] and cp["source_m0_forecast_sha256"]==fid
                 and cp["model_version"]==CAT and cp["attestation_source"]=="GITHUB_HOST_ARTIFACT_ARCHIVED_EXACT_ORIGINAL_CHALLENGER_SQLITE"
                 and pp["github_event_id"]=="actions-artifact:"+cp["github_artifact_id"])
            captured,host,kick=map(as_utc,(a["generated_at_utc"],pp["github_server_event_utc"],a["kickoff_utc"]))
            need(REVIEW<captured<=host==as_utc(cp["github_server_artifact_created_utc"])<=kick-timedelta(minutes=90)
                 and host<=as_utc(cp["audited_at_utc"])<=at and host<=as_utc(pp["audit_utc"])<=at)
            key=(ident["league"],ident["fixture"])
            need(key not in seen);seen.add(key)
            rows.append({**ident,"market":"1X2_90MIN","model":"CATBOOST_NO_XG","p_1x2":probability(b["p_1x2"],("1","X","2")),
                         "m0_p_1x2":probability(a["p_1x2"],("1","X","2")),"freeze_sha256":b["challenger_sha256"],
                         "host_at":host.isoformat(),"generated_at":captured.isoformat()})
        return rows


def collect(r13=None,step17=None,*,at=None):
    at=at or datetime.now(timezone.utc)
    out={"schema":"kb3-owner-research-leaders-v1","research_only":True,"production_approved":False,
         "as_of":at.isoformat(),"r13":[],"catboost":[],"status":{}}
    for key,path,fn in (("r13",r13,r13_rows),("catboost",step17,cat_rows)):
        if path is None:
            out["status"][key]="NOT_CONFIGURED"
            continue
        try:
            out[key]=fn(path,at)
            out["status"][key]="VERIFIED_LOCAL" if out[key] else "NO_VERIFIED_FORECASTS"
        except BlockingIOError:
            out["status"][key]="BUSY_RETRY"
        except FileNotFoundError:
            out["status"][key]="SOURCE_MISSING"
        except (OSError,ValueError,TypeError,KeyError,IndexError,sqlite3.Error,zipfile.BadZipFile):
            out["status"][key]="UNVERIFIED"
    return out
