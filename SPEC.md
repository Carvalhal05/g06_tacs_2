# Goods lift between two floors
This document specifies the context, requirements and design of a lift controller between two floors, independently of the programming language (in our project we are using python). A test plan is provided in `TEST.md`. Each item has an id, to facilitate cross reference and traceabbility (including from code).

## 1. Context
A goods lift serves **two floors**, 0 (ground) and 1 (first). Each floor has:

- a **landing door** with a motor, and "fully open" and "closed" sensors;
- a **call button** and a **light** on each side, the light green while the door is fully open and red when the door is closed;
- a **passage sensor**: a light ray across the doorway, which reports that someone went through, in either direction, once the ray has been broken and then stayed clear for a short while, so that people walking together count as one passage;
- a **siren**, for the alarm, activated in case a door gets stuck.

There is a **single cabin**, which moves between the two floors, with:

- a motor, and "at floor 0" and "at floor 1" position sensors;
- a **cabin door** is not modelled;

The **users (played by the tests)** load and unload goods: they call the lift, wait for the door to open, go through, and the door closes.

## 2. Requirements

### 2.1 Function requirements

This section describes what the goods lift does for its users: the journeys they make (user stories), and the alternative and exception flows that can happen in any of them. They say **what** happens; section 2.2 says within what limits.

#### Table 1. Users' journeys

| # | Journey |
|---|---|
| **J1** | A user calls the lift at floor 0, the cabin is at floor 0, the door opens, the user loads or unloads, the door closes. |
| **J2** | A user calls the lift at floor 1; the cabin is at floor 0, travels to floor 1, the door opens, the user goes through, the door closes. |
| **J3** | A user calls the lift at a floor and, before the door opens, calls again at the same floor; the second press is ignored while the first request is pending, and the request is served once. |
| **J4** | Several users call at the same time, at either floor: the requests are served **first come, first served** (FIFO). |

#### Table 2. Alternative and exception flows

| # | Flow | What the goods lift does |
|---|---|---|
| **A1** | A user is too slow to go through an open door. | The door closes on its own after `MAX_OPEN`; the user must call again. |
| **E1** | A landing door gets stuck while opening or closing, because it is broken or because something or someone blocks it. | The lift raises the alarm at that floor, and latches `Fault`: the cabin is kept at that floor, and the other floor stays closed until the lift is reset (excluded — 2.4). |
| **E2** | The cabin gets stuck while travelling (the motor does not move it). | After `ARRIVAL_TIMEOUT`, the lift raises the alarm at the floor that requested it, and latches `Fault`: the pending request stays pending, and the other floor stays closed until reset. A person in the doorway should rather make a closing door reopen, which needs an obstruction sensor (excluded — 2.4). |

### 2.2 Non-functional requirements: temporal properties

This section describes how well, and within what limits, the goods lift must do what section 2.1 says: safety, timeliness and robustness, with the times they require.

#### Table 3. Temporal properties

| # | Kind | Property | Hazard if violated |
|---|---|---|---|
| **P1** | safety | A landing door opens (`Motor(Open)` and `FullyOpen`) only when the cabin is at that floor and stopped. | a user falls into the lift shaft (severe) |
| **P2** | safety | At most one landing door is open, partially or fully, at any time. | two open doors, so the shaft is open at both ends (severe) |
| **P3** | bounded response | A `Call(f)` is served (the cabin reaches `f` and the door opens) within `CALL_RESPONSE_LIMIT` = 15 s, unless an alarm comes first, or the cabin is in `Fault`, or the other floor never releases the cabin. This covers the worst case: the cabin is at the other floor and travels (`TRAVEL`), the door opens (`DOOR_TIME`), and there is a margin. | a user waits for ever (medium) |
| **P4** | robustness | Assuming a working cabin travels in about `TRAVEL` = 3 s, a movement not confirmed by the position sensor within `ARRIVAL_TIMEOUT` = 20 s raises the alarm at that moment, and only then (E2). | a stuck cabin blocks the lift with no warning, or false alarms stop it for nothing (medium) |
| **P5** | robustness | Assuming a working door opens or closes in about `DOOR_TIME` = 1 s, a movement not confirmed by its sensor within `DOOR_TIMEOUT` = 2 s raises the alarm at that moment, and only then (E1). | a stuck door blocks the lift with no warning, or false alarms stop it for nothing (medium) |
| **P6** | timing | Once fully open, a door starts closing when a user has gone through or `MAX_OPEN` = 30 s has elapsed since it opened, whichever happens first (A1). | a door left open keeps users at the other floor waiting (P3); one that closes early shuts a slow user out (low) |
| **P7** | safety | The cabin is at exactly one floor at any time (never in two). | an inconsistent state, with wrong decisions (medium) |
| **P8** | bounded response | After `Release(f)`, the coordinator grants the cabin to the next request in FIFO order within `GRANT_LIMIT` = 1 s, unless there are no pending requests. | starvation of requests (medium) |

