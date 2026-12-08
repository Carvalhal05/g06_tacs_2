"""The test driver (TEST.md, sections 3.2 to 3.4): the environment, not the system.

`read` turns a scenario file into a `Scenario`: its users, its times and its
faults. `run` starts the lift `speed` times faster than real time, plays the
users on the calling thread, stops the lift, and returns its log in the lift's
time. The users talk only to the floors' hardware, and see only the lights and
the sirens.
"""

import heapq
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path

from goods_lift import (
    cabin_coordinator,
    cabin_hardware,
    floor_controller,
    floor_hardware,
)
from goods_lift.goods_lift import GoodsLift, HardwareConfig, Timing, UserLinks
from goods_lift.messages import (
    Entry,
    Floor,
    FloorOut,
    Light,
    LockOut,
    Shown,
    StartTimer,
    UserAction,
)
from goods_lift.run_context import RunContext

# Test values (TEST.md, sections 3.3 and 3.4), in ms of the lift's time.
WALK = 1_000  # users go through a door this long after its light turns green
CROSS = 500  # a user presses the next floor's button this long after going through
QUIET = 35_000  # a run ends once nothing is planned or logged for this long


@dataclass(frozen=True)
class User:
    """A user: arrives at `at` ms and goes through the doors of `route`, in order."""

    name: str
    at: int
    route: tuple[Floor, ...]


@dataclass(frozen=True)
class Scenario:
    """What the users do and what goes wrong (TEST.md, section 3.3), in ms."""

    users: tuple[User, ...] = ()
    walk: int = WALK
    cross: int = CROSS
    door: int = floor_hardware.DOOR_TIME
    travel: int = cabin_hardware.TRAVEL
    stuck_doors: Mapping[Floor, int] = field(default_factory=dict)  # movement
    stuck_trip: int | None = None


def read(path: Path) -> Scenario:
    """The scenario in the file at `path`."""
    return parse(path.read_text(encoding="utf-8"), str(path))


def parse(text: str, source: str = "scenario") -> Scenario:
    """The scenario written in `text`; `source` names it in errors."""
    times: dict[str, int] = {}
    stuck_doors: dict[Floor, int] = {}
    stuck_trip: int | None = None
    users: dict[str, User] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        where = f"{source}, line {number}"
        match line.replace("=", " = ").split():
            case [("walk" | "cross" | "door" | "travel") as name, "=", value]:
                if name in times:
                    raise ValueError(f"{where}: {name} is given twice")
                times[name] = _number(value, 0, where)
            case ["stuck", "=", "door", floor, movement]:
                door = _floor(floor, where)
                if door in stuck_doors:
                    raise ValueError(f"{where}: floor {floor}'s door is stuck twice")
                stuck_doors[door] = _number(movement, 1, where)
            case ["stuck", "=", "cabin", trip]:
                if stuck_trip is not None:
                    raise ValueError(f"{where}: the cabin is stuck twice")
                stuck_trip = _number(trip, 1, where)
            case ["user", name, "at", at, "through", *route] if route:
                if name in users:
                    raise ValueError(f"{where}: user {name} is given twice")
                floors = tuple(_floor(floor, where) for floor in route)
                users[name] = User(name, _number(at, 0, where), floors)
            case _:
                raise ValueError(f"{where}: cannot read {line!r}")
    return Scenario(
        users=tuple(users.values()),
        walk=times.get("walk", WALK),
        cross=times.get("cross", CROSS),
        door=times.get("door", floor_hardware.DOOR_TIME),
        travel=times.get("travel", cabin_hardware.TRAVEL),
        stuck_doors=stuck_doors,
        stuck_trip=stuck_trip,
    )


def _number(word: str, least: int, where: str) -> int:
    if not word.isdigit() or int(word) < least:
        raise ValueError(f"{where}: {word!r} is not a whole number from {least} on")
    return int(word)


def _floor(word: str, where: str) -> Floor:
    if word not in ("0", "1"):
        raise ValueError(f"{where}: {word!r} is not a floor (0 or 1)")
    return Floor(int(word))


def run(scenario: Scenario, speed: int) -> tuple[Entry, ...]:
    """Runs `scenario` on the lift, `speed` times faster than real time, and
    returns the whole log, in the lift's time."""
    if speed < 1 or 1000 % speed != 0:
        raise ValueError(f"the speed, {speed}, must divide 1000")
    context = RunContext()
    lift = GoodsLift()
    links = lift.start(_timing(speed), _hardware(scenario, speed), context)
    try:
        _Users(scenario, speed, links, context).play()
    finally:
        lift.stop()
    return tuple(_in_lift_time(entry, speed) for entry in context.run())


def _faster(ms: int, speed: int) -> int:
    """`ms` of the lift's time, in ms of real time."""
    if ms % speed != 0:
        raise ValueError(f"{ms} ms is not a multiple of the speed, {speed}")
    return ms // speed


