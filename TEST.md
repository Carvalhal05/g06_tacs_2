# Goods lift between two floors: test plan
 
How the specification in [SPEC.md](SPEC.md) is verified: what is tested, and
when it is enough (sections 1 and 2, independent of the language), and how the
tests are built, in Python (section 3). Ids (J1, A1, E1, P1, D1, T1, S1, ...)
refer to SPEC.md and to the scenarios below. Each test is a scenario, run on
the real threads: a text file saying what the users do and what goes wrong,
and an expected log, the messages the system must log, written from the
specification.
 
## 1. Criteria
 
The tests are adequate when:
 
1. **Coverage.** The scenarios exercise every user journey (J1 to J5), every
   alternative and exception flow (A1, A2, E1 to E3), and every state and
   every transition of the three state machines (T1 to T21: M1, M2 and M3), as
   section 2 shows.
2. **Requirements verification.** Every property (P1 to P11) is challenged by
   at least one scenario. The actual logs match the expected logs, timing
   bounds included, and the expected logs are written from the specification,
   never from the program's output: when they differ, the specification
   decides whether the code or the specification is wrong. The safety
   properties P1, P2, P8, P10 and P11 are also checked over each whole log
   (section 3.1), since a gap (`...`) in an expected log may hide a violation.
3. **Design conformance.** The decision functions (`on_input` in
   `floor_controller.py`, `cabin_coordinator.py` and `cabin_hardware.py`) are
   reviewed against their state machines (SPEC.md, section 3.3): every
   transition, with its guard, outputs (in the listed order) and next state;
   nothing more; and every other event ignored (the sneak paths, D6),
   including the ones a correct floor never sends (a `Request` from the holder
   or from a floor already queued, a `Release` from a floor that is not the
   holder). The decision tests (section 3.5) back the review up, transition by
   transition. The expected logs also check the messages between the
   components against the cabin protocol (SPEC.md, section 3.1.1). The review
   is repeated after every change to a state machine or its code.
4. **Concurrency.** S8 runs 10 times, to exercise competing calls at both
   floors: every run must match one of the two outcomes allowed by D14 (D17),
   and how often each happened is reported. S9 also runs 10 times, since the
   two floors' alarms may be logged in three orders.
5. **One command.** `pytest` runs every test, and `ruff check .` and `mypy .`
   report no warnings (README.md).
 
**Limitations.** Passing these tests is evidence that the tested scenarios are
right, not proof for every interleaving of the threads. Only a stuck landing
door and a stuck cabin are simulated as faults; lost or duplicated messages,
other sensor faults (a passage sensor that never fires, a wrong position
sensor) and arbitrary delays are not. A message out of protocol in a part of
the log that an expected log skips (`...`) may go unseen, unless it also
breaks one of the whole-log checks. Python threads take turns (GIL), so the
timing tolerance (`SLACK`) is wider than in the worked example.
 
## 2. Test scenarios
 
Each scenario has a scenario file and an expected log in `scenarios/`, in the
format of section 3.3 (where "walk" and "cross" are defined); times are as on
a real lift. Only S1 has a sequence diagram (SPEC.md, section 3.2, Figure 3);
the others are described here, in enough detail to write their expected logs.
The cabin starts at floor 0 (`Idle(0)`, `At(0)`). Each name gives the
journeys and flows it runs, then the properties it challenges. The scenarios
are listed in the order they are implemented.
 
