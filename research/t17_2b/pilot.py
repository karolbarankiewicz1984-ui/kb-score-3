"""One real-time observation. Inputs are never modified. No result or betting calls."""
import argparse, json, sqlite3, sys, zipfile, re
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'t17_2'))
from replay import market, price_ok, utc, sha, check

def now():
    return datetime.now(timezone.utc)

def gate(freeze, proof, captured, hosted, received, decision, kickoff):
    if not proof or not freeze <= proof <= captured <= hosted <= received <= decision:
        return 'ORDER'
    if decision >= kickoff - timedelta(minutes=90):
        return 'CUTOFF'
    if decision-captured > timedelta(minutes=5):
        return 'STALE'
    return 'OBSERVED'

def evidence(db, received):
    rows={}
    with sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as c:
        c.row_factory=sqlite3.Row
        c.execute('pragma trusted_schema=off')
        c.execute('pragma query_only=on')
        check(c.execute('pragma quick_check').fetchone()[0]=='ok')
        for f in c.execute("""select f.id,f.model,f.native_match_id,f.league,
        f.home_team_id,f.away_team_id,f.kickoff_utc,f.captured_at_utc,f.payload_json,
        p.original_forecast_sha256,p.github_server_event_utc,p.proof_id,p.model as pm
        from forecasts f left join m0720_github_push_proofs p on p.forecast_id=f.id"""):
            if utc(f['kickoff_utc'])<=received+timedelta(minutes=90):
                continue
            k=f['native_match_id']
            x=json.loads(f['payload_json'])
            check(k not in rows and f['model']==x['model_version']=='M0_ELO_POISSON_RESEARCH_720TRAIN_V1')
            check(x['forecast_sha256']==f['id'] and x['provider_match_id']==k)
            check(x['league_country']==f['league'] and all(x[t]==f[t] for t in ('home_team_id','away_team_id')))
            check(utc(x['kickoff_utc'])==utc(f['kickoff_utc']))
            check(utc(x['generated_at_utc'])==utc(f['captured_at_utc'])==utc(x['feature_cutoff_utc']))
            check(set(x['p_1x2'])=={'1','X','2'} and set(x['p_over'])=={'1.5','2.5','3.5'} and 'p_btts_yes' in x)
            if f['proof_id']:
                check(f['original_forecast_sha256']==f['id'] and f['pm']==f['model'])
            rows[k]=dict(f)
    return rows

def collect(rows, path):
    with zipfile.ZipFile(path) as z:
        def read(name):
            check(z.namelist().count(name)==1 and z.getinfo(name).file_size<250_000_000)
            return json.loads(z.read(name))
        data=read('collection.json')
        links=read('fixture_links.json')
        check(data['links']['links']==links['links'] and links['source_provider']=='PitchAPI')
        check(data['provider']=='OddsPapi' and links['odds_provider']=='OddsPapi')
        identities=defaultdict(set)
        for i in read('market_overlay.json')['comparisons']:
            j=i.get('resolved_identity') or {}
            identities[i['fixture_id'],i['odds_fixture_id']].add(
                (j.get('country_code'),j.get('home_team_id'),j.get('away_team_id')))
    snaps=defaultdict(list)
    for s in data['snapshots']:
        snaps[s['fixture_id']].append(s)
    matched={}
    blocked=Counter()
    for l in links['links']:
        k=l['fixture_id']
        if k not in rows or l['status']!='matched': continue
        f=rows[k]
        oid=l['odds_fixture_id']
        check(k not in matched)
        if l.get('match_rule')!='verified_country_league_teams_kickoff' or len(snaps[oid])!=1:
            blocked['LINK_OR_SNAPSHOT']+=1
            continue
        s=snaps[oid][0]
        if not (utc(l['kickoff_utc'])==utc(s['kickoff_utc'])==utc(f['kickoff_utc']) and
                identities[k,oid]=={(f['league'],f['home_team_id'],f['away_team_id'])}):
            blocked['IDENTITY']+=1
            continue
        cap=utc(s['captured_at_utc'])
        quotes={}
        for q in s['quotes']:
            key=market(q)
            if key and price_ok(q,cap):
                check(key not in quotes)
                quotes[key]=[key,q['market_id'],q['outcome_id'],q['odds']]
        if quotes:
            matched[k]=(cap,oid,list(quotes.values()))
    return matched,dict(blocked)

def main():
    parser=argparse.ArgumentParser()
    for arg in ('db','commit','packet','digest','run','artifact','host','out'):
        parser.add_argument('--'+arg,required=True)
    a=parser.parse_args()
    received=now()
    check(re.fullmatch('[a-f0-9]{40}',a.commit) and a.run.isdigit() and a.artifact.isdigit())
    hosted=utc(a.host)
    check(a.digest=='sha256:'+sha(Path(a.packet).read_bytes()))
    dbhash=sha(Path(a.db).read_bytes())
    rows=evidence(a.db,received)
    matches,blocked=collect(rows,a.packet)
    check(dbhash==sha(Path(a.db).read_bytes()))
    stamp=now()
    reasons=Counter()
    events=[]
    for k,(cap,oid,quotes) in sorted(matches.items()):
        f=rows[k]
        proof=utc(f['github_server_event_utc']) if f['proof_id'] else None
        status=gate(utc(f['captured_at_utc']),proof,cap,hosted,received,stamp,utc(f['kickoff_utc']))
        reasons[status]+=len(quotes)
        events.append(dict(forecast=f['id'],proof=f['proof_id'],league=f['league'],
            freeze=f['captured_at_utc'],proof_time=f['github_server_event_utc'],fixture=k,
            kickoff=f['kickoff_utc'],odds_fixture=oid,capture=cap.isoformat(),
            status=status,n=len(quotes),quotes=quotes if status=='OBSERVED' else []))
    report=dict(schema='T17.2B-v1',mode='observation_only',operator='superbet.pl',
        commit=a.commit,db_sha256=dbhash,run=a.run,artifact=a.artifact,archive=a.digest,
        hosted=a.host,received=received.isoformat(),decision=stamp.isoformat(),
        upcoming=len(rows),with_proof=sum(bool(f['proof_id']) for f in rows.values()),
        blocked=blocked,counts=dict(reasons),events=events,top=False,roi=None,
        result='CANDIDATE_PENDING_HOST' if reasons['OBSERVED'] else
               ('STALE_PACKET' if stamp-hosted>timedelta(minutes=5) else 'NO_ELIGIBLE_QUOTES'))
    with open(a.out,'x') as out:
        json.dump(report,out,sort_keys=True,indent=2)
    print(report['result'],len(events),dict(reasons),sha(Path(a.out).read_bytes()))

if __name__=='__main__':
    main()
