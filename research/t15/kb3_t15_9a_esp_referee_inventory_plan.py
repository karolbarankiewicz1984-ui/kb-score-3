"""T15.9A: read-only ESP native history inventory and phased single-season plan.

Reuses the audited B1/B2/B3a/B3b pilot. Never sends a request, reads a key,
writes private state, fits a model, merges providers or certifies PIT.
"""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
import math
import sqlite3
from urllib.parse import parse_qs, urlencode

import kb3_t15_2b3b_execute as b3

p,a,b1,b0,pilot,c,pre,auto,schema=(b3.p,b3.a,b3.b1,b3.b0,b3.pilot,b3.c,b3.pre,b3.auto,b3.schema)
need=schema.require
sha=p.sha
CID=b1.COMPETITIONS["ESP"]
SEASONS=("2023/2024","2024/2025","2025/2026")
TARGET=SEASONS[-1]
N=380
PER_PAGE=100
PAGES=4
BLOCK=27
CAP=28
FIELDS=a.FIELDS
TABLES=("attempts","receipts","checkpoints")
COV_EP="/v1/coverage/leagues/"+CID

def page_endpoint(sid,page):
    return "/v1/matches?"+urlencode({"competition_id":CID,"season_id":sid,
                        "status":"finished","page":page,"per_page":PER_PAGE})

def read_anchor(db,store):
    directory=store/b3.DIRNAME
    c.verify_private_dir(directory)
    raw,_=c.private_file(directory/"approval.json")
    marker=schema.obj(schema.decode(raw))
    plan=marker["plan"]
    need(marker["approval"]==b3.APPROVAL and marker["approval_sha"]==b3.APPROVAL_SHA
         and marker["plan_sha256"]==sha(plan)==b3.PLAN_SHA,"B3B_APPROVAL_MARKER_DRIFT")
    # Audit already acquired pilot receipts and anchors; no execution. This
    # historical chain covers only earlier in-scope pilots (never ENG TEST).
    out=b3.audit(db,plan,store)
    need(out["status"]=="COMPLETE" and out["attempts"]==17 and len(out["accepted"])==16
         and out["distinct_corrob_referees"]==15 and out["plan_sha256"]==b3.PLAN_SHA
         and out["quota"]["day"]["remaining"]==935 and out["quota"]["minute"]["remaining"]==43,
         "B3B_OWNER_COMPLETION_DRIFT")
    targets=[t for t in plan["targets"] if t["sample"]["scope"]=="ESP"]
    accepted=[v for v in out["accepted"] if v["scope"]=="ESP"]
    need(len(targets)==len(accepted)==3 and {t["sample"]["season"] for t in targets}==set(SEASONS)
         and all(v["referee_agrees"] for v in accepted)
         and {t["sample"]["match_id"] for t in targets}=={v["match_id"] for v in accepted}
         and tuple(sum(t["period_sum_available"][f] for t in targets) for f in FIELDS)==(1,3,3),
         "ESP_B3B_OWNER_PILOT_DRIFT")
    return targets,{"b3b_plan_sha256":b3.PLAN_SHA,"b3b_approval_sha256":b3.APPROVAL_SHA,
                    "pilot_receipts":[dict(target=t,detail_sha256=pilot.plan.raw_sha(db,t["detail_endpoint"]))
                                      for t in targets]}

def coverage(db,targets,now):
    saved=b0.receipt(db,COV_EP)
    need(saved is not None and saved[2]<=now,"ESP_COVERAGE_REQUIRED")
    norm=b1.catalog(saved[0],CID)
    need(norm==saved[1],"ESP_COVERAGE_DRIFT")
    result=norm["historical_seasons"]
    need(set(result)==set(SEASONS) and len({v["id"] for v in result.values()})==3 and
         all(v["finished"]==v["team_stats"]==N for v in result.values()),
         "ESP_COVERAGE_OWNER_COUNTS_DRIFT")
    for t in targets:
        m=t["sample"]
        need(m["competition_id"]==CID and m["season_id"]==result[m["season"]]["id"],
             "ESP_PILOT_CATALOG_DRIFT")
    return result,pilot.plan.raw_sha(db,COV_EP)

