"""T16.4 prospective metadata-only reservation *proposal* and overlap guard.

This is an isolated research tool, not a change to any existing consumer.
It cannot certify independence or authorise a fit; activation needs a host
publication proof and audited enforcement by all competing consumers.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import sqlite3

SCHEMA = 'KB3_T16_4_FORWARD_PROPOSAL_V1'
MODEL = 'M0_ELO_POISSON_RESEARCH_720TRAIN_V1'
LEAGUES = ('BEL','ESP','FRA','GER','ITA','NED','POL','TUR')
SEASON = '2026/2027'
POLICY = {'train_min_per_league':80,'train_min_per_class':20,'eval_min_per_league':100,'eval_min_iso_weeks':7}
# Explicit inventory of identified consumers. Not an exhaustive proof of enforcement.
CONSUMERS = ('M0_CALIBRATION','HOLDOUT50_POSTFIT','STEP17_FORWARD_COMPARISON',
             'OPERATIONAL_REGISTRY_TRAIN','OPERATIONAL_REGISTRY_EVALUATION',
             'OTHER_RESEARCH_TRAIN_OR_EVAL')
HOST_SOURCES = {'GITHUB_SERVER_PUSH_EVENT_PLUS_HISTORICAL_DB_BYTES',
                'GITHUB_SERVER_ACTIONS_ARTIFACT_PLUS_EXACT_DB_BYTES'}


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,
                                     allow_nan=False).encode()).hexdigest()


def hashfile(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def utc(s):
    d=datetime.fromisoformat(s.replace('Z','+00:00'))
    need(d.utcoffset()==timedelta(0),'UTC_REQUIRED')
    return d


def digest(s):
    return isinstance(s,str) and len(s)==64 and all(c in '0123456789abcdef' for c in s)


def fixture(r):
    # Other model/provider IDs must resolve to this canonical M0 native fixture;
    # unresolved crosswalk is not a disjoint fixture. No date-based deduplication.
    need(r['league'] in LEAGUES and r['season']==SEASON and r['source']=='PitchAPI'
         and isinstance(r['native_match_id'],str) and bool(r['native_match_id'].strip()),
         'UNRESOLVED_CANONICAL_FIXTURE')
    return (r['source'],r['league'],r['season'],r['native_match_id'])


def check_disjoint(reserved, consumer_rows, *, consumer):
    """Fail closed for a caller attempting to use reserved forecast/fixture IDs.

    Call before selecting labels for a competing research consumer; a different
    forecast ID/model cannot bypass the fixture check. This module does not
    itself wire the function into existing production or research consumers.
    """
    need(consumer in CONSUMERS,'UNKNOWN_CONSUMER')
    protected={fixture(x) for x in reserved}
    ids={x['forecast_id'] for x in reserved}
    for r in consumer_rows:
        need(digest(r.get('forecast_id')),'UNRESOLVED_FORECAST_ID')
        need(fixture(r) not in protected and r['forecast_id'] not in ids,
             'T16_4_RESERVED_FIXTURE_CONFLICT')
    return True


def proof_status(r, asof):
    p=r['proof']
    if p is None:
        return 'HOST_PROOF_MISSING'
    capture,kick=utc(r['captured_at_utc']),utc(r['kickoff_utc'])
    need(digest(p['proof_id']) and sha({k:v for k,v in p.items() if k!='proof_id'})==p['proof_id']
         and p['forecast_id']==p['original_forecast_sha256']==r['forecast_id']
         and p['model']==MODEL and p['source'] in HOST_SOURCES
         and capture<=utc(p['github_server_event_utc'])<=kick-timedelta(minutes=90)
         and utc(p['github_server_event_utc'])<=utc(p['audit_utc'])<=asof,'HOST_PROOF_INVALID')
    return 'HOST_PROOF_VERIFIED_IN_SNAPSHOT'


def build_proposal(rows, *, available_at, snapshot_asof, snapshot_sha, prior_used=()):
    """Select all still-unsettled, timely 8-league fixtures in canonical order.

    Neither outcomes nor probabilities influence selection. A local timestamp
    is only an as-of choice, not a host publication or an active reservation.
    """
    now,asof=utc(available_at),utc(snapshot_asof)
    need(now>=asof and digest(snapshot_sha),'SOURCE_CLOCK_OR_PIN')
    excluded=set(prior_used)
    keys=set();ids=set();selected=[]
    for r in rows:
        k=fixture(r);fid=r['forecast_id']
        need(digest(fid) and k not in keys and fid not in ids,'DUPLICATE_FIXTURE_OR_FORECAST')
        keys.add(k);ids.add(fid)
        capture,kick=utc(r['captured_at_utc']),utc(r['kickoff_utc'])
        need(capture<=asof and capture<kick-timedelta(minutes=90),'FORECAST_CLOCK_INVALID')
        proof=proof_status(r,asof)
        if r['settled'] or r['locked'] or fid in excluded or now>=kick-timedelta(minutes=90):
            continue
        selected.append({k:r[k] for k in ('forecast_id','source','league','season','native_match_id',
                      'captured_at_utc','kickoff_utc','home_team_id','away_team_id')} |
                        {'cutoff_utc':(kick-timedelta(minutes=90)).isoformat(),'host_proof_state':proof,
                         'role':'TRAIN_CANDIDATE_PROPOSAL_ONLY'})
    selected.sort(key=lambda r:(utc(r['kickoff_utc']),fixture(r),r['forecast_id']))
    p={'schema':SCHEMA,'snapshot_sha256':snapshot_sha,'snapshot_as_of_utc':snapshot_asof,
       'proposal_local_as_of_utc':available_at,'policy':POLICY,'selection':'ALL_TIMELY_UNSETTLED_METADATA_ONLY',
       'prior_used_id_set_sha256':sha(sorted(excluded)),'required_consumer_review':list(CONSUMERS),
       'members':selected,'reservation_active':False,'qualified_train':0,'qualified_eval':0,
       'holdout_labels_selected':False,'sports_provider_calls':0,'production_approved':False}
    p['proposal_sha256']=sha(p)
    return p



def validate_proposal(p, expected_sha):
    need(p.get('schema')==SCHEMA and p.get('policy')==POLICY
         and digest(expected_sha) and p.get('proposal_sha256')==expected_sha==sha({k:v for k,v in p.items() if k!='proposal_sha256'})
         and p.get('reservation_active') is False and p.get('qualified_train')==p.get('qualified_eval')==0,
         'PROPOSAL_PIN_OR_SCOPE')
    members=p['members']
    need(len(members)==len({fixture(x) for x in members})==len({x['forecast_id'] for x in members})
         and all(digest(x['forecast_id']) and x['role']=='TRAIN_CANDIDATE_PROPOSAL_ONLY' for x in members),
         'PROPOSAL_DUPLICATE_OR_ROLE')
    return members


def audit_proposal(p, rows, *, snapshot_asof, snapshot_sha, observed_consumer_ids, expected_proposal_sha):
    """Follow the same proposal without crediting it as a new independent sample.

    Consumer IDs are caller-supplied verified inventories, not evidence that all
    possible consumers were observed. Missing consumer coverage never implies zero
    use or independence. Only metadata and proof status are emitted.
    """
    members=validate_proposal(p,expected_proposal_sha);asof=utc(snapshot_asof)
    need(digest(snapshot_sha) and asof>=utc(p['snapshot_as_of_utc']), 'AUDIT_SOURCE_PIN_OR_CLOCK')
    need(all(k in CONSUMERS and isinstance(v,list)
             for k,v in observed_consumer_ids.items()),'AUDIT_CONSUMER_INVENTORY')
    by_id={r['forecast_id']:r for r in rows}
    by_fixture={fixture(r):r for r in rows}
    need(len(by_id)==len(rows)==len(by_fixture),'AUDIT_DUPLICATE_CURRENT_FIXTURE')
    used={}
    for consumer, entries in observed_consumer_ids.items():
        ids, identities = set(), set()
        for item in entries:
            fid = item['forecast_id'] if isinstance(item, dict) else item
            need(digest(fid), 'UNRESOLVED_FORECAST_ID')
            ids.add(fid)
            resolved = by_id.get(fid)
            if isinstance(item, dict):
                canonical = fixture(item)
                need(resolved is None or fixture(resolved) == canonical, 'AUDIT_CONSUMER_IDENTITY_DRIFT')
                identities.add(canonical)
            elif resolved is not None:
                identities.add(fixture(resolved))
            else:
                need(False, 'AUDIT_CONSUMER_CANONICAL_ID_REQUIRED')
        used[consumer] = (ids, identities)
    overlap={k:0 for k in used};counts={g:Counter() for g in LEAGUES}
    for m in members:
        f=m['forecast_id'];r=by_id.get(f);c=counts[m['league']];c['proposed']+=1
        identity = fixture(m)
        current_fixture = by_fixture.get(identity)
        need(r is None or fixture(r)==identity,'AUDIT_IDENTITY_DRIFT')
        need(current_fixture is None or current_fixture['forecast_id']==f,'AUDIT_FORECAST_REPLACED')
        matching = [k for k, (ids, fixtures) in used.items() if f in ids or identity in fixtures]
        for k in matching:
            overlap[k]+=1
        if matching:c['observed_competing_use']+=1
        if r is None:
            c['missing_from_snapshot']+=1;continue
        need(all(r[k]==m[k] for k in ('kickoff_utc','captured_at_utc','home_team_id','away_team_id')),
             'AUDIT_FROZEN_METADATA_DRIFT')
        c[proof_status(r,asof)]+=1
        if r['settled']:c['settled_metadata_not_independent_or_result_certified']+=1
        elif utc(r['kickoff_utc'])+timedelta(hours=3)<=asof:c['pending_mature_original_clock']+=1
        else:c['pending_immature_original_clock']+=1
    return {'proposal_sha256':p['proposal_sha256'],'snapshot_sha256':snapshot_sha,
            'snapshot_as_of_utc':snapshot_asof,'snapshot_precedes_proposal_local_clock':asof<utc(p['proposal_local_as_of_utc']),
            'by_league':{k:dict(v) for k,v in counts.items()},
            'consumer_overlap_counts':overlap,'missing_consumer_inventories':sorted(set(CONSUMERS)-set(used)),
            'independence_certified':False,'reservation_active':False,'qualified_train':0,'qualified_eval':0,
            'holdout_labels_selected':False,'sports_provider_calls':0}


# SQLite authorizer: read only the fields needed for identity/clocks, not any
# score, outcome, probabilities from settlements, or FIT/HOLDOUT payload labels.
SAFE_COLUMNS={
 'forecasts':{'id','model','league','native_match_id','home_team_id','away_team_id','kickoff_utc','captured_at_utc','params_sha256','source_chain_sha256','payload_json'},
 'settlements':{'forecast_id','league','native_match_id'},
 'm0720_github_push_proofs':{'proof_id','forecast_id','model','github_event_id','github_commit_sha','github_server_event_utc','original_forecast_sha256','source','audit_utc'},
 'm0720_calibrators':{'payload_json','candidate_sha256','sample_ids_sha256'},
 'm0720_holdout_reviews':{'payload_json','review_sha256','forecast_ids_sha256'}}


def authorizer(action, a, b, _db, _trigger):
    if action==sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if b in SAFE_COLUMNS.get(a,()) else sqlite3.SQLITE_DENY
    if action==sqlite3.SQLITE_SELECT or action==sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def read_rows(db):
    db.row_factory=sqlite3.Row
    db.execute('pragma query_only=ON')
    db.set_authorizer(authorizer)
    fit=list(db.execute("select json_extract(payload_json,'$.training_forecast_ids'),sample_ids_sha256 from m0720_calibrators"))
    hold=list(db.execute("select json_extract(payload_json,'$.holdout_forecast_ids'),forecast_ids_sha256 from m0720_holdout_reviews"))
    need(len(fit)==len(hold)==1,'PROTECTED_MEMBERSHIP_UNIQUE')
    fit_ids,hold_ids=json.loads(fit[0][0]),json.loads(hold[0][0])
    need(len(fit_ids)==100 and len(set(fit_ids))==100 and len(hold_ids)==50 and len(set(hold_ids))==50
         and not set(fit_ids)&set(hold_ids) and sha(fit_ids)==fit[0][1] and sha(hold_ids)==hold[0][1],
         'PROTECTED_MEMBERSHIP_PIN')
    locked=set(fit_ids)|set(hold_ids)
    proofs={}
    for row in db.execute('select proof_id,forecast_id,model,github_event_id,github_commit_sha,github_server_event_utc,original_forecast_sha256,source,audit_utc from m0720_github_push_proofs where model=?',(MODEL,)):
        need(row['forecast_id'] not in proofs,'DUPLICATE_PROOF')
        proofs[row['forecast_id']]=dict(row)
    items=[]
    for row in db.execute('''select f.id,f.model,f.league,f.native_match_id,f.home_team_id,f.away_team_id,
        f.kickoff_utc,f.captured_at_utc,f.params_sha256,f.source_chain_sha256,f.payload_json,
        exists(select 1 from settlements s where s.forecast_id=f.id) as settled
        from forecasts f where f.model=? and f.league in (?,?,?,?,?,?,?,?)''',(MODEL,*LEAGUES)):
        b=json.loads(row['payload_json']); fid=row['id']
        need(b.pop('forecast_sha256',None)==fid==sha(b) and b.get('model_version')==MODEL
             and b.get('league_country')==row['league'] and b.get('provider_match_id')==row['native_match_id']
             and b.get('home_team_id')==row['home_team_id'] and b.get('away_team_id')==row['away_team_id']
             and b.get('generated_at_utc')==row['captured_at_utc'] and b.get('kickoff_utc')==row['kickoff_utc']
             and b.get('source_chain_sha256')==row['source_chain_sha256'] and b.get('params_sha256')==row['params_sha256']
             and b.get('phase')=='EARLY','FORECAST_HASH_IDENTITY_DRIFT')
        items.append({'forecast_id':fid,'source':'PitchAPI','season':SEASON,'league':row['league'],
                      'native_match_id':row['native_match_id'],'home_team_id':row['home_team_id'],
                      'away_team_id':row['away_team_id'],'kickoff_utc':row['kickoff_utc'],
                      'captured_at_utc':row['captured_at_utc'],'source_chain_sha256':row['source_chain_sha256'],
                      'settled':bool(row['settled']),
                      'locked':fid in locked,'proof':proofs.get(fid)})
    ids={r['forecast_id'] for r in items}
    need(locked<=ids and set(proofs)<=ids,'M0_SCOPE_MISMATCH')
    return items


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,required=True);p.add_argument('--db-sha256',required=True)
    p.add_argument('--snapshot-as-of',required=True);p.add_argument('--proposal-as-of')
    p.add_argument('--prior-used-ids',type=Path,help='Exact JSON list of already used forecast IDs; not labels')
    p.add_argument('--audit-proposal',type=Path,help='Follow an immutable proposal without activating it')
    p.add_argument('--proposal-sha256',help='Externally pinned canonical proposal hash required for audit')
    p.add_argument('--observed-consumer-ids',type=Path,help='JSON mapping of verified consumer inventories; empty is not proof')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    need(a.db.resolve()!=a.output.resolve() and hashfile(a.db)==a.db_sha256,'SOURCE_PIN_OR_OUTPUT')
    with closing(sqlite3.connect(a.db.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        rows=read_rows(db)
    if a.audit_proposal:
        need(a.observed_consumer_ids and a.proposal_sha256 and not a.proposal_as_of and not a.prior_used_ids,'AUDIT_ARGS_REQUIRED')
        result=audit_proposal(json.loads(a.audit_proposal.read_text()),rows,snapshot_asof=a.snapshot_as_of,
            snapshot_sha=a.db_sha256,observed_consumer_ids=json.loads(a.observed_consumer_ids.read_text()),
            expected_proposal_sha=a.proposal_sha256)
    else:
        need(a.proposal_as_of and a.prior_used_ids and not a.observed_consumer_ids and not a.proposal_sha256,'PROPOSAL_ARGS_REQUIRED')
        prior=json.loads(a.prior_used_ids.read_text());need(isinstance(prior,list) and all(digest(x) for x in prior)
              and len(prior)==len(set(prior)),'PRIOR_USED_IDS_INVALID')
        result=build_proposal(rows,available_at=a.proposal_as_of,snapshot_asof=a.snapshot_as_of,
                              snapshot_sha=a.db_sha256,prior_used=prior)
    need(hashfile(a.db)==a.db_sha256,'SOURCE_CHANGED')
    with a.output.open('x') as out:json.dump(result,out,sort_keys=True,indent=2);out.write('\n')
    if a.audit_proposal:
        print('T16_4_PROPOSAL_AUDIT_ONLY',result['proposal_sha256'],result['by_league'],
              result['consumer_overlap_counts'],'NO_ACTIVE_RESERVATION NO_QUALIFIED_TRAIN_EVAL')
    else:
        print('T16_4_PROPOSAL_ONLY',result['proposal_sha256'],len(result['members']),
              dict(Counter(x['league'] for x in result['members'])),
              dict(Counter(x['host_proof_state'] for x in result['members'])),
              'NO_ACTIVE_RESERVATION NO_QUALIFIED_TRAIN_EVAL')


if __name__=='__main__':
    main()