def _timing(speed: int) -> Timing:
    """The times of SPEC.md, `speed` times shorter (D9)."""
    floor = floor_controller.Timing.SPEC
    coordinator = cabin_coordinator.Timing.SPEC
    return Timing(
        floor=floor_controller.Timing(
            max_open=_faster(floor.max_open, speed),
            door_timeout=_faster(floor.door_timeout, speed),
        ),
        coordinator=cabin_coordinator.Timing(
            arrival_timeout=_faster(coordinator.arrival_timeout, speed),
        ),
    )


def _hardware(scenario: Scenario, speed: int) -> HardwareConfig:
    """The fake hardware of `scenario`, `speed` times faster."""

    def floor(at: Floor) -> floor_hardware.Config:
        movement = scenario.stuck_doors.get(at)
        return floor_hardware.Config(
            door=_faster(scenario.door, speed),
            fault=None if movement is None else floor_hardware.Fault(movement),
        )

    trip = scenario.stuck_trip
    return HardwareConfig(
        floors=(floor(Floor.F0), floor(Floor.F1)),
        cabin=cabin_hardware.Config(
            travel=_faster(scenario.travel, speed),
            fault=None if trip is None else cabin_hardware.Fault(trip),
        ),
    )


def _in_lift_time(entry: Entry, speed: int) -> Entry:
    """`entry` with its time, and its timer's duration if any, `speed` times longer."""
    event = entry.event
    match event:
        case FloorOut(message=StartTimer(ms)):
            event = replace(event, message=StartTimer(ms * speed))
        case LockOut(message=StartTimer(ms)):
            event = replace(event, message=StartTimer(ms * speed))
    return Entry(entry.time * speed, event)


class _Users:
    """The users of a scenario, played on the calling thread (TEST.md, section 3.2).

    A user presses the call button of the next floor on their route, and waits
    there. When a floor's light turns green, everyone waiting at it goes
    through together `walk` later: one `Pass`. If the light is still green then,
    they are through, and each presses the next floor's button `cross` later;
    if not, the door was no longer fully open, and they stay at it. These users
    never press again.
    """

    def __init__(
        self, scenario: Scenario, speed: int, links: UserLinks, context: RunContext
    ) -> None:
        self._scenario = scenario
        self._speed = speed
        self._links = links
        self._context = context
        self._plan: list[tuple[int, int, Callable[[], None]]] = []  # (when, order, do)
        self._planned = 0  # actions planned so far, to keep their order
        self._last_action = 0  # when the last user action was done
        self._next: dict[str, int] = {user.name: 0 for user in scenario.users}
        self._waiting: dict[Floor, list[User]] = {floor: [] for floor in Floor}
        self._light: dict[Floor, Light] = {floor: Light.RED for floor in Floor}

    def play(self) -> None:
        """Plays the users until nothing is planned and the lift has been quiet for
        `QUIET`, or until the stop flag is set (a component failed)."""
        for user in self._scenario.users:
            self._plan_at(self._faster(user.at), partial(self._press, user))
        while not self._context.stopped():
            shown = self._context.receive(self._links.shown, self._next_time())
            if shown is not None:  # see everything shown so far before acting
                self._see(shown)
                continue
            now = self._context.now()
            if self._plan and self._plan[0][0] <= now:
                _, _, action = heapq.heappop(self._plan)
                action()
                self._last_action = self._context.now()
            elif not self._plan and now >= self._quiet_end():
                return

    def _faster(self, ms: int) -> int:
        return _faster(ms, self._speed)

    def _plan_at(self, when: int, action: Callable[[], None]) -> None:
        heapq.heappush(self._plan, (when, self._planned, action))
        self._planned += 1

    def _next_time(self) -> int:
        return self._plan[0][0] if self._plan else self._quiet_end()

    def _quiet_end(self) -> int:
        """When the run ends, if nothing more is planned or logged."""
        log = self._context.run()
        last = max(self._last_action, log[-1].time if log else 0)
        return last + self._faster(QUIET)

    def _press(self, user: User) -> None:
        floor = user.route[self._next[user.name]]
        self._context.send(self._links.floors[floor], UserAction.PRESS)
        self._waiting[floor].append(user)

    def _see(self, shown: Shown) -> None:
        match shown.what:
            case Light() as light:
                self._light[shown.floor] = light
                if light is Light.GREEN and self._waiting[shown.floor]:
                    group = tuple(self._waiting[shown.floor])
                    self._waiting[shown.floor].clear()
                    self._plan_at(
                        self._context.now() + self._faster(self._scenario.walk),
                        partial(self._pass, shown.floor, group),
                    )
            case _:
                pass  # the siren: the users hear it, and wait

    def _pass(self, floor: Floor, group: tuple[User, ...]) -> None:
        self._context.send(self._links.floors[floor], UserAction.PASS)
        if self._light[floor] is not Light.GREEN:
            self._waiting[floor].extend(group)  # too late: they stay at the door
            return
        for user in group:
            self._next[user.name] += 1
            if self._next[user.name] < len(user.route):
                self._plan_at(
                    self._context.now() + self._faster(self._scenario.cross),
                    partial(self._press, user),
                )
