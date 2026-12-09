"""The shared vocabulary: every message of SPEC.md, Table 4, and the log entry.

Immutable data with no behaviour, and no other module of the lift used. The
`str` of each message is the form it takes in the log (Table 4, last column),
so the log prints exactly what the expected logs say.
"""

# Implements: D1, D8
# D1: the components share only these messages; D8: the log's form.

from dataclasses import dataclass
from enum import Enum
from typing import Literal


class Floor(Enum):
    """One of the two floors. It prints as `F0` or `F1`; `value` is 0 or 1."""

    F0 = 0
    F1 = 1

    def __str__(self) -> str:
        return self.name

    @property
    def other(self) -> "Floor":
        """The other floor."""
        return Floor(1 - self.value)


class _Word(Enum):
    """An enum that prints as its value: one word of the log."""

    def __str__(self) -> str:
        return str(self.value)


class Motion(_Word):
    """Which way a landing door's motor moves it."""

    OPEN = "Open"
    CLOSE = "Close"


class Light(_Word):
    """The colour of a floor's light: green while its door is fully open."""

    GREEN = "Green"
    RED = "Red"


class UserAction(_Word):
    """What a user does at a floor's hardware (Table 4, rows 1 and 2): not logged."""

    PRESS = "Press"  # presses the call button
    PASS = "Pass"  # tries to go through: it happens only if the door is fully open


class HardwareIn(_Word):
    """From a floor's hardware to its controller (Table 4, rows 5 to 7)."""

    BUTTON = "Button"
    FULLY_OPEN = "FullyOpen"
    CLOSED = "Closed"
    PASSED = "Passed"


class Signal(_Word):
    """The messages that carry no data (Table 4, rows 4, 10, 11, 16 and 17)."""

    ALARM = "Alarm"  # floor controller -> floor hardware -> users
    REQUEST = "Request"  # floor controller -> coordinator
    RELEASE = "Release"  # floor controller -> coordinator
    STOP_TIMER = "StopTimer"  # a controller -> itself
    TIMEOUT = "Timeout"  # a component's timer -> the component


@dataclass(frozen=True)
class Shown:
    """What a floor's hardware shows its users (Table 4, rows 3 and 4): not logged."""

    floor: Floor
    what: Light | Literal[Signal.ALARM]  # Green/Red light, or Alarm siren

    def __str__(self) -> str:
        return f"Shown({self.floor}, {self.what})"


@dataclass(frozen=True)
class Motor:
    """Start moving the door (Table 4, row 8)."""

    motion: Motion

    def __str__(self) -> str:
        return f"Motor({self.motion})"


@dataclass(frozen=True)
class SetLight:
    """Set the floor's light (Table 4, row 9). Logged as `Light(Green)`."""

    light: Light

    def __str__(self) -> str:
        return f"Light({self.light})"


@dataclass(frozen=True)
class Granted:
    """Coordinator -> floor: the floor now holds the cabin (Table 4, row 12)."""

    floor: Floor

    def __str__(self) -> str:
        return f"Granted({self.floor})"


@dataclass(frozen=True)
class FaultNotice:
    """Coordinator -> floor: the cabin is stuck, E2 (Table 4, row 13)."""

    floor: Floor

    def __str__(self) -> str:
        return f"FaultNotice({self.floor})"


@dataclass(frozen=True)
class MoveTo:
    """Coordinator -> cabin hardware: move the cabin (Table 4, row 14)."""

    floor: Floor

    def __str__(self) -> str:
        return f"MoveTo({self.floor.value})"


@dataclass(frozen=True)
class AtFloor:
    """Cabin hardware -> coordinator: the cabin has reached a floor (row 15)."""

    floor: Floor

    def __str__(self) -> str:
        return f"AtFloor({self.floor.value})"


@dataclass(frozen=True)
class StartTimer:
    """A component -> itself: time out `ms` from now, replacing any running timer."""

    ms: int

    def __str__(self) -> str:
        return f"StartTimer({self.ms})"


# What each inbox holds (SPEC.md, Figure 2): one bounded queue per component.
type ToFloorHardware = UserAction | Motor | SetLight | Literal[Signal.ALARM]
type ToFloor = HardwareIn | Granted | FaultNotice
type ToCoordinator = FloorOut | AtFloor  # Request, Release: as the floor logs them
type ToCabin = MoveTo
type ToUsers = Shown


# The four forms of the log (SPEC.md, Table 4; TEST.md, section 3.3).


@dataclass(frozen=True)
class FloorIn:
    """A floor controller received a message from its hardware or its timer."""

    floor: Floor
    message: HardwareIn | Signal

    def __str__(self) -> str:
        return f"In({self.floor}, {self.message})"


@dataclass(frozen=True)
class FloorOut:
    """A floor controller sent a message: to its hardware, the coordinator or itself.

    A `Request` or `Release` is sent to the coordinator in this form, as logged.
    """

    floor: Floor
    message: Motor | SetLight | StartTimer | Signal

    def __str__(self) -> str:
        return f"Out({self.floor}, {self.message})"


@dataclass(frozen=True)
class LockIn:
    """The coordinator received a message from the cabin or from its timer."""

    message: AtFloor | Signal

    def __str__(self) -> str:
        return f"LockIn({self.message})"


@dataclass(frozen=True)
class LockOut:
    """The coordinator sent a message: to a floor, the cabin or itself."""

    message: Granted | FaultNotice | MoveTo | StartTimer | Signal

    def __str__(self) -> str:
        return f"LockOut({self.message})"


type Event = FloorIn | FloorOut | LockIn | LockOut


@dataclass(frozen=True)
class Entry:
    """One line of the log: an event and its time, in ms from the start of the run.

    It prints as a line of an actual log (tracecheck/README.md): the event, then
    its time as a comment.
    """

    time: int
    event: Event

    def __str__(self) -> str:
        return f"{str(self.event):<40}# {self.time} ms"
