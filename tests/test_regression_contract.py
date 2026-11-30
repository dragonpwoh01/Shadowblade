"""Contract regression tests for the whole tactical evolution.

These pin content that must survive the new systems: twenty stages,
six weapons, eight stances, twenty-seven compatible pairs, the original
five actions, separate saves, and a persistent memory restart.

Run with:  py -m unittest discover -s tests -t .
"""

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rich.console import Console

import combat
import enemy_memory
import tactics
from animation import animator
from content import REGIONS, STAGES
from enemy_ai import FightObserver
from enemy_memory import EnemyMemory
from movesets import get_moveset
from progress import load_unlocked_stances, save_unlocked_stances
from run_state import RunState
from synergies import WEAPON_ORDER, WEAPON_STANCE_COMPATIBILITY

EXPECTED_STAGES = [
    (1, "Ashen Ronin", 16, "regular"),
    (2, "Wandering Swordsman", 16, "regular"),
    (3, "Ashen Spearman", 18, "regular"),
    (4, "Bandit Duelist", 17, "regular"),
    (5, "Wandering Swordsman", 17, "regular"),
    (6, "Corrupted Samurai", 20, "regular"),
    (7, "Ashen Spearman Elite", 20, "regular"),
    (8, "Wandering Swordsman Elite", 21, "regular"),
    (9, "Ronin Veteran", 22, "regular"),
    (10, "Ronin of the Ash Gate", 26, "boss"),
    (11, "Mistbound Wanderer", 22, "regular"),
    (12, "Reed Stalker", 23, "regular"),
    (13, "Lantern Keeper", 23, "regular"),
    (14, "Drowned Spearman", 24, "regular"),
    (15, "Pale Tide Ronin", 24, "regular"),
    (16, "Bell-Rope Duelist", 25, "regular"),
    (17, "Bog Ambusher", 25, "regular"),
    (18, "Moonlit Sentinel", 26, "regular"),
    (19, "Tideworn Champion", 27, "regular"),
    (20, "Warden of the Drowned Gate", 34, "boss"),
]


class ContentContractTests(unittest.TestCase):
    def test_twenty_stages_are_unchanged(self):
        actual = [
            (stage["stage"], stage["name"], stage["hp"], stage["kind"])
            for stage in STAGES
        ]
        self.assertEqual(actual, EXPECTED_STAGES)

    def test_two_regions_and_four_boss_rewards(self):
        self.assertEqual([region["key"] for region in REGIONS],
                         ["ashen", "mistveil"])
        self.assertEqual(REGIONS[0]["boss_reward"], "ash_gate_katana")
        self.assertEqual(REGIONS[1]["boss_reward"], "tidebound_tachi")

    def test_six_weapons_and_eight_stances(self):
        self.assertEqual(len(WEAPON_ORDER), 6)
        self.assertEqual(len(combat.STANCE_ORDER), 4)
        self.assertEqual(len(combat.SECRET_STANCE_ORDER), 4)
        self.assertEqual(len(combat.STANCES), 8)

    def test_twenty_seven_compatible_pairs(self):
        pairs = [
            (weapon, stance)
            for weapon in WEAPON_ORDER
            for stance in WEAPON_STANCE_COMPATIBILITY[weapon]
        ]
        self.assertEqual(len(pairs), 27)
        self.assertEqual(len(set(pairs)), 27)

    def test_original_five_actions_are_unchanged(self):
        self.assertEqual(combat.ACTIONS, [
            "Parry High",
            "Parry Low",
            "Dash Slash",
            "Feint",
            "Iaido Strike",
        ])


class MovesetContractTests(unittest.TestCase):
    def test_every_pair_resolves_every_unlocked_tactical_action(self):
        for weapon in WEAPON_ORDER:
            for stance in WEAPON_STANCE_COMPATIBILITY[weapon]:
                moveset = get_moveset(weapon, stance)
                self.assertIsNotNone(moveset, (weapon, stance))
                for action in tactics.actions_for_weapon(weapon):
                    for intent in ("high", "low", "heavy", "feint"):
                        result = tactics.resolve_tactical_action(
                            action, intent, stance, moveset
                        )
                        self.assertEqual(result["tactical_action"], action)
                        self.assertGreaterEqual(result["enemy_damage"], 0)
                        self.assertGreaterEqual(result["player_damage"], 0)

    def test_every_pair_has_a_weapon_art(self):
        for weapon in WEAPON_ORDER:
            for stance in WEAPON_STANCE_COMPATIBILITY[weapon]:
                moveset = get_moveset(weapon, stance)
                result = tactics.resolve_tactical_action(
                    "Weapon Art", "high", stance, moveset
                )
                self.assertGreaterEqual(result["enemy_damage"], 9)

    def test_each_weapon_has_a_distinct_tactical_pool(self):
        pools = {
            weapon: frozenset(tactics.actions_for_weapon(weapon))
            for weapon in WEAPON_ORDER
        }
        self.assertEqual(len(set(pools.values())), len(WEAPON_ORDER))


