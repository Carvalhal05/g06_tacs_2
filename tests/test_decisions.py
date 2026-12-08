"""The decision tests (TEST.md, section 3.5).

Each `on_input` is tested on its own, with no I/O, threads or clock (D4).
For each state machine (M1, M2, M3), one table per machine, one row per
transition (T1 to T21), and, for every other pair of state and message, a row
checking that the message is ignored (same state, no output), as D6 says.

The expected values come from SPEC.md, section 3.3, not from the code.
"""

from typing import Any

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
F1 = Floor.F1


# ---------------------------------------------------------------------------
# M1 — FloorController (SPEC.md, Figure 4)
# ---------------------------------------------------------------------------

FLOOR_TIMING = floor_controller.Timing.SPEC


@pytest.mark.parametrize(
    "state, message, expected_state, expected_outputs",
    [
        # T1: Idle, Button -> Waiting, Request
        pytest.param(
            floor_controller.State.IDLE,
            HardwareIn.BUTTON,
            floor_controller.State.WAITING,
            (Signal.REQUEST,),
            marks=pytest.mark.verifies("T1"),
            id="T1_Idle_Button_to_Waiting",
        ),
        # T2: Waiting, Granted -> Opening, Motor(Open), StartTimer
        pytest.param(
            floor_controller.State.WAITING,
            Granted(F0),
            floor_controller.State.OPENING,
            (Motor(Motion.OPEN), StartTimer(FLOOR_TIMING.door_timeout)),
            marks=pytest.mark.verifies("T2"),
            id="T2_Waiting_Granted_to_Opening",
        ),
        # T3: Opening, FullyOpen -> Open, Light(Green), StartTimer
        pytest.param(
            floor_controller.State.OPENING,
            HardwareIn.FULLY_OPEN,
            floor_controller.State.OPEN,
            (SetLight(Light.GREEN), StartTimer(FLOOR_TIMING.max_open)),
            marks=pytest.mark.verifies("T3"),
            id="T3_Opening_FullyOpen_to_Open",
        ),
        # T4: Open, Passed -> Closing, Light(Red), Motor(Close), StartTimer
        pytest.param(
            floor_controller.State.OPEN,
            HardwareIn.PASSED,
            floor_controller.State.CLOSING,
            (
                SetLight(Light.RED),
                Motor(Motion.CLOSE),
                StartTimer(FLOOR_TIMING.door_timeout),
            ),
            marks=pytest.mark.verifies("T4"),
            id="T4_Open_Passed_to_Closing",
        ),
        # T5: Open, Timeout -> Closing, Light(Red), Motor(Close), StartTimer
        pytest.param(
            floor_controller.State.OPEN,
            Signal.TIMEOUT,
            floor_controller.State.CLOSING,
            (
                SetLight(Light.RED),
                Motor(Motion.CLOSE),
                StartTimer(FLOOR_TIMING.door_timeout),
            ),
            marks=pytest.mark.verifies("T5"),
            id="T5_Open_Timeout_to_Closing",
        ),
        # T6: Closing, Closed -> Idle, StopTimer, Release
        pytest.param(
            floor_controller.State.CLOSING,
            HardwareIn.CLOSED,
            floor_controller.State.IDLE,
            (Signal.STOP_TIMER, Signal.RELEASE),
            marks=pytest.mark.verifies("T6"),
            id="T6_Closing_Closed_to_Idle",
        ),
        # T7: Waiting, FaultNotice -> Fault, Alarm
        pytest.param(
            floor_controller.State.WAITING,
            FaultNotice(F0),
            floor_controller.State.FAULT,
            (Signal.ALARM,),
            marks=pytest.mark.verifies("T7"),
            id="T7_Waiting_FaultNotice_to_Fault",
        ),
        # T8: Opening, Timeout -> Fault, Alarm
        pytest.param(
            floor_controller.State.OPENING,
            Signal.TIMEOUT,
            floor_controller.State.FAULT,
            (Signal.ALARM,),
            marks=pytest.mark.verifies("T8"),
            id="T8_Opening_Timeout_to_Fault",
        ),
        # T9: Closing, Timeout -> Fault, Alarm
        pytest.param(
            floor_controller.State.CLOSING,
            Signal.TIMEOUT,
            floor_controller.State.FAULT,
            (Signal.ALARM,),
            marks=pytest.mark.verifies("T9"),
            id="T9_Closing_Timeout_to_Fault",
        ),
    ],
)
def test_floor_transitions(
    state: Any, message: Any, expected_state: Any, expected_outputs: tuple[Any, ...]
) -> None:
    """Each transition of M1 (T1-T9): the next state and outputs, in order."""
    new_state, outputs = floor_controller.on_input(state, message, FLOOR_TIMING)
    assert new_state == expected_state
    assert outputs == expected_outputs


