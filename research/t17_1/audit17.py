"""T17.1. Run in directory with m17.db, a17.zip, meta17.json and RUN_ID.zip files."""
import sqlite3, hashlib, json, zipfile
from collections import Counter, defaultdict
from datetime import datetime as dt, timedelta
from pathlib import Path
from decimal import Decimal
def sha(data):
    return hashlib.sha256(data).hexdigest()
def utc(x):
    t=dt.fromisoformat(x.replace('Z','+00:00'))
    assert t.tzinfo
    return t
def decode(path):
    return json.loads(Path(path).read_bytes())
def check(ok):
    if not ok:
        raise ValueError('inconsistent source')
check(sha(Path('m17.db').read_bytes())=='b3b148b61a258b102eecc4997214886dd3bcff1f127e876b5f35586d39d421c2')
check(sha(Path('a17.zip').read_bytes())=='8b71fe01ae855943238cf4f279952a2fec7e6ebf670d1ea350103ccb95cf0f39')
db=sqlite3.connect('file:m17.db?mode=ro&immutable=1',uri=True)
db.row_factory=sqlite3.Row
check(db.execute('pragma integrity_check').fetchone()[0]=='ok')
forecasts={}
for row in db.execute("""select f.*,p.github_server_event_utc as host,p.original_forecast_sha256 as proof
 from forecasts f left join m0720_github_push_proofs p on p.forecast_id=f.id"""):
    x=json.loads(row['payload_json'])
    key=row['native_match_id']
    check(key not in forecasts and x['forecast_sha256']==row['id'] and key==x['provider_match_id'])
    check(utc(x['generated_at_utc'])==utc(row['captured_at_utc'])==utc(x['feature_cutoff_utc']))
    check(set(x['p_1x2'])=={'1','X','2'} and set(x['p_over'])=={'1.5','2.5','3.5'} and 'p_btts_yes' in x)
    forecasts[key]=dict(row)
meta=decode('meta17.json')
manifest=json.loads(zipfile.ZipFile('a17.zip').read('AUDIT_INPUTS.json'))['files']
check(set(meta)=={k.split('/')[1] for k in manifest if k.endswith('/collection.json')})
rules={'101':('1x2',0,{'1':'101','X':'102','2':'103'}),'104':('bothteamsscore',0,{'Yes':'104','No':'105'})}
for line,mid in [(1.5,108),(2.5,1010),(3.5,1012)]:
    rules[str(mid)]=('totals',line,{'Over':str(mid),'Under':str(mid+1)})
def market(q):
    mid=q['market_id']
    if mid not in rules or q['period']!='fulltime' or q['player_prop'] or q['bookmaker']!='superbet.pl':
        return None
    kind,line,ids=rules[mid]
    if q['market_type']!=kind or q['handicap']!=line or ids.get(q['outcome_name'])!=q['outcome_id']:
        return None
    return (kind,line,q['outcome_name'])
stats=Counter()
by_market=defaultdict(Counter)
stages=defaultdict(set)
records=[]
lags=[]
def scan(run,host,links,snaps):
    index=defaultdict(list)
    for s in snaps:
        index[s['fixture_id']].append(s)
    for link in links:
        k=link['fixture_id']
        if k not in forecasts: continue
        stages['seen'].add(k)
        stats[link['status']]+=1
        if link['status']!='matched' or link.get('match_rule')!='verified_country_league_teams_kickoff': continue
        stages['matched'].add(k)
        f=forecasts[k]
        freeze=utc(f['captured_at_utc'])
        kick=utc(f['kickoff_utc'])
        for s in index[link['odds_fixture_id']]:
            stats['snapshots']+=1
            if utc(link['kickoff_utc'])!=kick or utc(s['kickoff_utc'])!=kick:
                stats['kickoff_diff']+=1
                continue
            stages['kick'].add(k)
            cap=utc(s['captured_at_utc'])
            lags.append((k,(cap-freeze).total_seconds()))
            if cap<=freeze: stages['early_snapshot'].add(k)
            for q in s['quotes']:
                mk=market(q)
                if not mk: continue
                stats['quotes']+=1
                bucket=by_market[mk[:2]]
                bucket['all']+=1
                stages['quotes'].add(k)
                if Decimal(str(q['odds']))<Decimal('1.20'):
                    stats['low']+=1
                    bucket['low']+=1
                    continue
                stages['floor'].add(k)
                if cap>freeze:
                    stats['late']+=1
                    bucket['late']+=1
                    continue
                stages['early'].add(k)
                if not cap<=host<=freeze or host>=kick-timedelta(minutes=90):
                    stats['bad_host']+=1
                    continue
                if f['proof']!=f['id'] or not f['host'] or not freeze<=utc(f['host'])<kick-timedelta(minutes=90):
                    stats['bad_freeze']+=1
                    continue
                if not q.get('changed_at_utc') or utc(q['changed_at_utc'])>cap:
                    stats['change_clock']+=1
                    continue
                check(any(i['fixture_id']==k and i['odds_fixture_id']==s['fixture_id']
                          and i['resolved_identity']['home_team_id']==f['home_team_id']
                          and i['resolved_identity']['away_team_id']==f['away_team_id']
                          and i['resolved_identity']['country_code']==f['league']
                          for i in overlay['comparisons']))
                bucket['candidate']+=1
                stages['candidate'].add(k)
                records.append((k,*mk,cap.isoformat(),run,q['odds']))
for run,(art,t,digest) in sorted(meta.items()):
    path=Path(run+'.zip')
    check('sha256:'+sha(path.read_bytes())==digest)
    with zipfile.ZipFile(path) as z:
        def load(name):
            raw=z.read(name)
            check(sha(raw)==manifest['audit_inputs/'+run+'/'+name])
            return json.loads(raw)
        overlay=load('market_overlay.json')
        links=load('fixture_links.json')
        check(links['source_provider']=='PitchAPI')
        collection=load('collection.json')
        check(links['links']==collection['links']['links'])
        scan(run,utc(t),links['links'],collection['snapshots'])
    del collection
print(stats)
print('candidate rows',len(records),'unique',len(set(x[:4] for x in records)))
for league in sorted(set(f['league'] for f in forecasts.values())):
    group={k for k,f in forecasts.items() if f['league']==league}
    print(league,len(group),sum(bool(forecasts[k]['host']) for k in group),{s:len(keys&group) for s,keys in stages.items()})
print('min lag seconds',min(v for k,v in lags))
print('proof_equal',sum(f['proof']==f['id'] for f in forecasts.values()))

print(dict(by_market))
print(records)
check(len(records)==11 and {r[0] for r in records}=={'m_398Ugm'} and len(set(x[:4] for x in records))==11)
check(stats['quotes']==stats['late']+stats['low']+len(records))