| # | Scenario | What happens | Inputs | Expected log | New transitions |
|---|---|---|---|---|---|
| S1 | Main scenario (J1, J5, A2; P1, P2, P3, P6, P7, P9, P11) | A user calls at floor 0, where the cabin is idle: the door opens at once. The user goes through, and presses floor 1 while floor 0 is still closing, so floor 1 is queued; once floor 0 is closed it releases the cabin, which travels to floor 1, whose door opens; the user goes through, the door closes, and the cabin is idle at floor 1. | user 1 at 0 through 0, 1; walk 1 s, cross 0.5 s | all of it, as in Figure 3 of SPEC.md | T1 to T4, T6; T10, T20, T15, T12, T14; T17, T18 |
| S2 | Call from the other floor, pressed twice (J2, J3, E3; P1, P3, P4, P5) | The cabin is idle at floor 0; a user calls at floor 1, and the cabin starts travelling. A second user presses floor 1 while it is still waiting: the press is ignored (no second `Request`). The cabin arrives, the door opens, both users go through together (one `Passed`), and the door closes. | user 1 at 0 through 1; user 2 at 1000 through 1 | all of it: one `Request`, one trip, one door cycle, no alarm | T11 |
| S3 | Call while the cabin is travelling (J2, J5, A2; P3, P4, P9, P11) | A user calls at floor 1, and the cabin leaves floor 0. While it travels, a second user calls at floor 0: the call is queued, not ignored. Floor 1 is served; once it is closed and released, the cabin travels back to floor 0, which is served. | user 1 at 0 through 1; user 2 at 1500 through 0 | all of it: two trips, two door cycles, in FIFO order | T21 |
| S4 | The user is slower than `MAX_OPEN` (J1, A1; P6, P7) | The user takes 35 s to go through, so the door closes on its `MAX_OPEN` timer, not before, with no alarm, and the cabin is released; the user stays outside. | user 1 at 0 through 0; walk 35 s | all of it: one door cycle closed by `Timeout` after `MAX_OPEN`, and no `Passed` | T5 |
| S5 | Landing door stuck while opening (J1, E1; P5, P10) | Floor 0 is granted the cabin and starts opening its door, which never confirms it is fully open: on `DOOR_TIMEOUT` it raises the alarm and latches `Fault`, keeping the cabin. A later call at floor 1 is queued and never served. | user 1 at 0 through 0; user 2 at 5000 through 1; floor 0's 1st door movement never confirmed | all of it: floor 0 opens, times out `DOOR_TIMEOUT` later, alarm; floor 1's `Request`; nothing after | T8 |
| S6 | Landing door stuck while closing (J1, E1; P2, P5, P10) | As S1 until the user has gone through floor 0 and pressed floor 1, which is queued; floor 0's door never confirms it has closed, so on `DOOR_TIMEOUT` it raises the alarm and keeps the cabin: floor 1 never opens. | as S1; floor 0's 2nd door movement (its first closing) never confirmed | the end: floor 0 starts closing, floor 1 is queued, floor 0 times out `DOOR_TIMEOUT` later and raises the alarm; nothing after | T9 |
| S7 | Cabin stuck while travelling (J2, E2; P4, P10) | A user calls at floor 1; the cabin never arrives. On `ARRIVAL_TIMEOUT` the coordinator latches `Fault` and sends `FaultNotice` to floor 1, which raises the alarm. A later call at floor 0 gets `FaultNotice` at once, and floor 0 raises the alarm too. No door ever opens. | user 1 at 0 through 1; user 2 at 25000 through 0; the cabin's 1st trip never arrives | all of it | T19; T13, T16; T7 |
| S9 | Cabin stuck with a floor queued (J2, J5, E2; P4, P10), regression | As S3 until floor 0 is queued during the trip to floor 1; then the cabin never arrives. On `ARRIVAL_TIMEOUT` the coordinator latches `Fault` and sends `FaultNotice` to floor 1, the destination, and then to floor 0, the queued floor (D15): both raise the alarm. Found in S7's review: before D15 was fixed, floor 0 was dropped with no alarm and waited for ever. | as S3; the cabin's 1st trip never arrives | all of it; the two floors' alarms may be logged in three orders, so the expected log has three alternatives | none (T13 changed) |
| S8 | Two users at the same time, one at each floor (J4; P1, P2, P8, P9, P11) | User 1 at floor 0 and user 2 at floor 1 press at the same instant, so the requests race to the coordinator. If floor 0 wins: it is served at once (T10), floor 1 is queued (T20) and served after a trip. If floor 1 wins: the cabin travels to floor 1 (T11), floor 0 is queued during the trip (T21), and is served after the trip back. Two door cycles, one at a time. | user 1 at 0 through 0; user 2 at 0 through 1; run 10 times | one of two alternatives; how often each happened is reported | none |
| S10 | P3 worst-case boundary stress (J1, J5, A1, A2; P1, P2, P3, P4, P6, P7, P9, P11) | User 1 calls at floor 0 and takes longer than `MAX_OPEN` (`walk = 35 s`), forcing the full 30 s open timeout. User 2 calls at floor 1 one second after floor 0 opens (`at 2000`): floor 1 is queued, waits for floor 0 to time out, close, release, travel and open (~34 s vs the 35 s limit of P3), then also closes on `MAX_OPEN`. | user 1 at 0 through 0; user 2 at 2000 through 1; walk 35 s | all of it: both doors close on `Timeout` after `MAX_OPEN`, and floor 1's `Light(Green)` arrives within `CALL_RESPONSE_LIMIT` (~34 s) | none (stresses P3 near its 35 s boundary) |
 
