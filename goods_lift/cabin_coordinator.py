"""The cabin coordinator: the state machine M2 (SPEC.md, section 3.3) and its thread.

It holds the cabin, the shared resource, and the FIFO queue of the floors
waiting for it (D2). `on_input` only decides, with no I/O, threads or clock
(D4); `run` is the coordinator's thread, and does what was decided, with its
own timer (D5).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from queue import Queue
from typing import ClassVar, Literal, assert_never

from goods_lift.messages import (
    AtFloor,
    FaultNotice,
    Floor,
    FloorOut,
    Granted,
    LockIn,
    LockOut,
    MoveTo,
    Signal,
    StartTimer,
    ToCabin,
    ToCoordinator,
    ToFloor,
)
from goods_lift.run_context import RunContext

# Required times (SPEC.md, section 2.2), in ms.
ARRIVAL_TIMEOUT = 20_000  # P4: a trip not confirmed by then raises the alarm
# Implements: D16
GRANT_LIMIT = 3_000  # P9: after a Release, the next waiting floor is served within it


# The states of M2. `queue` holds the waiting floors, first come first, and is
# empty when Idle (D2); the destination of a trip is not in it.


@dataclass(frozen=True)
class Idle:
    """The cabin is free, stopped at `floor`."""

    floor: Floor


@dataclass(frozen=True)
class Serving:
    """`floor` holds the cabin, stopped there: the holder."""

    floor: Floor
    queue: tuple[Floor, ...] = ()


@dataclass(frozen=True)
class Moving:
    """The cabin is travelling to `floor`, which will hold it."""

    floor: Floor
    queue: tuple[Floor, ...] = ()


@dataclass(frozen=True)
class Fault:
    """Latched: the cabin is stuck (E2), and the queue was discarded (D15)."""


type State = Idle | Serving | Moving | Fault

INITIAL: State = Idle(Floor.F0)  # the cabin starts at floor 0 (TEST.md, section 2)


# Implements: D9
@dataclass(frozen=True)
class Timing:
    """The coordinator's times, in ms, given when the lift starts (D9)."""

    arrival_timeout: int

    SPEC: ClassVar["Timing"]  # the required times of SPEC.md


Timing.SPEC = Timing(arrival_timeout=ARRIVAL_TIMEOUT)

# A floor's `Request` and `Release` arrive as `FloorOut(floor, Signal.REQUEST)`
# and `FloorOut(floor, Signal.RELEASE)`, as the floor logs them.
type Input = FloorOut | AtFloor | Literal[Signal.TIMEOUT]
type Output = Granted | FaultNotice | MoveTo | StartTimer | Literal[Signal.STOP_TIMER]


# Implements: T10, T11, T12, T13, T14, T15, T16, T20, T21, J1, J2, J4, J5, A2, E2,
#   P1, P2, P3, P4, P8, P9, P10, P11, D2, D4, D6, D7, D10, D14, D15
def on_input(
    state: State, message: Input, timing: Timing
) -> tuple[State, tuple[Output, ...]]:
    """The next state, and the outputs in the order of M2, for `message` in `state`.

    The holder's `Release(f)` goes into the choice `next`: T14 if the queue is
    empty, T15 if not; one `case` each, on the queue's pattern.

    `Fault` is latched: its only transition is T16, back to itself, so every
    other message in it (`Release`, `AtFloor`, `Timeout`) falls to the last
    `case`.
    """
    match state, message:
        case Idle(f), FloorOut(g, Signal.REQUEST) if g == f:  # T10
            return Serving(f), (Granted(f),)
        case Idle(f), FloorOut(g, Signal.REQUEST) if g != f:  # T11
            return Moving(g), (  # g is the destination, not queued: queue empty
                MoveTo(g),
                StartTimer(timing.arrival_timeout),
            )
        case Serving(f, queue), FloorOut(g, Signal.REQUEST) if (
            g != f and g not in queue
        ):  # T20
            return Serving(f, (*queue, g)), ()
        case Serving(f, ()), FloorOut(g, Signal.RELEASE) if g == f:  # T14
            return Idle(f), ()
        case Serving(f, (h, *rest)), FloorOut(g, Signal.RELEASE) if g == f:  # T15
            return Moving(h, tuple(rest)), (
                MoveTo(h),
                StartTimer(timing.arrival_timeout),
            )
        case Moving(g, queue), AtFloor(h) if h == g:  # T12
            return Serving(g, queue), (Signal.STOP_TIMER, Granted(g))
        case Moving(g, queue), Signal.TIMEOUT:  # T13: ARRIVAL_TIMEOUT, cabin stuck (E2)
            return Fault(), (  # latched; every queued floor told, then discarded (D15)
                FaultNotice(g),
                *(FaultNotice(h) for h in queue),
            )
        case Moving(g, queue), FloorOut(h, Signal.REQUEST) if (
            h != g and h not in queue
        ):  # T21
            return Moving(g, (*queue, h)), ()
        case Fault(), FloorOut(d, Signal.REQUEST):  # T16: no queue in Fault (D15)
            return Fault(), (FaultNotice(d),)
        case _:  # D6: every message with no transition is ignored
            return state, ()


# Implements: P4, D1, D4, D5, D8, D9, D10
def run(
    *,
    timing: Timing,
    inbox: Queue[ToCoordinator],
    floors: Mapping[Floor, Queue[ToFloor]],
    cabin: Queue[ToCabin],
    context: RunContext,
) -> None:
    """The coordinator's thread, until the stop flag is set.

    It logs every message it receives from the cabin and from its timer, and
    every message it sends; a floor's `Request` and `Release` are logged by
    the floor, which sends them. A `StartTimer` is logged before its deadline
    is set, so that the timeout is never logged too early.
    """
    state = INITIAL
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
            case FloorOut():
                pass  # logged by the floor, its sender
            case _:
                context.log(LockIn(message))
        state, outputs = on_input(state, message, timing)
        for output in outputs:
            context.log(LockOut(output))
            match output:
                case StartTimer(ms):
                    deadline = context.now() + ms
                case Signal.STOP_TIMER:
                    deadline = None
                case Granted(floor) | FaultNotice(floor):
                    context.send(floors[floor], output)
                case MoveTo():
                    context.send(cabin, output)
                case _ as unreachable:
                    assert_never(unreachable)
