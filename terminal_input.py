"""Real terminal input for the mouse-aware combat screen.

Three backends are provided:

* ``WindowsConsoleInput`` uses the Win32 console input buffer
  (``ReadConsoleInputW``) and receives genuine ``MOUSE_EVENT`` records,
  including movement for hover feedback. This is the default on Windows.
* ``AnsiInput`` enables SGR mouse tracking (``?1006``) for VT terminals
  on other platforms.
* ``ScriptedInput`` replays events for tests. It never touches a terminal.

Keyboard events are normalised to the same shape on every platform, so the
UI layer contains no platform-specific input code.
"""

from dataclasses import dataclass
import os
import re
import sys


class InputUnavailable(RuntimeError):
    """Raised when no interactive terminal input can be opened."""


@dataclass(frozen=True)
class KeyEvent:
    key: str                 # up/down/left/right/enter/escape/tab/backspace/char
    char: str = ""
    ctrl: bool = False


@dataclass(frozen=True)
class MouseEvent:
    x: int
    y: int
    kind: str = "press"      # move | press | release | wheel_up | wheel_down
    button: str = "left"


@dataclass(frozen=True)
class ResizeEvent:
    width: int = 0
    height: int = 0


class InputBackend:
    """Small interface shared by every input source."""

    def read(self, timeout=None):
        raise NotImplementedError

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()


# ---------------------------------------------------------------------------
# Scripted backend (tests)
# ---------------------------------------------------------------------------
class ScriptedInput(InputBackend):
    """Replay a fixed list of events, or call a callback for the next one."""

    def __init__(self, events=(), on_read=None):
        self.events = list(events)
        self.on_read = on_read
        self.closed = False
        self.read_count = 0

    def read(self, timeout=None):
        self.read_count += 1
        if self.events:
            return [self.events.pop(0)]
        if self.on_read is not None:
            event = self.on_read()
            return [] if event is None else [event]
        return []

    def close(self):
        self.closed = True


# ---------------------------------------------------------------------------
# Windows console backend
# ---------------------------------------------------------------------------
KEY_EVENT = 0x0001
MOUSE_EVENT = 0x0002
WINDOW_BUFFER_SIZE_EVENT = 0x0004

ENABLE_PROCESSED_INPUT = 0x0001
ENABLE_LINE_INPUT = 0x0002
ENABLE_ECHO_INPUT = 0x0004
ENABLE_WINDOW_INPUT = 0x0008
ENABLE_MOUSE_INPUT = 0x0010
ENABLE_QUICK_EDIT_MODE = 0x0040
ENABLE_EXTENDED_FLAGS = 0x0080

FROM_LEFT_1ST_BUTTON_PRESSED = 0x0001
RIGHTMOST_BUTTON_PRESSED = 0x0002
FROM_LEFT_2ND_BUTTON_PRESSED = 0x0004

MOUSE_MOVED = 0x0001
DOUBLE_CLICK = 0x0002
MOUSE_WHEELED = 0x0004
MOUSE_HWHEELED = 0x0008

STD_INPUT_HANDLE = -10
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258
INFINITE = 0xFFFFFFFF

_VK_KEYS = {
    0x25: "left",
    0x26: "up",
    0x27: "right",
    0x28: "down",
    0x24: "home",
    0x23: "end",
    0x21: "pageup",
    0x22: "pagedown",
    0x0D: "enter",
    0x1B: "escape",
    0x09: "tab",
    0x08: "backspace",
}


