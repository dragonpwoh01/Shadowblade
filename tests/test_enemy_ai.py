"""Tests for adaptive enemy personalities and observation.

Run with:  py -m unittest discover -s tests -t .
"""

import random
import unittest

import enemy_ai
from content import FIGHTER_TYPES, STAGES
from late_content import MISTVEIL_STAGES


class PersonalityTests(unittest.TestCase):
    def test_every_fighter_has_a_personality(self):
        fighters = set(FIGHTER_TYPES) | {
            stage["fighter"] for stage in STAGES if "fighter" in stage
        } | {
            stage["fighter"]
            for stage in MISTVEIL_STAGES
            if "fighter" in stage
        }
        for fighter in fighters:
            name = enemy_ai.PERSONALITY_BY_FIGHTER.get(fighter)
            self.assertIn(name, enemy_ai.PERSONALITIES, fighter)

    def test_boss_defaults_to_master(self):
        self.assertEqual(
            enemy_ai.personality_for({"kind": "boss", "fighter": "unknown"}),
            "Master",
        )

    def test_explicit_personality_wins(self):
        self.assertEqual(
            enemy_ai.personality_for({
                "kind": "boss",
                "fighter": "ash_gate",
                "personality": "Berserker",
            }),
            "Berserker",
        )

    def test_each_personality_has_bias_and_limits(self):
        for name, data in enemy_ai.PERSONALITIES.items():
            self.assertEqual(set(data["bias"]), set(enemy_ai.ATTACK_KEYS), name)
            self.assertGreater(data["adapt_strength"], 0)
            self.assertLessEqual(data["adapt_strength"], 1)
            self.assertGreaterEqual(data["mistake_chance"], 0)
            self.assertLessEqual(data["mistake_chance"], 1)


class FamilyTests(unittest.TestCase):
    def test_action_families(self):
        cases = {
            "Parry High": "parry_high",
            "Parry Low": "parry_low",
            "Guard": "block",
            "Dodge": "dodge",
            "Sidestep": "sidestep",
            "Iaido Strike": "iaido",
            "Dash Slash": "dash",
            "Heavy Attack": "attack",
            "Weapon Art": "attack",
            "Iron Reversal": "technique",
            "Feint": "feint",
        }
        for action, family in cases.items():
            self.assertEqual(enemy_ai.action_family(action), family, action)


class ObserverTests(unittest.TestCase):
    def test_observer_counts_turns_and_outcomes(self):
        observer = enemy_ai.FightObserver()
        observer.record("Parry High", "low", {
            "parry_success": True, "enemy_damage": 7, "player_damage": 0,
        })
        observer.record("Guard", "heavy", {"player_damage": 4})
        summary = observer.summary()
        self.assertEqual(summary["turns"], 2)
        self.assertEqual(summary["families"]["parry_high"], 1)
        self.assertEqual(summary["outcomes"]["parry_successes"], 1)
        self.assertEqual(summary["outcomes"]["damage_dealt"], 7)
        self.assertEqual(summary["outcomes"]["won_exchanges"], 1)

    def test_recent_actions_are_bounded(self):
        observer = enemy_ai.FightObserver(max_recent=4)
        for action in ("Thrust", "Sweep", "Heavy Attack", "Guard", "Dodge"):
            observer.record(action, "high")
        self.assertEqual(len(observer.summary()["recent_actions"]), 4)

    def test_combo_patterns_are_recorded_and_bounded(self):
        observer = enemy_ai.FightObserver(max_patterns=3)
        for action in ("Thrust", "Sweep", "Heavy Attack", "Thrust",
                       "Light Attack", "Guard Break", "Thrust", "Sweep"):
            observer.record(action, "high")
        summary = observer.summary()
        self.assertTrue(summary["patterns"])
        self.assertLessEqual(len(summary["patterns"]), 3)

    def test_non_offensive_action_breaks_the_pattern_run(self):
        observer = enemy_ai.FightObserver()
        observer.record("Feint", "high")
        observer.record("Thrust", "high")
        self.assertEqual(summary_patterns(observer), {})

    def test_summary_from_record_caps_old_evidence(self):
        record = {
            "samples": 5000,
            "families": {"parry_high": 900},
            "intents": {"low": 100},
            "outcomes": {},
            "patterns": {},
        }
        summary = enemy_ai.summary_from_record(record, max_samples=200)
        self.assertEqual(summary["samples"], 200)
        self.assertEqual(summary["turns"], 200)

    def test_merge_summaries_adds_counters(self):
        first = enemy_ai.FightObserver()
        first.record("Parry High", "low")
        second = enemy_ai.FightObserver()
        second.record("Parry High", "low")
        merged = enemy_ai.merge_summaries(first.summary(), second.summary())
        self.assertEqual(merged["turns"], 2)
        self.assertEqual(merged["families"]["parry_high"], 2)