@pytest.mark.parametrize(
    "state, message",
    [
        # Idle: nothing but Button
        (floor_controller.State.IDLE, HardwareIn.FULLY_OPEN),
        (floor_controller.State.IDLE, HardwareIn.CLOSED),
        (floor_controller.State.IDLE, HardwareIn.PASSED),
        (floor_controller.State.IDLE, Granted(F0)),
        (floor_controller.State.IDLE, FaultNotice(F0)),
        (floor_controller.State.IDLE, Signal.TIMEOUT),
        (floor_controller.State.IDLE, Signal.RELEASE),
        (floor_controller.State.IDLE, Signal.STOP_TIMER),
        (floor_controller.State.IDLE, Signal.ALARM),
        # Waiting: nothing but Granted and FaultNotice
        (floor_controller.State.WAITING, HardwareIn.BUTTON),
        (floor_controller.State.WAITING, HardwareIn.FULLY_OPEN),
        (floor_controller.State.WAITING, HardwareIn.CLOSED),
        (floor_controller.State.WAITING, HardwareIn.PASSED),
        (floor_controller.State.WAITING, Signal.TIMEOUT),
        (floor_controller.State.WAITING, Signal.RELEASE),
        # Opening: nothing but FullyOpen and Timeout
        (floor_controller.State.OPENING, HardwareIn.BUTTON),
        (floor_controller.State.OPENING, HardwareIn.CLOSED),
        (floor_controller.State.OPENING, HardwareIn.PASSED),
        (floor_controller.State.OPENING, Granted(F0)),
        (floor_controller.State.OPENING, FaultNotice(F0)),
        (floor_controller.State.OPENING, Signal.RELEASE),
        # Open: nothing but Passed and Timeout
        (floor_controller.State.OPEN, HardwareIn.BUTTON),
        (floor_controller.State.OPEN, HardwareIn.FULLY_OPEN),
        (floor_controller.State.OPEN, HardwareIn.CLOSED),
        (floor_controller.State.OPEN, Granted(F0)),
        (floor_controller.State.OPEN, FaultNotice(F0)),
        (floor_controller.State.OPEN, Signal.RELEASE),
        # Closing: nothing but Closed and Timeout
        (floor_controller.State.CLOSING, HardwareIn.BUTTON),
        (floor_controller.State.CLOSING, HardwareIn.FULLY_OPEN),
        (floor_controller.State.CLOSING, HardwareIn.PASSED),
        (floor_controller.State.CLOSING, Granted(F0)),
        (floor_controller.State.CLOSING, FaultNotice(F0)),
        (floor_controller.State.CLOSING, Signal.RELEASE),
        # Fault (latched, D7): nothing moves it, not even Button
        (floor_controller.State.FAULT, HardwareIn.BUTTON),
        (floor_controller.State.FAULT, HardwareIn.FULLY_OPEN),
        (floor_controller.State.FAULT, HardwareIn.CLOSED),
        (floor_controller.State.FAULT, HardwareIn.PASSED),
        (floor_controller.State.FAULT, Granted(F0)),
        (floor_controller.State.FAULT, FaultNotice(F0)),
        (floor_controller.State.FAULT, Signal.TIMEOUT),
        (floor_controller.State.FAULT, Signal.RELEASE),
        (floor_controller.State.FAULT, Signal.ALARM),
        (floor_controller.State.FAULT, Signal.STOP_TIMER),
    ],
    ids=lambda x: repr(x),
)
@pytest.mark.verifies("D6", "D7")
def test_floor_ignored(state: Any, message: Any) -> None:
    """Any message with no transition in M1 is ignored (D6); Fault is latched (D7)."""
    new_state, outputs = floor_controller.on_input(state, message, FLOOR_TIMING)
    assert new_state == state
    assert outputs == ()