To test more, add a scenario file and its expected log: one test runs every
file in the folder. A scenario that fails unexpectedly is reduced and kept as
a regression test (S9, S10, ...).
 
**Coverage of the state machines.** The last column of the table gives the
transitions each scenario adds to those before it. S1 to S7 take all 21:
T1 to T9 of the floor controller (M1), T10 to T16, T20 and T21 of the cabin
coordinator (M2, the `Release` into the choice included), and T17 to T19 of
the cabin hardware (M3). Every state is reached: `Fault` of a floor by S5, S6
(holding the cabin, D11) and S7 (not holding it); `Fault` of the coordinator
and of the cabin hardware only by S7 and S9 (S9 is the only scenario that takes T13 with a floor queued). S8 adds no transition; it adds a
journey and concurrency, and it does not rely on chance for coverage: T20 and
T21 are also taken deterministically by S1 and S3. The coverage is designed,
not measured by the tests, but the expected logs check it: each names the
messages of the transitions its scenario adds, so a scenario that missed one
would fail.
 
**Coverage of the requirements.**
 
| Requirement | Scenarios |
|---|---|
| J1, J2, J3, J4, J5 | S1, S10; S2, S3, S7, S9; S2; S8; S1, S3, S9, S10 |
| A1, A2 | S4, S10; S1, S3, S10 |
| E1, E2, E3 | S5, S6; S7, S9; S2 |
| P1, P2, P8, P10, P11 (safety) | every scenario, over the whole log (section 3.1); in the expected logs, P1 by every `Motor(Open)` following the cabin's arrival at that floor, P2 and P11 by every `MoveTo` and `Granted` following the other floor's `Closed`, P10 by S5, S6, S7 and S9 ending with no opening |
| P3 (`CALL_RESPONSE_LIMIT`) | S1, S2, S3, S10 (boundary stress, ~34 s wait vs 35 s limit): `Button` to `Light(Green)` |
| P4 (`ARRIVAL_TIMEOUT`) | in time: S1, S2, S3, S10 (`AtFloor` within it, no alarm); stuck: S7, S9 (`Timeout` neither before nor after it) |
| P5 (`DOOR_TIMEOUT`) | in time: S1 to S4, S10 (complete logs, no alarm); stuck: S5, S6 (`Timeout` neither before nor after it) |
| P6, P7 (`MAX_OPEN`) | S1, S2 (closing after `Passed`, within `MAX_OPEN`); S3 (closing after `Passed`, order only, no time bound); S4, S10 (closing on `Timeout`, neither before nor after `MAX_OPEN`) |
| P9 (`GRANT_LIMIT`) | S1, S3, S8, S10: `Release` to the coordinator's next `MoveTo` |
 
