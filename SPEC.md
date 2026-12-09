# Goods lift between two floors
 
This document specifies the context, requirements and design of a lift controller between two floors, independently of the programming language (in our project we are using Python). A test plan is provided in `TEST.md`. Each item has an id, to facilitate cross reference and traceability (including from code).
 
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
 
### 2.1 Functional requirements
 
This section describes what the goods lift does for its users: the journeys they make (user stories), and the alternative and exception flows that can happen in any of them. They say what happens; section 2.2 says within what limits.
 
**Table 1. Users' journeys**
 
| # | Journey |
| :--- | :--- |
| **J1** | A user calls the lift at floor 0, the cabin is at floor 0, the door opens, the user loads or unloads, the door closes. |
| **J2** | A user calls the lift at floor 1; the cabin is at floor 0, travels to floor 1, the door opens, the user goes through, the door closes. |
| **J3** | A user calls the lift at a floor and, before the door opens, calls again at the same floor; the second press is ignored while the first request is pending, and the request is served once. |
| **J4** | Several users call at the same time, at either floor. The lift serves them by the **current-floor-first policy, then FIFO among the waiting floors**: if the cabin is idle at one of the requested floors, that floor is served immediately (its door opens); every other pending call is queued in arrival order and served once the current holder releases. |
| **J5** | A user calls at one floor while the cabin is busy at the other (serving it, or travelling to it). The call is queued and the user waits; when the cabin is released, the user is served — either immediately, if the cabin is already at the user's floor, or after a trip, if not. |
 
**Table 2. Alternative and exception flows**
 
| # | Flow | What the goods lift does |
| :--- | :--- | :--- |
| **A1** | A user is too slow to go through an open door. | The door closes on its own after `MAX_OPEN`; the user must call again. |
| **A2** | A user calls while the cabin is busy at the other floor (serving it or travelling to it)| The call is **queued** (not ignored) and served in FIFO order after the current holder releases. If the floor already has a pending request, the new press is ignored. |
| **E1** | A landing door gets stuck while opening or closing, because it is broken or because something or someone blocks it. | The lift raises the alarm at that floor, and latches `Fault`: the cabin is kept at that floor (`Release` is never sent), so any queued requests remain unserved and the other floor stays closed until reset. |
| **E2** | The cabin gets stuck while travelling (the motor does not move it). | After `ARRIVAL_TIMEOUT`, the lift raises the alarm at the floor that requested it and at every floor queued, and latches `Fault`: the pending request stays pending, and the other floor stays closed until reset. Any queued requests are **discarded**, once their floors have been told. |
| **E3** | A floor is already waiting (its request is in the queue), and its `Button` is pressed again. | The new press is ignored: one pending request per floor. |
 
### 2.2 Non-functional requirements: temporal properties
 
This section describes how well, and within what limits, the goods lift must do what section 2.1 says: safety, timeliness and robustness, with the times they require.
 
**Table 3. Temporal properties**
 
