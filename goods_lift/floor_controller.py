"""One floor's controller: the state machine M1 (SPEC.md, section 3.3) and its thread.

`on_input` only decides, with no I/O, threads or clock (D4); `run` is the
floor's thread, and does what was decided, with its own timer (D5).
"""

from dataclasses import dataclass
from enum import Enum
from queue import Queue
from typing import ClassVar, Literal, assert_never

from goods_lift.messages import (
    FaultNotice,
    Floor,
    FloorIn,
    FloorOut,
    Granted,
    HardwareIn,
    Light,
    Motion,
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


# Implements: D9
@dataclass(frozen=True)
class Timing:
    """The floor's times, in ms, given when the lift starts (D9)."""

    max_open: int
    door_timeout: int

    SPEC: ClassVar["Timing"]  # the required times of SPEC.md


Timing.SPEC = Timing(max_open=MAX_OPEN, door_timeout=DOOR_TIMEOUT)

type Input = HardwareIn | Granted | FaultNotice | Literal[Signal.TIMEOUT]
type Output = (
    Motor
    | SetLight
    | StartTimer
    | Literal[Signal.REQUEST, Signal.RELEASE, Signal.STOP_TIMER, Signal.ALARM]
)


# Implements: T1, T2, T3, T4, T5, T6, T7, T8, T9, J1, J3, A1, E1, E2, E3,
#   P1, P2, P3, P4, P5, P6, P7, P10, P11, D2, D4, D6, D7, D11
def on_input(
    state: State, message: Input, timing: Timing
) -> tuple[State, tuple[Output, ...]]:
    """The next state, and the outputs in the order of M1, for `message` in `state`.

    `Fault` is latched (D7): it has no transition out, so every message in it
    falls to the last `case`, and a floor that held the cabin never releases
    it (D11).
    """
    match state, message:
        case State.IDLE, HardwareIn.BUTTON:  # T1
            return State.WAITING, (Signal.REQUEST,)
        case State.WAITING, Granted():  # T2
            return State.OPENING, (
                Motor(Motion.OPEN),
                StartTimer(timing.door_timeout),
            )
        case State.OPENING, HardwareIn.FULLY_OPEN:  # T3
            return State.OPEN, (
                SetLight(Light.GREEN),
                StartTimer(timing.max_open),
            )
        case State.OPEN, HardwareIn.PASSED:  # T4
            return State.CLOSING, (
                SetLight(Light.RED),
                Motor(Motion.CLOSE),
                StartTimer(timing.door_timeout),
            )
        case State.OPEN, Signal.TIMEOUT:  # T5: MAX_OPEN has elapsed (A1)
            return State.CLOSING, (
                SetLight(Light.RED),
                Motor(Motion.CLOSE),
                StartTimer(timing.door_timeout),
            )
        case State.CLOSING, HardwareIn.CLOSED:  # T6
            return State.IDLE, (Signal.STOP_TIMER, Signal.RELEASE)
        case State.WAITING, FaultNotice():  # T7: the cabin is stuck (E2)
            return State.FAULT, (Signal.ALARM,)  # latched, holds no cabin (D7, D11)
        case State.OPENING, Signal.TIMEOUT:  # T8: DOOR_TIMEOUT, door stuck opening (E1)
            return State.FAULT, (Signal.ALARM,)  # latched, keeps the cabin (D7, D11)
        case State.CLOSING, Signal.TIMEOUT:  # T9: DOOR_TIMEOUT, door stuck closing (E1)
            return State.FAULT, (Signal.ALARM,)  # latched, keeps the cabin (D7, D11)
        case _:  # D6: every message with no transition is ignored; in Fault, all (D7)
            return state, ()


# Implements: P5, P6, P7, D1, D4, D5, D8, D9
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
                case _ as unreachable:
                    assert_never(unreachable)
