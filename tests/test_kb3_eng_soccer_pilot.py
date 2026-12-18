import hashlib
import importlib.util
import json
import os
import unittest
from pathlib import Path

from scripts.kb3_eng_soccer_pilot import Fixture, validate_stats


@unittest.skipUnless(os.environ.get("KB3_R11_SCHEMA_PATH"), "requires pinned R11d schema from #231")
class SoccerPilotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(os.environ["KB3_R11_SCHEMA_PATH"])
        expected = "3ff9a5ee7d5e56d3fa2a5a6de1c66cd26e1223d62964e5cef4da4577f368df43"
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("R11D_SCHEMA_PIN_MISMATCH")
        spec = importlib.util.spec_from_file_location("r11_schema", path)
        cls.schema = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.schema)

    def setUp(self):
        self.fixture = Fixture("2023/24", "competition_eng", "season_a", "match_a",
                               "team_home", "team_away", "2024-01-03T19:00:00Z")
        self.detail = {"data": {
            "id": "match_a", "season_id": "season_a", "competition_id": "competition_eng",
            "status": "finished", "utc_date": self.fixture.kickoff_utc,
            "home_team": {"id": "team_home"}, "away_team": {"id": "team_away"},
            "score": {"went_to_extra_time": False, "went_to_penalties": False,
                      "after_extra_time": None, "penalty_shootout": None,
                      "regulation": {"home": 2, "away": 0}},
        }}
        self.stats = {"match_id": "match_a", "data": {"overview": {
            field: {"all": {"home": 6, "away": 0}, "first_half": None}
            for field in ("fouls", "corner_kicks", "total_shots", "shots_on_target",
                          "yellow_cards", "red_cards")
        }}}

    def review(self):
        return validate_stats(self.schema, self.fixture, json.dumps(self.detail).encode(),
                              json.dumps(self.stats).encode(), observed_utc="2026-12-18T07:00:00Z")

    def test_complete_zero_is_preserved_and_cards_are_diagnostic_only(self):
        result = self.review()
        self.assertTrue(result["verified_90m"])
        self.assertTrue(result["complete_core"])
        self.assertIn("yellow_cards", result["both_sides_fields"])
        self.assertFalse(result["modeling_cards"])

    def test_wrong_team_missing_echo_or_competition_rejected(self):
        self.stats["event"] = {"home_team_id": "team_away"}
        with self.assertRaisesRegex(self.schema.Stop, "ENG_STATS_SCOPE_MISMATCH"):
            self.review()
        del self.stats["match_id"]
        with self.assertRaisesRegex(self.schema.Stop, "ENG_STATS_MATCH_ID_NOT_VERIFIED"):
            self.review()
        self.detail["data"]["competition_id"] = "competition_pol"
        with self.assertRaisesRegex(self.schema.Stop, "ENG_DETAIL_ID_MISMATCH"):
            self.review()

    def test_extra_time_or_unknown_period_rejected(self):
        score = self.detail["data"]["score"]
        score["went_to_extra_time"] = True
        with self.assertRaisesRegex(self.schema.Stop, "NON_REGULATION_MATCH"):
            self.review()
        del score["went_to_extra_time"]
        with self.assertRaisesRegex(self.schema.Stop, "REGULATION_SCOPE_UNVERIFIED"):
            self.review()

    def test_null_not_counted_bool_rejected_and_on_target_bounded(self):
        shots = self.stats["data"]["overview"]["shots_on_target"]["all"]
        shots["away"] = None
        self.assertFalse(self.review()["complete_core"])
        shots["away"] = True
        with self.assertRaisesRegex(self.schema.Stop, "INVALID_INTEGER"):
            self.review()
        shots["away"] = 1
        with self.assertRaisesRegex(self.schema.Stop, "ON_TARGET_EXCEEDS_TOTAL"):
            self.review()


if __name__ == "__main__":
    unittest.main()