def classify_endpoint(ep,sids):
    # Metadata only. A season ID from the pinned catalog binds scope. Never
    # open unscoped bodies, ENG or foreign seasons. Ambiguous scoped metadata
    # stops planning, rather than allowing a potentially duplicate request.
    if not ep.startswith("/v1/matches?"):return None
    q=parse_qs(ep.split("?",1)[1],keep_blank_values=True)
    cs=q.get("competition_id",[]);ss=q.get("season_id",[])
    if CID not in cs and not set(ss)&set(sids):return None
    if len(ss)!=1 or ss[0] not in sids or (cs and cs!=[CID]):
        return ("REVIEW",ss[0] if len(ss)==1 and ss[0] in sids else None,None,None)
    sid=ss[0]
    if (set(q)-{"competition_id","season_id","status","page","per_page"} or
        any(len(v)!=1 for v in q.values()) or q.get("status")!=["finished"]):
        return ("REVIEW",sid,None,None)
    size=q.get("per_page",[""])[0];page=q.get("page",["1"])[0]
    if not size.isascii() or not page.isascii() or not size.isdecimal() or not page.isdecimal():
        return ("REVIEW",sid,None,None)
    per,number=int(size),int(page)
    if not (1<=per<=100 and 1<=number<=math.ceil(N/per)):
        return ("REVIEW",sid,None,None)
    return ("PAGE",sid,per,number)

def endpoint_history(db,ep):
    return tuple(db.execute("SELECT COUNT(*) FROM "+t+" WHERE endpoint=?",(ep,)).fetchone()[0]
                 for t in TABLES)

def scoped_history(db,sids):
    # Scope discovery is metadata only; even unqualified queries are not read
    # unless they identify ESP or one pinned historical ESP season explicitly.
    seen={}
    for tab in TABLES:
        for (ep,) in db.execute("SELECT DISTINCT endpoint FROM "+tab+" WHERE substr(endpoint,1,12)='/v1/matches?'"):
            kind=classify_endpoint(ep,sids)
            if kind is not None:seen[ep]=kind
    return [(ep,kind,endpoint_history(db,ep)) for ep,kind in sorted(seen.items())]

def fixture(row,label,sid,recorded):
    row=schema.obj(row)
    need(row.get("competition_id")==CID and row.get("season_id")==sid,"ESP_FIXTURE_SCOPE_CONFLICT")
    need(isinstance(row.get("status"),str) and row["status"].lower()=="finished","ESP_MATCH_NOT_FINISHED")
    ko=schema.utc(row.get("utc_date"));year=int(label[:4])
    need(datetime(year,7,1,tzinfo=timezone.utc)<=ko<datetime(year+1,7,1,tzinfo=timezone.utc)
         and ko<recorded,"ESP_FIXTURE_CLOCK_CONFLICT")
    teams=[]
    for side in schema.SIDES:
        value=schema.obj(row.get(side+"_team"))
        name=value.get("name")
        tid=schema.native(value.get("id"),"team")
        need(isinstance(name,str) and name.strip() and row.get(side+"_team_id",tid)==tid,
             "ESP_TEAM_IDENTITY_CONFLICT")
        teams.append(tid)
    need(teams[0]!=teams[1],"ESP_SAME_TEAM")
    return dict(id=schema.native(row.get("id"),"match"),season=label,season_id=sid,
                kickoff_utc=schema.stamp(ko.timestamp()),home=teams[0],away=teams[1],
                regulation=schema.regulation_score(row))

def sample_shape(m,size,page):
    return dict(scope="ESP",competition_id=CID,season=m["season"],season_id=m["season_id"],
                match_id=m["id"],kickoff_utc=m["kickoff_utc"],home=m["home"],away=m["away"],
                total_pages=math.ceil(N/size),classification="SOURCE_NATIVE_PROVISIONAL",
                phase_scope="UNVERIFIED",regulation_verified=True)

