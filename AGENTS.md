# Project rules for AI agents

Read `SPEC.md` first, then `TEST.md`. They are the reference: if the code and
the specification disagree, or the two documents do, stop and say so, and do
not change a property to make a test pass. Propose changes to these documents,
but do not edit them unless asked.

## Setup

Python 3.12 or later; pytest runs the tests, and ruff and mypy check the code.
Install them once, in `.venv`, and activate it in every new shell:

```
python3.12 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install pytest ruff mypy
```

## Architecture

Package `goods_lift`.

- `goods_lift/floor_controller.py` and `goods_lift/cabin_coordinator.py`: one
  component each. `on_input` only decides (no I/O, threads or clock); `run` is
  the component's thread and does what was decided.
- `goods_lift/messages.py`: every message and log entry, as enums and frozen
  dataclasses, named as in `SPEC.md`; their `str` is the format of the expected
  logs. It uses no other module, and the components depend on each other only
  through it.
- `goods_lift/goods_lift.py`: the system. `GoodsLift.start` creates the queues
  and starts the threads of the six components: two floor controllers, the
  cabin coordinator, and the hardware of each floor and of the cabin; `stop`
  ends them. It is given the times (D9) and the fake hardware's settings.
  Components get their queues there, never from each other. It knows nothing
  of the scenario.
- `goods_lift/floor_hardware.py` and `goods_lift/cabin_hardware.py`: fake
  hardware, one thread per floor and one for the cabin. Part of the system, in
  place of real drivers (D3); it never decides for the controller. The cabin's
  has an `on_input` too, for its state machine (M3).
- `goods_lift/run_context.py`: clock, event log (under a `threading.Lock`) and
  stop flag (a `threading.Event`). Nothing else is shared.
- `tests/test_goods_lift.py`: the system test, which runs every scenario file,
  checks the safety properties over the whole log (`tests/safety.py`), and has
  `tracecheck/tracecheck.py` compare the actual log with the expected log. Do
  not reimplement that comparison.
- `tests/scenario_runner.py`: the test driver. A `Scenario` (users, times,
  faults) and its file format, and `run`, which starts the lift, plays the
  users on the calling thread, and stops the lift. The users talk only to the
  floors' hardware. Environment, not system.
- `tests/test_decisions.py`: tests each `on_input` on its own (`TEST.md`,
  section 3.5).
- `scenarios/`: scenario files and expected logs (`*.expected.txt`). One test
  runs every file there: to add a scenario, add its file and its expected log.

Every change keeps these rules:

- The cabin protocol (D2; `SPEC.md`, section 3.1.1): a floor opens its door
  only after `Granted`, and sends `Release` only after `Closed`; only the
  coordinator sends `MoveTo`; floors talk only to the coordinator. P1, P2, P10
  and P11 depend on it.
- The controller uses only the real clock. Running faster than real time is
  the test driver's job: it gives shorter times, speeds up the environment the
  same way, and converts the log back.
- The log holds every message to or from a floor controller or the coordinator,
  once, in the form of `SPEC.md`, Table 4 (the coordinator's timer: `TEST.md`,
  section 3.3). A message from one of them to another is logged by its sender
  only. Messages between the users and the hardware are not logged.
  `StartTimer` is logged before the deadline is set: the `after` bounds rely on
  it.
- The airlock's test drops every `LockIn` from the log. Do not copy that: here,
  `LockIn(AtFloor(f))` and `LockIn(Timeout)` are in the expected logs.

## Conventions

- One small task at a time, on its own branch. Run `pytest`, `ruff check .` and
  `mypy .` before reporting a task as finished, and report any failure as it
  is.
- Test first: each task starts from a scenario that fails (its file and
  expected log, from the specification), in the order of `TEST.md`, section 2.
  Implement just enough for it to pass, then refactor with every scenario
  passing. The first task comes before any scenario: build the skeleton of the
  system, the log and the test driver. It is done when S1 runs, and fails only
  because the behaviour is missing.
- An expected log is written from the specification: the main scenario's
  sequence diagram in `SPEC.md`, or the scenario's description in `TEST.md`;
  never from the program's output.
- The expected logs and the safety checks (`tests/safety.py`) judge the code.
  The students write them, or a session that has not seen the code drafts them
  and they review them. Never make a test pass by editing one of them, changing
  a scenario file or raising `SLACK`: if they disagree with the code, stop and
  say so.
- A time bound in an expected log (`after 2000 of t1`, `within 2000 of t1`) is
  a required time of `SPEC.md`, named in a comment (`# P5: DOOR_TIMEOUT`).
- Tests on threads keep wide margins: no scenario may depend on the order of
  two events less than half a second apart (in the lift's time); where events
  happen together, the expected log lists every order allowed.
- Every failure found by a test becomes a regression test: a reduced scenario
  (S9, S10, ...).
- Every timing value is a named constant that matches `SPEC.md` (required
  times) or `TEST.md` (test and implementation values).
- `on_input` is one `match` on the state and the message: one `case` per
  transition, with its id (`# T4`) and its outputs in the order of the diagram,
  and a last `case _` for every ignored message (D6).
- Annotate every function: by default, mypy skips the body of one that is not.
- Traceability: every item in `SPEC.md` and `TEST.md` has an id (J1 journeys,
  A1 and E1 alternative and exception flows, P1 properties, T1 transitions of
  the state machines, D1 design decisions, S1 scenarios). Code that provides
  one carries `# Implements: P1`, and a test that checks one carries
  `# Verifies: P1`. Say which ids each change serves, in the pull request too.
- When a task is finished, propose its row for `AGENT_LOG.md`: tool and model,
  skill used, goal, context and prompt summary. The student adds what was
  accepted, what was wrong, and how it was noticed.

## Skills

When a task matches one of these, read its `SKILL.md`, in `.github/skills/`,
and follow it:

| Skill | When |
|---|---|
| `add-scenario` | starting a scenario: adds its files and sees it fail |
| `derive-expected-log` | writing an expected log, in a session that has not seen the code |
| `review-state-machine` | after changing an `on_input` |

Where a skill and this file differ, this file decides.

## Forbidden

- shared state between components other than `RunContext`: globals, locks, a
  reference to another component (send a message instead)
- unbounded queues (use `queue.Queue(maxsize=QUEUE)`, not `queue.Queue()` or
  `queue.SimpleQueue`)
- a `put` or `get` with no timeout (use `send` and `receive` of `RunContext`,
  so that every thread sees the stop flag)
- `time.sleep`, the clock or I/O in `on_input`
- `asyncio`, thread pools and `threading.Timer` (use one `threading.Thread` per
  component, which checks its own deadline, D5)
- a bare `except:`, or catching an exception and ignoring it, except
  `queue.Empty` and `queue.Full`
- `# type: ignore` or `# noqa` to silence a check (fix what it reports)
- any library beyond the standard one and pytest, without the teachers'
  approval (ruff and mypy are tools: the code never imports them)
