"""Persistent, mouse-aware combat HUD for Shadow Blade.

One ``CombatScreen`` lives for one duel. It owns presentation, contextual
button navigation and health-bar animation; it never decides rules. The
duel engine (``combat.play_fight``) supplies state, executes the selected
action and reports the exchange back to this screen.

The screen renders its own fixed row grid instead of stacking new Rich
panels, which keeps click coordinates exact and lets the whole fight
update in place. Keyboard, mouse and scripted input all arrive as the same
small event objects from ``terminal_input``.
"""

from collections import deque
from dataclasses import dataclass
import os
import sys
import time

from rich.cells import cell_len
from rich.console import Console, Group
from rich.live import Live
from rich.text import Text
import questionary

from animation import animator
from combat_actions import (
    CATEGORY_HINTS,
    CATEGORY_TITLES,
    MAIN_BUTTONS,
    MenuOption,
    Selection,
    category_options,
    technique_targets,
)
from content import region_for_stage
from movesets import get_moveset
import tactics
from terminal_input import (
    InputUnavailable,
    KeyEvent,
    MouseEvent,
    ResizeEvent,
    create_input_backend,
)


@dataclass
class Button:
    """A rendered clickable box, in screen cells."""

    label: str
    option: MenuOption
    row: int
    start: int
    end: int


def _fit(text, width):
    """Crop text to a cell width, adding an ellipsis when it is cut."""
    if width <= 0:
        return ""
    if cell_len(text) <= width:
        return text
    if width == 1:
        return "…"
    out = []
    used = 0
    for char in text:
        char_width = cell_len(char)
        if used + char_width > width - 1:
            break
        out.append(char)
        used += char_width
    return "".join(out) + "…"


def _bar_style(value, maximum, flash=False):
    if flash:
        return "bold bright_red"
    if maximum <= 0:
        return "red"
    ratio = value / maximum
    if ratio > 0.6:
        return "green"
    if ratio > 0.3:
        return "yellow"
    return "red"


def _health_bar(current, maximum, width, flash=False, shake=0):
    """A Rich Text bar. The numeric value is never derived from this."""
    width = max(3, int(width))
    if maximum <= 0:
        filled = 0
    else:
        filled = int(round(width * max(0, min(current, maximum)) / maximum))
    if shake:
        filled += shake
    filled = max(0, min(width, filled))
    text = Text(no_wrap=True, overflow="crop")
    text.append("█" * filled, style=_bar_style(current, maximum, flash))
    text.append("░" * (width - filled), style="grey37")
    return text


def _resource_bar(current, maximum, width, color):
    width = max(3, int(width))
    filled = int(round(width * max(0, min(current, maximum)) / maximum))
    filled = max(0, min(width, filled))
    text = Text(no_wrap=True, overflow="crop")
    text.append("█" * filled, style=color)
    text.append("░" * (width - filled), style="grey30")
    return text