def normalized_fixture(m):
    return {k:v for k,v in m.items() if k!="season_id"}

def check_live(db,ep,saved,now):
    """Bind accepted live receipt to exact request/checkpoint and clocks."""
    row=db.execute("""SELECT r.origin,r.status,r.observed_utc,r.recorded_utc,r.endpoint,
                      a.endpoint,a.started,r.request_id
                      FROM checkpoints k JOIN receipts r ON r.id=k.receipt_id
                      LEFT JOIN attempts a ON a.id=r.request_id WHERE k.endpoint=?""",(ep,)).fetchone()
    need(row is not None and row[4]==ep and saved[2]<=now,"ESP_RECEIPT_CLOCK_OR_LINK_DRIFT")
    if row[0]=="LIVE_GET":
        need(row[1]==200 and row[5]==ep and row[6] is not None and row[7] is not None and
             row[6]<=schema.utc(row[2]).timestamp()<=schema.utc(row[3]).timestamp(),
             "ESP_LIVE_RECEIPT_REQUEST_DRIFT")
    else:
        need(row[0]=="LEGACY_LOCAL_FILE" and row[2] is None,"ESP_UNREVIEWED_RECEIPT_ORIGIN")
    return row[0]

def list_rows(db,ep,saved,label,sid,size,page,now):
    check_live(db,ep,saved,now)
    payload,norm,recorded,_=saved
    a.x.secure_scope(payload,CID)
    meta=schema.obj(payload.get("meta"))
    need(type(meta.get("current_page",meta.get("page"))) is int and
         meta.get("current_page",meta.get("page"))==page and
         meta.get("total_pages")==math.ceil(N/size) and
         ("per_page" not in meta or meta["per_page"]==size),"ESP_LIST_PAGINATION_DRIFT")
    raw=schema.rows(payload.get("data"))
    need(len(raw)==min(size,N-(page-1)*size),"ESP_LIST_PAGE_COUNT_DRIFT")
    matches=[fixture(x,label,sid,recorded) for x in raw]
    need(len({m["id"] for m in matches})==len(matches),"ESP_LIST_DUPLICATE_ID")
    # B2 pilot normalizes one sample; canonical local collection uses
    # fixtures/ids. Refuse unknown normalized schemas, never infer coverage.
    if size==1 and page==1 and norm==sample_shape(matches[0],size,page):
        pass
    else:
        need(isinstance(norm,dict) and norm.get("ids")==sorted(m["id"] for m in matches)
             and norm.get("fixtures")==[normalized_fixture(m) for m in matches],
             "ESP_LIST_NORMALIZED_DRIFT")
    return list(zip(matches,raw))