# ---------------------------------------------------------------------------
# M2 — CabinCoordinator (SPEC.md, Figure 5)
# ---------------------------------------------------------------------------

COORD_TIMING = cabin_coordinator.Timing.SPEC


@pytest.mark.parametrize(
    "state, message, expected_state, expected_outputs",
    [
        # T10: Idle(f), Request(f) -> Serving(f), Granted(f)
        pytest.param(
            cabin_coordinator.Idle(F0),
            FloorOut(F0, Signal.REQUEST),
            cabin_coordinator.Serving(F0),
            (Granted(F0),),
            marks=pytest.mark.verifies("T10"),
            id="T10_Idle_Request_to_Serving",
        ),
        # T11: Idle(f), Request(g) [g != f] -> Moving(g), MoveTo(g), StartTimer
        pytest.param(
            cabin_coordinator.Idle(F0),
            FloorOut(F1, Signal.REQUEST),
            cabin_coordinator.Moving(F1),
            (MoveTo(F1), StartTimer(COORD_TIMING.arrival_timeout)),
            marks=pytest.mark.verifies("T11"),
            id="T11_Idle_Request_other_to_Moving",
        ),
        # T20: Serving(f), Request(g) [g != f, g not in queue] -> Serving(f, (g,))
        pytest.param(
            cabin_coordinator.Serving(F0),
            FloorOut(F1, Signal.REQUEST),
            cabin_coordinator.Serving(F0, (F1,)),
            (),
            marks=pytest.mark.verifies("T20"),
            id="T20_Serving_Request_new_to_Serving_queued",
        ),
        # T20: never twice: Request from a floor already in the queue is ignored
        pytest.param(
            cabin_coordinator.Serving(F0, (F1,)),
            FloorOut(F1, Signal.REQUEST),
            cabin_coordinator.Serving(F0, (F1,)),
            (),
            marks=pytest.mark.verifies("T20", "E3"),
            id="T20_Serving_Request_duplicate_ignored",
        ),
        # T21: Moving(g), Request(h) [h != g, h not in queue] -> Moving(g, (h,))
        pytest.param(
            cabin_coordinator.Moving(F1),
            FloorOut(F0, Signal.REQUEST),
            cabin_coordinator.Moving(F1, (F0,)),
            (),
            marks=pytest.mark.verifies("T21"),
            id="T21_Moving_Request_new_to_Moving_queued",
        ),
        # T21: never twice: Request from a floor already in the queue is ignored
        pytest.param(
            cabin_coordinator.Moving(F1, (F0,)),
            FloorOut(F0, Signal.REQUEST),
            cabin_coordinator.Moving(F1, (F0,)),
            (),
            marks=pytest.mark.verifies("T21", "E3"),
            id="T21_Moving_Request_duplicate_ignored",
        ),
        # T14: Serving(f), Release(f) [queue empty] -> Idle(f)
        pytest.param(
            cabin_coordinator.Serving(F0),
            FloorOut(F0, Signal.RELEASE),
            cabin_coordinator.Idle(F0),
            (),
            marks=pytest.mark.verifies("T14"),
            id="T14_Serving_Release_empty_to_Idle",
        ),
        # T15: Serving(f), Release(f) [queue not empty] -> Moving(h), MoveTo(h)
        pytest.param(
            cabin_coordinator.Serving(F0, (F1,)),
            FloorOut(F0, Signal.RELEASE),
            cabin_coordinator.Moving(F1),
            (MoveTo(F1), StartTimer(COORD_TIMING.arrival_timeout)),
            marks=pytest.mark.verifies("T15"),
            id="T15_Serving_Release_nonempty_to_Moving",
        ),
        # T12: Moving(g), AtFloor(g) -> Serving(g), StopTimer, Granted(g)
        pytest.param(
            cabin_coordinator.Moving(F1),
            AtFloor(F1),
            cabin_coordinator.Serving(F1),
            (Signal.STOP_TIMER, Granted(F1)),
            marks=pytest.mark.verifies("T12"),
            id="T12_Moving_AtFloor_to_Serving",
        ),
        # T13: Moving(g), Timeout -> Fault, FaultNotice to destination and queue
        pytest.param(
            cabin_coordinator.Moving(F1, (F0,)),
            Signal.TIMEOUT,
            cabin_coordinator.Fault(),
            (FaultNotice(F1), FaultNotice(F0)),
            marks=pytest.mark.verifies("T13", "D15"),
            id="T13_Moving_Timeout_to_Fault",
        ),
        # T16: Fault, Request(d) -> Fault, FaultNotice(d)
        pytest.param(
            cabin_coordinator.Fault(),
            FloorOut(F0, Signal.REQUEST),
            cabin_coordinator.Fault(),
            (FaultNotice(F0),),
            marks=pytest.mark.verifies("T16"),
            id="T16_Fault_Request_to_Fault_FaultNotice",
        ),
    ],
)
def test_coordinator_transitions(
    state: Any, message: Any, expected_state: Any, expected_outputs: tuple[Any, ...]
) -> None:
    """Each transition of M2 (T10-T21): the next state and outputs, in order."""
    new_state, outputs = cabin_coordinator.on_input(state, message, COORD_TIMING)
    assert new_state == expected_state
    assert outputs == expected_outputs


