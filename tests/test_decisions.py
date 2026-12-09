"""Decision function tests for M1, M2 and M3 (TEST.md, section 3.5).

Each `on_input` is tested on its own, with no I/O, threads or clock (D4):
every transition (T1 to T21, for both floors and with/without a queued floor),
and the full Cartesian complement of ignored `(state, message)` pairs (D6, D7,
D15). Expected outcomes come from SPEC.md, section 3.3.
"""

# Verifies: T1, T2, T3, T4, T5, T6, T7, T8, T9, T10, T11, T12, T13, T14, T15,
#   T16, T17, T18, T19, T20, T21, A1, A2, E1, E2, E3, D4, D6, D7, D14, D15

import ast
import inspect
from collections.abc import Callable
from dataclasses import is_dataclass
from enum import Enum
from textwrap import dedent

import pytest

from goods_lift import cabin_coordinator, cabin_hardware, floor_controller
from goods_lift.messages import (
    AtFloor,
    FaultNotice,
    Floor,
    FloorOut,
    Granted,
    HardwareIn,
    Light,
    Motion,
    Motor,
    MoveTo,
    SetLight,
    Signal,
    StartTimer,
)

F0 = Floor.F0
FLOOR_TIMING = floor_controller.Timing.SPEC
COORD_TIMING = cabin_coordinator.Timing.SPEC
TRAVEL = cabin_hardware.TRAVEL

# ---------------------------------------------------------------------------
# M1 — FloorController (SPEC.md, Figure 4)
# ---------------------------------------------------------------------------

type FloorCase = tuple[
    str,
    floor_controller.State,
    floor_controller.Input,
    floor_controller.State,
    tuple[floor_controller.Output, ...],
]

S = floor_controller.State
M1_TRANSITIONS: tuple[FloorCase, ...] = (
    ("T1", S.IDLE, HardwareIn.BUTTON, S.WAITING, (Signal.REQUEST,)),
    (
        "T2",
        S.WAITING,
        Granted(F0),
        S.OPENING,
        (Motor(Motion.OPEN), StartTimer(FLOOR_TIMING.door_timeout)),
    ),
    (
        "T3",
        S.OPENING,
        HardwareIn.FULLY_OPEN,
        S.OPEN,
        (SetLight(Light.GREEN), StartTimer(FLOOR_TIMING.max_open)),
    ),
    (
        "T4",
        S.OPEN,
        HardwareIn.PASSED,
        S.CLOSING,
        (
            SetLight(Light.RED),
            Motor(Motion.CLOSE),
            StartTimer(FLOOR_TIMING.door_timeout),
        ),
    ),
    (
        "T5",
        S.OPEN,
        Signal.TIMEOUT,
        S.CLOSING,
        (
            SetLight(Light.RED),
            Motor(Motion.CLOSE),
            StartTimer(FLOOR_TIMING.door_timeout),
        ),
    ),
    ("T6", S.CLOSING, HardwareIn.CLOSED, S.IDLE, (Signal.STOP_TIMER, Signal.RELEASE)),
    ("T7", S.WAITING, FaultNotice(F0), S.FAULT, (Signal.ALARM,)),
    ("T8", S.OPENING, Signal.TIMEOUT, S.FAULT, (Signal.ALARM,)),
    ("T9", S.CLOSING, Signal.TIMEOUT, S.FAULT, (Signal.ALARM,)),
)

M1_INPUTS: tuple[floor_controller.Input, ...] = (
    *HardwareIn,
    Granted(F0),
    FaultNotice(F0),
    Signal.TIMEOUT,
)
_M1_DEFINED = {(state, message) for _, state, message, _, _ in M1_TRANSITIONS}
M1_IGNORED: tuple[tuple[floor_controller.State, floor_controller.Input], ...] = tuple(
    (state, message)
    for state in floor_controller.State
    for message in M1_INPUTS
    if (state, message) not in _M1_DEFINED
)


