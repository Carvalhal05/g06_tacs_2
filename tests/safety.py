"""The safety properties, checked over a whole log (TEST.md, section 3.1).

An expected log may skip part of a run (`...`), and a violation there would go
unseen; so P1, P2, P8, P10 and P11 are also checked over every log, whatever
the scenario.
"""

# Verifies: P1, P2, P8, P10, P11

from collections.abc import Iterable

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


class Violation(AssertionError):
    """A safety property that the log breaks."""


def check_safety(log: Iterable[Entry]) -> None:
    """Replays `log` in order, and raises `Violation` at the first entry that
    breaks P1, P2, P8, P10 or P11."""
    at: Floor | None = Floor.F0  # where the cabin is stopped; None while it moves
    moving_to: Floor | None = None  # the floor of the MoveTo pending, if any
    open_doors: set[Floor] = set()  # from Motor(Open) or FullyOpen until Closed
    faulted = False  # whether Fault has been latched (Alarm or FaultNotice)
    for entry in log:
        event, time = entry.event, entry.time
        match event:
            case (
                FloorOut(floor, Motor(Motion.OPEN))
                | FloorIn(floor, HardwareIn.FULLY_OPEN)
            ):
                if floor.other in open_doors:
                    raise Violation(
                        f"P2: {event} at {time} ms, the door of {floor.other} open"
                    )
                if at is not floor:
                    where = "moving" if at is None else f"at floor {at.value}"
                    raise Violation(f"P1: {event} at {time} ms, the cabin {where}")
                if isinstance(event, FloorOut) and faulted:
                    raise Violation(
                        f"P10: {event} at {time} ms, after Fault was latched"
                    )
                open_doors.add(floor)
            case FloorIn(floor, HardwareIn.CLOSED):
                open_doors.discard(floor)
            case FloorOut(_, Signal.ALARM) | LockOut(FaultNotice(_)):
                faulted = True
            case LockOut(MoveTo(floor)):
                if open_doors:
                    doors = " and ".join(str(f) for f in Floor if f in open_doors)
                    raise Violation(f"P11: {event} at {time} ms, door open at {doors}")
                if moving_to is not None:
                    raise Violation(
                        f"P8: {event} at {time} ms, already moving to {moving_to.value}"
                    )
                if at is floor:
                    raise Violation(
                        f"P8: {event} at {time} ms, already at floor {floor.value}"
                    )
                at, moving_to = None, floor
            case LockIn(AtFloor(floor)):
                if moving_to is not floor:
                    raise Violation(f"P8: {event} at {time} ms, with no MoveTo to it")
                at, moving_to = floor, None
