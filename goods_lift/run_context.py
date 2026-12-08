"""What the threads of one run share: the clock, the event log and the stop flag.

Nothing else is shared between threads (D1). Also the helpers that every
component uses for its bounded inbox and its thread: `send` and `receive` never
block for longer than `POLL`, so every thread sees the stop flag in time.
"""

# Implements: D1, D5, D8, D9
# D1: bounded queues, nothing else shared; D5: receive until a deadline; D8: every
# message logged with its time, in time order; D9: the real clock, and no other.

import threading
import time
from collections.abc import Callable, Iterable
from queue import Empty, Full, Queue

from goods_lift.messages import Entry, Event

POLL = 50  # ms of real time: the longest a thread waits between looks at the stop flag
QUEUE = 32  # messages: the size of every inbox
JOIN = 2_000  # ms of real time: how long `join` waits for a thread to end


class _Component(threading.Thread):
    """A component's thread. If its body fails, it keeps the error, for `join` to
    raise, and sets the stop flag, so that the run ends instead of hanging."""

    def __init__(
        self, name: str, body: Callable[[], None], context: "RunContext"
    ) -> None:
        super().__init__(name=name, daemon=True)
        self._body = body
        self._context = context
        self.error: Exception | None = None  # read only after the thread has ended

    def run(self) -> None:
        try:
            self._body()
        except Exception as error:
            self.error = error
            self._context.stop()


class RunContext:
    """The clock, the event log and the stop flag of one run."""

    def __init__(self) -> None:
        self._start = time.monotonic_ns()  # never changes
        self._lock = threading.Lock()
        self._log: list[Entry] = []  # guarded by _lock
        self._stop = threading.Event()

    def now(self) -> int:
        """The real time, in ms since the run started."""
        return (time.monotonic_ns() - self._start) // 1_000_000

    def log(self, event: Event) -> None:
        """Adds `event` to the log, with the time read under the lock, so that the
        log is in time order."""
        with self._lock:
            self._log.append(Entry(self.now(), event))

    def run(self) -> tuple[Entry, ...]:
        """The log of the run: finished once the lift has stopped, or so far."""
        with self._lock:
            return tuple(self._log)

    def stop(self) -> None:
        """Sets the stop flag: every thread ends within about `POLL`."""
        self._stop.set()

    def stopped(self) -> bool:
        """Whether the stop flag is set."""
        return self._stop.is_set()

    def queue[T](self) -> Queue[T]:
        """A new inbox, bounded to `QUEUE` messages."""
        return Queue(maxsize=QUEUE)

    def send[T](self, inbox: Queue[T], message: T) -> bool:
        """Puts `message` in `inbox`, waiting while it is full. False if the stop
        flag was set first, and the message was not sent."""
        while not self.stopped():
            try:
                inbox.put(message, timeout=POLL / 1000)
                return True
            except Full:
                continue
        return False

    def receive[T](self, inbox: Queue[T], deadline: int | None = None) -> T | None:
        """The next message in `inbox`, or None once `POLL` has passed, or the
        `deadline` (a time of `now`), whichever comes first. A deadline already
        passed takes a message only if one is there."""
        wait = POLL
        if deadline is not None:
            wait = max(0, min(wait, deadline - self.now()))
        try:
            return inbox.get(timeout=wait / 1000)
        except Empty:
            return None

    def thread(self, name: str, body: Callable[[], None]) -> threading.Thread:
        """A new thread, not started, that runs `body`. If `body` fails, the stop
        flag is set and `join` raises the error."""
        return _Component(name, body, self)

    def join(self, threads: Iterable[threading.Thread]) -> None:
        """Waits for every thread to end, for at most `JOIN` each. Raises if one did
        not end, or if one failed."""
        threads = list(threads)
        for thread in threads:
            thread.join(timeout=JOIN / 1000)
        for thread in threads:
            if thread.is_alive():
                raise RuntimeError(f"{thread.name} did not stop within {JOIN} ms")
        for thread in threads:
            if isinstance(thread, _Component) and thread.error is not None:
                raise RuntimeError(f"{thread.name} failed") from thread.error
