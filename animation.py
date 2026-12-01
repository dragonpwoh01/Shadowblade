"""Reusable terminal animation helpers for Shadow Blade.

Presentation only: nothing here changes combat, health or progression.
The animator supports typewriter text, timed beats, animated separators,
combat beats, skippable introductions and reduced-motion mode.

All delays are short by design. With animations disabled, reduced motion
or the "instant" speed every helper prints immediately and never sleeps.
"""

import re
import sys
import textwrap
import time

import questionary

from settings import DEFAULT_SETTINGS, VALID_SPEEDS


def _ensure_utf8_stdout():
    """Keep Unicode panels safe on Windows terminals and piped output."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass


_ensure_utf8_stdout()

ASCII_FALLBACK = {
    "═": "=",
    "━": "-",
    "─": "-",
    "🟢": "(o)",
    "🔴": "(x)",
    "→": "->",
    "…": "...",
    "ō": "o",
    "Ō": "O",
    "ū": "u",
    "Ū": "U",
    "ā": "a",
    "ē": "e",
    "ī": "i",
}


def terminal_safe(text, console=None):
    """Replace characters the output stream cannot encode."""
    encoding = "utf-8"
    stream = getattr(console, "file", None) if console is not None else None
    encoding = getattr(stream, "encoding", None) or getattr(
        sys.stdout, "encoding", None
    ) or "utf-8"
    safe = []
    for char in text:
        try:
            char.encode(encoding)
            safe.append(char)
        except (UnicodeEncodeError, LookupError):
            safe.append(ASCII_FALLBACK.get(char, "?"))
    return "".join(safe)

# (seconds per word, seconds per beat, seconds per separator chunk)
# Normal is the default: readable, but quick enough for repeated duels.
SPEED_PRESETS = {
    "cinematic": (0.030, 0.28, 0.010),
    "normal": (0.010, 0.12, 0.004),
    "fast": (0.003, 0.04, 0.0015),
    "instant": (0.0, 0.0, 0.0),
}

MENU_STYLE = questionary.Style([
    ("qmark", "fg:#c0392b bold"),
    ("question", "bold"),
    ("pointer", "fg:#e74c3c bold"),
    ("highlighted", "fg:#f1c40f bold"),
    ("selected", "fg:#2ecc71"),
    ("answer", "fg:#f1c40f"),
    ("instruction", "fg:#7f8c8d"),
])


def _default_key_reader():
    """Return True when a key is waiting, without blocking."""
    try:
        import msvcrt
        return msvcrt.kbhit()
    except ImportError:
        import select
        try:
            return bool(select.select([sys.stdin], [], [], 0)[0])
        except (OSError, ValueError):
            return False


def _default_key_consumer():
    try:
        import msvcrt
        msvcrt.getwch()
    except ImportError:
        try:
            sys.stdin.read(1)
        except (OSError, ValueError):
            pass


class Animator:
    """One reusable presentation controller."""

    def __init__(self, settings=None, sleep_fn=time.sleep,
                 key_reader=None, key_consumer=None):
        self._sleep = sleep_fn
        self._key_reader = key_reader or _default_key_reader
        self._key_consumer = key_consumer or _default_key_consumer
        self.enabled = True
        self.reduced_motion = False
        self.speed = "normal"
        self.configure(settings or DEFAULT_SETTINGS)

    def configure(self, settings):
        """Apply a presentation settings dictionary."""
        speed = settings.get("animation_speed", "normal")
        if speed not in VALID_SPEEDS:
            speed = "normal"
        self.speed = speed
        self.enabled = bool(settings.get("animations_enabled", True))
        self.reduced_motion = bool(settings.get("reduced_motion", False))

    def current_settings(self):
        return {
            "animation_speed": self.speed,
            "animations_enabled": self.enabled,
            "reduced_motion": self.reduced_motion,
        }

    # --- Timing -------------------------------------------------------
    def delays(self):
        """Word, beat and separator delays for the current mode."""
        if not self.enabled or self.reduced_motion or self.speed == "instant":
            return (0.0, 0.0, 0.0)
        return SPEED_PRESETS.get(self.speed, SPEED_PRESETS["normal"])

    def is_animating(self):
        return self.delays()[0] > 0

    def beat(self, seconds=0.25, gate=None):
        if gate and gate.get("skip"):
            return
        _, beat_delay, _ = self.delays()
        if beat_delay <= 0:
            return
        self._sleep(min(seconds, beat_delay * (seconds / 0.25 if seconds else 1)))

    def loading(self, console, label="Steel is drawn", dots=3):
        """A very short loading reveal for starting combat."""
        _, _, chunk_delay = self.delays()
        console.print(label, style="dim", end="", highlight=False)
        try:
            console.file.flush()
        except Exception:
            pass
        for _ in range(dots):
            if chunk_delay <= 0:
                console.print(".", style="dim", end="", highlight=False)
            else:
                console.print(".", style="dim", end="", highlight=False)
                try:
                    console.file.flush()
                except Exception:
                    pass
                self._sleep(chunk_delay * 4)
        console.print()

    def pause(self, seconds):
        """A fixed pause that respects instant/reduced-motion mode."""
        if self.delays()[1] <= 0:
            return
        self._sleep(seconds)

    def key_waiting(self):
        if not self.is_animating():
            return False
        try:
            return bool(self._key_reader())
        except Exception:
            return False

    def _consume_key(self):
        try:
            self._key_consumer()
        except Exception:
            pass

    @staticmethod
    def _flush(console):
        try:
            console.file.flush()
        except (AttributeError, OSError, ValueError):
            pass

    def intro_gate(self):
        """State shared by every line of one skippable introduction."""
        return {"skip": False}

    # --- Text ---------------------------------------------------------
    def type_line(self, console, text, style=None, gate=None, slow=False,
                  end="\n", rate=1.0, markup=True):
        """Reveal text word by word. Any key skips the rest instantly."""
        if not text:
            if end:
                console.print()
            return
        text = terminal_safe(text, console)
        word_delay, _, _ = self.delays()
        if slow:
            word_delay *= 1.7
        word_delay *= rate

        if not self.is_animating() or (gate and gate.get("skip")):
            console.print(
                text, style=style, highlight=False, end=end, markup=markup
            )
            return

        words = re.findall(r"\S+\s*", text)
        skipped = False
        for index, word in enumerate(words):
            console.print(
                word, style=style, highlight=False, end="", markup=markup
            )
            self._flush(console)
            if word_delay:
                self._sleep(word_delay)
            if index % 2 == 0 and self.key_waiting():
                self._consume_key()
                skipped = True
                if gate is not None:
                    gate["skip"] = True
                rest = "".join(words[index + 1:])
                if rest:
                    console.print(
                        rest, style=style, highlight=False, end="", markup=markup
                    )
                break
        console.print(end=end)
        return skipped

    def type_lines(self, console, lines, style=None, gate=None, slow=False):
        for text in lines:
            if isinstance(text, tuple):
                line_text, line_style = text
            else:
                line_text, line_style = text, style
            self.type_line(console, line_text, line_style, gate=gate, slow=slow)
            self.beat(gate=gate)

    # --- Structure ----------------------------------------------------
    def separator(self, console, char="━", style="red", width=None, gate=None):
        """Draw a horizontal line progressively."""
        char = terminal_safe(char, console)
        available = getattr(console, "width", 60) or 60
        line_width = min(width or available, available)
        line_width = max(8, line_width)
        _, _, chunk_delay = self.delays()

        if chunk_delay <= 0 or (gate and gate.get("skip")):
            console.print(char * line_width, style=style, highlight=False)
            return

        chunk = char * 2
        for _ in range(line_width // 2):
            console.print(chunk, style=style, highlight=False, end="")
            try:
                console.file.flush()
            except Exception:
                pass
            self._sleep(chunk_delay)
        if line_width % 2:
            console.print(char, style=style, highlight=False, end="")
        console.print()

    def section(self, console, title, subtitle=None, style="red", gate=None):
        """A titled cinematic section: separator, title, subtitle, separator."""
        self.separator(console, "━", style, gate=gate)
        self.type_line(console, title.upper(), f"bold {style}", gate=gate)
        if subtitle:
            self.type_line(console, subtitle, "dim", gate=gate)
        self.separator(console, "━", style, gate=gate)

    def screen_clear(self, console):
        console.clear()

    def transition(self, console, label, style="red", gate=None):
        """A short, readable divider for a new scene or screen."""
        self.separator(console, "═", style, gate=gate)
        self.type_line(
            console, label.upper(), f"bold {style}", gate=gate, rate=0.8
        )
        self.separator(console, "═", style, gate=gate)

    def reveal_block(self, console, title, lines, accent="cyan", gate=None,
                     rate=0.65):
        """Reveal a panel-like block one line at a time.

        Lines may be plain strings or (text, style) pairs. The left rule
        keeps the block readable without a full-screen redraw, so nothing
        flickers and long blocks stay scrollable.
        """
        self.separator(console, "─", accent, gate=gate)
        if title:
            self.type_line(
                console, title.upper(), f"bold {accent}", gate=gate, rate=0.8
            )
            self.separator(console, "─", accent, gate=gate)

        available = getattr(console, "width", 80) or 80
        inner_width = max(24, available - 6)
        for entry in lines:
            if isinstance(entry, tuple):
                text, style = entry
            else:
                text, style = entry, "white"
            if not text:
                console.print()
                continue
            segments = textwrap.wrap(text, width=inner_width) or [""]
            for segment in segments:
                console.print(f"  [{accent}]│[/{accent}] ", end="")
                self.type_line(
                    console, segment, style, gate=gate, rate=rate, markup=False
                )
        self.separator(console, "─", accent, gate=gate)

    def flash_line(self, console, frames, style=None, gate=None):
        """Animate a short event on one line, then leave the final frame.

        Only a real terminal redraws frames in place. Piped output and
        tests receive the final frame once, which keeps logs clean.
        """
        if not frames:
            return
        final = terminal_safe(frames[-1], console)
        if (
            gate and gate.get("skip")
            or not self.is_animating()
            or not getattr(console, "is_terminal", False)
        ):
            console.print(
                f"  {final}", style=style, highlight=False, markup=False
            )
            return

        _, beat_delay, _ = self.delays()
        width = max(len(frame) for frame in frames) + 4
        for frame in frames[:-1]:
            padded = terminal_safe(frame, console).ljust(width)
            console.print(
                f"\r  {padded}", style=style, end="", highlight=False,
                markup=False,
            )
            self._flush(console)
            self._sleep(min(0.075, max(0.012, beat_delay * 0.35)))
        console.print(
            f"\r  {final.ljust(width)}", style=style, highlight=False,
            markup=False,
        )

    # --- Combat feedback ----------------------------------------------
    def combat_beat(self, console, action, result, gate=None, intent=None):
        """A short, readable flourish after one exchange.

        It never changes the result dictionary; it only prints. Frames are
        drawn in place on a real terminal and collapse to one line when
        output is redirected, so the combat log stays clean.
        """
        if result.get("parry_success"):
            frames = ["╱ PARRY", "╱═ PARRY ═╲", "── PARRY ──"]
            style = "bold green"
        elif result.get("feint_failed") or result.get("baited"):
            frames = ["── READ", "── READ ──", "── READ ──"]
            style = "bold red"
        elif result.get("counter_success"):
            frames = ["── COUNTER", "── COUNTER ──", "── COUNTER ──"]
            style = "bold green"
        elif result.get("technique_used"):
            technique = result["technique_used"].replace("_", " ").upper()
            frames = [
                f"── {technique}",
                f"── {technique} ──",
                f"── {technique} ──",
            ]
            style = "bold magenta"
        elif action == "Iaido Strike":
            frames = ["── IAIDO", "── IAIDO", "── IAIDO DRAW ──"]
            style = "bold yellow"
        elif action == "Dash Slash" and result.get("enemy_damage", 0) > 0:
            frames = ["──»", "──» DASH", "──» DASH »──"]
            style = "bold cyan"
        elif intent == "heavy" and result.get("player_damage", 0) > 0:
            frames = ["── HEAVY", "── HEAVY CHARGE", "── HEAVY CHARGE ──"]
            style = "bold red"
        elif result.get("opening_granted"):
            frames = ["── FEINT", "── FEINT ──", "── OPENING ──"]
            style = "bold yellow"
        elif action == "Feint":
            frames = ["── FEINT", "── FEINT ──", "── FEINT ──"]
            style = "dim yellow"
        elif result.get("player_damage", 0) > 0:
            frames = ["── HIT", "── HIT ──", "── HIT ──"]
            style = "bold red"
        elif result.get("enemy_damage", 0) > 0:
            frames = ["── CUT", "── CUT ──", "── CUT ──"]
            style = "white"
        else:
            return

        self.flash_line(console, frames, style=style, gate=gate)

    def victory_flourish(self, console, enemy_name, gate=None):
        self.flash_line(
            console,
            ["·  ·  ·", "—  —  —", "─── STILLNESS ───"],
            style="dim",
            gate=gate,
        )
        self.separator(console, "═", "bold green", gate=gate)
        self.type_line(
            console, f"{enemy_name} falls.", "bold green", gate=gate, slow=True
        )
        self.type_line(
            console, "You clean your blade and look to the road ahead.",
            "dim", gate=gate,
        )
        self.separator(console, "═", "bold green", gate=gate)

    def defeat_flourish(self, console, gate=None):
        self.flash_line(
            console,
            ["·  ·  ·", "—  —  —", "─── SILENCE ───"],
            style="dim red",
            gate=gate,
        )
        self.separator(console, "═", "bold red", gate=gate)
        self.type_line(
            console, "Your blade falls to the dust.", "bold red",
            gate=gate, slow=True,
        )
        self.separator(console, "═", "bold red", gate=gate)


# One global controller; main.py may reconfigure it from saved settings.
animator = Animator()


def menu_style():
    """Shared arrow-key menu style."""
    return MENU_STYLE
