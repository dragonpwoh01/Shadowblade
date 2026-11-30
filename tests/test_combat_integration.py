"""Integration tests for the live tactical duel loop.

Run with:  py -m unittest discover -s tests -t .
"""

import io
import json
import tempfile
import unittest
from pathlib import Path

from rich.console import Console

import combat
from animation import animator
from enemy_ai import FightObserver
from enemy_memory import EnemyMemory
from movesets import get_moveset
from synergies import WEAPON_ORDER, WEAPON_STANCE_COMPATIBILITY


class FakePrompt:
    def __init__(self, value):
        self.value = value

    def ask(self):
        return self.value


class QueueSelect:
    """Return scripted values, then None to leave the duel."""

    def __init__(self, answers):
        self.answers = list(answers)

    def __call__(self, *args, **kwargs):
        if not self.answers:
            return FakePrompt(None)
        return FakePrompt(self.answers.pop(0))


class FixedRng:
    def random(self):
        return 1.0

    def choice(self, items):
        return items[0]


def player_state():
    return {
        "health": 15,
        "max_health": 15,
        "techniques": {},
        "items": {},
        "sharpened_edge": 0,
        "equipped_weapon": "kage",
    }


class MenuTests(unittest.TestCase):
    def test_menu_keeps_original_actions_and_adds_weapon_moves(self):
        choices = combat.combat_menu_choices([], None, "kage")
        actions = [choice for choice in choices if isinstance(choice, str)]
        for original in combat.ACTIONS:
            self.assertIn(original, actions)
        self.assertIn("Weapon Art", actions)
        self.assertIn("Light Attack", actions)
        self.assertIn("Guard", actions)

    def test_menu_groups_are_separators_not_actions(self):
        choices = combat.combat_menu_choices([], None, "nodachi")
        separators = [
            choice for choice in choices if not isinstance(choice, str)
        ]
        self.assertTrue(separators)
        self.assertTrue(
            any("ATTACK" in str(getattr(item, "title", ""))
                for item in separators)
        )

    def test_every_weapon_keeps_the_five_original_actions(self):
        for weapon in WEAPON_ORDER:
            actions = [
                choice for choice in combat.combat_menu_choices([], None, weapon)
                if isinstance(choice, str)
            ]
            for original in combat.ACTIONS:
                self.assertIn(original, actions, weapon)
            self.assertIn("Weapon Art", actions, weapon)

    def test_moveset_art_exists_for_every_compatible_pair(self):
        for weapon in WEAPON_ORDER:
            for stance in WEAPON_STANCE_COMPATIBILITY[weapon]:
                self.assertIsNotNone(get_moveset(weapon, stance))