| # | Kind | Property | Hazard if violated |
| :--- | :--- | :--- | :--- |
| **P1** | safety | A landing door opens (`Motor(Open)` and `FullyOpen`) only when the cabin is at that floor and stopped. | a user falls into the lift shaft (severe) |
| **P2** | safety | At most one landing door is open, partially or fully, at any time. | two open doors, so the shaft is open at both ends (severe) |
| **P3** | bounded response | A `Call(f)` is served (cabin at `f`, door `FullyOpen`, `Light(Green)`) within `CALL_RESPONSE_LIMIT = 35s`, under the assumptions in Table 3b. | a user waits for ever (medium) |
| **P4** | robustness | Assuming a working cabin travels in about `TRAVEL = 3s`, a movement not confirmed by the position sensor within `ARRIVAL_TIMEOUT = 20s` raises the alarm at that moment, and only then (E2). | a stuck cabin blocks the lift with no warning, or false alarms stop it for nothing (medium) |
| **P5** | robustness | Assuming a working door opens or closes in about `DOOR_TIME = 1s`, a movement not confirmed by its sensor within `DOOR_TIMEOUT = 2s` raises the alarm at that moment, and only then (E1). | a stuck door blocks the lift with no warning, or false alarms stop it for nothing (medium) |
| **P6**  | bounded response | Once fully open, a door starts closing within `MAX_OPEN = 30s` of opening (as soon as a user goes through, `Passed`, or when `MAX_OPEN` elapses, A1). | the cabin is not released while the door is open, so the other floor waits (low) |
| **P7**  | safety (timing) | Once fully open, a door does **not** start closing **before** a user has gone through (`Passed`) **or** `MAX_OPEN = 30s` has elapsed since it opened, whichever happens first. | a door that closes early shuts a slow user out (low) |
| **P8** | safety | The cabin is at exactly one floor at any time (never in two). | an inconsistent state, with wrong decisions (medium) |
| **P9** | bounded response | After `Release(f)`, the coordinator reacts to the **next request in FIFO order among the waiting floors** (it sends `MoveTo` towards it, or `Granted` if the cabin is already there) within `GRANT_LIMIT = 3s`, unless the queue is empty. | the cabin stays idle while a request is pending, so a waiting user is not served (medium) |
| **P10** | safety | After `Fault` is latched (E1 or E2), no `Motor(Open)` is sent by any floor until the lift is reset (reset is out of scope). | an opening with the shaft inconsistent (severe) |
| **P11** | safety | `MoveTo(f)` is sent by the coordinator only when no floor holds the cabin with its door open or partially open. | the cabin moves with a door open, leaving the shaft open (severe) |
 
All are **temporal properties**: statements about the valid traces of events over time (checkable on the event logs). P1, P2, P8, P10 and P11 are **safety properties**: nothing bad ever happens. P3, P4, P5, P6, P7 and P9 are **real-time properties**: something good happens within a time limit (bounded liveness), and, for P4, P5 and P7, not before its time either (safety). The protocol between the components that makes P1, P2, P10 and P11 hold is part of the design (section 3.1.1).
 
**Table 3a. Every journey, its safety and its bounded response**
 
| Journey | Safety (must never happen) | Bounded response (must happen within T) |
| :--- | :--- | :--- |
| **J1** | P1, P2, P8, P11 | P3 (`CALL_RESPONSE_LIMIT`), P6 (`MAX_OPEN`), P7 (`MAX_OPEN`) |
| **J2** | P1, P2, P8, P11 | P3 (`CALL_RESPONSE_LIMIT`), P4 (`ARRIVAL_TIMEOUT`), P6 (`MAX_OPEN`), P7 (`MAX_OPEN`) |
| **J3** | P1, P2, P8, P11 | P3 (`CALL_RESPONSE_LIMIT`) (the single request is served) |
| **J4** | P1, P2, P8, P11 | P3 (`CALL_RESPONSE_LIMIT`), P6 (`MAX_OPEN`), P7 (`MAX_OPEN`), P9 (`GRANT_LIMIT`) |
| **J5** | P1, P2, P8, P11 | P3 (`CALL_RESPONSE_LIMIT`), P6 (`MAX_OPEN`), P7 (`MAX_OPEN`), P9 (`GRANT_LIMIT`) |
 
> J4 and J5 share the same properties because they are the same protocol seen from two angles: J4 is the **multi-request** case (several users at once), J5 is the **single-request while busy** case (one user waits). Both are bounded by P3 (the call is served) and P9 (the coordinator reacts to the release); both require P6/P7 (the door closes correctly). The difference is only in the **policy** (D14), not in the properties.
 
**Table 3b. Assumptions for P3 (`CALL_RESPONSE_LIMIT = 35 s`)**
 
| # | Assumption |
|---|---|
| a | The other floor's door, if open when the call arrives, is closed within `MAX_OPEN + DOOR_TIME` = 31s. |
| b | A working cabin travels in about `TRAVEL` = 3s. |
| c | A working door opens in about `DOOR_TIME` = 1s. |
| d | No alarm comes first (E1, E2). |
| e | The cabin is not in `Fault`. |
| f | At most one pending request per floor (E3), so at most one other floor can hold the cabin ahead of this call. |
| g | The cabin is not travelling to the other floor when the call arrives; otherwise the trip there is added (worst case 3 + 35 = 38 s, not covered by P3). |
| h | The other floor's door is not still opening when the call arrives; otherwise up to `DOOR_TIME` = 1 s is added (worst case 1 + 35 = 36 s, not covered by P3). |
 
