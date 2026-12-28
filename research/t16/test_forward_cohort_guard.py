import copy
import json
from datetime import datetime
import sqlite3
import unittest
from research.t16 import forward_cohort_guard as g

ASOF='2026-12-28T02:23:07Z'
NOW='2026-12-28T09:00:00Z'
KICK='2027-01-02T11:30:00Z'


def row(fid='a'*64, native='m_one', league='ITA', *, proof=True, settled=False, locked=False,
        kickoff=KICK, captured='2026-12-26T13:28:07Z'):
    r={'forecast_id':fid,'source':'PitchAPI','league':league,'season':g.SEASON,'native_match_id':native,
       'captured_at_utc':captured,'kickoff_utc':kickoff,'home_team_id':'t_h','away_team_id':'t_a',
       'settled':settled,'locked':locked,'proof':None}
    if proof:
        p={'forecast_id':fid,'model':g.MODEL,'github_event_id':'1','github_commit_sha':'c'*40,
           'github_server_event_utc':'2026-12-26T13:30:00Z','original_forecast_sha256':fid,
           'source':'GITHUB_SERVER_PUSH_EVENT_PLUS_HISTORICAL_DB_BYTES','audit_utc':'2026-12-27T00:00:00Z'}
        p['proof_id']=g.sha(p);r['proof']=p
    return r


def plan(rows, now=NOW, prior=()):
    return g.build_proposal(rows,available_at=now,snapshot_asof=ASOF,snapshot_sha='d'*64,prior_used=prior)


