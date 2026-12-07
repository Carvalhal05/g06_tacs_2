"""One floor's controller: the state machine M1 (SPEC.md, section 3.3) and its thread.

`on_input` only decides, with no I/O, threads or clock (D4); `run` is the
floor's thread, and does what was decided, with its own timer (D5).
"""

from dataclasses import dataclass
from enum import Enum
from queue import Queue
from typing import ClassVar

from goods_lift.messages import (
    FaultNotice,
    Floor,
    FloorIn,
    FloorOut,
    Granted,
    HardwareIn,
    Motor,
    SetLight,
    Signal,
    StartTimer,
    ToCoordinator,
    ToFloor,
    ToFloorHardware,
)
from goods_lift.run_context import RunContext

# Required times (SPEC.md, section 2.2), in ms.
MAX_OPEN = 30_000  # P6, P7: a fully open door starts closing by then, and not before
DOOR_TIMEOUT = 2_000  # P5: a door movement not confirmed by then raises the alarm
CALL_RESPONSE_LIMIT = 35_000  # P3: a call is served within it


class State(Enum):
    """The states of M1."""

    IDLE = "Idle"
    WAITING = "Waiting"
    OPENING = "Opening"
    OPEN = "Open"
    CLOSING = "Closing"
    FAULT = "Fault"


@dataclass(frozen=True)
class Timing:
    """The floor's times, in ms, given when the lift starts (D9)."""

    max_open: int
    door_timeout: int

    SPEC: ClassVar["Timing"]  # the required times of SPEC.md


Timing.SPEC = Timing(max_open=MAX_OPEN, door_timeout=DOOR_TIMEOUT)

type Input = HardwareIn | Granted | FaultNotice | Signal
type Output = Motor | SetLight | StartTimer | Signal


def on_input(
    state: State, message: Input, timing: Timing
) -> tuple[State, tuple[Output, ...]]:
    """The next state, and the outputs in the order of M1, for `message` in `state`.

    Still to implement, one `case` each (TEST.md, section 2):
    T1 Idle, Button / Request -> Waiting
    T2 Waiting, Granted / Motor(Open), StartTimer(DOOR_TIMEOUT) -> Opening
    T3 Opening, FullyOpen / Light(Green), StartTimer(MAX_OPEN) -> Open
    T4 Open, Passed / Light(Red), Motor(Close), StartTimer(DOOR_TIMEOUT) -> Closing
    T5 Open, Timeout / Light(Red), Motor(Close), StartTimer(DOOR_TIMEOUT) -> Closing
    T6 Closing, Closed / StopTimer, Release -> Idle
    T7 Waiting, FaultNotice / Alarm -> Fault
    T8 Opening, Timeout / Alarm -> Fault
    T9 Closing, Timeout / Alarm -> Fault
    """
    match state, message:
        case _:  # D6: every message with no transition is ignored
            return state, ()


# Implements: D4, D5, D8, D9
def run(
    *,
    floor: Floor,
    timing: Timing,
    inbox: Queue[ToFloor],
    hardware: Queue[ToFloorHardware],
    coordinator: Queue[ToCoordinator],
    context: RunContext,
) -> None:
    """The floor's thread, until the stop flag is set.

    It logs every message it receives from its hardware and from its timer, and
    every message it sends; `Granted` and `FaultNotice` are logged by the
    coordinator, which sends them. A `StartTimer` is logged before its deadline
    is set, so that the timeout is never logged too early.
    """
    state = State.IDLE
    deadline: int | None = None  # the timer: a time of context.now(), or None
    while not context.stopped():
        message: Input
        if deadline is not None and context.now() >= deadline:
            deadline = None
            message = Signal.TIMEOUT
        else:
            received = context.receive(inbox, deadline)
            if received is None:
                continue
            message = received
        match message:
            case Granted() | FaultNotice():
                pass  # logged by the coordinator, its sender
            case _:
                context.log(FloorIn(floor, message))
        state, outputs = on_input(state, message, timing)
        for output in outputs:
            event = FloorOut(floor, output)
            context.log(event)
            match output:
                case StartTimer(ms):
                    deadline = context.now() + ms
                case Signal.STOP_TIMER:
                    deadline = None
                case Signal.REQUEST | Signal.RELEASE:
                    context.send(coordinator, event)
                case Motor() | SetLight() | Signal.ALARM:
                    context.send(hardware, output)
                case _:
                    raise ValueError(f"a floor controller cannot send {output}")