def _load_windows_types():
    """Build the ctypes structures lazily so other platforms can import."""
    import ctypes
    from ctypes import wintypes

    class COORD(ctypes.Structure):
        _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]

    class KEY_EVENT_RECORD(ctypes.Structure):
        _fields_ = [
            ("bKeyDown", wintypes.BOOL),
            ("wRepeatCount", wintypes.WORD),
            ("wVirtualKeyCode", wintypes.WORD),
            ("wVirtualScanCode", wintypes.WORD),
            ("uChar", ctypes.c_wchar),
            ("dwControlKeyState", wintypes.DWORD),
        ]

    class MOUSE_EVENT_RECORD(ctypes.Structure):
        _fields_ = [
            ("dwMousePosition", COORD),
            ("dwButtonState", wintypes.DWORD),
            ("dwControlKeyState", wintypes.DWORD),
            ("dwEventFlags", wintypes.DWORD),
        ]

    class WINDOW_BUFFER_SIZE_RECORD(ctypes.Structure):
        _fields_ = [("dwSize", COORD)]

    class MENU_EVENT_RECORD(ctypes.Structure):
        _fields_ = [("dwCommandId", wintypes.UINT)]

    class FOCUS_EVENT_RECORD(ctypes.Structure):
        _fields_ = [("bSetFocus", wintypes.BOOL)]

    class EventUnion(ctypes.Union):
        _fields_ = [
            ("KeyEvent", KEY_EVENT_RECORD),
            ("MouseEvent", MOUSE_EVENT_RECORD),
            ("WindowBufferSizeEvent", WINDOW_BUFFER_SIZE_RECORD),
            ("MenuEvent", MENU_EVENT_RECORD),
            ("FocusEvent", FOCUS_EVENT_RECORD),
        ]

    class INPUT_RECORD(ctypes.Structure):
        _fields_ = [
            ("EventType", wintypes.WORD),
            ("Event", EventUnion),
        ]

    return ctypes, wintypes, INPUT_RECORD


def translate_input_records(records, previous_buttons=0):
    """Turn Win32 INPUT_RECORD objects into normalised UI events.

    Exposed separately from the console handle so the decoding can be
    tested with synthetic records on any platform.
    """
    events = []
    buttons = previous_buttons
    for record in records:
        if record.EventType == KEY_EVENT:
            key = record.Event.KeyEvent
            if not key.bKeyDown:
                continue
            vk = int(key.wVirtualKeyCode)
            char = key.uChar or ""
            ctrl = bool(int(key.dwControlKeyState) & 0x000C)
            if vk in _VK_KEYS:
                events.append(KeyEvent(_VK_KEYS[vk], ctrl=ctrl))
            elif char == "\r":
                events.append(KeyEvent("enter"))
            elif char == "\x1b":
                events.append(KeyEvent("escape"))
            elif char == "\t":
                events.append(KeyEvent("tab"))
            elif char == "\x08":
                events.append(KeyEvent("backspace"))
            elif char:
                events.append(KeyEvent("char", char=char, ctrl=ctrl))

        elif record.EventType == MOUSE_EVENT:
            mouse = record.Event.MouseEvent
            x = int(mouse.dwMousePosition.X)
            y = int(mouse.dwMousePosition.Y)
            state = int(mouse.dwButtonState)
            flags = int(mouse.dwEventFlags)

            if flags & MOUSE_WHEELED:
                delta = (state >> 16) & 0xFFFF
                if delta >= 0x8000:
                    delta -= 0x10000
                events.append(MouseEvent(x, y, "wheel_up" if delta > 0 else "wheel_down"))
            elif flags & MOUSE_HWHEELED:
                pass
            elif flags & MOUSE_MOVED:
                events.append(MouseEvent(x, y, "move"))
            else:
                pressed = state & (
                    FROM_LEFT_1ST_BUTTON_PRESSED
                    | RIGHTMOST_BUTTON_PRESSED
                    | FROM_LEFT_2ND_BUTTON_PRESSED
                )
                changed = pressed ^ (buttons & (
                    FROM_LEFT_1ST_BUTTON_PRESSED
                    | RIGHTMOST_BUTTON_PRESSED
                    | FROM_LEFT_2ND_BUTTON_PRESSED
                ))
                if changed & FROM_LEFT_1ST_BUTTON_PRESSED:
                    kind = "press" if pressed & FROM_LEFT_1ST_BUTTON_PRESSED else "release"
                    events.append(MouseEvent(x, y, kind, "left"))
                if changed & RIGHTMOST_BUTTON_PRESSED:
                    kind = "press" if pressed & RIGHTMOST_BUTTON_PRESSED else "release"
                    events.append(MouseEvent(x, y, kind, "right"))
                if changed & FROM_LEFT_2ND_BUTTON_PRESSED:
                    kind = "press" if pressed & FROM_LEFT_2ND_BUTTON_PRESSED else "release"
                    events.append(MouseEvent(x, y, kind, "middle"))
            buttons = state

        elif record.EventType == WINDOW_BUFFER_SIZE_EVENT:
            size = record.Event.WindowBufferSizeEvent.dwSize
            events.append(ResizeEvent(int(size.X), int(size.Y)))

    return events, buttons