def list_inventory(db,label,meta,history,pilot_target,now):
    sid=meta["id"]
    matches={};refs=defaultdict(set);shapes=defaultdict(set);phases=defaultdict(list)
    sizes=defaultdict(dict);pins=[];review=[];blocked=set();scoped=[]
    for ep,(kind,s,per,page),counts in history:
        if s not in (sid,None):continue
        scoped.append([ep,kind,s,per,page,list(counts)])
        if kind=="REVIEW":
            review.append(ep)
            continue
        if not counts[2]:
            if per==PER_PAGE:blocked.add(page)
            # Other page sizes with no verified result are not implicitly retried.
            # An ambiguous failed *full* collection is held for explicit review.
            elif per!=1:review.append(ep)
            continue
        need(counts[2]==1,"ESP_LIST_CHECKPOINT_DUPLICATE")
        saved=b0.receipt(db,ep)
        need(saved is not None,"ESP_LIST_CHECKPOINT_DRIFT")
        entries=list_rows(db,ep,saved,label,sid,per,page,now)
        ids={m["id"] for m,row in entries}
        if page in sizes[per]:
            need(sizes[per][page]==ids,"ESP_EQUIVALENT_PAGE_CONFLICT")
        else:
            need(not any(ids&other for other in sizes[per].values()),"ESP_CROSS_PAGE_DUPLICATE")
            sizes[per][page]=ids
        digest=pilot.plan.raw_sha(db,ep)
        pins.append([ep,digest])
        for m,row in entries:
            mid=m["id"]
            need(matches.get(mid,m)==m,"ESP_LIST_FIXTURE_CONFLICT")
            matches[mid]=m
            shape,rid=a.referee_shape(row)
            shapes[mid].add(shape)
            if rid is not None and mature(saved,m,now):refs[mid].add(rid)
            phases[mid].append({k:row[k] for k in p.phase_fields(row)})
    need(len(matches)<=N,"ESP_LIST_EXCEEDS_DECLARED_TOTAL")
    need(pilot_target["sample"]["match_id"] in matches
         and [pilot_target["list_endpoint"],pilot_target["list_sha256"]] in pins,
         "ESP_B2_PILOT_LIST_NOT_REUSED")
    complete=any(len(pages)==math.ceil(N/per) and
                 len(set().union(*pages.values()))==N for per,pages in sizes.items())
    if complete:need(len(matches)==N,"ESP_COMPLETE_LIST_MEMBERSHIP_DRIFT")
    missing_pages=[i for i in range(1,PAGES+1) if i not in sizes[PER_PAGE] and i not in blocked]
    return dict(matches=matches,refs=refs,shapes=shapes,phases=phases,
                pins=pins,scoped_history=scoped,canonical_pages=len(sizes[PER_PAGE]),
                complete=complete,missing_pages=missing_pages,blocked_pages=sorted(blocked),
                review=review,other_page_sizes=sorted(k for k in sizes if k!=PER_PAGE))

def mature(saved,m,now):
    ko=schema.utc(m["kickoff_utc"])+timedelta(hours=3)
    return ko<=saved[2]<=now and (saved[3] is None or ko<=schema.utc(saved[3])<=saved[2])

def phase_conflict(items):
    values=defaultdict(set)
    for row in items:
        for k,v in row.items():values[k].add(pilot.plan.canonical(v))
    return any(len(v)>1 for v in values.values())

def inspect(db,m,inv,pilot_target,now):
    ep="/v1/matches/"+m["id"];st=ep+"/stats"
    s=b0.receipt(db,st);d=b0.receipt(db,ep)
    sh=endpoint_history(db,st);dh=endpoint_history(db,ep)
    need((s is not None)==bool(sh[2]) and (d is not None)==bool(dh[2]),
         "ESP_SUBRESOURCE_CHECKPOINT_DRIFT")
    ridset=set(inv["refs"][m["id"]]);shapes=set(inv["shapes"][m["id"]])
    fields={f:False for f in FIELDS};stats_ok=False
    pilot_row=m["id"]==pilot_target["sample"]["match_id"]
    ph=list(inv["phases"][m["id"]])
    if s is not None:
        origin=check_live(db,st,s,now)
        sample=sample_shape(m,1,1)
        target={"sample":sample,"list_sha256":pilot_target["list_sha256"] if pilot_row else
                next(x[1] for x in inv["pins"]),"list_referee_shape":"ID" if ridset else "MISSING"}
        summary=a.stats_summary(s[0],target,require_echo=origin!="LIVE_GET")
        if pilot_row:
            need(pilot.plan.raw_sha(db,st)==pilot_target["stats_sha256"] and
                 summary==s[1] and summary["period_sum_available"]==pilot_target["period_sum_available"],
                 "ESP_PILOT_STATS_DRIFT")
        else:
            need(s[1]==schema.stats(schema.obj(s[0]["data"])),"ESP_STATS_NORMALIZED_DRIFT")
        stats_ok=mature(s,m,now)
        if stats_ok:fields=summary["period_sum_available"]
    detail_ok=False
    if d is not None:
        check_live(db,ep,d,now)
        a.x.secure_scope(d[0],CID)
        item=schema.obj(d[0]["data"])
        need(fixture(item,m["season"],m["season_id"],d[2])==m,"ESP_DETAIL_FIXTURE_DRIFT")
        if not pilot_row:
            need(d[1]=={"fixture":normalized_fixture(m)},"ESP_DETAIL_NORMALIZED_DRIFT")
        shape,rid=a.referee_shape(item)
        shapes.add(shape)
        if rid is not None:ridset.add(rid)
        ph.append({k:item[k] for k in p.phase_fields(item)})
        detail_ok=mature(d,m,now)
    conflict=len(ridset)>1
    phase_bad=phase_conflict(ph)
    # List refs come from finished historic receipts; do not treat as
    # before-kickoff assignments. A detail with invalid clock is not usable
    # even if it supplies an otherwise plausible ID.
    rid=next(iter(ridset)) if len(ridset)==1 and not phase_bad and (d is None or detail_ok) else None
    if pilot_row:
        need(s is not None and d is not None and stats_ok and detail_ok and not conflict,
             "ESP_PILOT_PAIR_DRIFT")
    stats_eligible=s is None and not any(sh) and not conflict and not phase_bad and (
        rid is not None or (d is None and not any(dh)))
    detail_eligible=d is None and not any(dh) and rid is None and not conflict and not phase_bad and any(fields.values())
    return dict(fixture=m,stats_endpoint=st,detail_endpoint=ep,
        stats_history=list(sh),detail_history=list(dh),stats_cached=s is not None,detail_cached=d is not None,
        stats_ok=stats_ok,detail_ok=detail_ok,ref_id=rid,ref_conflict=conflict,phase_conflict=phase_bad,
        shapes=sorted(shapes),fields=fields,stats_eligible=stats_eligible,detail_eligible=detail_eligible,
        stats_sha=pilot.plan.raw_sha(db,st) if s else None,
        detail_sha=pilot.plan.raw_sha(db,ep) if d else None)