class CombatScreen:
    """One persistent duel interface."""

    MAIN_FOOTER = "Mouse: click    Arrows: move    Enter: choose    Esc: back"

    def __init__(
        self,
        enemy,
        stance,
        player_state,
        *,
        console=None,
        input_backend=None,
        headless=False,
        unlocked_stances=None,
        stage=None,
        width=None,
        height=None,
        clock=time.monotonic,
        sleep_fn=time.sleep,
        personality="",
        memory_hint="",
        live_factory=None,
    ):
        self.console = console or Console()
        self.enemy = dict(enemy)
        self.player_state = dict(player_state)
        self.stance = stance
        self.weapon_key = player_state.get("equipped_weapon") or "kage"
        self.moveset = get_moveset(self.weapon_key, stance)

        self.player_max = int(player_state.get("max_health", 15))
        self.player_health = int(player_state.get("health", self.player_max))
        self.enemy_max = int(self.enemy.get("hp", 20))
        self.enemy_health = self.enemy_max

        self.techniques = dict(player_state.get("techniques", {}))
        self.items = dict(player_state.get("items", {}))
        self.sharpened_edge = int(player_state.get("sharpened_edge", 0))
        self.stamina = tactics.STAMINA_MAX
        self.posture = tactics.POSTURE_MAX
        self.enemy_stamina = tactics.STAMINA_MAX
        self.enemy_posture = tactics.POSTURE_MAX

        self.turn = 1
        self.stage = stage or int(self.enemy.get("stage", 1) or 1)
        try:
            self.region_name = region_for_stage(self.stage).get("name", "")
        except Exception:
            self.region_name = ""
        self.personality = personality
        self.memory_hint = memory_hint
        self.clue = "The duel begins. Read his line."
        self.history = []
        self.log = deque(maxlen=4)
        self.opening = False
        self.combo = ""
        self.consumable_status = ""
        self.consumable_used = False
        self.usables = []
        self.movement_note = ""

        if unlocked_stances is None:
            unlocked_stances = self._load_unlocked()
        self.unlocked_stances = set(unlocked_stances or ())
        self.unlocked_stances.update([stance])

        self.category = None
        self._focus = 0
        self._focus_memory = {}
        self._notice = ""
        self._hover = None
        self.buttons = []
        self._last_plain = []
        self._frames = []
        self._dirty = True
        self._closed = False
        self._headless = headless
        self._input = input_backend
        self._owns_input = input_backend is None and not headless
        self._live = None
        self._live_factory = live_factory
        self._clock = clock
        self._sleep = sleep_fn
        self._lock_until = 0.0
        self._width = width
        self._height = height
        self._display_player = float(self.player_health)
        self._display_enemy = float(self.enemy_health)
        self._flash_player = 0
        self._flash_enemy = 0
        self._shake_player = 0
        self._shake_enemy = 0
        self._shake_tick = 0
        self._last_render_at = 0.0
        self._banner = ""
        self.outcome = ""

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def _load_unlocked(self):
        try:
            from progress import load_unlocked_stances
            return load_unlocked_stances()
        except Exception:
            return set()

    def open(self):
        if self._closed:
            return
        if self._headless:
            self._render(force=True)
            return
        if self._input is None:
            try:
                self._input = create_input_backend()
            except InputUnavailable:
                raise
            self._owns_input = True
        try:
            if self._live_factory is not None:
                self._live = self._live_factory(self.console)
            else:
                self._live = Live(
                    Group(),
                    console=self.console,
                    screen=True,
                    auto_refresh=False,
                    redirect_stdout=False,
                    redirect_stderr=False,
                )
            self._live.start(refresh=False)
            self._render(force=True)
        except Exception:
            self.close()
            raise

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._live is not None:
            try:
                self._live.stop()
            except Exception:
                pass
            self._live = None
        if self._owns_input and self._input is not None:
            self._input.close()
            self._input = None

    def finish(self, outcome):
        """Compact final frame, then release the screen."""
        self.outcome = outcome
        label = "VICTORY" if outcome == "victory" else "DEFEAT"
        style = "bold green" if outcome == "victory" else "bold red"
        self._banner = label
        self._notice = (
            "The enemy falls. The road continues."
            if outcome == "victory"
            else "Your blade falls to the dust."
        )
        self._render(force=True)
        if not self._headless and animator.is_animating():
            self._sleep(0.18)
        self.close()

    # ------------------------------------------------------------------
    # State supplied by the duel engine
    # ------------------------------------------------------------------
    def update_turn(
        self,
        *,
        turn,
        player_health,
        enemy_health,
        clue,
        history=(),
        techniques=None,
        items=None,
        stamina=None,
        posture=None,
        enemy_stamina=None,
        enemy_posture=None,
        opening=False,
        combo="",
        sharpened_edge=None,
        consumable_used=False,
        usable=(),
        consumable_status="",
        memory_hint=None,
        personality=None,
    ):
        self.turn = turn
        old_player = self.player_health
        old_enemy = self.enemy_health
        self.player_health = int(player_health)
        self.enemy_health = int(enemy_health)
        if abs(self._display_player - old_player) < 0.5:
            self._display_player = float(self.player_health)
        if abs(self._display_enemy - old_enemy) < 0.5:
            self._display_enemy = float(self.enemy_health)
        self.clue = clue or ""
        self.history = list(history)[-4:]
        if techniques is not None:
            self.techniques = dict(techniques)
        if items is not None:
            self.items = dict(items)
        if stamina is not None:
            self.stamina = int(stamina)
        if posture is not None:
            self.posture = int(posture)
        if enemy_stamina is not None:
            self.enemy_stamina = int(enemy_stamina)
        if enemy_posture is not None:
            self.enemy_posture = int(enemy_posture)
        self.opening = bool(opening)
        self.combo = combo or ""
        if sharpened_edge is not None:
            self.sharpened_edge = int(sharpened_edge)
        self.consumable_used = bool(consumable_used)
        self.usables = list(usable)
        self.consumable_status = consumable_status or ""
        if memory_hint is not None:
            self.memory_hint = memory_hint
        if personality is not None:
            self.personality = personality
        self._dirty = True

    def add_log(self, text, style="white"):
        if text:
            self.log.append((text, style))

    def notify(self, text, style="yellow"):
        self._notice = text
        self.add_log(text, style)
        self._dirty = True

    def update_health(self, player_health, enemy_health):
        self.player_health = max(0, int(player_health))
        self.enemy_health = max(0, int(enemy_health))
        self._display_player = float(self.player_health)
        self._display_enemy = float(self.enemy_health)
        self._dirty = True

    def set_stance(self, stance):
        """Reflect a mid-duel stance change in the live HUD."""
        self.stance = stance
        self.moveset = get_moveset(self.weapon_key, stance)
        self.unlocked_stances.add(stance)
        self._dirty = True

    def show_exchange(
        self,
        action,
        messages,
        player_health,
        enemy_health,
        *,
        stamina=None,
        posture=None,
        enemy_stamina=None,
        enemy_posture=None,
        heavy=False,
    ):
        """Record one resolved exchange and animate the bars in place."""
        self.add_log(f"Turn {self.turn} — {action}", "bold white")
        for text, color in messages or ():
            self.add_log(text, color or "white")
        if stamina is not None:
            self.stamina = int(stamina)
        if posture is not None:
            self.posture = int(posture)
        if enemy_stamina is not None:
            self.enemy_stamina = int(enemy_stamina)
        if enemy_posture is not None:
            self.enemy_posture = int(enemy_posture)
        self.player_health = max(0, int(player_health))
        self.enemy_health = max(0, int(enemy_health))
        self._animate_health(
            float(self.player_health),
            float(self.enemy_health),
            heavy=heavy,
        )

    def show_banner(self, title, lines=()):
        text = title
        if lines:
            text += " — " + " ".join(str(line) for line in lines if line)
        self._banner = title
        self.add_log(text, "bold yellow")
        self._dirty = True
        self._render(force=True)

    # ------------------------------------------------------------------
    # Health animation
    # ------------------------------------------------------------------
    def _animation_duration(self, heavy=False):
        if (
            not animator.enabled
            or animator.reduced_motion
            or animator.speed == "instant"
        ):
            return 0.0
        if animator.speed == "fast":
            duration = 0.10
        elif animator.speed == "cinematic":
            duration = 0.32
        else:
            duration = 0.22
        if heavy:
            duration *= 1.25
        return duration

    def _animate_health(self, player_to, enemy_to, heavy=False):
        player_from = float(self._display_player)
        enemy_from = float(self._display_enemy)
        player_drop = player_to < player_from
        enemy_drop = enemy_to < enemy_from
        duration = self._animation_duration(heavy)
        if duration <= 0 or (
            abs(player_to - player_from) < 0.5
            and abs(enemy_to - enemy_from) < 0.5
        ):
            self._display_player = player_to
            self._display_enemy = enemy_to
            self._flash_player = 0
            self._flash_enemy = 0
            self._shake_player = 0
            self._shake_enemy = 0
            self._render(force=True)
            return

        frames = 7
        delay = duration / frames
        for index in range(1, frames + 1):
            t = index / frames
            eased = 1.0 - (1.0 - t) ** 3
            self._display_player = player_from + (player_to - player_from) * eased
            self._display_enemy = enemy_from + (enemy_to - enemy_from) * eased
            self._flash_player = 1 if player_drop and index <= 3 else 0
            self._flash_enemy = 1 if enemy_drop and index <= 3 else 0
            self._shake_player = 1 if player_drop and index <= 3 else 0
            self._shake_enemy = 1 if enemy_drop and index <= 3 else 0
            self._shake_tick = index
            self._render(force=True)
            self._sleep(delay)
        self._display_player = player_to
        self._display_enemy = enemy_to
        self._flash_player = 0
        self._flash_enemy = 0
        self._shake_player = 0
        self._shake_enemy = 0
        self._render(force=True)

    # ------------------------------------------------------------------
    # Selection loop
    # ------------------------------------------------------------------
    def select(self):
        if self._closed:
            return Selection("abandon")
        self._dirty = True
        self._render(force=True)
        try:
            while True:
                events = self._read_events()
                if not events:
                    if self._headless:
                        return Selection("abandon")
                    continue
                for event in events:
                    if isinstance(event, ResizeEvent):
                        if event.width:
                            self._width = event.width
                        if event.height:
                            self._height = event.height
                        self._dirty = True
                        continue
                    selection = self.handle_event(event)
                    if selection is not None:
                        self._lock_until = self._clock() + 0.15
                        self.category = None
                        self._focus = 0
                        self._notice = ""
                        self._hover = None
                        self._banner = ""
                        return selection
                self._render()
        except BaseException:
            # Never leave the terminal in alternate-screen/raw mode.
            self.close()
            raise

    def _read_events(self):
        if self._input is None:
            return []
        try:
            events = self._input.read(timeout=None)
        except Exception:
            self._sleep(0.05)
            return []
        return events or []

    # ------------------------------------------------------------------
    # Events and contextual navigation
    # ------------------------------------------------------------------
    def handle_event(self, event):
        if isinstance(event, KeyEvent):
            result = self._handle_key(event)
        elif isinstance(event, MouseEvent):
            result = self._handle_mouse(event)
        else:
            return None
        if result is not None:
            self._lock_until = self._clock() + 0.15
        return result

    def _handle_mouse(self, event):
        if event.kind == "move":
            button = self._button_at(event.x, event.y)
            key = self.buttons.index(button) if button is not None else None
            if key != self._hover:
                self._hover = key
                self._dirty = True
            return None
        if event.kind != "press":
            return None
        if event.button == "right":
            self._go_back()
            return None
        if self._clock() < self._lock_until:
            return None
        button = self._button_at(event.x, event.y)
        if button is None:
            self._notice = ""
            self._dirty = True
            return None
        self._hover = self.buttons.index(button)
        return self._activate(button.option)

    def _handle_key(self, event):
        if event.key in ("down", "right", "tab"):
            self._move_focus(1)
        elif event.key in ("up", "left"):
            self._move_focus(-1)
        elif event.key == "home":
            self._focus = 0
            self._dirty = True
        elif event.key == "end":
            self._focus = max(0, len(self._current_options()) - 1)
            self._dirty = True
        elif event.key == "escape":
            self._go_back()
        elif event.key in ("enter", "char") and (
            event.key == "enter" or event.char == " "
        ):
            options = self._current_options()
            if options:
                self._focus = max(0, min(self._focus, len(options) - 1))
                return self._activate(options[self._focus])
        return None

    def _move_focus(self, step):
        options = self._current_options()
        if not options:
            return
        self._focus = (self._focus + step) % len(options)
        self._notice = ""
        self._hover = None
        self._dirty = True

    def _current_options(self):
        if self.category is None:
            return [
                MenuOption(
                    label=label,
                    kind="category",
                    value=category,
                    detail=CATEGORY_HINTS.get(category, "Open this category."),
                )
                for category, label in MAIN_BUTTONS
            ]
        if self.category == "leave_confirm":
            return [
                MenuOption(label="KEEP FIGHTING", kind="back",
                           detail="Return to the duel."),
                MenuOption(label="LEAVE DUEL", kind="leave",
                           detail="Abandon this fight and end the run."),
            ]
        options = category_options(
            self.category,
            weapon_key=self.weapon_key,
            stance=self.stance,
            techniques=self.techniques,
            items=self.items,
            health=self.player_health,
            max_health=self.player_max,
            consumable_used=self.consumable_used,
            current_stance=self.stance,
            unlocked_stances=self.unlocked_stances,
        )
        options = list(options)
        options.append(MenuOption(label="BACK", kind="back", detail="Return."))
        return options

    def _remember_focus(self):
        options = self._current_options()
        if self.category is not None and 0 <= self._focus < len(options):
            chosen = options[self._focus]
            self._focus_memory[self.category] = (chosen.kind, chosen.value, chosen.label)

    def _restore_focus(self):
        remembered = self._focus_memory.get(self.category)
        if remembered is None:
            self._focus = 0
            return
        for index, option in enumerate(self._current_options()):
            if (option.kind, option.value, option.label) == remembered:
                self._focus = index
                return
        self._focus = 0

    def _go_back(self):
        self._remember_focus()
        if self.category == "consumable_tech":
            self.category = "inventory"
        elif self.category in (None, "leave_confirm"):
            self.category = "leave_confirm" if self.category is None else None
        else:
            self.category = None
        self._restore_focus()
        self._notice = ""
        self._dirty = True

    def _activate(self, option):
        if isinstance(option, Button):
            option = option.option
        if not option.enabled:
            self._notice = option.reason or option.detail or "Not available."
            self._dirty = True
            self._render()
            return None
        if option.kind == "category":
            self._remember_focus()
            self.category = option.value
            self._restore_focus()
            self._notice = ""
            self._hover = None
            self._dirty = True
            self._render()
            return None
        if option.kind == "back":
            self._go_back()
            self._render()
            return None
        if option.kind == "leave":
            return Selection("abandon")
        if option.kind == "notice":
            self._notice = option.detail
            self._dirty = True
            self._render()
            return None
        if option.kind == "stance":
            return Selection("stance", stance=option.value)
        if option.kind == "consumable":
            targets = technique_targets(self.techniques)
            if (
                option.value == "spirit_elixir"
                and len(targets) > 1
                and not option.extra.get("technique_key")
            ):
                self._remember_focus()
                self.category = "consumable_tech"
                self._restore_focus()
                self._dirty = True
                self._render()
                return None
            return Selection(
                "consumable",
                key=option.value,
                technique_key=option.extra.get("technique_key", ""),
            )
        if option.kind == "action":
            return Selection("action", action=option.value)
        return None

    def _button_at(self, x, y):
        for button in self.buttons:
            if button.row == y and button.start <= x <= button.end:
                return button
        return None

    def buttons_with_label(self, label):
        return [button for button in self.buttons if button.label == label]

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def size(self):
        if self._width and self._height:
            return self._width, self._height
        try:
            width, height = self.console.size
        except Exception:
            width, height = 80, 24
        return self._width or width, self._height or height

    def _render(self, force=False):
        if self._closed:
            return self._last_plain
        if not force and not self._dirty:
            return self._last_plain
        rows, buttons = self._compose()
        self.buttons = buttons
        self._last_plain = [row.plain for row in rows]
        self._frames.append(list(self._last_plain))
        if len(self._frames) > 80:
            self._frames.pop(0)
        self._dirty = False
        self._last_render_at = self._clock()
        if not self._headless and self._live is not None:
            try:
                self._live.update(Group(*rows), refresh=True)
            except Exception:
                pass
        return self._last_plain

    def _compose(self):
        width, height = self.size()
        width = max(20, int(width))
        height = max(8, int(height))
        for verbosity in (3, 2, 1, 0):
            rows, buttons = self._compose_with(width, verbosity, height)
            if len(rows) <= height:
                return rows, buttons
        rows = rows[:height]
        buttons = [button for button in buttons if button.row < height]
        return rows, buttons

    def _compose_with(self, width, verbosity, height):
        rows = []
        buttons = []
        options = self._current_options()
        if self._focus >= len(options):
            self._focus = max(0, len(options) - 1)
        hovered_option = None
        if self._hover is not None and 0 <= self._hover < len(self.buttons):
            hovered_option = self.buttons[self._hover].option

        def add_row(text):
            text.truncate(width, overflow="crop")
            rows.append(text)
            return len(rows) - 1

        # Title ---------------------------------------------------------
        if verbosity >= 2:
            title = Text(no_wrap=True, overflow="crop")
            title.append(" SHADOW BLADE", style="bold red")
            title.append("  ·  ", style="dim")
            title.append(f"STAGE {self.stage}", style="bold white")
            if self.region_name:
                title.append(f"  ·  {self.region_name.upper()}", style="dim")
            title.append(f"  ·  TURN {self.turn}", style="dim")
            if self._banner:
                title.append(f"  ·  {self._banner}", style="bold yellow")
            add_row(title)
            add_row(Text("─" * width, style="red", no_wrap=True, overflow="crop"))

        # Combatants ----------------------------------------------------
        bar_width = min(18, max(6, width // 6))
        label_width = 13
        player = Text(no_wrap=True, overflow="crop")
        player.append(" YOU".ljust(label_width), style="bold cyan")
        player.append_text(_health_bar(
            self._display_player, self.player_max, bar_width,
            flash=bool(self._flash_player),
            shake=(1 if self._shake_tick % 2 else -1) if self._shake_player else 0,
        ))
        player.append(
            f"  {int(round(self.player_health))}/{self.player_max}",
            style="bold white",
        )
        player.append(f"  {self.stance.upper()}", style="yellow")
        if self.opening:
            player.append("  OPENING", style="bold green")
        add_row(player)

        enemy_label = _fit(" " + str(self.enemy.get("name", "ENEMY")).upper(), label_width)
        enemy = Text(no_wrap=True, overflow="crop")
        enemy.append(enemy_label.ljust(label_width), style="bold red")
        enemy.append_text(_health_bar(
            self._display_enemy, self.enemy_max, bar_width,
            flash=bool(self._flash_enemy),
            shake=(1 if self._shake_tick % 2 else -1) if self._shake_enemy else 0,
        ))
        enemy.append(
            f"  {int(round(self.enemy_health))}/{self.enemy_max}",
            style="bold white",
        )
        if self.personality:
            enemy.append(f"  {self.personality.upper()}", style="dim red")
        add_row(enemy)

        # Clue / battlefield --------------------------------------------
        if verbosity >= 1:
            add_row(Text(no_wrap=True, overflow="crop"))
            clue = Text(no_wrap=True, overflow="crop")
            clue.append(" INTENT  ", style="bold yellow")
            clue.append(_fit(self.clue, width - 10), style="italic yellow")
            add_row(clue)
        if verbosity >= 3:
            for text, style in list(self.log)[-3:]:
                line = Text(no_wrap=True, overflow="crop")
                line.append("   › ", style="dim")
                line.append(_fit(text, width - 5), style=style or "white")
                add_row(line)

        # Resources -----------------------------------------------------
        res_width = min(12, max(5, width // 7))
        resources = Text(no_wrap=True, overflow="crop")
        resources.append(" STAMINA ", style="yellow")
        resources.append_text(_resource_bar(
            self.stamina, tactics.STAMINA_MAX, res_width, "yellow"
        ))
        resources.append(f" {self.stamina}/{tactics.STAMINA_MAX}", style="white")
        resources.append("   POSTURE ", style="magenta")
        resources.append_text(_resource_bar(
            self.posture, tactics.POSTURE_MAX, res_width, "magenta"
        ))
        resources.append(f" {self.posture}/{tactics.POSTURE_MAX}", style="white")
        add_row(resources)

        if verbosity >= 3:
            enemy_res = Text(no_wrap=True, overflow="crop")
            enemy_res.append(" FOE     ", style="dim red")
            enemy_res.append_text(_resource_bar(
                self.enemy_stamina, tactics.STAMINA_MAX, res_width, "yellow"
            ))
            enemy_res.append(f" {self.enemy_stamina}", style="dim")
            enemy_res.append("  POSTURE ", style="dim magenta")
            enemy_res.append_text(_resource_bar(
                self.enemy_posture, tactics.POSTURE_MAX, res_width, "magenta"
            ))
            enemy_res.append(f" {self.enemy_posture}", style="dim")
            add_row(enemy_res)

        # Side information ---------------------------------------------
        if verbosity >= 2:
            side = Text(no_wrap=True, overflow="crop")
            side.append(" WEAPON ", style="dim")
            side.append(str(self.weapon_key).replace("_", " ").upper(), style="cyan")
            if self.combo:
                side.append("   COMBO ", style="dim")
                side.append(self.combo, style="green")
            if self.sharpened_edge:
                side.append(f"   EDGE {self.sharpened_edge}", style="cyan")
            if self.consumable_status:
                side.append("   " + _fit(self.consumable_status, max(8, width - 50)),
                            style="dim")
            add_row(side)
        if verbosity >= 3 and self.memory_hint:
            hint = Text(no_wrap=True, overflow="crop")
            hint.append(" ", style="dim")
            hint.append(_fit(self._plain(self.memory_hint), width - 2), style="dim cyan")
            add_row(hint)

        # Primary buttons ----------------------------------------------
        add_row(Text("─" * width, style="red", no_wrap=True, overflow="crop"))
        primary = [
            MenuOption(
                label=label,
                kind="category",
                value=category,
                detail=CATEGORY_HINTS.get(category, ""),
            )
            for category, label in MAIN_BUTTONS
        ]
        self._add_option_rows(
            rows, buttons, primary, width,
            self._focus if self.category is None else None,
            hovered_option,
        )
        if self.category is not None:
            add_row(Text(" ", no_wrap=True, overflow="crop"))
            header = Text(no_wrap=True, overflow="crop")
            header.append(" " + CATEGORY_TITLES.get(
                self.category, self.category.upper()
            ), style="bold cyan")
            add_row(header)
            hint_text = CATEGORY_HINTS.get(self.category, "")
            if hint_text and verbosity >= 1:
                hint_line = Text(no_wrap=True, overflow="crop")
                hint_line.append(" " + _fit(hint_text, width - 1), style="dim")
                add_row(hint_line)
            self._add_option_rows(
                rows, buttons, options, width, self._focus, hovered_option
            )

        # Detail / notice / footer -------------------------------------
        detail = self._detail_text(options)
        if detail and verbosity >= 1:
            detail_line = Text(no_wrap=True, overflow="crop")
            detail_line.append(" " + _fit(detail, width - 1), style="dim white")
            add_row(detail_line)
        if self._notice and verbosity >= 1:
            notice_line = Text(no_wrap=True, overflow="crop")
            notice_line.append(" " + _fit(self._notice, width - 1), style="bold yellow")
            add_row(notice_line)
        if verbosity >= 2:
            foot = Text(no_wrap=True, overflow="crop")
            foot.append(" " + _fit(self.MAIN_FOOTER, width - 1), style="dim")
            add_row(foot)
        return rows, buttons

    @staticmethod
    def _plain(text):
        """Strip the tiny amount of Rich markup used by memory hints."""
        return (
            str(text)
            .replace("[cyan]", "").replace("[/cyan]", "")
            .replace("[yellow]", "").replace("[/yellow]", "")
            .replace("[dim]", "").replace("[/dim]", "")
            .replace("[red]", "").replace("[/red]", "")
            .replace("[green]", "").replace("[/green]", "")
        )

    def _detail_text(self, options):
        if self._notice:
            return self._notice
        if self._hover is not None and 0 <= self._hover < len(self.buttons):
            option = self.buttons[self._hover].option
            return option.reason or option.detail
        if self.category is not None and options:
            option = options[min(self._focus, len(options) - 1)]
            return option.reason or option.detail
        return "Choose a category. Hover or arrow-key through the buttons."

    def _add_option_rows(self, rows, buttons, options, width, focus, hovered=None):
        indent = 1
        current = Text(no_wrap=True, overflow="crop")
        current.append(" " * indent)
        rows.append(current)
        row_index = len(rows) - 1
        x = indent
        for index, option in enumerate(options):
            label = f"[ {option.label} ]"
            available = max(8, width - indent)
            if cell_len(label) > available:
                inner = max(3, available - 4)
                label = f"[ {_fit(option.label, inner)} ]"
            box_width = cell_len(label)
            gap = 2 if x > indent else 0
            if x + gap + box_width > width and x > indent:
                current = Text(no_wrap=True, overflow="crop")
                current.append(" " * indent)
                rows.append(current)
                row_index = len(rows) - 1
                x = indent
                gap = 0
            if gap:
                current.append(" " * gap)
                x += gap
            is_hover = (
                hovered is not None
                and option.kind == hovered.kind
                and option.value == hovered.value
                and option.label == hovered.label
            )
            style = self._button_style(option, index == focus, is_hover)
            start = x
            current.append(label, style=style)
            x += box_width
            buttons.append(Button(
                label=option.label,
                option=option,
                row=row_index,
                start=start,
                end=x - 1,
            ))

    def _button_style(self, option, focused, hovered=False):
        if not option.enabled:
            return "dim reverse" if hovered or focused else "dim"
        if focused:
            return "bold black on bright_yellow"
        if hovered:
            return "bold black on bright_white"
        return "bold white"


class MenuScreen:
    """A small persistent mouse/keyboard list for non-combat menus."""

    FOOTER = "Mouse: click    Arrows: move    Enter: choose    Esc: back"
    CANCELLED = object()

    def __init__(self, prompt, choices, *, console=None, input_backend=None,
                 headless=False, width=None, height=None, clock=time.monotonic,
                 sleep_fn=time.sleep):
        self.prompt = prompt
        self.choices = list(choices)
        self.console = console or Console()
        self._input = input_backend
        self._owns_input = input_backend is None and not headless
        self._headless = headless
        self._width = width
        self._height = height
        self._clock = clock
        self._sleep = sleep_fn
        self._live = None
        self._closed = False
        self._focus = 0
        self._hover = None
        self._buttons = []
        self._rows = []
        self._lock_until = 0.0

    def size(self):
        if self._width and self._height:
            return self._width, self._height
        try:
            width, height = self.console.size
        except Exception:
            width, height = 80, 24
        return self._width or width, self._height or height

    def open(self):
        if self._headless:
            self._render(force=True)
            return
        if self._input is None:
            self._input = create_input_backend()
            self._owns_input = True
        self._live = Live(
            Group(), console=self.console, screen=True, auto_refresh=False,
            redirect_stdout=False, redirect_stderr=False,
        )
        self._live.start(refresh=False)
        self._render(force=True)

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._live is not None:
            try:
                self._live.stop()
            except Exception:
                pass
            self._live = None
        if self._owns_input and self._input is not None:
            self._input.close()
            self._input = None

    def run(self):
        if not self.choices:
            return None
        if self._headless:
            self._render(force=True)
        else:
            self.open()
        try:
            while True:
                events = self._input.read(timeout=None) if self._input else []
                if not events:
                    if self._headless:
                        return None
                    continue
                for event in events:
                    if isinstance(event, ResizeEvent):
                        if event.width:
                            self._width = event.width
                        if event.height:
                            self._height = event.height
                        continue
                    result = self.handle_event(event)
                    if result is not None:
                        self._lock_until = self._clock() + 0.15
                        return None if result is self.CANCELLED else result
                self._render()
        finally:
            self.close()

    def handle_event(self, event):
        if isinstance(event, KeyEvent):
            if event.key in ("down", "right", "tab"):
                self._focus = (self._focus + 1) % len(self.choices)
            elif event.key in ("up", "left"):
                self._focus = (self._focus - 1) % len(self.choices)
            elif event.key == "home":
                self._focus = 0
            elif event.key == "end":
                self._focus = len(self.choices) - 1
            elif event.key == "escape":
                return self.CANCELLED
            elif event.key == "enter" or (event.key == "char" and event.char == " "):
                return self.choices[self._focus]
            self._render()
            return None
        if isinstance(event, MouseEvent):
            if event.kind == "move":
                button = self._button_at(event.x, event.y)
                index = self._buttons.index(button) if button else None
                if index != self._hover:
                    self._hover = index
                    self._render()
                return None
            if event.kind != "press":
                return None
            if self._clock() < self._lock_until:
                return None
            button = self._button_at(event.x, event.y)
            if button is not None:
                return self.choices[self._buttons.index(button)]
        return None

    def _button_at(self, x, y):
        for button in self._buttons:
            if button.row == y and button.start <= x <= button.end:
                return button
        return None

    def _render(self, force=False):
        if self._closed:
            return
        if not force:
            pass
        width, height = self.size()
        width = max(20, int(width))
        rows = []
        title = Text(no_wrap=True, overflow="crop")
        title.append(" SHADOW BLADE", style="bold red")
        title.append("  ·  " + _fit(self.prompt, width - 20), style="white")
        rows.append(title)
        rows.append(Text("─" * width, style="red", no_wrap=True, overflow="crop"))
        self._buttons = []
        for index, choice in enumerate(self.choices):
            if len(rows) >= height - 2:
                break
            row = Text(no_wrap=True, overflow="crop")
            style = "bold black on bright_yellow" if index == self._focus else "bold white"
            if index == self._hover:
                style = "bold black on bright_white"
            label = _fit(f"[ {choice} ]", width - 2)
            row.append(" " + label, style=style)
            start = 1
            self._buttons.append(
                Button(choice, None, len(rows), start, start + cell_len(label) - 1)
            )
            rows.append(row)
        foot = Text(no_wrap=True, overflow="crop")
        foot.append(" " + _fit(self.FOOTER, width - 1), style="dim")
        rows.append(foot)
        rows = rows[:height]
        self._rows = rows
        if not self._headless and self._live is not None:
            try:
                self._live.update(Group(*rows), refresh=True)
            except Exception:
                pass


def _mouse_menus_available(console=None):
    mode = os.environ.get("SHADOWBLADE_UI", "").strip().lower()
    if mode in ("classic", "keyboard", "off", "0", "false"):
        return False
    if mode in ("mouse", "persistent", "ui", "1", "true"):
        return True
    try:
        return bool(sys.stdin.isatty() and sys.stdout.isatty())
    except Exception:
        return False


class _MenuPrompt:
    def __init__(self, prompt, choices, pointer=">", style=None, console=None):
        self.prompt = prompt
        self.choices = list(choices)
        self.pointer = pointer
        self.style = style
        self.console = console

    def ask(self):
        if not _mouse_menus_available(self.console):
            return questionary.select(
                self.prompt,
                choices=self.choices,
                pointer=self.pointer,
                style=self.style,
            ).ask()
        try:
            return MenuScreen(
                self.prompt, self.choices, console=self.console
            ).run()
        except Exception:
            return questionary.select(
                self.prompt,
                choices=self.choices,
                pointer=self.pointer,
                style=self.style,
            ).ask()


def select_menu(prompt, choices, pointer=">", style=None, console=None, **kwargs):
    """Drop-in replacement for questionary.select with mouse support.

    Non-interactive sessions keep using Questionary, so redirected output
    and existing tests are unchanged.
    """
    return _MenuPrompt(prompt, choices, pointer=pointer, style=style, console=console)