All are *temporal properties*: statements about the valid traces of events over time (checkable on the event logs). P1, P2 and P7 are *safety properties*: nothing bad ever happens. P3, P4, P5, P6 and P8 are *real-time properties*: something good happens within a time limit (*bounded liveness*), and, for P4, P5 and P6, not before its time either (*safety*). The protocol between the components that makes P1 and P2 hold is part of the design (section 3.1).

**Named times.** `CALL_RESPONSE_LIMIT` = 15 s, `TRAVEL` = 3 s, `DOOR_TIME` = 1 s, `DOOR_TIMEOUT` = 2 s, `ARRIVAL_TIMEOUT` = 20 s, `MAX_OPEN` = 30 s, `GRANT_LIMIT` = 1 s. The tests run faster by giving shorter times (D9).

#### Table 3a. Every journey, its safety and its bounded response

| Journey | Safety (must never happen) | Bounded response (must happen within T) |
|---|---|---|
| **J1** | P1, P2, P7 | P3 (`CALL_RESPONSE_LIMIT`), P6 (`MAX_OPEN`) |
| **J2** | P1, P2, P7 | P3, P4 (`ARRIVAL_TIMEOUT`) |
| **J3** | P1, P2, P7 | P3 (the single request is served) |
| **J4** | P1, P2, P7 | P3, P8 (`GRANT_LIMIT`) |

### 2.3 Main journey, as the user sees it