Worst case: 30 (open) + 1 (close) + 3 (travel) + 1 (open) = 35 s.
 
### 2.3 Main journey, as the user sees it
 
```mermaid
sequenceDiagram
    actor U as user
    participant F0 as floor 0
    participant F1 as floor 1
    U->>F0: Press
    Note over F0: opens (within CALL_RESPONSE_LIMIT = 35s, P3)
    F0->>U: Green
    Note over U,F0: the door stays open until the user passes, or MAX_OPEN = 30s elapses (P6, P7)
    U->>F0: Pass
    F0->>U: Red
    Note over F0: closes
    U->>F1: Press
    Note over F0,F1: floor 1 opens only once floor 0 is closed and the cabin is there (P1, P2, P11)
    F1->>U: Green
    U->>F1: Pass
    F1->>U: Red
    Note over F1: closes
```
> **Figure 1.** UML sequence diagram showing the main journey, J1, as the user sees it: the interactions between the user and the lift, with the properties and times of section 2.2. A user who does not go through within `MAX_OPEN` = 30 s finds the door closing (A1, P6, P7), and must press again. Section 3.2 adds the interactions inside the lift. The other journeys use the same four messages (`Press`, `Pass`, `Green`, `Red`).
 
### 2.4 Constraints, assumptions and exclusions
 
**Constraints, on the solution:**
- Each component runs on its own thread, and they share nothing but bounded message queues and the run context: the event log, the clock and the stop flag (section 3.4).
- The hardware is faked by threads, behind the same queues that drivers for real devices would use.
- The code uses only the standard library of its language, and a test framework.
 
**Assumptions:**
- Nobody can go through a door that is not fully open. In practice, a person could go through a partially open door.
- A **cabin door** opens and closes together with the landing door of the floor where the cabin is; it is not modelled.
- The passage sensor works; if it fails, the door closes on `MAX_OPEN`.
- The call buttons work; a stuck button is treated as repeated presses, ignored while a request is pending (E3).
- The other floor's users behave: if a door is open at the other floor, its user either goes through within `MAX_OPEN` or does not, but the door always closes within `MAX_OPEN`. This assumption is what makes `CALL_RESPONSE_LIMIT = 35s` hold.
- The cabin hardware works, unless a fault is injected (E2); when it works, it travels in about `TRAVEL`.
- The door hardware works, unless a fault is injected (E1); when it works, it opens or closes in about `DOOR_TIME`.
- The doors open and close within `DOOR_TIME` = 1 s, so the `DOOR_TIMEOUT` alarm of P5 does not fire in normal operation.
 
**Exclusions:**
- More than two floors — only 0 and 1.
- Weight of the load, overload, weight sensors — out of scope.
- A **separate cabin door** with its own motor and sensors — assumed solidary with the landing door. A real lift would model it separately, to catch a cabin door stuck independently of the landing door; this is left out, to keep the model small and the tests thorough.
- An emergency stop — not modelled.
- Resetting the lift after an alarm — not modelled (the `Fault` is memorized).
- Cancelling a request after pressing — not modelled.
- Several users at the same floor at the same time — modelled as one request per floor: a floor that already has a pending request ignores new `Buttons` (E3).
- Reopening a closing door on obstruction — not modelled; this needs an obstruction sensor, which is out of scope.
- Direct communication between floors — only through the coordinator.
 
## 3. Design
 
### 3.1 Structure
 
The system structure at runtime is described by a communication diagram (Figure 2): each box is an active object (`name : Class`) with its own thread and inbox, sharing no memory with the others (D1); each line is a link between two objects, labelled with the messages that the link carries, with their direction ($\downarrow$ from the upper object to the lower one, $\uparrow$ the other way). A line is not a queue: each object has a single inbox, one bounded queue that receives the messages of all its links, in the order they arrive, so its thread waits in one place only. The dashed object is the environment: the users, played by the tests, on the test's thread. The messages are not numbered: their order is in the sequence diagram of section 3.2, which has the same objects, and in the state machines of section 3.3.
 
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
    fc0 ---|"Request, Release ↓\n↑ Granted, FaultNotice"| cc
    fc1 ---|"Request, Release ↓\n↑ Granted, FaultNotice"| cc
    cc ---|"MoveTo ↓\n↑ AtFloor"| ch
    classDef env stroke-dasharray: 5 5
    class user env