## 3. Test implementation
 
### 3.1 Test architecture
 
The tests drive the system from outside, as its users would, and judge it only
by its log. One test runs every scenario file through the test driver, checks
the safety properties over the whole log, and has the provided tool,
[`tracecheck`](tracecheck/README.md), compare it with the expected log:
 
```mermaid
sequenceDiagram
    participant T as test_goods_lift
    participant F as scenarios/
    participant R as ScenarioRunner
    participant L as GoodsLift
    participant C as RunContext
    participant K as tracecheck
    loop each scenario file
        T->>F: read s1_main.txt, s1_main.expected.txt
        T->>R: run(scenario, speed)
        R->>L: start(timing, hardware_config, context)
        loop the users, on the test's thread
            R->>L: Press, Pass, to a floor's hardware
            L-->>R: Green, Red, Alarm
            L->>C: log every message, with its time
        end
        R->>L: stop()
        C-->>R: the log
        R-->>T: the log
        Note over T: check P1, P2, P8, P10, P11 over the whole log<br/>write the actual log to build/scenarios/
        T->>K: expected log, actual log
        K-->>T: ok, or where they differ
    end
```
 
| Part | Where | Responsibility |
|---|---|---|
| The scenarios | `scenarios/` | a scenario file and an expected log for each scenario (section 3.3) |
| The test | `tests/test_goods_lift.py`: `test_every_scenario_file` | runs every scenario file through the test driver (one pytest case per file, with `pytest.mark.parametrize`); checks the safety properties over the whole log (`check_safety`, below); writes the actual log to `build/scenarios/` and runs `tracecheck` on it; reports which alternative each run of S8 matched |
| The safety check | `tests/safety.py`: `check_safety(log)` and `tests/test_safety.py` | replays the log and fails at the first violation of P1, P2, P8, P10 or P11 (below); unit-tested on synthetic failing logs |
| The test driver | `tests/scenario_runner.py` | reads a scenario file into a `Scenario` (users, times, faults); `run(scenario, speed)` starts the lift with its times divided by `speed` (section 3.4), plays the users on the calling thread, who talk only to the floors' hardware (section 3.2), stops the lift, and returns the log in the lift's time |
| The decision tests | `tests/test_decisions.py` | test each decision function on its own (section 3.5) |
| The checker | `tracecheck/tracecheck.py`, provided with the worked example | compares an actual log with its expected log, in order and within the time bounds, and says where they differ (Python 3.8 or later, standard library only) |
| Run every test | `pytest`, then `ruff check .` and `mypy .` | |
 
The system is in `goods_lift/` (the modules of SPEC.md, section 3.4); the tests
and the test driver, in `tests/`. They use the system only through
`GoodsLift.start`, `stop` and the messages; the system never uses them. Every
test cites the ids it verifies (`# Verifies: P3`).
 
`check_safety` follows the log in order, keeping the cabin's position (0 at
the start; "moving to f" from `LockOut(MoveTo(f))`; at f from
`LockIn(AtFloor(f))`), each landing door's state (open, partially or fully,
from `Out(Ff, Motor(Open))` or `In(Ff, FullyOpen)` until `In(Ff, Closed)`) and
whether `Fault` has been latched (any `Alarm` or `LockOut(FaultNotice)`), and
fails when:
 
| Property | Violation in the log |
|---|---|
| P1 | `Out(Ff, Motor(Open))` or `In(Ff, FullyOpen)` while the cabin is not at f, or is moving |
| P2 | `Out(Ff, Motor(Open))` or `In(Ff, FullyOpen)` while the other floor's door is open (checked before P1 so it stays reachable) |
| P8 | `LockIn(AtFloor(f))` with no `LockOut(MoveTo(f))` pending, or `LockOut(MoveTo(f))` while already moving or already at f |
| P10 | `Out(Ff, Motor(Open))` after any `Alarm` or `LockOut(FaultNotice)` |
| P11 | `LockOut(MoveTo(f))` while either door is open |
 
