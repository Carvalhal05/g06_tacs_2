"""Unit tests for the whole-log safety checker (TEST.md, section 3.1).

Proves that `check_safety` accepts valid traces and raises `Violation` on
synthetic logs breaking each safety property: P1, P2, P8, P10 and P11.
"""

# Verifies: P1, P2, P8, P10, P11

import pytest

from goods_lift.messages import (
    AtFloor,
    Entry,
    FaultNotice,
    Floor,
    FloorIn,
    FloorOut,
    HardwareIn,
    LockIn,
    LockOut,
    Motion,
    Motor,
    MoveTo,
    Signal,
)
from tests.safety import Violation, check_safety

F0 = Floor.F0
F1 = Floor.F1


def test_valid_two_floor_cycle_passes() -> None:
    """A normal cycle serving floor 0 then moving to floor 1 raises no violation."""
    log = [
        Entry(0, FloorOut(F0, Motor(Motion.OPEN))),
        Entry(1000, FloorIn(F0, HardwareIn.FULLY_OPEN)),
        Entry(2000, FloorOut(F0, Motor(Motion.CLOSE))),
        Entry(3000, FloorIn(F0, HardwareIn.CLOSED)),
        Entry(3010, LockOut(MoveTo(F1))),
        Entry(6010, LockIn(AtFloor(F1))),
        Entry(6020, FloorOut(F1, Motor(Motion.OPEN))),
        Entry(7020, FloorIn(F1, HardwareIn.FULLY_OPEN)),
        Entry(8020, FloorOut(F1, Motor(Motion.CLOSE))),
        Entry(9020, FloorIn(F1, HardwareIn.CLOSED)),
    ]
    check_safety(log)


@pytest.mark.parametrize(
    ("prop", "log"),
    [
        (
            "P1",
            [Entry(0, FloorOut(F1, Motor(Motion.OPEN)))],
        ),
        (
            "P1",
            [
                Entry(0, LockOut(MoveTo(F1))),
                Entry(500, FloorOut(F1, Motor(Motion.OPEN))),
            ],
        ),
        (
            "P1",
            [
                Entry(0, LockOut(MoveTo(F1))),
                Entry(500, FloorIn(F0, HardwareIn.FULLY_OPEN)),
            ],
        ),
        (
            "P2",
            [
                Entry(0, FloorOut(F0, Motor(Motion.OPEN))),
                Entry(100, FloorOut(F1, Motor(Motion.OPEN))),
            ],
        ),
        (
            "P2",
            [
                Entry(0, FloorOut(F0, Motor(Motion.OPEN))),
                Entry(100, FloorIn(F1, HardwareIn.FULLY_OPEN)),
            ],
        ),
        (
            "P8",
            [Entry(0, LockIn(AtFloor(F1)))],
        ),
        (
            "P8",
            [
                Entry(0, LockOut(MoveTo(F1))),
                Entry(100, LockOut(MoveTo(F0))),
            ],
        ),
        (
            "P8",
            [Entry(0, LockOut(MoveTo(F0)))],
        ),
        (
            "P10",
            [
                Entry(0, FloorOut(F0, Signal.ALARM)),
                Entry(100, FloorOut(F0, Motor(Motion.OPEN))),
            ],
        ),
        (
            "P10",
            [
                Entry(0, LockOut(MoveTo(F1))),
                Entry(20000, LockOut(FaultNotice(F1))),
                Entry(20010, LockIn(AtFloor(F1))),
                Entry(20020, FloorOut(F1, Motor(Motion.OPEN))),
            ],
        ),
        (
            "P11",
            [
                Entry(0, FloorOut(F0, Motor(Motion.OPEN))),
                Entry(100, LockOut(MoveTo(F1))),
            ],
        ),
    ],
    ids=[
        "P1_motor_open_wrong_floor",
        "P1_motor_open_while_moving",
        "P1_fully_open_while_moving",
        "P2_second_door_motor_open",
        "P2_second_door_fully_open",
        "P8_at_floor_without_move",
        "P8_move_while_already_moving",
        "P8_move_to_current_floor",
        "P10_open_after_alarm",
        "P10_open_after_fault_notice",
        "P11_move_while_door_open",
    ],
)
def test_safety_catches_violation(prop: str, log: list[Entry]) -> None:
    """Every safety violation raises Violation naming the broken property."""
    with pytest.raises(Violation, match=rf"^{prop}:"):
        check_safety(log)
