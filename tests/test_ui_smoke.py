"""Presentation smoke tests for the cinematic terminal screens.

These tests render every major screen into a StringIO console in instant
mode. They verify that the UI layer completes and prints its key labels;
they never exercise or alter combat balance.
"""

import io
import json
import os
import random
import tempfile
import unittest
from unittest import mock

from rich.console import Console

import main
from animation import animator
from content import MINIBOSSES, REGIONS
from run_state import RunState

FIRST_CHOICE = object()


class FakePrompt:
    def __init__(self, value):
        self.value = value

    def ask(self):
        return self.value


def select_answers(answers):
    """Build a questionary.select replacement from a list of answers."""
    queue = list(answers)

    def fake_select(*args, **kwargs):
        value = queue.pop(0) if queue else None
        if value is FIRST_CHOICE:
            choices = kwargs.get("choices") or []
            value = choices[0] if choices else None
        return FakePrompt(value)

    return fake_select


class PresentationSmokeTests(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.console = Console(
            file=self.output,
            width=100,
            force_terminal=False,
            color_system=None,
            legacy_windows=False,
        )
        self.original_console = main.console
        self.original_settings = animator.current_settings()
        main.console = self.console
        animator.configure({"animation_speed": "instant"})

    def tearDown(self):
        main.console = self.original_console
        animator.configure(self.original_settings)

    def text(self):
        return self.output.getvalue()

    def reset_output(self):
        self.output.seek(0)
        self.output.truncate(0)

    def test_title_instructions_and_encounter_intro(self):
        state = RunState("Chudan", rng=random.Random(1))
        enemy = state.current_enemy()
        gate = animator.intro_gate()

        main.show_title()
        self.assertIn("SHADOW BLADE", self.text())
        self.assertIn("A DUEL OF READ AND RUIN", self.text())

        main.show_instructions()
        self.assertIn("HOW TO DUEL", self.text())

        main.show_region_introduction(REGIONS[1], gate)
        self.assertIn("A NEW REGION", self.text())
        self.assertIn("Mistveil Lowlands".upper(), self.text().upper())

        self.reset_output()
        main.show_stage_banner(state, enemy, gate)
        self.assertIn("THE ATMOSPHERE", self.text())
        self.assertIn("THE ENEMY", self.text())
        self.assertIn(enemy["name"].upper(), self.text())

        main.show_enemy_introduction(enemy, gate)
        self.assertIn("FIGHTER IDENTITY", self.text())
        self.assertIn("SCOUT INTELLIGENCE", self.text())

    def test_inventory_armory_and_reward_screens(self):
        state = RunState("Chudan", rng=random.Random(2))
        state.add_item("healing_elixir")
        state.add_sharpened_edge(1)

        main.show_inventory(state)
        self.assertIn("INVENTORY", self.text())
        self.assertIn("Health: 15/15", self.text())
        self.assertIn("Sharpened Edge", self.text())

        self.reset_output()
        with mock.patch.object(
            main.questionary, "select", side_effect=select_answers([FIRST_CHOICE])
        ):
            main.switch_weapon(state)
        self.assertIn("THE ARMORY", self.text())
        self.assertIn("Synergy", self.text())
        self.assertIn("already in your hands", self.text())

        self.reset_output()
        with mock.patch.object(
            main.questionary, "select", side_effect=select_answers([FIRST_CHOICE])
        ):
            main.choose_reward(state)
        self.assertIn("SPOIL CLAIMED", self.text())

        self.reset_output()
        miniboss_key = next(iter(MINIBOSSES))
        rewards = state.grant_miniboss_rewards(miniboss_key)
        main.show_miniboss_rewards(rewards, miniboss_key)
        self.assertIn("MINI-BOSS SPOILS", self.text())
        self.assertIn("Guaranteed reward", self.text())

        self.reset_output()
        main.show_boss_reward(REGIONS[0], True)
        self.assertIn("MAJOR VICTORY REWARD", self.text())
        self.assertIn("LEGENDARY BLADE", self.text())

    def test_completion_defeat_and_fight_result_screens(self):
        state = RunState("Chudan", rng=random.Random(3))
        state.stage = 10
        main.show_completion(state)
        self.assertIn("ASHEN PROVINCE COMPLETE", self.text())

        self.reset_output()
        state.stage = 20
        main.show_completion(state)
        self.assertIn("MISTVEIL LOWLANDS COMPLETE", self.text().upper())

        self.reset_output()
        main.show_run_defeat(state)
        self.assertIn("RUN OVER", self.text())

        self.reset_output()
        main.show_fight_result("victory", {"name": "Ashen Ronin"})
        self.assertIn("Ashen Ronin falls.", self.text())

        self.reset_output()
        main.show_fight_result("defeat", {"name": "Ashen Ronin"})
        self.assertIn("Your blade falls to the dust.", self.text())

    def test_stance_preparation_and_settings_screens(self):
        state = RunState("Chudan", rng=random.Random(4))
        enemy = state.current_enemy()

        with mock.patch.object(
            main.questionary, "select", side_effect=select_answers([FIRST_CHOICE])
        ):
            stance = main.choose_stance(unlocked=set())
        self.assertIn(stance, main.STANCES)
        self.assertIn("CHOOSE YOUR STANCE", self.text())

        self.reset_output()
        with mock.patch.object(
            main.questionary,
            "select",
            side_effect=select_answers(["Continue to the duel"]),
        ):
            self.assertEqual(main.preparation_menu(state, enemy), "continue")
        self.assertIn("PREPARATION", self.text())

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.json")
            with mock.patch.dict(
                os.environ, {"SHADOWBLADE_SETTINGS_FILE": path}, clear=False
            ), mock.patch.object(
                main.questionary,
                "select",
                side_effect=select_answers(["Back"]),
            ):
                main.presentation_settings_menu()
            with open(path, encoding="utf-8") as handle:
                saved = json.load(handle)
        self.assertEqual(saved["animation_speed"], "instant")

    def test_skipped_intro_prints_everything_without_delays(self):
        state = RunState("Chudan", rng=random.Random(5))
        enemy = state.current_enemy()
        gate = {"skip": True}
        main.show_stage_banner(state, enemy, gate)
        main.show_enemy_introduction(enemy, gate)
        self.assertIn(enemy["name"].upper(), self.text())
        self.assertIn("SCOUT INTELLIGENCE", self.text())


if __name__ == "__main__":
    unittest.main()