def summary_patterns(observer):
    return observer.summary()["patterns"]


class AdaptationTests(unittest.TestCase):
    def test_high_parry_habit_is_punished_with_low_and_feint(self):
        summary = {
            "turns": 20,
            "samples": 20,
            "families": {"parry_high": 10},
            "intents": {},
            "outcomes": {},
            "patterns": {},
        }
        base = {"high": 4, "low": 3, "heavy": 3, "feint": 1}
        before = enemy_ai.adaptive_weights(base, None, "Master")
        after = enemy_ai.adaptive_weights(base, summary, "Master")
        self.assertGreater(after["low"], before["low"])
        self.assertGreater(after["feint"], before["feint"])
        self.assertLess(after["high"], before["high"])

    def test_low_confidence_barely_changes_weights(self):
        summary = {
            "turns": 1,
            "samples": 1,
            "families": {"parry_high": 1},
            "intents": {},
            "outcomes": {},
            "patterns": {},
        }
        base = {"high": 4, "low": 3, "heavy": 3, "feint": 1}
        before = enemy_ai.adaptive_weights(base, None, "Master")
        after = enemy_ai.adaptive_weights(base, summary, "Master")
        for key in enemy_ai.ATTACK_KEYS:
            self.assertLess(abs(before[key] - after[key]), 0.15, key)

    def test_weights_stay_bounded_and_positive(self):
        summary = {
            "turns": 40,
            "samples": 40,
            "families": {
                "parry_high": 20,
                "parry_low": 20,
                "block": 20,
                "dodge": 20,
                "feint": 20,
                "iaido": 20,
            },
            "intents": {},
            "outcomes": {},
            "patterns": {},
        }
        base = {"high": 0, "low": 0, "heavy": 0, "feint": 0}
        weights = enemy_ai.adaptive_weights(base, summary, "Berserker")
        for attack in enemy_ai.ATTACK_KEYS:
            self.assertGreaterEqual(weights[attack], 1.0)
            self.assertLessEqual(weights[attack], 14.0)

    def test_zero_confidence_uses_personality_bias_only(self):
        summary = {
            "turns": 20,
            "samples": 20,
            "families": {"parry_high": 20},
            "intents": {},
            "outcomes": {},
            "patterns": {},
        }
        base = {"high": 4, "low": 3, "heavy": 3, "feint": 1}
        biased = enemy_ai.adaptive_weights(base, None, "Berserker")
        unlearned = enemy_ai.adaptive_weights(base, summary, "Berserker", 0.0)
        self.assertEqual(biased, unlearned)


class ChoiceTests(unittest.TestCase):
    def test_choices_respect_anti_repeat_rules(self):
        rng = random.Random(7)
        base = {"high": 2, "low": 2, "heavy": 2, "feint": 2}
        history = []
        for _ in range(60):
            attack = enemy_ai.choose_attack(
                base, None, "Master", rng, history
            )
            self.assertIn(attack, enemy_ai.ATTACK_KEYS)
            if len(history) >= 2:
                self.assertFalse(
                    attack == history[-1] == history[-2], history
                )
            if history and history[-1] == "heavy":
                self.assertNotEqual(attack, "heavy")
            if "feint" in history[-2:]:
                self.assertNotEqual(attack, "feint")
            history.append(attack)

    def test_mistake_path_still_returns_a_legal_attack(self):
        class ZeroRng:
            def random(self):
                return 0.0

        attack = enemy_ai.choose_attack(
            {"high": 1, "low": 1, "heavy": 1, "feint": 1},
            None, "Assassin", ZeroRng(), ["heavy"],
        )
        self.assertIn(attack, enemy_ai.ATTACK_KEYS)
        self.assertNotEqual(attack, "heavy")


class NoteTests(unittest.TestCase):
    def test_tendency_notes_describe_habits(self):
        summary = {
            "turns": 10,
            "samples": 10,
            "families": {"parry_high": 5, "feint": 3},
            "outcomes": {"parry_attempts": 6, "parry_successes": 5},
            "patterns": {"Thrust > Sweep": 2},
        }
        notes = enemy_ai.tendency_notes(summary)
        self.assertTrue(any("high parries" in note for note in notes))
        self.assertTrue(any("parries reliably" in note for note in notes))

    def test_no_notes_without_evidence(self):
        self.assertEqual(enemy_ai.tendency_notes(None), [])


if __name__ == "__main__":
    unittest.main()