```mermaid
sequenceDiagram
    actor U as user
    participant F0 as floor 0
    participant F1 as floor 1
    U->>F0: Press
    Note over F0: opens (within CALL_RESPONSE_LIMIT = 15 s, P3)
    F0->>U: Green
    Note over U,F0: the user has MAX_OPEN = 30 s to pass (P6)
    U->>F0: Pass
    F0->>U: Red
    Note over F0: closes
    U->>F1: Press
    Note over F0,F1: floor 1 opens only when the cabin is there and floor 0 is closed (P1, P2)
    F1->>U: Green
    U->>F1: Pass
    F1->>U: Red
    Note over F1: closes

## 2.4 Constraints, assumptions and exclusions

**Constraints, on the solution:**
- Each component runs on its own thread, and they share nothing but bounded message queues and the run context: the event log, the clock and the stop flag (section 3.4).
- The hardware is faked by threads, behind the same queues that drivers for real devices would use.
- The code uses only the standard library of its language, and a test framework (pytest). No other libraries without the teachers' approval.

**Assumptions:**
- Nobody can go through a door that is not fully open. In practice, a person could go through a partially open door.
- A **cabin door** opens and closes together with the landing door of the floor where the cabin is; it is not modelled separately, because the cabin is at exactly one floor at a time (P7) and at most one landing door is open at a time (P2).
- The passage sensor works; if it fails, the door closes on `MAX_OPEN`.
- The call buttons work; a stuck button is treated as repeated presses, ignored while a request is pending (J3).

**Exclusions:**
- More than two floors — only 0 and 1.
- Weight of the load, overload, weight sensors — out of scope.
- A **separate cabin door** with its own motor and sensors — assumed solidary with the landing door (see Assumptions). A real lift would model it separately, to catch a cabin door stuck independently of the landing door; this is left out, to keep the model small and the tests thorough.
- An emergency stop or a panic button — not modelled.
- Resetting the lift after an alarm — not modelled (the `Fault` is latched, as in the worked example).
- Cancelling a request after pressing — not modelled (J3 covers a repeated press, not a cancellation).
- Several users at the same floor at the same time — modelled as one request per floor: a floor that already has a pending request ignores new `Button`s (D6).
- Direct communication between floors — only through the coordinator.

---

## 3. Design

### 3.1 Structure

The system structure at runtime is described by a communication diagram (Figure 3): each box is an active object (`name : Class`) with its own thread and inbox, sharing no memory with the others (D1); each line is a link between two objects, labelled with the messages that the link carries, with their direction (`↓` from the upper object to the lower one, `↑` the other way). A line is not a queue: each object has a single inbox, one bounded queue that receives the messages of all its links, in the order they arrive, so its thread waits in one place only. The dashed object is the environment: the users, played by the tests, on the test's thread. The messages are not numbered: their order is in the sequence diagram of section 3.2, which has the same objects, and in the state machines of section 3.3.

```mermaid
flowchart TB
    user((user))
    hw0["floor 0 hardware : FloorHardware (fake)"]
    hw1["floor 1 hardware : FloorHardware (fake)"]
    fc0["floor 0 controller : FloorController"]
    fc1["floor 1 controller : FloorController"]
    cc["cabin coordinator : CabinCoordinator"]
    ch["cabin hardware : CabinHardware (fake)"]
    user ---|"Press, Pass ↓\n↑ Green, Red, Alarm"| hw0
    user ---|"Press, Pass ↓\n↑ Green, Red, Alarm"| hw1
    hw0 ---|"Button, FullyOpen, Closed, Passed ↓\n↑ Motor, Light, Alarm"| fc0
    hw1 ---|"Button, FullyOpen, Closed, Passed ↓\n↑ Motor, Light, Alarm"| fc1
    fc0 ---|"Request, Release ↓\n↑ Granted"| cc
    fc1 ---|"Request, Release ↓\n↑ Granted"| cc
    cc ---|"MoveTo ↓\n↑ AtFloor, Moving"| ch
    classDef env stroke-dasharray: 5 5
    class user env
