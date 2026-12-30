"""T17.2 pinned read-only replay. No outcome queries or historical decisions."""
import sqlite3, hashlib, json, zipfile
from collections import Counter, defaultdict
from datetime import datetime as dt, timedelta
from pathlib import Path
from decimal import Decimal
def sha(data):
    return hashlib.sha256(data).hexdigest()
def utc(x):
    t=dt.fromisoformat(x.replace('Z','+00:00'))
    check(t.tzinfo is not None)
    return t
def decode(path):
    return json.loads(Path(path).read_bytes())
def check(ok):
    if not ok:
        raise ValueError('inconsistent source')

rules={'101':('1x2',0,{'1':'101','X':'102','2':'103'}),'104':('bothteamsscore',0,{'Yes':'104','No':'105'})}
for line,mid in [(1.5,108),(2.5,1010),(3.5,1012)]:
    rules[str(mid)]=('totals',line,{'Over':str(mid),'Under':str(mid+1)})
def market(q):
    mid=q['market_id']
    if mid not in rules or q['period']!='fulltime' or q['player_prop'] or q['bookmaker']!='superbet.pl':
        return None
    kind,line,ids=rules[mid]
    if q['market_type']!=kind or q['handicap']!=line or q['outcome_name'] not in ids or ids[q['outcome_name']]!=q['outcome_id']:
        return None
    return (kind,line,q['outcome_name'])

def qualify(freeze, proof, cap, host, kick, max_minutes):
    if not proof or not freeze <= proof <= cap <= host:
        return 'order'
    # Hypothetical scheduler, not evidence that a decision actually happened.
    decision=host+timedelta(seconds=60)
    if decision >= kick-timedelta(minutes=90):
        return 'cutoff'
    if decision-cap > timedelta(minutes=max_minutes):
        return 'stale'
    return 'pass'

def price_ok(q,cap):
    price=Decimal(str(q['odds']))
    return (price.is_finite() and price>=Decimal('1.20') and q.get('changed_at_utc')
            and utc(q['changed_at_utc'])<=cap and q.get('bookmaker_outcome_id'))

def first_packets(events,minutes):
    selected={}
    reasons=Counter()
    for e in sorted(events,key=lambda e:(e['host'],e['run'],e['fixture'])):
        reason=qualify(*e['times'],minutes)
        reasons[reason]+=len(e['selections'])
        if reason=='pass':
            selected.setdefault(e['fixture'],e)
    return selected,reasons

if __name__=='__main__':
    check(sha(Path('meta17.json').read_bytes())=='9b139c8507d8195e11b8261927cba6198b0ce983547b70b74ad465e267df772c')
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
    events=[]
    counts=Counter()
    def scan(run,host,links,snaps):
        index=defaultdict(list)
        identities=defaultdict(set)
        for i in overlay['comparisons']:
            j=i.get('resolved_identity') or {}
            identities[i['fixture_id'],i['odds_fixture_id']].add(
                (j.get('country_code'),j.get('home_team_id'),j.get('away_team_id')))
        for s in snaps:
            index[s['fixture_id']].append(s)
        for l in links:
            k=l['fixture_id']
            if k not in forecasts or l['status']!='matched' or l.get('match_rule')!='verified_country_league_teams_kickoff':
                continue
            f=forecasts[k]
            oid=l['odds_fixture_id']
            kick=utc(f['kickoff_utc'])
            for s in index[oid]:
                if utc(l['kickoff_utc'])!=kick or utc(s['kickoff_utc'])!=kick:
                    continue
                cap=utc(s['captured_at_utc'])
                matches=[q for q in s['quotes'] if market(q)]
                counts['raw']+=len(matches)
                quotes=[q for q in matches if price_ok(q,cap)]
                counts['price_and_clock']+=len(quotes)
                if not quotes:
                    continue
                if identities[k,oid]!={(f['league'],f['home_team_id'],f['away_team_id'])}:
                    counts['identity_excluded']+=len(quotes)
                    continue
                check(len(index[oid])==1 and len({market(q) for q in quotes})==len(quotes))
                proof=utc(f['host']) if f['host'] and f['proof']==f['id'] else None
                events.append(dict(fixture=k,forecast=f['id'],league=f['league'],run=run,
                    operator='superbet.pl',odds_fixture=oid,archive_sha256=digest,host=host,
                    times=(utc(f['captured_at_utc']),proof,cap,host,kick),
                    simulated_at=host+timedelta(seconds=60),decision_recorded=False,
                    selections=[(market(q),q['market_id'],q['outcome_id'],q['odds']) for q in quotes]))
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
    check(counts['raw']==1375)
    result={'input':dict(counts),'forecasts':len(forecasts),'runs':len(meta),'scenarios':{}}
    def canonical(v):
        return json.dumps(v,sort_keys=True,default=lambda t:t.isoformat(),separators=(',',':')).encode()
    for m in (5,15,30):
        selected,reason=first_packets(events,m)
        rows=list(selected.values())
        result['scenarios'][m]=dict(matches=len(rows),observations=dict(reason),
            leagues=dict(Counter(e['league'] for e in rows)),
            markets=dict(Counter(str(mk[:2]) for e in rows for mk,*_ in e['selections'])),
            selections=sum(len(e['selections']) for e in rows),records_sha256=sha(canonical(rows)))
        if m==15:
            with open('replay15.json','xb') as out:
                out.write(canonical(rows))
    print(json.dumps(result,sort_keys=True,indent=2))