def support(rows,field):
    per=Counter(v["ref_id"] for v in rows if v["ref_id"] and v["fields"][field])
    return (sum(per.values()),len(per),*(sum(n>=k for n in per.values()) for k in (2,5,10,20)))

def choose_stage(inv,rows,meta):
    # First prove the whole fixture membership for a fixed season. Existing
    # per_page=1 pilot is reused; canonical pages are a different collection.
    # No guessed match IDs, no stats/details planned from missing list pages.
    if inv["review"] or inv["blocked_pages"]:
        return "LIST_HISTORY_REVIEW_REQUIRED",[],[]
    if not inv["complete"]:
        return "CANONICAL_LISTS",[
            dict(endpoint=page_endpoint(meta["id"],i),page=i,per_page=PER_PAGE)
            for i in inv["missing_pages"]],[]
    need(len(rows)==N,"ESP_COMPLETE_SEASON_COUNTS_DRIFT")
    block=sorted(rows,key=lambda v:(v["fixture"]["kickoff_utc"],v["fixture"]["id"]))[:BLOCK]
    # One phase only. Missing previously attempted endpoints stay excluded.
    stats=[dict(endpoint=v["stats_endpoint"],fixture=v["fixture"])
           for v in block if v["stats_eligible"]]
    detail=[dict(endpoint=v["detail_endpoint"],fixture=v["fixture"],stats_sha=v["stats_sha"],
                 fields=v["fields"]) for v in block if v["detail_eligible"]]
    if stats:return "PILOT_STATS",stats,block
    if detail:return "PILOT_DETAILS",detail,block
    return "PILOT_REVIEW_NO_NEW_HTTP",[],block