```

> **Figure 3.** UML communication diagram (adapted) showing the active objects in the system at runtime and the message types exchanged between them, as well as with the users. `↓` goes from the upper object to the lower one, `↑` the other way. The dashed object is the environment.

**Table 4. Messages**

| Message | From → to | Meaning | In the log |
| :--- | :--- | :--- | :--- |
| `Press` | user → floor hardware | the user presses the floor's call button | not logged |
| `Pass` | user → floor hardware | the user tries to go through; it happens only if the door is fully open | not logged |
| `Green`, `Red`, `Alarm` | floor hardware → user | the floor's light turns green or red; its siren sounds | not logged |
| `Button` | floor hardware → floor controller | a press, passed on | `In(F0, Button)` |
| `FullyOpen`, `Closed` | floor hardware → floor controller | the door's sensors: fully open; closed | `In(F0, FullyOpen)`, `In(F0, Closed)` |
| `Passed` | floor hardware → floor controller | the passage sensor: someone went through | `In(F0, Passed)` |
| `Motor(Open)`, `Motor(Close)` | floor controller → floor hardware | start moving the door | `Out(F0, Motor(Open))` |
| `Light(Green)`, `Light(Red)` | floor controller → floor hardware | set the floor's light | `Out(F0, Light(Green))` |
| `Alarm` | floor controller → floor hardware | sound the siren | `Out(F0, Alarm)` |
| `Request`, `Release` | floor controller → cabin coordinator | ask for the cabin; give it back | `Out(F0, Request)`, `Out(F0, Release)` |
| `Granted` | cabin coordinator → floor controller | the floor now holds the cabin | `LockOut(Granted(F0))` |
| `MoveTo(f)` | cabin coordinator → cabin hardware | move the cabin to floor `f` | `LockOut(MoveTo(1))` |
| `AtFloor(f)`, `Moving` | cabin hardware → cabin coordinator | the cabin reached `f`; it is moving | `LockIn(AtFloor(1))`, `LockIn(Moving)` |
| `StartTimer(ms)`, `StopTimer` | floor controller / coordinator → itself | set its timer to `ms` from now, replacing any running one; stop it | `Out(F0, StartTimer(2000))`, `Out(F0, StopTimer)` |
| `Timeout` | the component's timer → the component | the timer has run out | `In(F0, Timeout)` |

The two floor controllers and the cabin coordinator make the controller. The **shared resource** is the cabin, held by the coordinator, with a FIFO queue of the floors waiting for it (D2). With each floor's hardware and the cabin hardware, they make up the system; only the users are outside it, and they talk only to the hardware, as in section 2.3: they press the button and go through, and see the light. The hardware passes a press on to its controller as `Button`.

The floors and the coordinator use the cabin through a protocol, in section 3.1.1. This protocol is what makes P1 and P2 hold; the main scenario (section 3.2) and the state machines (section 3.3) specify it in full, and the tests check that the implementation follows it (`TEST.md`, criterion 3).

Each floor's hardware and the cabin hardware are part of the system (D3). Here they are fakes: one thread per floor and one for the cabin, standing for both the driver and the physical device. Real drivers would replace them behind the same channels, and nothing else would change.

#### 3.1.1 The cabin protocol: request, grant, release

The cabin is granted to one floor at a time. The protocol has three messages, and a FIFO queue of the floors waiting:

1. `Request(f)`: a floor controller asks the coordinator for the cabin, when its call button is pressed and it is not already waiting.
2. `Granted(f)`: the coordinator grants the cabin to floor `f`, either because it is already there (`Idle(f)` and `Request(f)`) or because it has travelled there and arrived (`AtFloor(f)`). Only the holder may open its landing door.
3. `Release(f)`: the floor controller gives the cabin back, once and only once its landing door is confirmed closed (`Closed`). The coordinator then grants it to the next floor in the FIFO queue, if any (`Granted(g)`), or becomes free at `f`.

A `Request` from the holder or from a floor already in the queue, and a `Release` from a floor that is not the holder, are ignored (D6). Correct floors never send these, but the coordinator does not rely on it: a floor queued twice would be granted the cabin again without asking, ignore it, and keep it for ever.

The cabin is the shared resource: it is owned by the coordinator, which is the only component that commands the cabin hardware (`MoveTo`), and it is the protocol above that makes P1, P2 and P7 hold, and bounds the wait (P3, P8).

### 3.2 Main scenario with internal interactions (S1)

Here we expand the diagram of the main journey (J1, section 2.3) with internal participants and interactions. Other scenarios (faults, timers, several users at once) are described in words in `TEST.md`, section 2.

```mermaid
sequenceDiagram
    actor U as user
    participant H0 as floor 0 hardware
    participant F0 as floor 0 controller
    participant CC as cabin coordinator
    participant CH as cabin hardware
    participant F1 as floor 1 controller
    participant H1 as floor 1 hardware
    Note left of U: t = 0 ms
    U->>H0: Press
    H0->>F0: Button
    F0->>CC: Request(0)
    Note over CC: cabin is at 0: grant immediately
    CC->>F0: Granted(0)
    F0->>H0: Motor(Open)
    F0->>F0: StartTimer(DOOR_TIMEOUT)
    H0->>F0: FullyOpen
    F0->>H0: Light(Green)
    F0->>F0: StartTimer(MAX_OPEN)
    H0->>U: Green
    U->>H0: Pass
    H0->>F0: Passed
    F0->>H0: Light(Red)
    F0->>H0: Motor(Close)
    F0->>F0: StartTimer(DOOR_TIMEOUT)
    H0->>U: Red
    Note left of U: t = 1 500 ms (while floor 0 is closing)
    U->>H1: Press
    H1->>F1: Button
    F1->>CC: Request(1)
    Note over CC: F0 holds the cabin: F1 is queued
    H0->>F0: Closed
    F0->>F0: StopTimer
    F0->>CC: Release(0)
    CC->>CH: MoveTo(1)
    CC->>CC: StartTimer(TRAVEL)
    CH->>CC: AtFloor(1)
    CC->>CC: StopTimer
    CC->>F1: Granted(1)
    F1->>H1: Motor(Open)
    F1->>F1: StartTimer(DOOR_TIMEOUT)
    H1->>F1: FullyOpen
    F1->>H1: Light(Green)
    F1->>F1: StartTimer(MAX_OPEN)
    H1->>U: Green
    U->>H1: Pass
    H1->>F1: Passed
    F1->>H1: Light(Red)
    F1->>H1: Motor(Close)
    F1->>F1: StartTimer(DOOR_TIMEOUT)
    H1->>U: Red
    H1->>F1: Closed
    F1->>F1: StopTimer
    F1->>CC: Release(1)
    CC->>CC: (queue empty) back to Idle(1)
