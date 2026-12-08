"""Fake hardware of one floor: call button, door motor and sensors, light, siren,
and passage sensor (SPEC.md, section 1).

It stands for the driver and the device, behind the same queues that a real
driver would use (D3). It never decides for the controller: it passes a press
on as `Button`, moves the door when told to, reports what its sensors see, and
shows the light and the siren to the users. A door movement can be made stuck,
never confirmed, as the scenario says (E1).
"""

# Implements: E1, D1, D3, D5

from dataclasses import dataclass
from enum import Enum
from queue import Queue
from typing import assert_never

from goods_lift.messages import (
    Floor,
    HardwareIn,
    Motion,
    Motor,
    SetLight,
    Shown,
    Signal,
    ToFloor,
    ToFloorHardware,
    ToUsers,
    UserAction,
)
from goods_lift.run_context import RunContext

DOOR_TIME = 1_000  # ms: how long a working door takes to open or to close (SPEC.md)


@dataclass(frozen=True)
class Fault:
    """A stuck door: its `movement`-th movement, counting openings and closings
    alike from the start of the run (1 for the first), is never confirmed."""

    movement: int


@dataclass(frozen=True)
class Config:
    """The floor's hardware: how long its door takes to move, and its fault."""

    door: int = DOOR_TIME  # ms
    fault: Fault | None = None


class _Door(Enum):
    CLOSED = "closed"
    OPENING = "opening"
    OPEN = "fully open"
    CLOSING = "closing"


def run(
    *,
    floor: Floor,
    config: Config,
    inbox: Queue[ToFloorHardware],
    controller: Queue[ToFloor],
    users: Queue[ToUsers],
    context: RunContext,
) -> None:
    """The floor hardware's thread, until the stop flag is set. Its own timer, the
    door's movement, is not logged."""
    door = _Door.CLOSED
    movements = 0  # door movements started so far
    deadline: int | None = None  # when the movement in progress ends
    while not context.stopped():
        if deadline is not None and context.now() >= deadline:
            deadline = None
            if door is _Door.OPENING:
                door = _Door.OPEN
                context.send(controller, HardwareIn.FULLY_OPEN)
            else:
                door = _Door.CLOSED
                context.send(controller, HardwareIn.CLOSED)
            continue
        message = context.receive(inbox, deadline)
        match message:
            case None:
                pass
            case UserAction.PRESS:
                context.send(controller, HardwareIn.BUTTON)
            case UserAction.PASS:
                if door is _Door.OPEN:  # nobody goes through a door not fully open
                    context.send(controller, HardwareIn.PASSED)
            case Motor(motion):
                movements += 1
                door = _Door.OPENING if motion is Motion.OPEN else _Door.CLOSING
                stuck = config.fault is not None and config.fault.movement == movements
                deadline = None if stuck else context.now() + config.door
            case SetLight(light):
                context.send(users, Shown(floor, light))
            case Signal.ALARM:
                context.send(users, Shown(floor, Signal.ALARM))
            case _ as unreachable:
                assert_never(unreachable)