```
> **Figure 2.** UML communication diagram (adapted) showing the active objects in the system at runtime and the message types exchanged between them, as well as with the users. The link cabin coordinator → floor controller carries FaultNotice as well, because on E2 the coordinator notifies the floor that requested the cabin and every floor queued (T13), and each enters Fault.
 
**Table 4. Messages**
 
| # | Message | From → to | Meaning | In the log |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `Press` | user → floor hardware | the user presses the floor's call button | not logged |
| 2 | `Pass` | user → floor hardware | the user tries to go through; it happens only if the door is fully open | not logged |
| 3 | `Green`, `Red` | floor hardware → user | the floor's light turns green or red | not logged |
| 4 | `Alarm` | floor hardware → user | the floor's siren sounds (on `Fault`) | not logged |
| 5 | `Button` | floor hardware → floor controller | a press, passed on | `In(F0, Button)` |
| 6 | `FullyOpen`, `Closed` | floor hardware → floor controller | the door's sensors: fully open; closed | `In(F0, FullyOpen)`, `In(F0, Closed)` |
| 7 | `Passed` | floor hardware → floor controller | the passage sensor: someone went through | `In(F0, Passed)` |
| 8 | `Motor(Open)`, `Motor(Close)` | floor controller → floor hardware | start moving the door | `Out(F0, Motor(Open))` |
| 9 | `Light(Green)`, `Light(Red)` | floor controller → floor hardware | set the floor's light | `Out(F0, Light(Green))` |
| 10 | `Alarm` | floor controller → floor hardware | sound the siren | `Out(F0, Alarm)` |
| 11 | `Request`, `Release` | floor controller → cabin coordinator | ask for the cabin; give it back | `Out(F0, Request)`, `Out(F0, Release)` |
| 12 | `Granted` | cabin coordinator → floor controller | the floor now holds the cabin | `LockOut(Granted(F0))` |
| 13 | `FaultNotice` | cabin coordinator → floor controller | on E2, tell the floor that requested the cabin, and every floor queued, that the cabin is stuck (T13); each floor latches `Fault` (T7) | `LockOut(FaultNotice(F0))` |
| 14 | `MoveTo(f)` | cabin coordinator → cabin hardware | move the cabin to floor `f` | `LockOut(MoveTo(1))` |
| 15 | `AtFloor(f)` | cabin hardware → cabin coordinator | the cabin reached `f` | `LockIn(AtFloor(1))` |
| 16 | `StartTimer(ms)`, `StopTimer` | floor controller / coordinator → itself | set its timer to `ms` from now, replacing any running one; stop it | floor: `Out(F0, StartTimer(2000))`, `Out(F0, StopTimer)`; coordinator: `LockOut(StartTimer(20000))`, `LockOut(StopTimer)` |
| 17 | `Timeout` | the component's timer → the component | the timer has run out | floor: `In(F0, Timeout)`; coordinator: `LockIn(Timeout)` |
 
The two floor controllers and the cabin coordinator make the controller. The **shared resource** is the cabin, held by the coordinator, with a FIFO queue of the floors waiting for it (D2). With each floor's hardware and the cabin hardware, they make up the system; only the users are outside it, and they talk only to the hardware, as in section 2.3: they press the button and go through, and see the light. The hardware passes a press on to its controller as `Button`.
 
The floors and the coordinator use the cabin through a protocol, in section 3.1.1. This protocol is what makes P1, P2, P10 and P11 hold; the main scenario (section 3.2) and the state machines (section 3.3) specify it in full, and the tests check that the implementation follows it (`TEST.md`, criterion 3).
 
Each floor's hardware and the cabin hardware are part of the system (D3). Here they are fakes: one thread per floor and one for the cabin, standing for both the driver and the physical device. Real drivers would replace them behind the same channels, and nothing else would change.
 
#### 3.1.1 The cabin protocol: request, grant, release
 
The cabin is granted to one floor at a time. The protocol has three messages and a **FIFO queue of the floors waiting**, maintained in **every non-Fault state** — not only in `Idle` — so that a request that arrives while the cabin is being served is not lost. The policy is **current-floor-first, then FIFO**:
 
- `Request(f)`: a floor controller asks the coordinator for the cabin, when its call button is pressed and it is not already waiting.
- `Granted(f)`: the coordinator grants the cabin to floor `f`, either because it is already there (`Idle(f)` and `Request(f)`) or because it has travelled there and arrived (`AtFloor(f)`).
- `Release(f)`: the floor controller gives the cabin back, once and only once its landing door is confirmed closed (`Closed`). The coordinator then serves the next floor in the FIFO queue, if any (`MoveTo(h)` and a travel: with two floors, the next waiting floor is always the other one), or becomes free at `f` (`Idle(f)` when the queue is empty).
 
> A `Request` is ignored **if `f` is the holder, the destination of the current movement (`Moving(f)`), or already in the queue**; a `Release` from a floor that is not the holder is ignored. **In `Fault`, a `Request` is ignored and the coordinator re-sends `FaultNotice(f)`.**
 
**Current-floor-first, then FIFO:**
 
- When the cabin is `Idle(f)` and `Request(f)` arrives, it is served **immediately** — this is the "priority to the current floor".
- When `Request(g)` with `g ≠ f` arrives at `Idle(f)`, the coordinator starts moving to `g` (**state `Moving(g)`; `g` is the destination, not in the queue**); any further `Request(h)` during the trip is **enqueued**, not ignored.
- When the cabin is `Serving(f)` and `Request(g)` arrives, `g` is **enqueued**, not ignored.
- When `Release(f)` arrives, the coordinator pops the queue: if it is empty, it goes to `Idle(f)`; if not, it serves the first waiting floor.
 
> The net effect is: **the floor where the cabin is idle is served first; every other pending call is served in arrival order**.
 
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
    Note left of U: t = 0ms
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
    Note left of U: t ≈ 2 500ms (while floor 0 is closing)
    U->>H1: Press
    H1->>F1: Button
    F1->>CC: Request(1)
    Note over CC: F0 holds the cabin: F1 is QUEUED
    H0->>F0: Closed
    F0->>F0: StopTimer
    F0->>CC: Release(0)
    CC->>CH: MoveTo(1)
    CC->>CC: StartTimer(ARRIVAL_TIMEOUT)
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
 
> **Figure 3.** UML sequence diagram showing the main scenario, S1, with the interactions inside the lift: the floors' hardware and controllers, the cabin coordinator and the cabin hardware. The user presses floor 1 while floor 0 is still closing, so floor 1 waits for the cabin, which floor 0 releases once it is closed; the cabin then travels to floor 1. The Request(1) is queued, and the Release(0) triggers a MoveTo(1). The expected log of S1 is copied from this diagram (TEST.md, section 3.3).
 
Presses, motor and light commands, and sensor events go between a floor and its hardware; timers are self-messages, since each component keeps its own (D5). Every arrow answers one received before it: the user goes through because the light turned green, and the door closes because the user went through. A note `t = ...` beside a press gives its time.
 
### 3.3 State machines
 
The state machines describe how each relevant component behaves. In the code, each is a decision function: given the state and a message, it returns the next state and what to do, with no I/O, threads or clock; the component's thread does what was decided (D4). The code can then be reviewed against the diagram, transition by transition.
 
#### M1: Floor controller
 
```mermaid
stateDiagram
    direction LR
    state FloorController {
        [*] --> Idle
        Idle --> Waiting: T1 Button / Request
        Waiting --> Opening: T2 Granted / Motor(Open), StartTimer(DOOR_TIMEOUT)
        Opening --> Open: T3 FullyOpen / Light(Green), StartTimer(MAX_OPEN)
        Open --> Closing: T4 Passed / Light(Red), Motor(Close), StartTimer(DOOR_TIMEOUT)
        Open --> Closing: T5 Timeout / Light(Red), Motor(Close), StartTimer(DOOR_TIMEOUT)
        Closing --> Idle: T6 Closed / StopTimer, Release
        Waiting --> Fault: T7 FaultNotice / Alarm
        Opening --> Fault: T8 Timeout / Alarm
        Closing --> Fault: T9 Timeout / Alarm
    }