class LiveTurnTests(unittest.TestCase):
    def test_boss_without_phase_data_gets_three_measures(self):
        from content import STAGES
        boss = dict(STAGES[9])
        phases = combat.boss_phases(boss)
        self.assertEqual(len(phases), 3)
        self.assertEqual(phases[0]["name"], "First Measure")
        self.assertEqual(
            phases[0]["weights"], boss["weights_cycle"][0]
        )
        self.assertEqual(combat.boss_phases({"kind": "regular"}), [])

    def test_special_turn_is_telegraphed_and_forced(self):
        special = {
            "name": "Crushing Wave",
            "attack": "heavy",
            "clue": "He gathers the whole tide behind one cut.",
            "every": 2,
            "bonus": 3,
        }
        turn = combat.build_live_enemy_turn(
            1, {"high": 1}, special=special, rng=FixedRng()
        )
        self.assertEqual(turn["attack"], "heavy")
        self.assertEqual(turn["tell"], "reliable")
        self.assertEqual(turn["special"], special)

    def test_clue_matches_the_chosen_attack(self):
        turn = combat.build_live_enemy_turn(
            0, {"low": 1}, rng=FixedRng(), personality="Guardian"
        )
        self.assertEqual(turn["attack"], "low")
        self.assertIn("low", turn["candidates"])

    def test_memory_hint_reports_familiarity(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "enemy_memory.json"
            memory = EnemyMemory(path)
            observer = FightObserver()
            observer.record("Parry High", "low", {"parry_success": True})
            enemy = {"name": "Ashen Ronin", "fighter": "aggressor", "stage": 1}
            memory.record_encounter(enemy, observer.summary(), "win")
            hint = combat.memory_hint_for(memory, enemy)
            self.assertIn("Glimpsed", hint)
            self.assertIn("1W", hint)


class DuelLoopTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.memory_path = Path(self.directory.name) / "enemy_memory.json"
        self.output = io.StringIO()
        self.original_console = combat.console
        self.original_select = combat.questionary.select
        self.original_settings = animator.current_settings()
        combat.console = Console(
            file=self.output,
            width=100,
            force_terminal=False,
            color_system=None,
            legacy_windows=False,
        )
        animator.configure({"animation_speed": "instant"})

    def tearDown(self):
        combat.console = self.original_console
        combat.questionary.select = self.original_select
        animator.configure(self.original_settings)
        self.directory.cleanup()

    def test_tactical_turn_updates_and_can_leave(self):
        combat.questionary.select = QueueSelect(["Light Attack"])
        enemy = {
            "name": "Ashen Ronin",
            "fighter": "aggressor",
            "hp": 20,
            "weights": {"high": 1},
            "tell_schedule": ["reliable"],
            "stage": 1,
        }
        memory = EnemyMemory(self.memory_path)
        result = combat.play_fight(
            enemy, "Chudan", player_state(), FixedRng(), memory
        )
        self.assertEqual(result["outcome"], "abandoned")
        text = self.output.getvalue()
        self.assertIn("Stamina", text)
        self.assertIn("Posture", text)
        self.assertIn("ATTACK", text)
        self.assertFalse(self.memory_path.exists())

    def test_victory_is_saved_to_enemy_memory(self):
        combat.questionary.select = QueueSelect(["Heavy Attack"])
        enemy = {
            "name": "Ashen Ronin",
            "fighter": "aggressor",
            "hp": 1,
            "weights": {"feint": 1},
            "tell_schedule": ["reliable"],
            "stage": 1,
        }
        memory = EnemyMemory(self.memory_path)
        result = combat.play_fight(
            enemy, "Chudan", player_state(), FixedRng(), memory
        )
        self.assertEqual(result["outcome"], "victory")
        self.assertTrue(self.memory_path.exists())

        saved = json.loads(self.memory_path.read_text(encoding="utf-8"))
        record = saved["records"]["individual:Ashen Ronin"]
        self.assertEqual(record["encounters"], 1)
        self.assertEqual(record["wins"], 1)
        self.assertGreater(record["samples"], 0)
        self.assertIn("family:aggressor", saved["records"])
        self.assertIn("faction:ashen", saved["records"])

    def test_memory_failure_does_not_break_the_duel(self):
        class BrokenMemory:
            def summary_for(self, enemy):
                return {}

            def familiarity(self, enemy):
                return {"encounters": 0}

            def notes_for(self, enemy):
                return []

            def record_encounter(self, *args, **kwargs):
                raise OSError("disk full")

        combat.questionary.select = QueueSelect(["Heavy Attack"])
        enemy = {
            "name": "Ashen Ronin",
            "fighter": "aggressor",
            "hp": 1,
            "weights": {"feint": 1},
            "tell_schedule": ["reliable"],
            "stage": 1,
        }
        result = combat.play_fight(
            enemy, "Chudan", player_state(), FixedRng(), BrokenMemory()
        )
        self.assertEqual(result["outcome"], "victory")


class ResourceRegressionTests(unittest.TestCase):
    def test_original_combat_actions_still_resolve_unchanged(self):
        baseline = combat.resolve_turn("Parry High", "high")
        self.assertEqual(baseline["enemy_damage"], combat.PARRY_COUNTER_DAMAGE)
        self.assertTrue(baseline["parry_success"])

    def test_tactical_actions_do_not_use_old_branch(self):
        self.assertIn("Light Attack", combat.tactics.TACTICAL_ACTIONS)
        result = combat.tactics.resolve_tactical_action(
            "Light Attack", "feint", "Chudan"
        )
        self.assertEqual(result["tactical_action"], "Light Attack")
        self.assertGreater(result["enemy_damage"], 0)


if __name__ == "__main__":
    unittest.main()