def make_plan(db,store,now):
    targets,anchor=read_anchor(db,store)
    meta,covsha=coverage(db,targets,now)
    pil={t["sample"]["season"]:t for t in targets}
    history=scoped_history(db,{v["id"] for v in meta.values()})
    by={};invs={};all_ids=set()
    for season in SEASONS:
        inv=list_inventory(db,season,meta[season],history,pil[season],now)
        need(not all_ids&set(inv["matches"]),"ESP_CROSS_SEASON_MATCH_ID_CONFLICT")
        all_ids.update(inv["matches"])
        invs[season]=inv
        by[season]=[inspect(db,m,inv,pil[season],now) for _,m in sorted(inv["matches"].items())]
    stage,requests,block=choose_stage(invs[TARGET],by[TARGET],meta[TARGET])
    endpoints=[v["endpoint"] for v in requests]
    need(len(set(endpoints))==len(endpoints) and all(not any(endpoint_history(db,ep)) for ep in endpoints),
         "ESP_ALREADY_ATTEMPTED_OR_DUPLICATE")
    cap=len(endpoints)+bool(endpoints)
    need(cap<=CAP and (stage!="CANONICAL_LISTS" or cap<=PAGES+1),"ESP_PLAN_CAP")
    # All global unresolved history is kept unchanged; this planner does not
    # interpret prior POL approvals as authorization for ESP. Separate exact
    # shared-history review and fresh quota required before any executor.
    state=pre.preflight(db,now)
    bad=auto.unresolved_attempts(db);probes=auto.unresolved_probes(db)
    ok=(state["POL_LOCAL_ACCOUNT_BINDING_PRESENT"] and
        state["POL_LOCAL_PENDING_ATTEMPTS"]==state["POL_LOCAL_PENDING_PROBES"]==0 and
        state["POL_LOCAL_LATEST_ATTEMPT_HTTP"]==state["POL_LOCAL_LATEST_PROBE_HTTP"]==200 and
        state["POL_LOCAL_UTC_DAY_CAP"]==800 and state["POL_LOCAL_ROLLING_MINUTE_CAP"]==30 and
        state["POL_LOCAL_UTC_DAY_RESERVATIONS"]+cap<=800 and
        state["POL_LOCAL_ROLLING_MINUTE_RESERVATIONS"]+cap<=30)
    ordinary=not bad and not probes
    plan=dict(schema="kb3.t15.9a.esp.native-inventory-plan.v1",scope="ESP",source="SOCCER_DATA_NATIVE",
              season=TARGET,coverage_sha256=covsha,anchor=anchor,meta=meta,
              list_inventory_sha256=sha({s:{k:v for k,v in inv.items() if k not in ("matches","refs","shapes","phases")}
                                         for s,inv in invs.items()}),
              inspected_rows_sha256=sha(by),stage=stage,requests=requests,
              block_ids=[v["fixture"]["id"] for v in block],max_http_attempts=cap,
              quota_probe_count=int(bool(requests)),shared_unresolved_history_sha256=sha([bad,probes]),
              ordinary_guard_ok=ordinary,no_retry=True,no_provider_calls_authorized=True,
              pit_certified=False,phase_certified=False)
    return by,invs,plan,state,ok,ordinary,len(bad),len(probes)