```

> **Figure 4.** UML sequence diagram showing the main scenario, S1, with the interactions inside the lift: the floors' hardware and controllers, the cabin coordinator and the cabin hardware. The user presses floor 1 while floor 0 is still closing, so floor 1 waits for the cabin, which floor 0 releases once it is closed; the cabin then travels to floor 1. The expected log of S1 is copied from this diagram (`TEST.md`, section 3.3).

Presses, motor and light commands, and sensor events go between a floor and its hardware; timers are self-messages, since each component keeps its own (D5). Every arrow answers one received before it: the user goes through because the light turned green, and the door closes because the user went through. A note `t = ...` beside a press gives its time.

### 3.3 State machines

The state machines describe how each relevant component behaves. In the code, each is a decision function: given the state and a message, it returns the next state and what to do, with no I/O, threads or clock; the component's thread does what was decided (D4). The code can then be reviewed against the diagram, transition by transition.

#### M1: Floor controller

```mermaid
stateDiagram-v2
    direction LR
    state FloorController {
        [*] --> Idle
        Idle --> Waiting: T1 Button / Request
        Waiting --> Opening: T2 Granted / Motor(Open), StartTimer(DOOR_TIMEOUT)
        Opening --> Open: T3 FullyOpen / Light(Green), StartTimer(MAX_OPEN)
        Open --> Closing: T4 Passed / Light(Red), Motor(Close), StartTimer(DOOR_TIMEOUT)
        Open --> Closing: T5 Timeout / Light(Red), Motor(Close), StartTimer(DOOR_TIMEOUT)
        Closing --> Idle: T6 Closed / StopTimer, Release
        Waiting --> Fault: T7 Alarm / (latched, keeps the cabin)
        Opening --> Fault: T8 Timeout / Alarm
        Closing --> Fault: T9 Timeout / Alarm
    }
```

> **Figure 5.** UML state machine diagram M1, of a floor controller: its 9 transitions, T1 to T9, each labelled with its id, then event / actions. Every other event is ignored (D6), and `Fault` is latched (D7).

`Fault` is latched (D7). All other messages with no transition are ignored (D6). In particular, a press while the door is opening, open or closing is ignored, for simplicity: a user who arrives while the door is closing must press again once it is closed. The arrival timer (`ARRIVAL_TIMEOUT`) belongs to the coordinator (D10), not to the floor: on E2 the coordinator raises the alarm and latches `Fault` (T13), and the floor learns of it through `Alarm` (T7).

#### M2: Cabin coordinator

```mermaid
stateDiagram-v2
    direction LR
    state CabinCoordinator {
        state next <<choice>>
        [*] --> Idle(at 0)
        Idle(f) --> Serving(f): T10 Request(f) / Granted(f)
        Idle(f) --> Moving(g): T11 Request(g) [g ≠ f] / MoveTo(g), StartTimer(TRAVEL)
        Serving(f) --> next: Release(f)
        Moving(g) --> Serving(g): T12 AtFloor(g) / StopTimer, Granted(g)
        Moving(g) --> Fault: T13 Timeout / Alarm
        next --> Idle(f): T14 [queue empty]
        next --> Moving(h): T15 [queue not empty] / MoveTo(h), StartTimer(TRAVEL)
        Fault --> Fault: T16 Request(d) / Alarm
    }
