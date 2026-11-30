"""Regression tests for tactical resources, actions and combos.

Run with:  py -m unittest discover -s tests -t .
"""

import unittest

import tactics
from movesets import get_moveset
from synergies import WEAPON_ORDER


class TacticalActionCoverageTests(unittest.TestCase):
    def test_original_five_actions_are_unchanged(self):
        self.assertEqual(
            tactics.ORIGINAL_ACTIONS,
            (
                "Parry High",
                "Parry Low",
                "Dash Slash",
                "Feint",
                "Iaido Strike",
            ),
        )

    def test_every_weapon_has_offence_defence_and_special(self):
        for weapon in WEAPON_ORDER:
            actions = tactics.actions_for_weapon(weapon)
            self.assertIn("Weapon Art", actions, weapon)
            self.assertTrue(
                any(action in tactics.TACTICAL_ACTIONS[:5] for action in actions),
                weapon,
            )
            self.assertTrue(
                any(action in ("Guard", "Dodge", "Retreat") for action in actions),
                weapon,
            )

    def test_weapons_do_not_all_share_every_move(self):
        action_sets = {
            weapon: set(tactics.actions_for_weapon(weapon))
            for weapon in WEAPON_ORDER
        }
        self.assertGreater(len({frozenset(s) for s in action_sets.values()}), 1)
        self.assertNotEqual(
            action_sets["dual_blades"], action_sets["nodachi"]
        )
        # No single weapon should own the entire tactical pool.
        full_pool = set(tactics.TACTICAL_ACTIONS)
        for weapon, actions in action_sets.items():
            self.assertNotEqual(actions, full_pool, weapon)

    def test_grouped_actions_include_every_action_once(self):
        grouped = tactics.grouped_actions_for_weapon("kage")
        flat = [action for _, group in grouped for action in group]
        self.assertEqual(len(flat), len(set(flat)))
        for action in tactics.ORIGINAL_ACTIONS:
            self.assertIn(action, flat)
        for action in tactics.actions_for_weapon("kage"):
            self.assertIn(action, flat)


class StaminaTests(unittest.TestCase):
    def test_costs_are_positive_and_speed_adjusted(self):
        fast = get_moveset("dual_blades", "Hasso")
        slow = get_moveset("nodachi", "Jodan")
        self.assertLess(
            tactics.stamina_cost("Iaido Strike", fast),
            tactics.stamina_cost("Iaido Strike", slow),
        )
        for action in tactics.TACTICAL_ACTIONS:
            self.assertGreaterEqual(tactics.stamina_cost(action), 0)

    def test_spending_stamina_reports_exhaustion(self):
        remaining, exhausted = tactics.spend_stamina(20, 12)
        self.assertEqual(remaining, 8)
        self.assertFalse(exhausted)
        remaining, exhausted = tactics.spend_stamina(8, 12)
        self.assertEqual(remaining, 0)
        self.assertTrue(exhausted)

    def test_stamina_regeneration_is_capped(self):
        self.assertEqual(tactics.regenerate_stamina(0), tactics.STAMINA_REGEN)
        self.assertEqual(
            tactics.regenerate_stamina(tactics.STAMINA_MAX),
            tactics.STAMINA_MAX,
        )
        self.assertEqual(tactics.stamina_gain("Recover"), 28)
        self.assertEqual(tactics.stamina_gain("Heavy Attack"), 0)


class PostureTests(unittest.TestCase):
    def test_posture_break_resets_to_partial_guard(self):
        posture, broke = tactics.apply_posture_damage(10, 15)
        self.assertTrue(broke)
        self.assertEqual(posture, tactics.POSTURE_RESET_AFTER_BREAK)
        posture, broke = tactics.apply_posture_damage(80, 10)
        self.assertFalse(broke)
        self.assertEqual(posture, 70)

    def test_posture_regeneration_is_capped(self):
        self.assertEqual(
            tactics.regenerate_posture(tactics.POSTURE_MAX),
            tactics.POSTURE_MAX,
        )
        self.assertEqual(tactics.regenerate_posture(0), tactics.POSTURE_REGEN)

    def test_guard_break_and_sweep_pressure_posture(self):
        guard_break = tactics.resolve_tactical_action(
            "Guard Break", "high", "Chudan"
        )
        light = tactics.resolve_tactical_action("Light Attack", "high", "Chudan")
        guard_enemy, _ = tactics.posture_damage("Guard Break", "high", guard_break)
        light_enemy, _ = tactics.posture_damage("Light Attack", "high", light)
        self.assertGreater(guard_enemy, light_enemy)

    def test_parry_success_restores_player_posture(self):
        result = {"enemy_damage": 0, "player_damage": 0, "parry_success": True}
        enemy_posture, player_posture = tactics.posture_damage(
            "Parry High", "high", result
        )
        self.assertEqual(player_posture, 0)
        self.assertGreater(enemy_posture, 0)


