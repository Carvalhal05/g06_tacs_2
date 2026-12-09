"""Fake hardware of the cabin: its motor and its position sensors, with the state
machine M3 (SPEC.md, section 3.3).

It stands for the driver and the device, behind the same queues that a real
driver would use (D3, D12). A trip can be made stuck, never arriving, as the
scenario says (E2).
"""

# Implements: D3, D12

from dataclasses import dataclass
from queue import Queue
from typing import Literal, assert_never

from goods_lift.messages import (
    AtFloor,
    Floor,
    MoveTo,
    Signal,
    StartTimer,
    ToCabin,
    ToCoordinator,
)
from goods_lift.run_context import RunContext

TRAVEL = 3_000  # ms: how long a working cabin takes to travel (SPEC.md)


@dataclass(frozen=True)
class Fault:
    """A stuck cabin: its `trip`-th trip from the start of the run (1 for the
    first) never arrives. Given to `on_input` as M3's event "Fault injected"."""

    trip: int


@dataclass(frozen=True)
class Config:
    """The cabin's hardware: how long it takes to travel, and its fault."""

    travel: int = TRAVEL  # ms
    fault: Fault | None = None


# The states of M3.


@dataclass(frozen=True)
class At:
    """The cabin is stopped at `floor`."""

    floor: Floor


@dataclass(frozen=True)
class MovingTo:
    """The cabin is travelling to `floor`."""

    floor: Floor


@dataclass(frozen=True)
class Stuck:
    """M3's state `Fault`: the cabin is stuck, and never arrives."""


type State = At | MovingTo | Stuck

INITIAL: State = At(Floor.F0)  # the cabin starts at floor 0 (TEST.md, section 2)

type Input = MoveTo | Literal[Signal.TIMEOUT] | Fault
type Output = StartTimer | AtFloor


# Implements: T17, T18, T19, J2, E2, P8, D4, D6
def on_input(
    state: State, message: Input, travel: int
) -> tuple[State, tuple[Output, ...]]:
    """The next state, and the outputs, for `message` in `state` (M3)."""
    match state, message:
        case At(here), MoveTo(there) if there != here:  # T17
            return MovingTo(there), (StartTimer(travel),)
        case MovingTo(there), Signal.TIMEOUT:  # T18
            return At(there), (AtFloor(there),)
        case MovingTo(), Fault():  # T19: stuck, no AtFloor
            return Stuck(), ()
        case _:  # every other message is ignored
            return state, ()


# Implements: E2, D1, D4, D5
def run(
    *,
    config: Config,
    inbox: Queue[ToCabin],
    coordinator: Queue[ToCoordinator],
    context: RunContext,
) -> None:
    """The cabin hardware's thread, until the stop flag is set. Its own timer, the
    trip, is not logged."""
    state = INITIAL
    trips = 0  # trips started so far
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
        state, outputs = on_input(state, message, config.travel)
        started = False  # whether this message started a trip (T17)
        for output in outputs:
            match output:
                case StartTimer(ms):
                    deadline = context.now() + ms
                    trips += 1
                    started = True
                case AtFloor():
                    context.send(coordinator, output)
                case _ as unreachable:
                    assert_never(unreachable)
        if started and config.fault is not None and config.fault.trip == trips:
            state, _ = on_input(state, config.fault, config.travel)  # T19
            deadline = None
