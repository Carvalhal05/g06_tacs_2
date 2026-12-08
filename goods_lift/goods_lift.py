"""The system: the six components, their inboxes and their threads (SPEC.md,
section 3.4, Table 5).

`GoodsLift.start` creates every inbox, gives each component the inboxes it
sends to, and starts the threads of the two floors' hardware, the two floor
controllers, the cabin coordinator and the cabin hardware; `stop` ends them.
The components never get a queue from each other. It knows nothing of the
users, beyond the hardware's inboxes and the lights and sirens it hands out.
"""

# Implements: D1, D2, D3, D9, D12
# D2: only the coordinator gets the cabin's inbox, so it alone sends MoveTo, and
# a floor gets no other floor's inbox, so floors talk only to the coordinator.

from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from queue import Queue
from threading import Thread

from goods_lift import (
    cabin_coordinator,
    cabin_hardware,
    floor_controller,
    floor_hardware,
)
from goods_lift.messages import (
    Floor,
    ToCabin,
    ToCoordinator,
    ToFloor,
    ToFloorHardware,
    ToUsers,
)
from goods_lift.run_context import RunContext


@dataclass(frozen=True)
class Timing:
    """The controllers' times, in ms (D9). By default, those of SPEC.md."""

    floor: floor_controller.Timing = floor_controller.Timing.SPEC
    coordinator: cabin_coordinator.Timing = cabin_coordinator.Timing.SPEC


@dataclass(frozen=True)
class HardwareConfig:
    """The fake hardware's settings: each floor's (by `Floor.value`) and the cabin's."""

    floors: tuple[floor_hardware.Config, floor_hardware.Config] = (
        floor_hardware.Config(),
        floor_hardware.Config(),
    )
    cabin: cabin_hardware.Config = cabin_hardware.Config()


@dataclass(frozen=True)
class UserLinks:
    """What the users have of the lift (SPEC.md, Figure 2): each floor's hardware
    inbox, for `Press` and `Pass`, and their own inbox, for what the floors show
    them (`Green`, `Red`, `Alarm`)."""

    floors: Mapping[Floor, Queue[ToFloorHardware]]
    shown: Queue[ToUsers]


class GoodsLift:
    """The goods lift: started once, then stopped."""

    def __init__(self) -> None:
        self._context: RunContext | None = None
        self._threads: list[Thread] = []

    def start(
        self, timing: Timing, hardware_config: HardwareConfig, context: RunContext
    ) -> UserLinks:
        """Creates the inboxes, starts the six threads, and returns the users' links."""
        if self._context is not None:
            raise RuntimeError("the lift has already been started")
        self._context = context
        to_hardware: dict[Floor, Queue[ToFloorHardware]] = {
            floor: context.queue() for floor in Floor
        }
        to_floor: dict[Floor, Queue[ToFloor]] = {
            floor: context.queue() for floor in Floor
        }
        to_coordinator: Queue[ToCoordinator] = context.queue()
        to_cabin: Queue[ToCabin] = context.queue()
        to_users: Queue[ToUsers] = context.queue()
        for floor in Floor:
            self._threads.append(
                context.thread(
                    f"floor {floor.value} hardware",
                    partial(
                        floor_hardware.run,
                        floor=floor,
                        config=hardware_config.floors[floor.value],
                        inbox=to_hardware[floor],
                        controller=to_floor[floor],
                        users=to_users,
                        context=context,
                    ),
                )
            )
            self._threads.append(
                context.thread(
                    f"floor {floor.value} controller",
                    partial(
                        floor_controller.run,
                        floor=floor,
                        timing=timing.floor,
                        inbox=to_floor[floor],
                        hardware=to_hardware[floor],
                        coordinator=to_coordinator,
                        context=context,
                    ),
                )
            )
        self._threads.append(
            context.thread(
                "cabin coordinator",
                partial(
                    cabin_coordinator.run,
                    timing=timing.coordinator,
                    inbox=to_coordinator,
                    floors=to_floor,
                    cabin=to_cabin,
                    context=context,
                ),
            )
        )
        self._threads.append(
            context.thread(
                "cabin hardware",
                partial(
                    cabin_hardware.run,
                    config=hardware_config.cabin,
                    inbox=to_cabin,
                    coordinator=to_coordinator,
                    context=context,
                ),
            )
        )
        for thread in self._threads:
            thread.start()
        return UserLinks(floors=to_hardware, shown=to_users)

    def stop(self) -> None:
        """Sets the stop flag and waits for every thread to end. Raises if one of
        them failed, or did not end."""
        if self._context is None:
            return
        self._context.stop()
        self._context.join(self._threads)