# Verifies: T1, T2, T3, T4, T5, T6, T7, T8, T9, A1, E1, E2, D4
@pytest.mark.parametrize(
    ("tid", "state", "message", "expected_state", "expected_outputs"),
    M1_TRANSITIONS,
    ids=[case[0] for case in M1_TRANSITIONS],
)
def test_floor_transitions(
    tid: str,
    state: floor_controller.State,
    message: floor_controller.Input,
    expected_state: floor_controller.State,
    expected_outputs: tuple[floor_controller.Output, ...],
) -> None:
    """Every M1 transition (T1-T9) yields the diagram's next state and output order."""
    assert floor_controller.on_input(state, message, FLOOR_TIMING) == (
        expected_state,
        expected_outputs,
    ), tid


# Verifies: E3, D6, D7
@pytest.mark.parametrize(
    ("state", "message"),
    M1_IGNORED,
    ids=[f"{s.value}_{m}" for s, m in M1_IGNORED],
)
def test_floor_ignored(
    state: floor_controller.State, message: floor_controller.Input
) -> None:
    """Every (state, message) outside T1-T9 is ignored (D6); Fault is latched (D7)."""
    assert floor_controller.on_input(state, message, FLOOR_TIMING) == (state, ())


# ---------------------------------------------------------------------------
# M2 — CabinCoordinator (SPEC.md, Figure 5)
# ---------------------------------------------------------------------------

type CoordinatorCase = tuple[
    str,
    cabin_coordinator.State,
    cabin_coordinator.Input,
    cabin_coordinator.State,
    tuple[cabin_coordinator.Output, ...],
]


def _m2_transitions() -> tuple[CoordinatorCase, ...]:
    """All 22 reachable M2 transitions across both floors and queue states."""
    timeout = COORD_TIMING.arrival_timeout
    cases: list[CoordinatorCase] = []
    for f in Floor:
        g = f.other
        cases.extend(
            [
                (
                    f"T10_{f}",
                    cabin_coordinator.Idle(f),
                    FloorOut(f, Signal.REQUEST),
                    cabin_coordinator.Serving(f),
                    (Granted(f),),
                ),
                (
                    f"T11_{f}_to_{g}",
                    cabin_coordinator.Idle(f),
                    FloorOut(g, Signal.REQUEST),
                    cabin_coordinator.Moving(g),
                    (MoveTo(g), StartTimer(timeout)),
                ),
                (
                    f"T20_{f}_queues_{g}",
                    cabin_coordinator.Serving(f),
                    FloorOut(g, Signal.REQUEST),
                    cabin_coordinator.Serving(f, (g,)),
                    (),
                ),
                (
                    f"T14_{f}",
                    cabin_coordinator.Serving(f),
                    FloorOut(f, Signal.RELEASE),
                    cabin_coordinator.Idle(f),
                    (),
                ),
                (
                    f"T15_{f}_to_{g}",
                    cabin_coordinator.Serving(f, (g,)),
                    FloorOut(f, Signal.RELEASE),
                    cabin_coordinator.Moving(g),
                    (MoveTo(g), StartTimer(timeout)),
                ),
                (
                    f"T12_{f}_empty",
                    cabin_coordinator.Moving(f),
                    AtFloor(f),
                    cabin_coordinator.Serving(f),
                    (Signal.STOP_TIMER, Granted(f)),
                ),
                (
                    f"T12_{f}_queued_{g}",
                    cabin_coordinator.Moving(f, (g,)),
                    AtFloor(f),
                    cabin_coordinator.Serving(f, (g,)),
                    (Signal.STOP_TIMER, Granted(f)),
                ),
                (
                    f"T13_{f}_empty",
                    cabin_coordinator.Moving(f),
                    Signal.TIMEOUT,
                    cabin_coordinator.Fault(),
                    (FaultNotice(f),),
                ),
                (
                    f"T13_{f}_queued_{g}",
                    cabin_coordinator.Moving(f, (g,)),
                    Signal.TIMEOUT,
                    cabin_coordinator.Fault(),
                    (FaultNotice(f), FaultNotice(g)),
                ),
                (
                    f"T21_{f}_queues_{g}",
                    cabin_coordinator.Moving(f),
                    FloorOut(g, Signal.REQUEST),
                    cabin_coordinator.Moving(f, (g,)),
                    (),
                ),
                (
                    f"T16_{f}",
                    cabin_coordinator.Fault(),
                    FloorOut(f, Signal.REQUEST),
                    cabin_coordinator.Fault(),
                    (FaultNotice(f),),
                ),
            ]
        )
    return tuple(cases)