class WindowsConsoleInput(InputBackend):
    """Win32 console input with genuine mouse press and hover events."""

    def __init__(self):
        if os.name != "nt":
            raise InputUnavailable("Windows console input requires Windows")
        self._ctypes, self._wintypes, self._record_type = _load_windows_types()
        kernel32 = self._ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32 = kernel32
        kernel32.GetStdHandle.restype = self._wintypes.HANDLE
        kernel32.GetStdHandle.argtypes = [self._ctypes.c_int]
        kernel32.GetConsoleMode.argtypes = [
            self._wintypes.HANDLE, self._ctypes.POINTER(self._wintypes.DWORD)
        ]
        kernel32.SetConsoleMode.argtypes = [
            self._wintypes.HANDLE, self._wintypes.DWORD
        ]
        kernel32.WaitForSingleObject.argtypes = [
            self._wintypes.HANDLE, self._wintypes.DWORD
        ]
        kernel32.WaitForSingleObject.restype = self._wintypes.DWORD
        kernel32.GetNumberOfConsoleInputEvents.argtypes = [
            self._wintypes.HANDLE, self._ctypes.POINTER(self._wintypes.DWORD)
        ]
        kernel32.ReadConsoleInputW.argtypes = [
            self._wintypes.HANDLE,
            self._ctypes.POINTER(self._record_type),
            self._wintypes.DWORD,
            self._ctypes.POINTER(self._wintypes.DWORD),
        ]
        kernel32.FlushConsoleInputBuffer.argtypes = [self._wintypes.HANDLE]
        self._handle = kernel32.GetStdHandle(STD_INPUT_HANDLE)
        if not self._handle or self._handle == self._wintypes.HANDLE(-1).value:
            raise InputUnavailable("No console input handle")

        mode = self._wintypes.DWORD()
        if not kernel32.GetConsoleMode(self._handle, self._ctypes.byref(mode)):
            raise InputUnavailable("Standard input is not a console")
        self._original_mode = int(mode.value)
        interactive = (
            self._original_mode
            & ~(ENABLE_LINE_INPUT | ENABLE_ECHO_INPUT | ENABLE_QUICK_EDIT_MODE)
        ) | ENABLE_EXTENDED_FLAGS | ENABLE_MOUSE_INPUT | ENABLE_WINDOW_INPUT
        if not kernel32.SetConsoleMode(self._handle, interactive):
            raise InputUnavailable("Could not enable console mouse input")
        self._previous_buttons = 0
        try:
            kernel32.FlushConsoleInputBuffer(self._handle)
        except Exception:
            pass

    def read(self, timeout=None):
        ctypes = self._ctypes
        wait_ms = INFINITE if timeout is None else max(0, int(timeout * 1000))
        result = self._kernel32.WaitForSingleObject(self._handle, wait_ms)
        if result == WAIT_TIMEOUT:
            return []
        if result != WAIT_OBJECT_0:
            return []

        count = self._wintypes.DWORD()
        if not self._kernel32.GetNumberOfConsoleInputEvents(
            self._handle, ctypes.byref(count)
        ):
            return []
        if count.value == 0:
            return []

        size = min(int(count.value), 64)
        records = (self._record_type * size)()
        read = self._wintypes.DWORD()
        if not self._kernel32.ReadConsoleInputW(
            self._handle, records, size, ctypes.byref(read)
        ):
            return []

        events, self._previous_buttons = translate_input_records(
            list(records)[: read.value], self._previous_buttons
        )
        return events

    def close(self):
        try:
            self._kernel32.SetConsoleMode(self._handle, self._original_mode)
        except Exception:
            pass
        try:
            self._kernel32.FlushConsoleInputBuffer(self._handle)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# ANSI / VT backend
# ---------------------------------------------------------------------------
_SGR_MOUSE = re.compile(rb"\x1b\[<(\d+);(\d+);(\d+)([Mm])")
_ARROWS = {
    b"\x1b[A": "up",
    b"\x1b[B": "down",
    b"\x1b[C": "right",
    b"\x1b[D": "left",
    b"\x1b[H": "home",
    b"\x1b[F": "end",
    b"\x1b[5~": "pageup",
    b"\x1b[6~": "pagedown",
}