The expected logs can also be checked by hand:
`python tracecheck/tracecheck.py --slack 1000 --dir scenarios build/scenarios`.
 
### 3.2 The fake environment
 
The test driver plays the users, on the test's thread; they talk only to the
floors' hardware, a fake that is part of the system (SPEC.md, D3). A landing
door moves in `door` (`DOOR_TIME`), and the cabin travels in `travel`
(`TRAVEL`), unless the scenario makes them stuck.
 
A scenario describes users, not the system's inputs one by one: each user
arrives at a given time and has a route, the floors whose doors they want to
go through, in order. A user presses the call button of the next floor on
their route. When a floor's light turns green, everyone waiting at it goes
through together `walk` later, and the passage sensor reports one `Passed`
for them all. Once through a door, a user presses the next floor's button
`cross` later. A `Pass` at a door that is not fully open does nothing (SPEC.md,
section 2.4). The users are known only to the scenario: the system never
identifies them, and the log holds only its own events.
 
A run ends when no user action is still planned and nothing has been logged
for `QUIET` (35 s): longer than any timer in the system (`MAX_OPEN` is the
longest), so nothing more can happen, and always finite, even when users never
finish their routes (S4 to S7). The test driver then stops every thread and
returns the whole log.
 
**Limitation: these users never press again.** A press while a door is
opening, open or closing is ignored (SPEC.md, M1), so a user who presses then
waits for ever; a user who reaches an open door too late (S4) stays put. Real
users would press again.
 
### 3.3 Scenario files and expected logs
 
A scenario file (`scenarios/<name>.txt`) has one item per line; text after `#`
is a comment. The parameters hold for the whole run, wherever they are
written. A door's movements are counted from the start of the run, openings
and closings alike: the 1st is its first opening, the 2nd its first closing.
The cabin's trips are counted the same way.
 
```text
walk = 1000                # users go through 1000 ms after a light turns green (default 1000)
cross = 500                # a user presses the next floor's button 500 ms after going through a door (default 500)
door = 1000                # a landing door takes 1000 ms to move (default DOOR_TIME, 1000)
travel = 3000              # the cabin takes 3000 ms to travel (default TRAVEL, 3000)
stuck = door 0 2           # a fault: floor 0's 2nd door movement, its first closing, is never confirmed
stuck = cabin 1            # a fault: the cabin's 1st trip never arrives (default: no fault)
user 1 at 0 through 0 1    # user 1 arrives at 0 ms, and goes through floor 0's door, then floor 1's
```
 
Its expected log (`scenarios/<name>.expected.txt`) has one line per arrow to
or from a controller (a floor controller or the coordinator), in order, as the
log prints it; the arrows between the users and the hardware, and the fake
hardware's own timers, are not logged. A line `...` stands for any number of
messages, and a line `or` separates alternatives; without a final `...`,
nothing may follow the last line, so the end of the log is checked too. A
label (`t1:`) names a line, and a later line may bound its time from it:
`after <ms> of t1` (at least) and `within <ms> of t1` (at most, plus `SLACK`),
with the required time of SPEC.md, section 2.2, named in a comment. The full
notation is in [tracecheck/README.md](tracecheck/README.md).
 
The messages, and the form each takes in the log, are in SPEC.md, Table 4. The
coordinator's own timer is logged like a floor's, with the `Lock` prefix:
`LockOut(StartTimer(20000))`, `LockOut(StopTimer)`, `LockIn(Timeout)`. To write
an expected log, follow the scenario through the state machines (SPEC.md,
section 3.3): each message a floor receives (`In`) is followed by the outputs
of the transition it triggers, in the order the state machine lists them. A
floor's `Request` is followed by the coordinator's reaction: `Granted` if the
cabin is idle at that floor (T10), `MoveTo` and `StartTimer` if it is idle at
the other one (T11), nothing if it is busy (T20, T21: queued). A floor's
`Release` is followed by `MoveTo` and `StartTimer` if a floor is queued (T15),
and by nothing otherwise (T14). The floor's own received `Granted` and
`FaultNotice` are left out, as Table 4 explains. S1's expected log, complete,
is the worked example. When only the end of a log matters, start it at the
first message that shows what the scenario is about, as S6 does:
 