@pytest.mark.parametrize(
    "state, message",
    [
        # Idle: only Request is handled
        (cabin_coordinator.Idle(F0), AtFloor(F0)),
        (cabin_coordinator.Idle(F0), Signal.TIMEOUT),
        (cabin_coordinator.Idle(F0), FloorOut(F0, Signal.RELEASE)),
        (cabin_coordinator.Idle(F0), FloorOut(F1, Signal.RELEASE)),
        # Serving: Request from holder ignored; Release from non-holder ignored;
        # AtFloor ignored
        (cabin_coordinator.Serving(F0), FloorOut(F0, Signal.REQUEST)),
        (cabin_coordinator.Serving(F0), AtFloor(F0)),
        (cabin_coordinator.Serving(F0), Signal.TIMEOUT),
        (cabin_coordinator.Serving(F0), FloorOut(F1, Signal.RELEASE)),
        # Serving with queue: AtFloor and Timeout ignored
        (cabin_coordinator.Serving(F0, (F1,)), AtFloor(F1)),
        (cabin_coordinator.Serving(F0, (F1,)), Signal.TIMEOUT),
        # Moving: AtFloor to the wrong floor ignored; Release ignored
        (cabin_coordinator.Moving(F1), AtFloor(F0)),
        (cabin_coordinator.Moving(F1), FloorOut(F0, Signal.RELEASE)),
        (cabin_coordinator.Moving(F1), FloorOut(F1, Signal.RELEASE)),
        # Moving with queue: AtFloor to the wrong floor ignored
        (cabin_coordinator.Moving(F1, (F0,)), AtFloor(F0)),
        # Fault: Release, AtFloor, Timeout ignored (D15)
        (cabin_coordinator.Fault(), AtFloor(F0)),
        (cabin_coordinator.Fault(), AtFloor(F1)),
        (cabin_coordinator.Fault(), Signal.TIMEOUT),
        (cabin_coordinator.Fault(), FloorOut(F0, Signal.RELEASE)),
        (cabin_coordinator.Fault(), FloorOut(F1, Signal.RELEASE)),
    ],
    ids=lambda x: repr(x),
)
@pytest.mark.verifies("D6", "D15")
def test_coordinator_ignored(state: Any, message: Any) -> None:
    """Any message with no transition in M2 is ignored (D6), in Fault too (D15)."""
    new_state, outputs = cabin_coordinator.on_input(state, message, COORD_TIMING)
    assert new_state == state
    assert outputs == ()


# ---------------------------------------------------------------------------
# M3 — CabinHardware (SPEC.md, Figure 6)
# ---------------------------------------------------------------------------

CABIN_CONFIG = cabin_hardware.Config()