```

> **Figure 6.** UML state machine diagram M2, of the cabin coordinator: the cabin is free at a floor, or serving, or moving, or in fault. Its transitions are T10 to T16; a release (T14 or T15) goes through a choice, on whether a floor is waiting. In `Fault` it keeps raising the alarm on every new request (T16).

Variables: `holder`, the floor that has the cabin (in the code it is part of the state, `Serving(floor)`), and `queue`, the waiting floors in FIFO order, empty when `Idle`. A `Request` from the holder or from a floor already in the queue, and a `Release` from a floor that is not the holder, are ignored (D6). Correct floors never send these (a floor asks again only after releasing), but the coordinator does not rely on it: a floor queued twice would be granted the cabin again without asking, ignore it, and keep it for ever.

#### M3: Cabin hardware (fake)

```mermaid
stateDiagram-v2
    direction LR
    state CabinHardware {
        [*] --> At(0)
        At(f) --> MovingTo(g): T17 MoveTo(g) [g ≠ f] / StartTimer(TRAVEL)
        MovingTo(g) --> At(g): T18 Timeout / AtFloor(g)
        MovingTo(g) --> Fault: T19 Fault injected / (stuck, no AtFloor)
    }
```

> **Figure 7.** UML state machine diagram M3, of the cabin hardware (fake): the cabin is at a floor, or moving, or stuck (a fault injected by the scenario). Its transitions are T17 to T19.

### 3.4 Implementation modules and dependencies

Each implementation module is a module in Python (a file), with the same name (`floor_controller.py`, `cabin_coordinator.py`, …); so are the functions (`on_input`). A dashed arrow means "uses" (Figure 8). These are the modules of the system; the test driver, which uses `GoodsLift` from outside, is in `TEST.md`, section 3.1.

```mermaid
flowchart TB
    subgraph modules [" "]
        gl["GoodsLift"]
        fc["FloorController"]
        cc["CabinCoordinator"]
        fh["FloorHardware"]
        ch["CabinHardware"]
        ctx["RunContext"]
        gl -.-> fc
        gl -.-> cc
        gl -.-> fh
        gl -.-> ch
        fc -.-> ctx
        cc -.-> ctx
        fh -.-> ctx
        ch -.-> ctx
    end
    msg["Messages"]
    modules -.-> msg
```

> **Figure 8.** UML-style dependency diagram of the modules of the system (files in Python): a dashed arrow means "uses". Every module in the box uses `Messages`, the vocabulary they share.

**Table 5. Implementation modules**

| Module | Responsibility | Exposes |
| :--- | :--- | :--- |
| `GoodsLift` | starts the system: creates the queues between the six components, starts their threads, and stops them; knows nothing of the users. The queues are the components' only link: bounded and blocking, and safe for many threads (`queue.Queue(maxsize=QUEUE)`) | `start(timing, hardware_config, context)`; its inputs and outputs for the users, the floors' hardware inboxes (`Press`, `Pass`) and the lights and sirens; `stop()` |
| `FloorController` | one floor's controller: the state machine of section 3.3 and its own timer (D5); its state belongs to its thread | the required times `MAX_OPEN`, `DOOR_TIMEOUT`, `CALL_RESPONSE_LIMIT`; `Timing`, with `Timing.SPEC` (D9); `State`; the decision function `on_input` (D4); `run`, the floor's thread |
| `CabinCoordinator` | the cabin and the FIFO queue of waiting floors (D2); its state belongs to its thread | `State`; the decision function `on_input`; `run`, its thread |
| `FloorHardware` | fake driver of one floor's call button, motor, sensors, light, siren and passage sensor; passes a press on as `Button`; makes a door stuck when the scenario says so (D3) | `DOOR_TIME`; `Fault`; `Config` (travel and fault); `run`, its thread |
| `CabinHardware` | fake driver of the cabin's motor and position sensors; makes the cabin stuck when the scenario says so (D3) | `TRAVEL`; `Fault`; `Config`; `run`, its thread |
| `RunContext` | what the threads of one run share, and helpers for queues and threads. The event log is under a lock (`threading.Lock`), with the time read inside it, so the log is in time order; the clock's start never changes; the stop flag is a `threading.Event`, set by `GoodsLift.stop` and read by every thread at least every `POLL` | `now`, `log`, `stop`, `stopped`, `run` (the finished log); `send`; `POLL`, `QUEUE`; `queue`, `receive`, `join` |
| `Messages` | the shared vocabulary: every message of section 3.1, and the log entry; immutable data (`@dataclass(frozen=True)`), with no behaviour; depends on nothing | `Floor`, `Motion`, `Light`; the messages `FloorIn`, `FloorOut`, `HardwareIn`, `LockIn`, `LockOut` (`Granted`), `Signal`; the log entry `Entry` |

Apart from the queues and the `RunContext`, nothing is shared between threads (D1). Each component's `run` is its thread, started by `GoodsLift.start` and ended by `GoodsLift.stop`. Every message, internal ones included, is logged with its time in the `RunContext` (D8), and the floors and the coordinator are given their times when the lift starts (D9).

**Traceability.** Every item has an id, cited in the code and in the tests: `# Implements: P1` in `floor_controller.py`, `# Verifies: P1` in `test_scenarios.py`, `# Verifies: T3` beside the test that exercises `Opening → Open`. The expected logs of `TEST.md` cite the transition that produces each event.

