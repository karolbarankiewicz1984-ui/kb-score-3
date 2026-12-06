"""Local-only team map and settlement coverage diagnostic from cached Step17 receipts.
No network, no changes to native-cycle, no private data printed.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone, timedelta
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile

from scripts.kb3_owner_native_panel import project
from scripts.kb3_owner_ui_bundle import private_path
from src.kb3_pit_ledger import as_utc

SCOPES={"BEL","ESP","FRA","GER","ITA","NED","POL","TUR"}
MEMBER=re.compile(r"(?:^|/)step17_native_xg_eight/(\d{4}-\d{2}-\d{2})/XG_SOURCE\.enc$")
HEX=re.compile(r"[a-f0-9]{64}")

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def extract(receipts, host, names, fixtures, stats):
    for rec in receipts:
        require(as_utc(rec["completed_at_utc"])<=host,"SOURCE_AFTER_HOST")
        p=rec["resource"].split(":")
        if len(p)==5 and p[:3]==["pitchapi","step17xg","fixtures"] and p[3] in SCOPES and p[4] in ("2025/2026","2026/2027"):
            league=p[3]
            for m in rec["payload"]["matches"]:
                sides=[m["home_team"],m["away_team"]]
                ids=[t["id"] for t in sides]
                if not all(isinstance(t,str) and t for t in ids):
                    continue
                identity=(league,m["id"],*ids,as_utc(m["time_utc"]))
                if m["status"]=="finished":
                    fixtures.add(identity)
                for t in sides:
                    name=t.get("name")
                    if isinstance(name,str) and 0<len(name.strip())<=150:
                        names[(league,t["id"])].add(name.strip())
        elif len(p)==4 and p[:3]==["pitchapi","step17xg","stats"]:
            stats.add(p[3])

def build(state,key,dest):
    from src.kb3_pitch_uefa_evidence import restore
    state,key,dest=map(private_path,(state,key,dest))
    require(not dest.is_relative_to(state) and dest!=key,
            "TEAM_OUTPUT_MUST_BE_SEPARATE")
    require(dest.name=="team-map.json","TEAM_OUTPUT_NAME")
    snap=json.loads(project(state))
    r=json.loads((state/"latest-report.json").read_bytes())
    require(r["as_of"]==snap["as_of"],"SNAPSHOT_CHANGED_RETRY")
    aid=r["source_artifact_id"]
    require(type(aid) is int and aid>0,"SOURCE_ARTIFACT_ID_INVALID")
    cache=state/"source-cache"
    meta=json.loads((cache/(str(aid)+".json")).read_bytes())
    require(meta["artifact_id"]==aid and meta["host_created_at_utc"]==r["source_host_utc"]
            and HEX.fullmatch(meta["artifact_sha256"]),"SOURCE_CACHE_IDENTITY_DRIFT")
    path=cache/(str(aid)+".zip")
    require(path.stat().st_size<=256*1024*1024,"SOURCE_CACHE_OVERSIZED")
    raw=path.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==meta["artifact_sha256"],"SOURCE_CACHE_DIGEST_DRIFT")
    names=defaultdict(set)
    finished=set()
    stats=set()
    # Read only latest cached archive; limit days to those the current cycle considered.
    pending_days=[as_utc(x["kickoff"]).date() for x in snap["rows"] if x["outcome"] is None]
    start=min([as_utc(r["as_of"]).date()-timedelta(days=7),*pending_days]).isoformat()
    host=as_utc(meta["host_created_at_utc"])
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members=z.namelist()
        require(len(members)==len(set(members)),"SOURCE_ZIP_DUPLICATE_MEMBERS")
        selected=sorted((m.group(1),n) for n in members if (m:=MEMBER.search(n)) and m.group(1)>=start)
        require(bool(selected) and len({d for d,_ in selected})==len(selected),"SOURCE_DAYS_INVALID")
        for day,n in selected:
            manifest=n.removesuffix(".enc")+".manifest.json"
            require(manifest in members and 0<z.getinfo(n).file_size<=80*1024*1024 and 0<z.getinfo(manifest).file_size<=1024*1024,"SOURCE_MEMBER_INVALID")
            with tempfile.TemporaryDirectory() as td:
                p=Path(td)/"source.enc";q=Path(td)/"source.manifest.json"
                p.write_bytes(z.read(n));q.write_bytes(z.read(manifest))
                receipts=restore(p,q,key,include_receipts=True)["receipts"]
                # Count only finished identities with a stats receipt in the same capture.
                f=set();s=set()
                extract(receipts,host,names,f,s)
                finished.update(f)
                stats.update(x for x in f if x[1] in s)
    rows=[{"league":l,"id":i,"name":next(iter(v))} for (l,i),v in sorted(names.items()) if len(v)==1]
    mapping={(x["league"],x["id"]) for x in rows}
    wanted={(x["league"],x[k]) for x in snap["rows"] for k in ("home","away")}
    now=datetime.now(timezone.utc)
    mature={(x["league"],x["fixture"],x["home"],x["away"],as_utc(x["kickoff"])) for x in snap["rows"] if x["outcome"] is None and as_utc(x["kickoff"])+timedelta(hours=3)<=now}
    report={"schema":"kb3-owner-team-map-v1","source":"LOCAL_VERIFIED_STEP17_RECEIPTS_CACHE:"+str(aid),"teams":rows}
    # Output is an optional presentation map, not a model artifact.
    dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,tmp=tempfile.mkstemp(prefix=".team-map-",dir=dest.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(report,f,ensure_ascii=False,allow_nan=False)
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return {"source_host_utc":r["source_host_utc"],"artifact_id":aid,"names":len(rows),
            "conflicting_names_excluded":sum(len(v)>1 for v in names.values()),
            "ledger_teams":len(wanted),"ledger_teams_named":len(wanted&mapping),
            "mature_pending_matches":len(mature),"finished_in_cache":len(mature&finished),
            "with_stats_receipt":len(mature&stats),"provider_api_calls":0}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state",required=True,type=Path)
    p.add_argument("--key",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    os.umask(0o077)
    print(json.dumps(build(a.state,a.key,a.out),ensure_ascii=False))

if __name__=="__main__":
    main()