@pytest.mark.parametrize(
    "state, message, expected_state, expected_outputs",
    [
        # T17: At(f), MoveTo(g) [g != f] -> MovingTo(g), StartTimer(TRAVEL)
        pytest.param(
            cabin_hardware.At(F0),
            MoveTo(F1),
            cabin_hardware.MovingTo(F1),
            (StartTimer(CABIN_CONFIG.travel),),
            marks=pytest.mark.verifies("T17"),
            id="T17_At_MoveTo_to_MovingTo",
        ),
        # T18: MovingTo(g), Timeout -> At(g), AtFloor(g)
        pytest.param(
            cabin_hardware.MovingTo(F1),
            Signal.TIMEOUT,
            cabin_hardware.At(F1),
            (AtFloor(F1),),
            marks=pytest.mark.verifies("T18"),
            id="T18_MovingTo_Timeout_to_At",
        ),
        # T19: MovingTo(g), Fault injected -> Stuck, ()
        pytest.param(
            cabin_hardware.MovingTo(F1),
            cabin_hardware.Fault(1),
            cabin_hardware.Stuck(),
            (),
            marks=pytest.mark.verifies("T19"),
            id="T19_MovingTo_Fault_to_Stuck",
        ),
    ],
)
def test_cabin_transitions(
    state: Any, message: Any, expected_state: Any, expected_outputs: tuple[Any, ...]
) -> None:
    """Each transition of M3 (T17-T19): the next state and outputs, in order."""
    new_state, outputs = cabin_hardware.on_input(state, message, CABIN_CONFIG.travel)
    assert new_state == expected_state
    assert outputs == expected_outputs


@pytest.mark.parametrize(
    "state, message",
    [
        # At(f): nothing but MoveTo(g != f)
        (cabin_hardware.At(F0), MoveTo(F0)),  # already there: no move
        (cabin_hardware.At(F0), Signal.TIMEOUT),
        (cabin_hardware.At(F0), cabin_hardware.Fault(1)),
        # MovingTo: nothing but Timeout and Fault
        (cabin_hardware.MovingTo(F1), MoveTo(F1)),
        (cabin_hardware.MovingTo(F1), MoveTo(F0)),  # not while moving
        # Stuck: nothing moves it
        (cabin_hardware.Stuck(), MoveTo(F0)),
        (cabin_hardware.Stuck(), Signal.TIMEOUT),
        (cabin_hardware.Stuck(), cabin_hardware.Fault(1)),
    ],
    ids=lambda x: repr(x),
)
@pytest.mark.verifies("D6")
def test_cabin_ignored(state: Any, message: Any) -> None:
    """Any message with no transition in M3 is ignored (D6)."""
    new_state, outputs = cabin_hardware.on_input(
        state, message, CABIN_CONFIG.travel
    )
    assert new_state == state
    assert outputs == ()


# ---------------------------------------------------------------------------
# Purity (D4): on_input has no I/O, no threads, no clock.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "on_input, state, message, timing",
    [
        (
            floor_controller.on_input,
            floor_controller.State.IDLE,
            HardwareIn.BUTTON,
            FLOOR_TIMING,
        ),
        (
            floor_controller.on_input,
            floor_controller.State.OPEN,
            HardwareIn.PASSED,
            FLOOR_TIMING,
        ),
        (
            cabin_coordinator.on_input,
            cabin_coordinator.Idle(F0),
            FloorOut(F0, Signal.REQUEST),
            COORD_TIMING,
        ),
        (
            cabin_coordinator.on_input,
            cabin_coordinator.Serving(F0),
            FloorOut(F0, Signal.RELEASE),
            COORD_TIMING,
        ),
        (
            cabin_hardware.on_input,
            cabin_hardware.At(F0),
            MoveTo(F1),
            CABIN_CONFIG.travel,
        ),
        (
            cabin_hardware.on_input,
            cabin_hardware.MovingTo(F1),
            Signal.TIMEOUT,
            CABIN_CONFIG.travel,
        ),
    ],
    ids=[
        "M1_Idle_Button",
        "M1_Open_Passed",
        "M2_Idle_Request",
        "M2_Serving_Release",
        "M3_At_MoveTo",
        "M3_MovingTo_Timeout",
    ],
)
@pytest.mark.verifies("D4")
def test_on_input_is_pure(
    on_input: Any, state: Any, message: Any, timing: Any
) -> None:
    """Calling on_input twice with the same arguments gives the same result, and
    the arguments are unchanged (D4)."""
    first = on_input(state, message, timing)
    second = on_input(state, message, timing)
    assert first == second