class ForwardCohortTests(unittest.TestCase):
    def test_selects_all_unsettled_by_metadata_no_activation(self):
        x=plan([row(),row('b'*64,'m_two',proof=False),row('c'*64,'m_three',settled=True),
                row('d'*64,'m_four',locked=True),row('e'*64,'m_five')],prior=['e'*64])
        self.assertEqual(len(x['members']),2)
        self.assertEqual({m['host_proof_state'] for m in x['members']},
                         {'HOST_PROOF_MISSING','HOST_PROOF_VERIFIED_IN_SNAPSHOT'})
        self.assertEqual(x['qualified_train'],0);self.assertEqual(x['qualified_eval'],0)
        self.assertFalse(x['reservation_active']); self.assertFalse(x['holdout_labels_selected'])
        self.assertEqual(x['policy'],{'train_min_per_league':80,'train_min_per_class':20,
                                     'eval_min_per_league':100,'eval_min_iso_weeks':7})

    def test_same_fixture_different_forecast_conflicts(self):
        reserved=plan([row()])['members']
        for consumer in g.CONSUMERS:
            with self.subTest(consumer=consumer),self.assertRaisesRegex(ValueError,'RESERVED_FIXTURE_CONFLICT'):
                g.check_disjoint(reserved,[row('b'*64)],consumer=consumer)
        self.assertTrue(g.check_disjoint(reserved,[row('b'*64,'m_two')],consumer=g.CONSUMERS[0]))

    def test_same_forecast_different_identity_conflicts(self):
        with self.assertRaisesRegex(ValueError,'RESERVED_FIXTURE_CONFLICT'):
            g.check_disjoint(plan([row()])['members'],[row(native='m_other')],consumer=g.CONSUMERS[1])

    def test_unresolved_crosswalk_and_unknown_consumer_fail(self):
        a=row('b'*64,'m_other');a['source']='OtherProvider'
        with self.assertRaisesRegex(ValueError,'UNRESOLVED_CANONICAL_FIXTURE'):
            g.check_disjoint(plan([row()])['members'],[a],consumer=g.CONSUMERS[2])
        with self.assertRaisesRegex(ValueError,'UNKNOWN_CONSUMER'):
            g.check_disjoint([],[],consumer='unknown')

    def test_duplicate_fixture_or_forecast_fails(self):
        for other in (row('b'*64),row(native='m_other')):
            with self.assertRaisesRegex(ValueError,'DUPLICATE_FIXTURE_OR_FORECAST'):
                plan([row(),other])

    def test_cutoff_proposal_at_90_minutes_is_too_late(self):
        self.assertEqual(len(plan([row()],now='2027-01-02T09:59:59Z')['members']),1)
        self.assertEqual(len(plan([row()],now='2027-01-02T10:00:00Z')['members']),0)

    def test_late_proof_and_bad_hash_fail_closed(self):
        a=row();a['proof']['github_server_event_utc']='2027-01-02T10:00:01Z';a['proof']['audit_utc']='2027-01-02T10:00:02Z'
        a['proof']['proof_id']=g.sha({k:v for k,v in a['proof'].items() if k!='proof_id'})
        with self.assertRaisesRegex(ValueError,'HOST_PROOF_INVALID'):plan([a])
        b=row();b['proof']['proof_id']='0'*64
        with self.assertRaisesRegex(ValueError,'HOST_PROOF_INVALID'):plan([b])

    def test_future_capture_and_ineligible_league_fail_closed(self):
        with self.assertRaisesRegex(ValueError,'FORECAST_CLOCK_INVALID'):plan([row(captured='2026-12-29T00:00:00Z')])
        with self.assertRaisesRegex(ValueError,'UNRESOLVED_CANONICAL_FIXTURE'):plan([row(league='ENG')])

    def test_order_does_not_change_proposal_or_hash(self):
        a,b=row(),row('b'*64,'m_two',proof=False)
        self.assertEqual(plan([a,b]),plan([b,a]))
        p=plan([a,b]);self.assertEqual(g.sha({k:v for k,v in p.items() if k!='proposal_sha256'}),p['proposal_sha256'])

    def test_proposal_audit_detects_competing_consumption_without_qualification(self):
        x=plan([row(),row('b'*64,'m_two',proof=False)])
        consumed=row(settled=True); y=g.audit_proposal(x,[consumed,row('b'*64,'m_two',proof=False)],
            snapshot_asof='2027-01-03T00:00:00Z',snapshot_sha='e'*64,
            observed_consumer_ids={'OPERATIONAL_REGISTRY_EVALUATION':['a'*64]},expected_proposal_sha=x['proposal_sha256'])
        self.assertEqual(y['consumer_overlap_counts']['OPERATIONAL_REGISTRY_EVALUATION'],1)
        self.assertEqual(y['by_league']['ITA']['observed_competing_use'],1)
        self.assertEqual(y['by_league']['ITA']['settled_metadata_not_independent_or_result_certified'],1)
        self.assertFalse(y['independence_certified']);self.assertEqual(y['qualified_train'],0)
        self.assertTrue(y['missing_consumer_inventories'])

    def test_audit_canonical_consumer_with_other_forecast_id(self):
        baseline = row()
        proposal = plan([baseline])
        report = g.audit_proposal(proposal, [baseline], snapshot_asof=ASOF, snapshot_sha='e'*64,
            observed_consumer_ids={'STEP17_FORWARD_COMPARISON': [row('b'*64)]},
            expected_proposal_sha=proposal['proposal_sha256'])
        self.assertEqual(report['consumer_overlap_counts']['STEP17_FORWARD_COMPARISON'], 1)
        self.assertFalse(report['reservation_active'])

    def test_audit_rejects_unmapped_ids_or_conflicting_crosswalk(self):
        baseline = row()
        proposal = plan([baseline])
        for inventory, error in ((['b'*64], 'AUDIT_CONSUMER_CANONICAL_ID_REQUIRED'),
                                 ([row(native='wrong')], 'AUDIT_CONSUMER_IDENTITY_DRIFT')):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                g.audit_proposal(proposal, [baseline], snapshot_asof=ASOF, snapshot_sha='e'*64,
                    observed_consumer_ids={'STEP17_FORWARD_COMPARISON': inventory},
                    expected_proposal_sha=proposal['proposal_sha256'])

    def test_mutated_proposal_or_frozen_identity_cannot_pass_audit(self):
        x=plan([row()]);x['members'][0]['native_match_id']='wrong'
        with self.assertRaisesRegex(ValueError,'PROPOSAL_PIN_OR_SCOPE'):
            g.audit_proposal(x,[row()],snapshot_asof=ASOF,snapshot_sha='e'*64,observed_consumer_ids={},expected_proposal_sha=x['proposal_sha256'])
        x=plan([row()]);a=row();a['home_team_id']='new'
        with self.assertRaisesRegex(ValueError,'AUDIT_FROZEN_METADATA_DRIFT'):
            g.audit_proposal(x,[a],snapshot_asof=ASOF,snapshot_sha='e'*64,observed_consumer_ids={},expected_proposal_sha=x['proposal_sha256'])
        with self.assertRaisesRegex(ValueError,'AUDIT_FORECAST_REPLACED'):
            g.audit_proposal(x,[row('b'*64)],snapshot_asof=ASOF,snapshot_sha='e'*64,observed_consumer_ids={},expected_proposal_sha=x['proposal_sha256'])

    def test_audit_baseline_is_not_post_proposal_evidence(self):
        x=plan([row()]);y=g.audit_proposal(x,[row()],snapshot_asof=ASOF,snapshot_sha='e'*64,observed_consumer_ids={},expected_proposal_sha=x['proposal_sha256'])
        self.assertTrue(y['snapshot_precedes_proposal_local_clock']);self.assertEqual(len(y['missing_consumer_inventories']),6)
        self.assertFalse(y['independence_certified'])

    def test_sqlite_authorizer_denies_labels_writes_and_wrong_table(self):
        db=sqlite3.connect(':memory:');db.executescript('create table settlements(forecast_id text,outcome text,score_home integer);create table protected_eng(label text);')
        db.execute("insert into settlements values('test','1',3)")
        db.set_authorizer(g.authorizer)
        self.assertEqual(db.execute('select forecast_id from settlements').fetchone()[0],'test')
        for q in ('select outcome from settlements','select score_home from settlements','select label from protected_eng','delete from settlements'):
            with self.subTest(q=q),self.assertRaises(sqlite3.DatabaseError):db.execute(q)
        db.close()


if __name__=='__main__':unittest.main()