M2_TRANSITIONS = _m2_transitions()
M2_STATES: tuple[cabin_coordinator.State, ...] = (
    *(cabin_coordinator.Idle(f) for f in Floor),
    *(cabin_coordinator.Serving(f) for f in Floor),
    *(cabin_coordinator.Serving(f, (f.other,)) for f in Floor),
    *(cabin_coordinator.Moving(f) for f in Floor),
    *(cabin_coordinator.Moving(f, (f.other,)) for f in Floor),
    cabin_coordinator.Fault(),
)
M2_INPUTS: tuple[cabin_coordinator.Input, ...] = (
    *(FloorOut(f, Signal.REQUEST) for f in Floor),
    *(FloorOut(f, Signal.RELEASE) for f in Floor),
    *(AtFloor(f) for f in Floor),
    Signal.TIMEOUT,
)
_M2_DEFINED = {(state, message) for _, state, message, _, _ in M2_TRANSITIONS}
M2_IGNORED: tuple[tuple[cabin_coordinator.State, cabin_coordinator.Input], ...] = tuple(
    (state, message)
    for state in M2_STATES
    for message in M2_INPUTS
    if (state, message) not in _M2_DEFINED
)


# Verifies: T10, T11, T12, T13, T14, T15, T16, T20, T21, A2, E2, D4, D14, D15
@pytest.mark.parametrize(
    ("tid", "state", "message", "expected_state", "expected_outputs"),
    M2_TRANSITIONS,
    ids=[case[0] for case in M2_TRANSITIONS],
)
def test_coordinator_transitions(
    tid: str,
    state: cabin_coordinator.State,
    message: cabin_coordinator.Input,
    expected_state: cabin_coordinator.State,
    expected_outputs: tuple[cabin_coordinator.Output, ...],
) -> None:
    """Every reachable M2 transition (T10-T16, T20, T21) across both floors."""
    assert cabin_coordinator.on_input(state, message, COORD_TIMING) == (
        expected_state,
        expected_outputs,
    ), tid


# Verifies: E3, D6, D15
@pytest.mark.parametrize(
    ("state", "message"),
    M2_IGNORED,
    ids=[f"{s}_{m}" for s, m in M2_IGNORED],
)
def test_coordinator_ignored(
    state: cabin_coordinator.State, message: cabin_coordinator.Input
) -> None:
    """All 55 non-transition pairs in M2 are ignored: duplicates, sneak paths, Fault."""
    assert cabin_coordinator.on_input(state, message, COORD_TIMING) == (state, ())


# ---------------------------------------------------------------------------
# M3 — CabinHardware (SPEC.md, Figure 6)
# ---------------------------------------------------------------------------

type CabinCase = tuple[
    str,
    cabin_hardware.State,
    cabin_hardware.Input,
    cabin_hardware.State,
    tuple[cabin_hardware.Output, ...],
]