class TacticalResolutionTests(unittest.TestCase):
    def test_light_attack_punishes_a_feint(self):
        punished = tactics.resolve_tactical_action(
            "Light Attack", "feint", "Chudan"
        )
        traded = tactics.resolve_tactical_action(
            "Light Attack", "high", "Chudan"
        )
        self.assertGreater(punished["enemy_damage"], traded["enemy_damage"])

    def test_dodge_slips_cuts_but_not_a_heavy_charge(self):
        clean = tactics.resolve_tactical_action("Dodge", "high", "Chudan")
        heavy = tactics.resolve_tactical_action("Dodge", "heavy", "Chudan")
        self.assertEqual(clean["player_damage"], 0)
        self.assertGreater(heavy["player_damage"], 0)

    def test_sidestep_is_the_heavy_charge_answer(self):
        result = tactics.resolve_tactical_action("Sidestep", "heavy", "Chudan")
        self.assertEqual(result["player_damage"], 0)

    def test_guard_costs_less_than_a_wrong_read(self):
        guard = tactics.resolve_tactical_action("Guard", "heavy", "Chudan")
        recover = tactics.resolve_tactical_action("Recover", "heavy", "Chudan")
        self.assertLess(guard["player_damage"], recover["player_damage"])

    def test_weapon_art_needs_a_compatible_moveset(self):
        no_style = tactics.resolve_tactical_action("Weapon Art", "high", "Chudan")
        self.assertGreater(no_style["player_damage"], 0)
        styled = tactics.resolve_tactical_action(
            "Weapon Art", "high", "Chudan", get_moveset("kage", "Chudan")
        )
        self.assertGreaterEqual(styled["enemy_damage"], 9)


class ComboTests(unittest.TestCase):
    def test_three_beat_combo_builds_and_finishes(self):
        tracker = tactics.ComboTracker()
        first = tracker.register("Thrust")
        second = tracker.register("Heavy Attack")
        third = tracker.register("Sweep")
        self.assertEqual(first["bonus"], 0)
        self.assertEqual(second["bonus"], 1)
        self.assertEqual(third["bonus"], 2)
        self.assertTrue(third["finisher"])

    def test_finisher_forces_a_recovery_beat(self):
        tracker = tactics.ComboTracker()
        for action in ("Thrust", "Heavy Attack", "Sweep"):
            tracker.register(action)
        recovery = tracker.register("Light Attack")
        self.assertEqual(recovery["bonus"], -1)
        self.assertLessEqual(tracker.step, 1)

    def test_repeating_the_same_cut_is_read(self):
        tracker = tactics.ComboTracker()
        tracker.register("Thrust")
        repeated = tracker.register("Thrust")
        self.assertEqual(repeated["bonus"], -1)

    def test_defensive_action_resets_the_chain(self):
        tracker = tactics.ComboTracker()
        tracker.register("Thrust")
        tracker.register("Heavy Attack")
        reset = tracker.register("Guard")
        self.assertEqual(reset["step"], 0)
        self.assertFalse(reset["finisher"])
        self.assertEqual(tracker.sequence, [])

    def test_sequence_is_bounded(self):
        tracker = tactics.ComboTracker()
        for action in ("Thrust", "Heavy Attack", "Sweep", "Thrust"):
            tracker.register(action)
        self.assertLessEqual(len(tracker.sequence), 3)


if __name__ == "__main__":
    unittest.main()