```text
...                                               # only the end of the log is compared
In(F0, Passed)
Out(F0, Light(Red))
Out(F0, Motor(Close))
t1: Out(F0, StartTimer(2000))
In(F1, Button)
Out(F1, Request)                                  # queued: floor 0 holds the cabin (T20)
In(F0, Timeout)             after 2000 of t1  within 2000 of t1    # P5: DOOR_TIMEOUT
Out(F0, Alarm)
```
 
A scenario whose expected log has alternatives (S8, S9) runs 10 times, the others
once; `REPEAT=n pytest` runs each n times. The scenarios run one after the
other, so that they do not delay each other's threads. For each, the test
writes the actual log to `build/scenarios/<name>.actual.txt`, in the format of
the expected log with each message's time as a comment. Never copy an actual
log into an expected log (criterion 2): the expected logs are written by us,
or drafted by an agent session that has not seen the code, and reviewed by us.
 
### 3.4 Testing on real threads
 
Everything runs on real threads and the real clock, `speed` times faster than
real time (10). The lift does not know it (SPEC.md, D9): the run divides every
time by `speed` (the floors' and the coordinator's times, given when the lift
starts, the doors' and the cabin's travel, and the users' times) and
multiplies the times in the log back, `StartTimer` durations included, so logs
and expected logs are in the lift's time. `speed` must divide 1000.
 
The operating system decides the schedule, Python threads take turns, and
threads are late by up to a few tens of milliseconds, sometimes more. So:
 
- Scenarios keep independent events apart, by half a second or more, which
  makes a change of order unlikely, but not impossible. Where several orders
  remain possible, the expected log allows each of them, with `or` or with a
  gap: in S8, the two presses, the two `Request`s and the coordinator's first
  decision may be logged in any order, so each alternative skips them with
  `...` and resumes once the first door is open.
- A `within` bound allows `SLACK` more than the requirement, since threads are
  late. An `after` bound allows nothing less: a correct timer never fires
  early. That relies on the implementation logging `StartTimer` before it sets
  the deadline.
- The scenarios are the same every time, but their timing is not, so a
  failure may not repeat: run it again (`REPEAT`), and read its actual log.
 
| Name | Value | Meaning |
|---|---|---|
| `DOOR_TIME` | 1 000 ms | fake hardware: time a landing door takes to move, unless the scenario file says otherwise (SPEC.md) |
| `TRAVEL` | 3 000 ms | fake hardware: time the cabin takes to travel, unless the scenario file says otherwise (SPEC.md) |
| `SPEED` | 10 | how much faster than real time the tests run |
| `SLACK` | 1 000 ms | how late a bounded line may be beyond its bound (`tracecheck --slack`): 100 ms of real time at speed 10, twice the worked example's, since Python threads take turns |
| `QUIET` | 35 000 ms | how long nothing must be logged, after the last user action, for a run to end (section 3.2) |
 
### 3.5 Decision tests
 
The decision functions have no I/O, threads or clock (D4), so they are also
tested on their own, in `tests/test_decisions.py`, as a table: for each state
machine, one row per transition (T1 to T21: state, message, expected next
state and outputs, in order), and, for every other pair of state and message,
a row checking that the message is ignored (same state, no output). The
coordinator's table includes the requests and releases a correct floor never
sends (D6), and the queue in every state (FIFO order, no duplicates, emptied
on `Fault`, D15). These tests run in milliseconds and pin each transition
down, but they are written from the same state machines as the code: they
support the review of criterion 3, they do not replace it.
 