M3_TRANSITIONS: tuple[CabinCase, ...] = tuple(
    case
    for f in Floor
    for case in (
        (
            f"T17_{f}_to_{f.other}",
            cabin_hardware.At(f),
            MoveTo(f.other),
            cabin_hardware.MovingTo(f.other),
            (StartTimer(TRAVEL),),
        ),
        (
            f"T18_{f}",
            cabin_hardware.MovingTo(f),
            Signal.TIMEOUT,
            cabin_hardware.At(f),
            (AtFloor(f),),
        ),
        (
            f"T19_{f}",
            cabin_hardware.MovingTo(f),
            cabin_hardware.Fault(1),
            cabin_hardware.Stuck(),
            (),
        ),
    )
)
M3_STATES: tuple[cabin_hardware.State, ...] = (
    *(cabin_hardware.At(f) for f in Floor),
    *(cabin_hardware.MovingTo(f) for f in Floor),
    cabin_hardware.Stuck(),
)
M3_INPUTS: tuple[cabin_hardware.Input, ...] = (
    *(MoveTo(f) for f in Floor),
    Signal.TIMEOUT,
    cabin_hardware.Fault(1),
)
_M3_DEFINED = {(state, message) for _, state, message, _, _ in M3_TRANSITIONS}
M3_IGNORED: tuple[tuple[cabin_hardware.State, cabin_hardware.Input], ...] = tuple(
    (state, message)
    for state in M3_STATES
    for message in M3_INPUTS
    if (state, message) not in _M3_DEFINED
)


# Verifies: T17, T18, T19, E2, D4
@pytest.mark.parametrize(
    ("tid", "state", "message", "expected_state", "expected_outputs"),
    M3_TRANSITIONS,
    ids=[case[0] for case in M3_TRANSITIONS],
)
def test_cabin_transitions(
    tid: str,
    state: cabin_hardware.State,
    message: cabin_hardware.Input,
    expected_state: cabin_hardware.State,
    expected_outputs: tuple[cabin_hardware.Output, ...],
) -> None:
    """Every M3 transition (T17-T19) across both floors."""
    assert cabin_hardware.on_input(state, message, TRAVEL) == (
        expected_state,
        expected_outputs,
    ), tid


# Verifies: D6
@pytest.mark.parametrize(
    ("state", "message"),
    M3_IGNORED,
    ids=[f"{s}_{m}" for s, m in M3_IGNORED],
)
def test_cabin_ignored(
    state: cabin_hardware.State, message: cabin_hardware.Input
) -> None:
    """Every (state, message) outside T17-T19 is ignored (D6)."""
    assert cabin_hardware.on_input(state, message, TRAVEL) == (state, ())


# ---------------------------------------------------------------------------
# Purity (D4): on_input uses no I/O, threads, queues, clock or global state.
# ---------------------------------------------------------------------------

def _is_pure_type(value: object) -> bool:
    """True iff `value` is an Enum subclass or a frozen dataclass type."""
    if not isinstance(value, type):
        return False
    if issubclass(value, Enum):
        return True
    params = getattr(value, "__dataclass_params__", None)
    return is_dataclass(value) and bool(getattr(params, "frozen", False))


# Verifies: D4
@pytest.mark.parametrize(
    "fn",
    [
        floor_controller.on_input,
        cabin_coordinator.on_input,
        cabin_hardware.on_input,
    ],
    ids=["M1_floor_controller", "M2_cabin_coordinator", "M3_cabin_hardware"],
)
def test_on_input_has_no_io_threads_or_clock(fn: Callable[..., object]) -> None:
    """Verify D4: `on_input` uses only Enum/frozen-dataclass types, no I/O or clock."""
    closure = inspect.getclosurevars(fn)
    assert not closure.nonlocals
    assert set(closure.builtins) <= {"tuple"}
    for name, value in closure.globals.items():
        assert _is_pure_type(value), f"non-pure global {name!r}: {value!r}"
    tree = ast.parse(dedent(inspect.getsource(fn)))
    for node in ast.walk(tree):
        assert not isinstance(
            node, (ast.Global, ast.Nonlocal, ast.Import, ast.ImportFrom)
        )
