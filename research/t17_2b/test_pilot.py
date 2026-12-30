import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile, json, zipfile, sys
from unittest.mock import patch
if __package__:
    from . import pilot as p
else:
    import pilot as p

class TestClock(unittest.TestCase):
    def setUp(self):
        self.t=datetime(2026,12,30,7,tzinfo=timezone.utc)

    def verify(self,expected,offsets):
        times=[self.t+timedelta(seconds=i) if i is not None else None for i in offsets]
        self.assertEqual(p.gate(*times),expected)

    def test_exact_five_minutes(self):
        self.verify('OBSERVED',[-100,-50,0,10,20,300,5701])

    def test_stale(self):
        self.verify('STALE',[-100,-50,0,10,20,301,6000])

    def test_cutoff(self):
        self.verify('CUTOFF',[-100,-50,0,10,20,300,5700])

    def test_no_proof(self):
        self.verify('ORDER',[-100,None,0,10,20,30,6000])

    def test_reversed_clocks(self):
        for i in range(5):
            offsets=[-100,-50,0,10,20,30,6000]
            offsets[i]=offsets[i+1]+1
            self.verify('ORDER',offsets)

    def test_packet(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            packet=root/'sample.zip'
            out=root/'receipt'
            link=dict(fixture_id='k',status='matched',odds_fixture_id='o',
                      match_rule='verified_country_league_teams_kickoff',kickoff_utc='2026-12-30T12:00:00Z')
            links=dict(source_provider='PitchAPI',odds_provider='OddsPapi',links=[link])
            identity=dict(country_code='ESP',home_team_id='H',away_team_id='A')
            row=dict(league='ESP',home_team_id='H',away_team_id='A',id='f',
                     captured_at_utc='2026-12-30T06:00:00Z',github_server_event_utc='2026-12-30T06:30:00Z',
                     kickoff_utc=link['kickoff_utc'],proof_id='p')
            q=dict(market_id='101',market_type='1x2',handicap=0,outcome_name='1',outcome_id='101',
                   period='fulltime',player_prop=False,bookmaker='superbet.pl',odds=1.2,
                   changed_at_utc='2026-12-30T06:40:00Z',bookmaker_outcome_id='test')
            snap=dict(fixture_id='o',kickoff_utc=link['kickoff_utc'],captured_at_utc='2026-12-30T06:59:00Z',
                      quotes=[q,q|dict(odds=1.19),q|dict(bookmaker='other')])
            with zipfile.ZipFile(packet,'w') as z:
                z.writestr('fixture_links.json',json.dumps(links))
                z.writestr('collection.json',json.dumps(dict(links=links,provider='OddsPapi',snapshots=[snap])))
                z.writestr('market_overlay.json',json.dumps(dict(comparisons=[link|dict(resolved_identity=identity)])))
            args=['pilot','--db',str(packet),'--commit','a'*40,'--packet',str(packet),'--digest',
                  'sha256:'+p.sha(packet.read_bytes()),'--run','1','--artifact','2','--host',
                  '2026-12-30T06:59:10Z','--out',str(out)]
            with patch.object(p,'now',return_value=self.t),patch.object(p,'evidence',return_value={'k':row}),patch.object(sys,'argv',args):
                p.main()
                r=json.loads(out.read_bytes())
                self.assertEqual(r['counts'],{'OBSERVED':1})
                self.assertFalse(r['top'])
                self.assertEqual(r['result'],'CANDIDATE_PENDING_HOST')
                with self.assertRaises(FileExistsError): p.main()
                row['home_team_id']='wrong'
                self.assertEqual(p.collect({'k':row},packet)[1],{'IDENTITY':1})
                args[8]='sha256:'+'0'*64
                with self.assertRaises(ValueError): p.main()