def parse_ansi_events(data):
    """Parse raw VT bytes into events, returning ``(events, remainder)``.

    Incomplete escape sequences stay in the remainder so the next read can
    finish them.
    """
    events = []
    buffer = bytes(data)
    while buffer:
        if buffer.startswith(b"\x1b[<"):
            match = _SGR_MOUSE.match(buffer)
            if not match:
                return events, buffer
            code = int(match.group(1))
            x = int(match.group(2)) - 1
            y = int(match.group(3)) - 1
            final = match.group(4)
            buffer = buffer[match.end():]
            if final == b"m":
                events.append(MouseEvent(x, y, "release", "left"))
                continue
            if code & 64:
                upward = not bool(code & 1)
                events.append(MouseEvent(x, y, "wheel_up" if upward else "wheel_down"))
                continue
            if code & 32:
                events.append(MouseEvent(x, y, "move"))
                continue
            if code & 3 == 0:
                events.append(MouseEvent(x, y, "press", "left"))
            elif code & 3 == 2:
                events.append(MouseEvent(x, y, "press", "right"))
            elif code & 3 == 1:
                events.append(MouseEvent(x, y, "press", "middle"))
            continue

        matched = False
        for sequence, key in _ARROWS.items():
            if buffer.startswith(sequence):
                events.append(KeyEvent(key))
                buffer = buffer[len(sequence):]
                matched = True
                break
        if matched:
            continue

        if buffer.startswith(b"\x1b["):
            # Unknown/incomplete CSI sequence: wait for more bytes.
            if len(buffer) < 3 or not buffer.endswith((b"~", b"A", b"B", b"C", b"D", b"H", b"F")):
                return events, buffer
            buffer = buffer[3:]
            continue

        byte = buffer[0]
        if byte == 0x1B:
            events.append(KeyEvent("escape"))
            buffer = buffer[1:]
            continue
        if byte in (0x0D, 0x0A):
            events.append(KeyEvent("enter"))
            buffer = buffer[1:]
            continue
        if byte == 0x09:
            events.append(KeyEvent("tab"))
            buffer = buffer[1:]
            continue
        if byte == 0x08 or byte == 0x7F:
            events.append(KeyEvent("backspace"))
            buffer = buffer[1:]
            continue
        if byte == 0x03:
            events.append(KeyEvent("char", char="\x03", ctrl=True))
            buffer = buffer[1:]
            continue
        if byte < 0x20:
            buffer = buffer[1:]
            continue

        # Decode one UTF-8 character, preserving incomplete sequences.
        length = 1
        if byte & 0xE0 == 0xC0:
            length = 2
        elif byte & 0xF0 == 0xE0:
            length = 3
        elif byte & 0xF8 == 0xF0:
            length = 4
        if len(buffer) < length:
            return events, buffer
        try:
            char = buffer[:length].decode("utf-8")
        except UnicodeDecodeError:
            buffer = buffer[1:]
            continue
        events.append(KeyEvent("char", char=char))
        buffer = buffer[length:]
    return events, buffer


class AnsiInput(InputBackend):
    """Minimal SGR-mouse reader for POSIX VT terminals."""

    ENABLE = b"\x1b[?1000h\x1b[?1006h"
    DISABLE = b"\x1b[?1006l\x1b[?1000l"

    def __init__(self, stream=None, out=None):
        if os.name == "nt":
            raise InputUnavailable("Use WindowsConsoleInput on Windows")
        import select
        import termios
        import tty

        self._select = select
        self._stream = stream or sys.stdin
        self._out = out or sys.stdout
        try:
            self._fd = self._stream.fileno()
            self._old = termios.tcgetattr(self._fd)
            tty.setcbreak(self._fd)
        except (OSError, ValueError, AttributeError) as exc:
            raise InputUnavailable(str(exc)) from exc
        self._buffer = b""
        try:
            self._out.write(self.ENABLE.decode("ascii"))
            self._out.flush()
        except Exception:
            pass

    def read(self, timeout=None):
        if not self._buffer:
            ready = self._select.select([self._fd], [], [], timeout)
            if not ready:
                return []
            try:
                chunk = os.read(self._fd, 4096)
            except OSError:
                return []
            if not chunk:
                return []
            self._buffer += chunk
        events, self._buffer = parse_ansi_events(self._buffer)
        return events

    def close(self):
        try:
            self._out.write(self.DISABLE.decode("ascii"))
            self._out.flush()
        except Exception:
            pass
        try:
            import termios
            termios.tcsetattr(self._fd, termios.TCSADRAIN, self._old)
        except Exception:
            pass


def create_input_backend():
    """Open the best real input backend for this platform."""
    if os.name == "nt":
        return WindowsConsoleInput()
    return AnsiInput()