```
> **Figure 4.** UML state machine diagram M1, of a floor controller: its 9 transitions, T1 to T9, each labelled with its id, then event / actions. Every other event is ignored (D6), and `Fault` is latched (D7).
 
`Fault` is latched (D7). All other messages with no transition are ignored (D6). In particular, a press while the door is opening, open or closing is ignored, for simplicity: a user who arrives while the door is closing must press again once it is closed. A press while `Waiting` is also ignored, because the floor already has a pending `Request` in the coordinator's queue (E3). The arrival timer (`ARRIVAL_TIMEOUT`) belongs to the coordinator (D10), not to the floor: on E2 the coordinator sends `FaultNotice`, and the floor enters `Fault` and sounds the siren.
 
#### M2: Cabin coordinator
 
```mermaid
stateDiagram
    direction LR
    state CabinCoordinator {
        state next <<choice>>
        [*] --> Idle(0)
        Idle(f) --> Serving(f): T10 Request(f) / Granted(f)
        Idle(f) --> Moving(g): T11 Request(g) [g ≠ f] / MoveTo(g), StartTimer(ARRIVAL_TIMEOUT)
        Serving(f) --> next: Release(f)
        Moving(g) --> Serving(g): T12 AtFloor(g) / StopTimer, Granted(g)
        Moving(g) --> Fault: T13 Timeout / FaultNotice(g), FaultNotice(h) for each h in queue
        next --> Idle(f): T14 [queue empty]
        next --> Moving(h): T15 [queue not empty] / MoveTo(h), dequeue(h), StartTimer(ARRIVAL_TIMEOUT)
        Fault --> Fault: T16 Request(d) / FaultNotice(d)
        Serving(f) --> Serving(f): T20 Request(g) [g ≠ f, g ∉ queue] / enqueue(g)
        Moving(g) --> Moving(g): T21 Request(h) [h ≠ g, h ∉ queue] / enqueue(h)
    }