### 3.5 Summary of design decisions

**Table 6. Summary of design decisions and their rationale**

| # | Decision | Rationale | Serves |
| :--- | :--- | :--- | :--- |
| **D1** | The lift controller is implemented by active objects (two floor controllers, one cabin coordinator, two floor hardware, one cabin hardware), each with its own thread and inbox; they share no memory and only exchange messages. | no data races; each component can be understood and reviewed alone | P1 to P8 |
| **D2** | The right to open is the cabin, held by the coordinator, with a FIFO queue of waiting floors; a floor releases it only once closed. | P1 and P2, as long as every floor follows the protocol (3.1.1); first come, first served bounds the wait (P3, P8); no data races | P1, P2, P3, P7, P8 |
| **D3** | Each floor's hardware and the cabin hardware are components of the system, and the users talk only to the floor hardware. | the boundary is what a user does and sees (2.3); real drivers replace the fakes with no other change; faults can be injected at the hardware | P1 to P8 |
| **D4** | Each component decides responses in a function with no I/O, threads or clock; its thread does what was decided. | the decisions can be reviewed against the state machines line by line | all |
| **D5** | Each component keeps one timer, a deadline that its own thread checks; starting a timer replaces the previous one. | no timer thread, and no late timeout from an old timer | P3 to P6 |
| **D6** | Messages with no transition are ignored. | many arrive in normal operation, because of timing (e.g., a press while the door is busy); abnormal ones due to internal errors can be checked in the logs | P1, P3, P5 |
| **D7** | `Fault` is latched, and keeps the cabin. | safety before service: the other floor stays closed until the lift is reset | P1, P2, P7 |
| **D8** | All messages are logged with their time, including internal ones. | the tests can check the whole system, the protocol between components included | all |
| **D9** | The floors' and the coordinator's times are parameters, given when the lift starts; the controller uses only the real clock. | the tests run faster by giving shorter times; the times can be calibrated without changing the code | P3 to P6, P8 |
| **D10** | The arrival timer (`ARRIVAL_TIMEOUT`) belongs to the coordinator, not to the floors. | the coordinator commands the cabin and receives `AtFloor`; the floors only wait for `Granted` or for `Alarm` (E2, T13, T7) | P4, P7 |
| **D11** | A floor in `Fault` keeps the cabin (it does not release it). | safety before service: no door opens while another is stuck; the lift blocks until reset | P1, P2, P7 |
| **D12** | The cabin hardware is a separate active object. | it can be faulted independently (E2), and the boundary between the coordinator (logic) and the cabin (physical) stays clear | P4, P7 |
| **D13** | The cabin door is not modelled separately; it is assumed to open and close together with the landing door of the floor where the cabin is. | keeps the model small (two floors, one cabin, two landing doors), as the problem statement asks; the cabin door cannot be open at a floor where the landing door is not, because of P2 and P7 | P1, P2, P7 |