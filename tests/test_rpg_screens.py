"""Tests for the RPG codex screens.

Run with:  py -m unittest discover -s tests -t .
"""

import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rich.console import Console

import rpg_screens
from content import MINIBOSSES, STAGES
from enemy_ai import FightObserver
from enemy_memory import EnemyMemory
from run_state import RunState
from synergies import WEAPON_ORDER


class FakePrompt:
    def __init__(self, value):
        self.value = value

    def ask(self):
        return self.value


def select_answers(answers):
    queue = list(answers)

    def fake_select(*args, **kwargs):
        return FakePrompt(queue.pop(0) if queue else None)

    return fake_select


def enemy_profile():
    return {"name": "Ashen Ronin", "fighter": "aggressor", "stage": 1}


class CodexBuilderTests(unittest.TestCase):
    def setUp(self):
        self.state = RunState("Chudan")
        self.state.add_item("healing_elixir")
        self.state.sharpened_edge = 2
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "enemy_memory.json"
        self.memory = EnemyMemory(self.path)

    def tearDown(self):
        self.directory.cleanup()

    def test_profile_lines_show_run_resources(self):
        lines = rpg_screens.profile_lines(self.state)
        text = "\n".join(lines)
        self.assertIn("CHŪDAN", text)
        self.assertIn("Health", text)
        self.assertIn("15/15", text)
        self.assertIn("Weapons carried", text)
        self.assertIn("Healing Elixir", text)
        self.assertEqual(rpg_screens.profile_lines(None), [])

    def test_armory_lists_all_six_weapons_and_compatible_forms(self):
        lines = rpg_screens.armory_lines(self.state)
        text = "\n".join(lines)
        for weapon in WEAPON_ORDER:
            self.assertIn(rpg_screens.WEAPONS[weapon]["name"], text)
        self.assertIn("Balanced Shadow", text)
        self.assertGreaterEqual(text.count("🟢"), 27)

    def test_bestiary_lists_every_stage_and_miniboss(self):
        lines = rpg_screens.bestiary_lines(self.memory)
        text = "\n".join(lines)
        for enemy in STAGES:
            self.assertIn(enemy["name"], text)
        for enemy in MINIBOSSES.values():
            self.assertIn(enemy["name"], text)
        self.assertIn("Berserker", text)
        self.assertIn("Master", text)

    def test_bestiary_uses_familiarity(self):
        observer = FightObserver()
        observer.record("Parry High", "low", {"parry_success": True})
        self.memory.record_encounter(
            enemy_profile(), observer.summary(), "win"
        )
        lines = rpg_screens.bestiary_lines(self.memory)
        self.assertTrue(any("Glimpsed" in line for line in lines))

    def test_intelligence_reports_learned_habits(self):
        observer = FightObserver()
        for _ in range(10):
            observer.record("Parry High", "low", {"parry_success": True})
        self.memory.record_encounter(
            enemy_profile(), observer.summary(), "win"
        )
        lines = rpg_screens.intelligence_lines(
            self.memory, enemy_profile()
        )
        text = "\n".join(lines)
        self.assertIn("Ashen Ronin", text)
        self.assertIn("Berserker", text)
        self.assertIn("high parries", text)
        self.assertIn("Encounters", text)

    def test_intelligence_handles_unknown_fighter(self):
        lines = rpg_screens.intelligence_lines(
            self.memory, {"name": "Nobody", "fighter": "unknown", "stage": 0}
        )
        self.assertIn("Unknown", "\n".join(lines))

    def test_history_reports_totals_and_recent_duels(self):
        observer = FightObserver()
        observer.record("Heavy Attack", "feint", {"enemy_damage": 9})
        self.memory.record_encounter(
            enemy_profile(), observer.summary(), "win"
        )
        self.memory.record_encounter(
            enemy_profile(), observer.summary(), "loss"
        )
        lines = rpg_screens.history_lines(self.memory, self.state)
        text = "\n".join(lines)
        self.assertIn("Duels: 2", text)
        self.assertIn("Victories: 1", text)
        self.assertIn("Defeats: 1", text)
        self.assertIn("Current run: Stage 1/20", text)
        self.assertIn("ASHEN RONIN", text.upper())

    def test_history_works_without_memory(self):
        with mock.patch.object(rpg_screens, "_memory_or_none", return_value=None):
            text = "\n".join(rpg_screens.history_lines(None, self.state))
        self.assertIn("Duels: 0", text)


class CodexScreenTests(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.console = Console(
            file=self.output,
            width=100,
            force_terminal=False,
            color_system=None,
            legacy_windows=False,
        )
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "enemy_memory.json"
        self.memory = EnemyMemory(self.path)
        observer = FightObserver()
        observer.record("Parry High", "low", {"parry_success": True})
        self.memory.record_encounter(
            enemy_profile(), observer.summary(), "win"
        )

    def tearDown(self):
        self.directory.cleanup()

    def test_codex_hub_opens_every_screen(self):
        answers = [
            "Character profile",
            "Armory & mastery",
            "Bestiary",
            "Enemy intelligence",
            "Ashen Ronin",
            "Combat history",
            "Return",
        ]
        with mock.patch.object(
            rpg_screens.questionary, "select", side_effect=select_answers(answers)
        ):
            rpg_screens.codex_menu(self.console, RunState("Chudan"), self.memory)
        text = self.output.getvalue()
        self.assertIn("CHARACTER PROFILE", text)
        self.assertIn("ARMORY & MASTERY", text)
        self.assertIn("BESTIARY", text)
        self.assertIn("ENEMY INTELLIGENCE", text)
        self.assertIn("COMBAT HISTORY", text)

    def test_intelligence_without_records_shows_guidance(self):
        empty = EnemyMemory(Path(self.directory.name) / "empty.json")
        rpg_screens.show_intelligence(self.console, empty)
        self.assertIn("No enemy has read you yet", self.output.getvalue())

    def test_codex_can_be_opened_before_a_run(self):
        with mock.patch.object(
            rpg_screens.questionary,
            "select",
            side_effect=select_answers(["Bestiary", "Return"]),
        ):
            rpg_screens.codex_menu(self.console, None, self.memory)
        self.assertIn("BESTIARY", self.output.getvalue())


if __name__ == "__main__":
    unittest.main()
