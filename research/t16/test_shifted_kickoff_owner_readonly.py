import copy
from pathlib import Path
import tempfile
import unittest
from research.t16 import shifted_kickoff_owner_readonly as s
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


class ShiftedOwnerTests(unittest.TestCase):
    def setUp(self):
        self.case={'league':'FRA','native_match_id':'m_x','frozen_source_chain_sha256':'a'*64,
                   'frozen_capture_utc':'2026-11-04T15:01:00Z','frozen_home_team_id':'t_home',
                   'frozen_away_team_id':'t_away'}
        self.kickoff='2026-11-07T16:15:00Z'
        self.match={'id':'m_x','time_utc':self.kickoff,'home_team':{'id':'t_home','name':'Club A'},
                    'away_team':{'id':'t_away','name':'Club B'},'score_home':99,'score_away':99}
        self.resource={'resource':'pitchapi:m0720:fixtures:FRA:2026/2027','chain_sha256':'a'*64,
                       'completed_at_utc':'2026-11-04T15:00:00Z','payload':{'matches':[self.match]}}

    def test_exact_native_names_only_no_result(self):
        out=s.source_team_names([self.resource],self.case,self.kickoff,frozen=True)
        self.assertEqual(out,{'home':'Club A','away':'Club B'})

    def test_swapped_sides_are_rejected(self):
        self.match['home_team'],self.match['away_team']=self.match['away_team'],self.match['home_team']
        with self.assertRaisesRegex(ValueError,'FIXTURE_SIDE_ID'):
            s.source_team_names([self.resource],self.case,self.kickoff,frozen=True)

    def test_wrong_chain_time_and_duplicate_resource_are_rejected(self):
        for changes,reason in [({'chain_sha256':'b'*64},'FROZEN_RESOURCE_CHAIN_OR_CLOCK'),
                               ({'completed_at_utc':'2026-11-04T15:02:00Z'},'FROZEN_RESOURCE_CHAIN_OR_CLOCK')]:
            with self.subTest(changes=changes),self.assertRaisesRegex(ValueError,reason):
                s.source_team_names([self.resource|changes],self.case,self.kickoff,frozen=True)
        with self.assertRaisesRegex(ValueError,'FIXTURE_RESOURCE_NOT_UNIQUE'):
            s.source_team_names([self.resource,self.resource],self.case,self.kickoff,frozen=True)
        with self.assertRaisesRegex(ValueError,'FIXTURE_SOURCE_CLOCK'):
            s.source_team_names([self.resource],self.case,'2026-11-07T18:00:00Z',frozen=False)

    def test_duplicate_fixture_or_missing_name_rejected(self):
        self.resource['payload']['matches'].append(copy.deepcopy(self.match))
        with self.assertRaisesRegex(ValueError,'FIXTURE_ID_NOT_UNIQUE'):
            s.source_team_names([self.resource],self.case,self.kickoff,frozen=True)
        self.resource['payload']['matches'].pop();self.match['away_team']['name']=' '
        with self.assertRaisesRegex(ValueError,'FIXTURE_SIDE_NAME'):
            s.source_team_names([self.resource],self.case,self.kickoff,frozen=True)

    def test_pinned_plan_rejects_tamper(self):
        real=Path(__file__).parent/'evidence'/'shifted-kickoff-owner-plan-2026-12-28.json'
        p=s.load_plan(real);self.assertEqual(len(p['cases']),5)
        import json
        p['cases'][0]['native_match_id']='wrong'
        with tempfile.TemporaryDirectory() as d:
            temp=Path(d)/'plan.json';temp.write_text(json.dumps(p))
            with self.assertRaisesRegex(ValueError,'OWNER_PLAN_PIN'):s.load_plan(temp)

    def test_locates_only_matching_local_rsa_key(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
            path=root/'owner.pem';path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
            (root/'unrelated.pem').write_text('not a key')
            self.assertEqual(s.find_local_key(root,s.key_fingerprint(path)),path)
            with self.assertRaisesRegex(ValueError,'OWNER_MATCHING_KEY_NOT_FOUND'):
                s.find_local_key(root,'0'*64)


if __name__=='__main__':unittest.main()
