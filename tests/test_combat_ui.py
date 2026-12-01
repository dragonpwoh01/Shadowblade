"""Tests for the persistent combat HUD, contextual buttons and input.

The terminal mouse backend is exercised through its event decoder and a
scripted backend. Real OS click delivery cannot be automated in a
headless test process; the Win32 record decoder and the screen hit-testing
are tested together so the click coordinate path is covered end to end.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rich.cells import cell_len

import combat
import combat_actions
import combat_ui
import terminal_input
from animation import animator
from combat_ui import CombatScreen, MenuScreen
from enemy_memory import EnemyMemory
from terminal_input import KeyEvent, MouseEvent, ScriptedInput


PLAYER = {
    "health": 15,
    "max_health": 15,
    "techniques": {},
    "items": {},
    "sharpened_edge": 0,
    "equipped_weapon": "kage",
}

ENEMY = {
    "name": "Ashen Ronin",
    "fighter": "aggressor",
    "hp": 20,
    "weights": {"high": 1},
    "tell_schedule": ["reliable"],
    "stage": 1,
}


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def make_screen(**kwargs):
    options = dict(
        headless=True,
        width=100,
        height=30,
        unlocked_stances=set(),
        input_backend=ScriptedInput([]),
    )
    options.update(kwargs)
    enemy = dict(options.pop("enemy", ENEMY))
    stance = options.pop("stance", "Chudan")
    player = dict(options.pop("player", PLAYER))
    return CombatScreen(enemy, stance, player, **options)


def click(screen, label, *, contains=False):
    screen._render(force=True)
    if contains:
        matches = [b for b in screen.buttons if label in b.label]
    else:
        matches = screen.buttons_with_label(label)
    assert matches, (label, [b.label for b in screen.buttons])
    button = matches[0]
    return screen.handle_event(
        MouseEvent((button.start + button.end) // 2, button.row)
    )


class LayoutTests(unittest.TestCase):
    def test_every_primary_button_opens_its_category(self):
        screen = make_screen()
        expected = {
            "ATTACK": "attack",
            "DEFEND": "defend",
            "DODGE / MOVE": "movement",
            "TECHNIQUES": "techniques",
            "WEAPON ART": "weapon_art",
            "STANCE": "stance",
            "INVENTORY": "inventory",
        }
        for label, category in expected.items():
            self.assertIsNone(click(screen, label))
            self.assertEqual(screen.category, category)
            click(screen, "BACK")
            self.assertIsNone(screen.category)

    def test_narrow_layout_never_overflows(self):
        screen = make_screen(width=40, height=30)
        click(screen, "ATTACK")
        lines = screen._render(force=True)
        for line in lines:
            self.assertLessEqual(cell_len(line), 40, line)
        for button in screen.buttons:
            self.assertGreaterEqual(button.start, 0)
            self.assertLessEqual(button.end, 39)

    def test_one_screen_updates_in_place(self):
        screen = make_screen()
        screen.open()
        before = len(screen._frames)
        click(screen, "ATTACK")
        click(screen, "BACK")
        self.assertGreater(len(screen._frames), before)
        self.assertFalse(screen._closed)


class ContextualMenuTests(unittest.TestCase):
    def test_attack_menu_is_generated_from_weapon_pool(self):
        screen = make_screen(player={**PLAYER, "equipped_weapon": "dual_blades"})
        click(screen, "ATTACK")
        labels = [option.label for option in screen._current_options()]
        self.assertIn("LIGHT ATTACK", labels)
        self.assertIn("THRUST", labels)
        self.assertIn("FEINT", labels)
        self.assertNotIn("HEAVY ATTACK", labels)
        self.assertNotIn("SWEEP", labels)
        self.assertEqual(labels[-1], "BACK")

    def test_click_attack_returns_action(self):
        screen = make_screen()
        click(screen, "ATTACK")
        selection = click(screen, "LIGHT ATTACK")
        self.assertEqual(selection.kind, "action")
        self.assertEqual(selection.action, "Light Attack")

    def test_defend_and_movement_return_actions(self):
        screen = make_screen()
        click(screen, "DEFEND")
        selection = click(screen, "PARRY HIGH")
        self.assertEqual(selection.action, "Parry High")

        moving = make_screen()
        click(moving, "DODGE / MOVE")
        selection = click(moving, "SIDESTEP")
        self.assertEqual(selection.action, "Sidestep")

    def test_technique_charges_and_disabled_option(self):
        player = {**PLAYER, "techniques": {"iron_reversal": 1}}
        screen = make_screen(player=player)
        click(screen, "TECHNIQUES")
        selection = click(screen, "IRON REVERSAL", contains=True)
        self.assertEqual(selection.action, "Iron Reversal")

        empty = make_screen(player={**PLAYER, "techniques": {
            "iron_reversal": 0
        }})
        click(empty, "TECHNIQUES")
        self.assertIsNone(click(empty, "IRON REVERSAL", contains=True))
        self.assertIn("charges", empty._notice.lower())
        self.assertEqual(empty.category, "techniques")

    def test_stance_menu_lists_only_compatible_unlocked(self):
        player = {**PLAYER, "equipped_weapon": "dual_blades"}
        screen = make_screen(
            player=player, stance="Hasso", unlocked_stances={"Kagebushi", "Gogan"}
        )
        click(screen, "STANCE")
        labels = " ".join(o.label for o in screen._current_options())
        self.assertIn("KAGEBUSHI", labels)
        self.assertNotIn("GOGAN", labels)  # incompatible with dual blades
        selection = click(screen, "KAGEBUSHI", contains=True)
        self.assertEqual(selection.kind, "stance")
        self.assertEqual(selection.stance, "Kagebushi")

    def test_inventory_and_spirit_technique_picker(self):
        player = {
            **PLAYER,
            "health": 9,
            "items": {"healing_elixir": 1, "spirit_elixir": 1},
            "techniques": {"iron_reversal": 0, "phantom_step": 0},
        }
        clock = FakeClock()
        screen = make_screen(player=player, clock=clock)
        click(screen, "INVENTORY")
        selection = click(screen, "HEALING ELIXIR", contains=True)
        self.assertEqual(selection.kind, "consumable")
        self.assertEqual(selection.key, "healing_elixir")

        clock.advance(1.0)
        click(screen, "INVENTORY")
        self.assertIsNone(click(screen, "SPIRIT ELIXIR", contains=True))
        self.assertEqual(screen.category, "consumable_tech")
        selection = click(screen, "IRON REVERSAL", contains=True)
        self.assertEqual(selection.key, "spirit_elixir")
        self.assertEqual(selection.technique_key, "iron_reversal")

    def test_full_health_disables_healing(self):
        player = {**PLAYER, "items": {"healing_elixir": 1}}
        screen = make_screen(player=player)
        click(screen, "INVENTORY")
        self.assertIsNone(click(screen, "HEALING ELIXIR", contains=True))
        self.assertIn("full", screen._notice.lower())


class NavigationTests(unittest.TestCase):
    def test_escape_and_back_navigation(self):
        screen = make_screen()
        click(screen, "ATTACK")
        self.assertIsNone(screen.handle_event(KeyEvent("escape")))
        self.assertIsNone(screen.category)
        self.assertIsNone(screen.handle_event(KeyEvent("escape")))
        self.assertEqual(screen.category, "leave_confirm")
        self.assertIsNone(click(screen, "KEEP FIGHTING"))
        self.assertIsNone(screen.category)

    def test_keyboard_navigation(self):
        screen = make_screen()
        self.assertIsNone(screen.handle_event(KeyEvent("enter")))
        self.assertEqual(screen.category, "attack")
        self.assertIsNone(screen.handle_event(KeyEvent("down")))
        screen._render(force=True)
        selection = screen.handle_event(KeyEvent("enter"))
        self.assertEqual(selection.action, "Heavy Attack")

    def test_hover_changes_feedback_and_detail(self):
        screen = make_screen()
        screen._render(force=True)
        button = screen.buttons_with_label("ATTACK")[0]
        screen.handle_event(MouseEvent(button.start, button.row, "move"))
        self.assertIsNotNone(screen._hover)
        self.assertIn("Every strike", screen._detail_text(screen._current_options()))
        option = screen._current_options()[0]
        self.assertNotEqual(
            screen._button_style(option, False, False),
            screen._button_style(option, False, True),
        )

    def test_double_click_is_not_repeated(self):
        clock = FakeClock()
        screen = make_screen(clock=clock, input_backend=ScriptedInput([]))
        click(screen, "ATTACK")
        first = click(screen, "LIGHT ATTACK")
        self.assertEqual(first.action, "Light Attack")
        second = click(screen, "LIGHT ATTACK")
        self.assertIsNone(second)  # debounced
        clock.advance(1.0)
        third = click(screen, "LIGHT ATTACK")
        self.assertEqual(third.action, "Light Attack")


class HealthAnimationTests(unittest.TestCase):
    def setUp(self):
        self._settings = animator.current_settings()

    def tearDown(self):
        animator.configure(self._settings)

    def test_health_bar_animates_but_number_is_immediate(self):
        animator.configure({"animation_speed": "normal"})
        sleeps = []
        screen = make_screen(sleep_fn=lambda s: sleeps.append(s))
        screen.update_health(15, 20)
        start = len(screen._frames)
        screen.show_exchange(
            "Heavy Attack", [], 10, 5, stamina=40, posture=60, heavy=True
        )
        new_frames = screen._frames[start:]
        self.assertGreater(len(new_frames), 1)
        self.assertTrue(any("10/15" in line for line in new_frames[0]))
        self.assertTrue(any("5/20" in line for line in new_frames[0]))
        self.assertAlmostEqual(screen._display_player, 10.0)
        self.assertAlmostEqual(screen._display_enemy, 5.0)
        self.assertTrue(sleeps)

    def test_reduced_motion_snaps(self):
        animator.configure({"animation_speed": "normal", "reduced_motion": True})
        sleeps = []
        screen = make_screen(sleep_fn=lambda s: sleeps.append(s))
        screen.update_health(15, 20)
        start = len(screen._frames)
        screen.show_exchange("Heavy Attack", [], 12, 18)
        self.assertEqual(len(screen._frames) - start, 1)
        self.assertEqual(sleeps, [])
        self.assertAlmostEqual(screen._display_enemy, 18.0)


class PlayFightIntegrationTests(unittest.TestCase):
    def setUp(self):
        self._settings = animator.current_settings()
        animator.configure({"animation_speed": "instant"})
        self._env = mock.patch.dict(os.environ, {
            "SHADOWBLADE_UI": "classic",
        }, clear=False)
        self._env.start()
        self.temp = tempfile.TemporaryDirectory()
        self.memory_path = Path(self.temp.name) / "enemy_memory.json"

    def tearDown(self):
        animator.configure(self._settings)
        self._env.stop()
        self.temp.cleanup()

    def _run(self, events, enemy=None, stance="Chudan", unlocked=()):
        screen = CombatScreen(
            enemy or ENEMY,
            stance,
            PLAYER,
            headless=True,
            width=100,
            height=30,
            unlocked_stances=set(unlocked),
            input_backend=ScriptedInput(events),
        )
        created = []

        def factory(e, s, p):
            created.append(screen)
            return screen

        result = combat.play_fight(
            enemy or ENEMY,
            stance,
            dict(PLAYER),
            memory=EnemyMemory(self.memory_path),
            ui_factory=factory,
        )
        return result, screen, created

    def test_one_persistent_screen_for_a_whole_fight(self):
        result, screen, created = self._run(
            [KeyEvent("enter"), KeyEvent("enter")],
            enemy={**ENEMY, "hp": 1, "weights": {"high": 1}},
        )
        self.assertEqual(result["outcome"], "victory")
        self.assertEqual(len(created), 1)
        self.assertTrue(screen._closed)
        self.assertGreaterEqual(len(screen._frames), 4)
        self.assertTrue(any("Light Attack" in line for line in screen._last_plain))

    def test_stance_button_changes_engine_and_hud(self):
        enemy = {**ENEMY, "hp": 8, "weights": {"feint": 1}}
        events = [
            *([KeyEvent("down")] * 5), KeyEvent("enter"),  # STANCE
            KeyEvent("down"), KeyEvent("enter"),           # JODAN
            KeyEvent("enter"), KeyEvent("right"), KeyEvent("enter"),
        ]
        result, screen, _ = self._run(events, enemy=enemy, unlocked={"Jodan"})
        self.assertEqual(result["outcome"], "victory")
        self.assertEqual(screen.stance, "Jodan")
        self.assertTrue(any("shift into" in text for text, _ in screen.log))

    def test_abandon_closes_the_screen(self):
        screen = CombatScreen(
            ENEMY, "Chudan", PLAYER, headless=True, width=100, height=30,
            unlocked_stances=set(),
            input_backend=ScriptedInput([KeyEvent("escape"), KeyEvent("down"),
                                         KeyEvent("enter")]),
        )
        result = combat.play_fight(
            ENEMY, "Chudan", dict(PLAYER),
            memory=EnemyMemory(self.memory_path),
            ui_factory=lambda e, s, p: screen,
        )
        self.assertEqual(result["outcome"], "abandoned")
        self.assertTrue(screen._closed)


class MenuTests(unittest.TestCase):
    def test_menu_mouse_click_and_keyboard(self):
        screen = MenuScreen(
            "Pick one", ["Alpha", "Beta"], headless=True, width=60, height=20,
            input_backend=ScriptedInput([MouseEvent(4, 2, "press")]),
        )
        screen._render(force=True)
        self.assertEqual(screen.handle_event(MouseEvent(4, 2, "press")), "Alpha")

        keyboard = MenuScreen(
            "Pick one", ["Alpha", "Beta"], headless=True, width=60, height=20,
            input_backend=ScriptedInput([KeyEvent("down"), KeyEvent("enter")]),
        )
        self.assertEqual(keyboard.run(), "Beta")

    def test_menu_escape_cancels(self):
        screen = MenuScreen(
            "Pick one", ["Alpha", "Beta"], headless=True, width=60, height=20,
            input_backend=ScriptedInput([KeyEvent("escape")]),
        )
        self.assertIsNone(screen.run())

    def test_non_interactive_falls_back_to_questionary(self):
        with mock.patch.dict(os.environ, {"SHADOWBLADE_UI": "classic"}):
            with mock.patch.object(combat_ui.questionary, "select") as select:
                select.return_value.ask.return_value = "Alpha"
                result = combat_ui.select_menu(
                    "Pick", ["Alpha", "Beta"]
                ).ask()
                self.assertEqual(result, "Alpha")
                select.assert_called_once()


class InputDecoderTests(unittest.TestCase):
    def test_ansi_sgr_mouse_and_arrows(self):
        events, rest = terminal_input.parse_ansi_events(b"\x1b[<0;10;5M\x1b[A")
        self.assertEqual(rest, b"")
        self.assertEqual(events[0], MouseEvent(9, 4, "press", "left"))
        self.assertEqual(events[1], KeyEvent("up"))

        events, rest = terminal_input.parse_ansi_events(b"\x1b[<35;3;2M")
        self.assertEqual(events[0].kind, "move")
        self.assertEqual(rest, b"")

    def test_windows_record_translation(self):
        ctypes, wintypes, INPUT_RECORD = terminal_input._load_windows_types()

        key = INPUT_RECORD()
        key.EventType = terminal_input.KEY_EVENT
        key.Event.KeyEvent.bKeyDown = True
        key.Event.KeyEvent.wVirtualKeyCode = 0x26
        key.Event.KeyEvent.uChar = "\x00"
        key.Event.KeyEvent.dwControlKeyState = 0

        press = INPUT_RECORD()
        press.EventType = terminal_input.MOUSE_EVENT
        press.Event.MouseEvent.dwMousePosition.X = 7
        press.Event.MouseEvent.dwMousePosition.Y = 3
        press.Event.MouseEvent.dwButtonState = terminal_input.FROM_LEFT_1ST_BUTTON_PRESSED
        press.Event.MouseEvent.dwEventFlags = 0

        move = INPUT_RECORD()
        move.EventType = terminal_input.MOUSE_EVENT
        move.Event.MouseEvent.dwMousePosition.X = 9
        move.Event.MouseEvent.dwMousePosition.Y = 4
        move.Event.MouseEvent.dwButtonState = 0
        move.Event.MouseEvent.dwEventFlags = terminal_input.MOUSE_MOVED

        events, buttons = terminal_input.translate_input_records(
            [key, press, move], previous_buttons=0
        )
        self.assertEqual(events[0], KeyEvent("up"))
        self.assertEqual(events[1], MouseEvent(7, 3, "press", "left"))
        self.assertEqual(events[2], MouseEvent(9, 4, "move"))
        self.assertEqual(buttons, 0)

        release_record = INPUT_RECORD()
        release_record.EventType = terminal_input.MOUSE_EVENT
        release_record.Event.MouseEvent.dwMousePosition.X = 7
        release_record.Event.MouseEvent.dwMousePosition.Y = 3
        release_record.Event.MouseEvent.dwButtonState = 0
        release_record.Event.MouseEvent.dwEventFlags = 0

        release, _ = terminal_input.translate_input_records(
            [release_record],
            previous_buttons=terminal_input.FROM_LEFT_1ST_BUTTON_PRESSED,
        )
        self.assertEqual(release[0].kind, "release")


if __name__ == "__main__":
    unittest.main()