```
> **Figure 5.** UML state machine diagram M2, of the cabin coordinator: the cabin is free at a floor, or serving, or moving, or in fault. A release, `Release(f)` from the holder, has no id of its own: it goes through a choice, on whether a floor is waiting, and takes T14 or T15. In `Fault` it keeps raising the alarm on every new request (T16) and ignores releases.
 
**Variables:** `holder`, the floor that has the cabin (in the code it is part of the state, `Serving(floor)`), and `queue`, the waiting floors in FIFO order, empty when `Idle`. A `Request` from the holder or from a floor already in the queue, and a `Release` from a floor that is not the holder, are ignored (D6). Correct floors never send these (a floor asks again only after releasing), but the coordinator does not rely on it: a floor queued twice would be granted the cabin again without asking, ignore it, and keep it for ever.
 
 
#### M3: Cabin hardware (fake)
 
```mermaid
stateDiagram
    direction LR
    state CabinHardware {
        [*] --> At(0)
        At(f) --> MovingTo(g): T17 MoveTo(g) [g ≠ f] / StartTimer(TRAVEL)
        MovingTo(g) --> At(g): T18 Timeout / AtFloor(g)
        MovingTo(g) --> Fault: T19 Fault injected / (stuck, no AtFloor)
    }
```
> **Figure 6.** UML state machine diagram M3, of the cabin hardware (fake): the cabin is at a floor, or moving, or stuck (a fault injected by the scenario).
 
### 3.4 Implementation modules and dependencies
 
Each implementation module is a module in Python (a file), with the same name (`floor_controller.py`, `cabin_coordinator.py`, `floor_hardware.py`, `cabin_hardware.py`, `run_context.py`, `messages.py`, `goods_lift.py`); so are the functions (`on_input`). 
 
A dashed arrow means "uses". These are the modules of the system; the test driver, which uses `GoodsLift` from outside, is in `TEST.md`, section 3.1.
 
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
 
> **Figure 7.** UML-style dependency diagram of the modules of the system (files in Python): a dashed arrow means "uses". Every module in the box uses `Messages`, the vocabulary they share.
 
 
**Table 5. Implementation modules**
 
| Module | Responsibility | Exposes |
| :--- | :--- | :--- |
| `GoodsLift` | starts the system: creates the queues between the six components, starts their threads, and stops them; knows nothing of the users. The queues are the components' only link: bounded and blocking, and safe for many threads (`queue.Queue(maxsize=QUEUE)`) | `start(timing, hardware_config, context)`; its inputs and outputs for the users, the floors' hardware inboxes (`Press`, `Pass`) and the lights and sirens; `stop()` |
| `FloorController` | one floor's controller: the state machine of section 3.3 and its own timer (D5); its state belongs to its thread | the required times `MAX_OPEN`, `DOOR_TIMEOUT`, `CALL_RESPONSE_LIMIT`; `Timing`, with `Timing.SPEC` (D9); `State`; the decision function `on_input` (D4); `run`, the floor's thread |
| `CabinCoordinator` | the cabin and the FIFO queue of waiting floors (D2); its state belongs to its thread | `State`; the decision function `on_input`; `ARRIVAL_TIMEOUT`, `GRANT_LIMIT`, `run`, its thread |
| `FloorHardware` | fake driver of one floor's call button, motor, sensors, light, siren and passage sensor; passes a press on as `Button`; makes a door stuck when the scenario says so (D3) | `DOOR_TIME`; `Fault`; `Config` (door and fault); `run`, its thread |
| `CabinHardware` | fake driver of the cabin's motor and position sensors; makes the cabin stuck when the scenario says so (D3) | `TRAVEL`; `Fault`; `Config`; `run`, its thread |
| `RunContext` | what the threads of one run share, and helpers for queues and threads. The event log is under a lock (`threading.Lock`), with the time read inside it, so the log is in time order; the clock's start never changes; the stop flag is a `threading.Event`, set by `GoodsLift.stop` and read by every thread at least every `POLL` | `now`, `log`, `stop`, `stopped`, `run` (the finished log); `send`; `POLL`, `QUEUE`; `queue`, `receive`, `join` |
| `Messages` | the shared vocabulary: every message of section 3.1, and the log entry; immutable data, with no behaviour; depends on nothing | `Floor`, `Motion`, `Light`; the messages `FloorIn`, `FloorOut`, `HardwareIn`, `LockIn`, `LockOut` (`Granted`, **`FaultNotice`**), `Signal`; the log entry `Entry` |
 
Apart from the queues and the `RunContext`, nothing is shared between threads (D1). Each component's `run` is its thread, started by `GoodsLift.start` and ended by `GoodsLift.stop`. Every message, internal ones included, is logged with its time in the `RunContext` (D8), and the floors and the coordinator are given their times when the lift starts (D9).
 
### 3.5 Summary of design decisions
 
**Table 6. Summary of design decisions and their rationale**
 
| # | Decision | Rationale | Serves |
| :--- | :--- | :--- | :--- |
| **D1** | The lift controller is implemented by active objects (two floor controllers, one cabin coordinator, two floor hardware, one cabin hardware), each with its own thread and inbox; they share no memory and only exchange messages. | no data races; each component can be understood and reviewed alone | P1 to P11 |
| **D2** | The right to open is the cabin, held by the coordinator, with a FIFO queue of waiting floors that is **maintained in every non-Fault state** (not only `Idle`); a floor releases it only once closed. The policy is **current-floor-first, then FIFO**: if the cabin is idle at a requested floor, that floor is served immediately; every other request is enqueued and served in arrival order after the holder releases. | P1 and P2, as long as every floor follows the protocol (3.1.1); no request is lost when several users press at the same time (J4, J5); first come, first served among the waiting floors bounds the wait (P3, P9); no data races | P1, P2, P3, P8, P9, P11 |
| **D3** | Each floor's hardware and the cabin hardware are components of the system, and the users talk only to the floor hardware. | the boundary is what a user does and sees (2.3); real drivers replace the fakes with no other change; faults can be injected at the hardware | P1 to P11 |
| **D4** | Each component decides responses in a function with no I/O, threads or clock; its thread does what was decided. | the decisions can be reviewed against the state machines line by line | all |
| **D5** | Each component keeps one timer, a deadline that its own thread checks; starting a timer replaces the previous one. | no timer thread, and no late timeout from an old timer | P3 to P7 |
| **D6** | Messages with no transition are ignored, **except** `Request` in `Serving` and `Moving`, which are enqueued; a `Request` from the holder or from a floor already in the queue is ignored (no duplicate); a `Release` from a floor that is not the holder is ignored. | many events arrive in normal operation, because of timing (e.g., a press while the door is busy); abnormal ones due to internal errors can be checked in the logs; the queue must not lose concurrent requests | P1, P3, P5, P9 |
| **D7** | `Fault` is latched, and keeps the cabin if the floor held it. | safety before service: the other floor stays closed until the lift is reset | P1, P2, P8, P10 |
| **D8** | All messages are logged with their time, including internal ones. | the tests can check the whole system, the protocol between components included | all |
| **D9** | The floors' and the coordinator's times are parameters, given when the lift starts; the controller uses only the real clock. | the tests run faster by giving shorter times; the times can be calibrated without changing the code | P3 to P7, P9 |
| **D10** | The arrival timer (`ARRIVAL_TIMEOUT`) belongs to the coordinator, not to the floors. | the coordinator commands the cabin and receives `AtFloor`; the floors only wait for `Granted` or for **`FaultNotice`** (E2) | P4, P8 |
| **D11** | A floor in `Fault` keeps the cabin **only if it held it when it entered `Fault`** (i.e., it was in `Opening`, `Open` or `Closing`). A floor that was `Waiting` when it entered `Fault` (E2) does not hold the cabin; the coordinator keeps it wherever it is. | safety before service: no door opens while another is stuck; the lift blocks until reset; but a waiting floor does not "hold" what it never had | P1, P2, P8, P10 |
| **D12** | The cabin hardware is a separate active object. | it can be faulted independently (E2), and the boundary between the coordinator (logic) and the cabin (physical) stays clear | P4, P8 |
| **D13** | The cabin door is not modelled separately; it is assumed to open and close together with the landing door of the floor where the cabin is. | keeps the model small (two floors, one cabin, two landing doors), as the problem statement asks; the cabin door cannot be open at a floor where the landing door is not, because of P2 and P8 | P1, P2, P8 |
| **D14** | **Policy: current-floor-first, then FIFO.** If the cabin is `Idle(f)` and `Request(f)` arrives, grant immediately; any other `Request` is served by moving to it (`Moving(g)`, `g` not in the queue); later requests are enqueued and served in arrival order after `Release`. | matches J4 and J5; matches what a real lift does; no request lost; the wait is bounded (P3, P9) | J4, J5, P3, P9 |
| **D15** | **On `Fault`, the coordinator notifies every floor in the queue, in FIFO order after the destination, and then discards the queue.** Any pending request is lost; a new `Request` only re-sends **`FaultNotice`**. | the lift is broken and the reset is out of scope (Exclusions); keeping a queue that will never be served is misleading; the alarm is the only correct response. A queued floor must be told: it is `Waiting`, where it ignores its button (E3), so it would never ask again, and its users would wait with no alarm (found in S7's review; S9) | P4, P10 |
| **D16** | `GRANT_LIMIT = 3s`, not 1s, because Python threads take turns and `queue.Queue` with `POLL` adds latency; the tests scale it down (D9). | the property must hold in CI, not only on the developer's machine; a 1s limit is fragile in Python | P9 |
| **D17** | The race scenario (**J4**) is run several times, or with a deterministic arrival order injected, and the test accepts one of the two expected logs (one per arrival order). | the outcome of a race is not deterministic; both outcomes are correct under D14, and the test must say so, not pick one arbitrarily; this is the "multiple runs when multiple outcomes are possible" the assignment asks for | J4, P3, P9 |