class SaveIsolationTests(unittest.TestCase):
    def test_memory_and_progress_never_share_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            progress_file = os.path.join(folder, "progress.json")
            memory_file = os.path.join(folder, "enemy_memory.json")
            with mock.patch.dict(os.environ, {
                "SHADOWBLADE_PROGRESS_FILE": progress_file,
                "SHADOWBLADE_MEMORY_FILE": memory_file,
            }, clear=False):
                save_unlocked_stances({"Kagebushi"})
                memory = EnemyMemory()
                observer = FightObserver()
                observer.record("Parry High", "low", {"parry_success": True})
                memory.record_encounter(
                    {"name": "Ashen Ronin", "fighter": "aggressor", "stage": 1},
                    observer.summary(),
                    "win",
                )

                self.assertEqual(load_unlocked_stances(), {"Kagebushi"})
                progress = json.loads(Path(progress_file).read_text(
                    encoding="utf-8"
                ))
                saved_memory = json.loads(Path(memory_file).read_text(
                    encoding="utf-8"
                ))
                self.assertEqual(progress, {"stances": ["Kagebushi"]})
                self.assertNotIn("stances", saved_memory)
                self.assertIn("records", saved_memory)

    def test_memory_survives_a_process_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "enemy_memory.json"
            enemy = {"name": "Ashen Ronin", "fighter": "aggressor", "stage": 1}
            observer = FightObserver()
            for _ in range(6):
                observer.record("Parry High", "low", {"parry_success": True})

            first = EnemyMemory(path)
            first.record_encounter(enemy, observer.summary(), "win")
            first.record_encounter(enemy, observer.summary(), "loss")

            restarted = EnemyMemory(path)
            familiar = restarted.familiarity(enemy)
            self.assertEqual(familiar["encounters"], 2)
            self.assertEqual(familiar["label"], "Familiar")
            self.assertGreater(restarted.summary_for(enemy)["samples"], 0)
            self.assertTrue(restarted.notes_for(enemy))

    def test_family_memory_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "enemy_memory.json"
            first = EnemyMemory(path)
            observer = FightObserver()
            observer.record("Guard", "heavy", {"player_damage": 4})
            first.record_encounter(
                {"name": "Ashen Ronin", "fighter": "aggressor", "stage": 1},
                observer.summary(),
                "loss",
            )
            restarted = EnemyMemory(path)
            relative = {
                "name": "The Ashen Brute", "fighter": "aggressor", "stage": 5
            }
            self.assertGreater(restarted.summary_for(relative)["samples"], 0)


class PlayableStagesTests(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.original_console = combat.console
        self.original_select = combat.questionary.select
        self.original_settings = animator.current_settings()
        combat.console = Console(
            file=self.output,
            width=90,
            force_terminal=False,
            color_system=None,
            legacy_windows=False,
        )
        animator.configure({"animation_speed": "instant"})

    def tearDown(self):
        combat.console = self.original_console
        combat.questionary.select = self.original_select
        animator.configure(self.original_settings)

    def test_every_stage_can_reach_a_victory(self):
        class Prompt:
            def ask(self):
                return "Heavy Attack"

        class Rng:
            def random(self):
                return 1.0

            def choice(self, items):
                return items[0]

        with tempfile.TemporaryDirectory() as folder:
            memory = EnemyMemory(Path(folder) / "enemy_memory.json")
            for stage in STAGES:
                state = RunState("Chudan")
                state.stage = stage["stage"]
                enemy = state.current_enemy()
                enemy["hp"] = 1
                enemy["stage"] = stage["stage"]
                # Force a first turn that a heavy cut can punish.
                enemy["weights"] = {"feint": 1}
                enemy["weights_cycle"] = None
                if enemy.get("phases"):
                    for phase in enemy["phases"]:
                        phase["weights"] = {"feint": 1}
                combat.questionary.select = lambda *a, **k: Prompt()
                result = combat.play_fight(
                    enemy, "Chudan", state.player_combat_state(), Rng(), memory
                )
                self.assertEqual(
                    result["outcome"], "victory", stage["stage"]
                )
            self.assertEqual(memory.career()["encounters"], 20)

    def test_both_bosses_use_tactical_phases(self):
        bosses = [stage for stage in STAGES if stage["kind"] == "boss"]
        self.assertEqual(len(bosses), 2)
        for boss in bosses:
            phases = combat.boss_phases(boss)
            self.assertEqual(len(phases), 3, boss["name"])
            self.assertEqual(phases[-1]["min_health_pct"], 0.0)


if __name__ == "__main__":
    unittest.main()