def report(by,invs,plan,state,ok,ordinary,bad,probes):
    print("T15_9A_SCOPE ESP SOCCER_DATA_NATIVE HISTORICAL_ONLY TARGET_2025_2026")
    print("T15_9A_B1_B2_B3A_B3B_PINNED_PILOT_VERIFIED True")
    print("T15_9A_SEASON DECLARED_FINISHED DECLARED_STATS VERIFIED_FIXTURES FULL_LIST CANONICAL_PAGES PAGE_TOTAL PRIOR_BLOCKED_PAGES AMBIGUOUS_LISTS STATS_CACHED STATS_MATURE DETAIL_CACHED DETAIL_MATURE REF_ID REF_CONFLICT PHASE_METADATA_CONFLICT DISTINCT_REF")
    for s,rows in by.items():
        i=invs[s]
        print(s,N,N,len(rows),i["complete"],i["canonical_pages"],PAGES,len(i["blocked_pages"]),
              len(i["review"]),sum(v["stats_cached"] for v in rows),sum(v["stats_ok"] for v in rows),
              sum(v["detail_cached"] for v in rows),sum(v["detail_ok"] for v in rows),
              sum(v["ref_id"] is not None for v in rows),sum(v["ref_conflict"] for v in rows),
              sum(v["phase_conflict"] for v in rows),len({v["ref_id"] for v in rows if v["ref_id"]}))
    print("T15_9A_FIELD_SUPPORT SEASON FIELD EXACT_STATS REF_PAIRS DISTINCT AT_LEAST2 AT_LEAST5 AT_LEAST10 AT_LEAST20")
    for s,rows in [*by.items(),("TOTAL",[v for group in by.values() for v in group])]:
        for f in FIELDS:print(s,f,sum(v["fields"][f] for v in rows),*support(rows,f))
    print("T15_9A_STAGE",plan["stage"])
    print("T15_9A_PILOT_BLOCK_COUNT",len(plan["block_ids"]))
    print("T15_9A_PROPOSED_LIST_PAGES",*(r["page"] for r in plan["requests"] if "page" in r))
    print("T15_9A_PROPOSED_DATA_GETS",len(plan["requests"]))
    print("T15_9A_PROPOSED_QUOTA_PROBES",plan["quota_probe_count"])
    print("T15_9A_PROPOSED_HTTP_CAP",plan["max_http_attempts"])
    print("T15_9A_PLAN_SHA256",sha(plan))
    for k in ("POL_LOCAL_ACCOUNT_BINDING_PRESENT","POL_LOCAL_PENDING_ATTEMPTS","POL_LOCAL_PENDING_PROBES",
              "POL_LOCAL_UTC_DAY_CAP","POL_LOCAL_ROLLING_MINUTE_CAP","POL_LOCAL_UTC_DAY_RESERVATIONS",
              "POL_LOCAL_ROLLING_MINUTE_RESERVATIONS","POL_LOCAL_LATEST_ATTEMPT_HTTP","POL_LOCAL_LATEST_PROBE_HTTP"):
        print(k,state[k])
    print("T15_9A_SHARED_UNRESOLVED_ATTEMPTS_PROBES",bad,probes)
    print("T15_9A_LOCAL_NUMERIC_GUARDS_OK",bool(ok))
    print("T15_9A_ORDINARY_HISTORY_GUARD_OK",ordinary)
    print("T15_9A_PROVIDER_REMAINING UNKNOWN_NO_FRESH_PROBE")
    print("T15_9A_AUTHORIZED_HTTP 0")
    print("T15_9A_PREMATCH_ASSIGNMENT_CERTIFIED 0 PHASE_CERTIFIED 0 CROSS_PROVIDER_CERTIFIED 0")
    status=("PLAN_BLOCKED_LIST_HISTORY_REVIEW" if plan["stage"]=="LIST_HISTORY_REVIEW_REQUIRED"
            else "PLAN_WAIT_SHARED_HISTORY_AND_SEPARATE_APPROVAL" if plan["requests"] and (not ordinary or not ok)
            else "PLAN_READY_FOR_SEPARATE_APPROVAL" if plan["requests"] else "NO_NEW_HTTP_PROPOSED_REVIEW")
    print("T15_9A_STATUS",status)
    print("T15_9A_READ_ONLY_PASS NO_PROVIDER_CALLS NO_PRIVATE_WRITES NO_RETRY NO_TRAINING NO_PIT_CERTIFICATION NO_PRODUCTION_CHANGES")

def read(store,now):
    c.verify_private_dir(store)
    path=store/"history.sqlite"
    pilot.secure_db_file(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON");db.execute("BEGIN")
        return make_plan(db,store,now)

def main():
    try:
        report(*read(Path.home()/"KB3/private/soccer-data",datetime.now(timezone.utc)))
    except (schema.Stop,pre.Stop,OSError,sqlite3.Error,ValueError,TypeError,KeyError,ArithmeticError) as exc:
        # Fixed codes only; never print raw rows/IDs or authorization secrets.
        print("T15_9A_STOP",str(exc) if isinstance(exc,(schema.Stop,pre.Stop)) else type(exc).__name__)
        raise SystemExit(1) from None

if __name__=="__main__":main()
