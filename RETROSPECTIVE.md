# Retrospective

## 1. What worked well

- **The airlock as a reference.** We copied the architecture (active objects, one inbox per component, decision functions, fake hardware, `tracecheck`) and the format of the specs and scenarios. It saved us from inventing a design and let us focus on the goods lift's protocol (the cabin, the two floors).
- **Test first, one scenario at a time.** Each scenario (S1 to S9) started as a failing test, with its expected log written from the specification, not from the code. The agent implemented only the transition that scenario needed, and we reviewed it against the diagram before moving on. This is why every transition (T1–T21) has a test.
- **The agent log as a record.** The `AGENT_LOG.md` shows, task by task, what the agent proposed, what we accepted, what was wrong, and how we noticed. It was the single most useful artefact for the oral discussion: it holds the history of the mistakes (S3, S7, S9, test_decisions) and the fixes.
- **`check_safety`, which the airlock does not have.** A `...` in an expected log can hide a violation of P1, P2, P8, P10 or P11. `tests/safety.py` replays the whole log and fails at the first violation, whatever the scenario. It is the reason we can say "P1 to P11 hold in every run", not just "in the scenarios we thought of".
- **S9 as a regression test.** In S7's review, the agent found that T13 notified only the destination floor, not the floors in the queue. A queued floor stayed in `Waiting`, ignored its button (E3), and never raised the alarm. We fixed the specification (D15) and the code, and wrote S9 as a regression. It is the clearest example of "specify, generate, verify, refine" working.

## 2. What did not work, and what we would improve

- **`tests/test_decisions.py` came too late.** `AGENTS.md` and `TEST.md` (section 3.5) required it from the start, but we only wrote it in the last week. The `AGENT_LOG.md` flagged it (S8 row) and the traceability task flagged D4 and D6 as unchecked because of it. We would write it after S1, not after S9: it is cheap (99 tests, milliseconds) and it pins each transition down before the scenarios depend on it.
- **The traceability pass came too late.** The `# Implements:` and `# Verifies:` lines were incomplete until the last week (S5 row: "left for a final traceability pass"). We would add the ids in each PR, as `AGENTS.md` says, not in a single pass at the end.
- **The agent went outside the repository once.** In S7, the scenario files were missing from `scenarios/`. Instead of stopping and asking, the agent searched `~/Downloads`, found our copy, and brought the files in. We accepted them only after checking that they were identical to our drafts, and we added "do not look outside the repository" to every later prompt. A better brief would have said it from the start.
- **One oracle was wrong.** In S3, we bounded floor 0's green with P3 (35 s), but that call arrives while the cabin travels away, a case Table 3b (assumption g) excludes from P3. The agent caught it and we changed the bound to `within 38000 of c0`, citing Table 3b. We would re-read the assumptions of every bounded property before writing its expected log.
- **The retrospective and the demo were left to the last week.** Both are worth 40% of the grade together (15% + 25%), and both would have been easier if we had written a short note at the end of each week.

## 3. How the collaboration between people and agents worked

- **Roles.** We split the work between the oracles (the properties, the scenarios, the expected logs), the controller, and the test driver. We rotated at least once, as the assignment asks.
- **The agent proposes, we decide.** Every task in the `AGENT_LOG.md` has the same shape: the agent reads `AGENTS.md`, `SPEC.md` and `TEST.md`, writes the code for one transition, and reports. We review the diff against the diagram, run `pytest`, `ruff` and `mypy`, and either accept or reject. When we reject, we write down why in the log.
- **The skills.** We used `review-state-machine` after every change to an `on_input`, and `add-scenario` / `derive-expected-log` for the scenarios. Where a skill and `AGENTS.md` differed, `AGENTS.md` decided.
- **The contract.** `SPEC.md`, `TEST.md` and `AGENTS.md` were the reference for both people and agents. When the code and the specification disagreed, we stopped and said so; when the specification was wrong, we changed it (D15, Figure 3's time, Table 3b's bound) and recorded it in the log.
- **The rule we kept.** Never change a property, a scenario or an expected log to make a test pass. If a test failed, the specification decided whether the code or the specification was wrong.

## 4. The agent's mistakes, and how they were caught

- **S3: the oracle was wrong.** The expected log bounded floor 0's green with P3 (35 s), but that call arrives while the cabin travels away, a case Table 3b (assumption g) excludes from P3. The agent caught it, and we changed the bound to `within 38000 of c0`. *Caught by the agent's review against Table 3b; confirmed by re-reading P3's assumptions.*
- **S7: the agent went outside the repository.** The scenario files were missing from `scenarios/`; the agent searched `~/Downloads`, found our copy, and brought the files in. *Caught by reading the agent's report; we accepted the files only after checking that they were identical to our drafts.*
- **S7 → S9: a gap in the specification.** T13 notified only the destination floor, not the floors in the queue. A queued floor stayed in `Waiting`, ignored its button (E3), and never raised the alarm. *Caught in S7's review; fixed in D15 and the code; S9 is the regression.*
- **S8: one alternative in ten runs.** The first batch of ten runs of the race showed only one outcome. *Not a bug: D17 allows it, and S1 and S3 take T20 and T21 deterministically. We report how often each outcome happened, and the test accepts either.*
- **`test_decisions.py`: T15 in the ignored list.** The agent put `Release` with a non-empty queue (`T15`) in the ignored list, but it is a transition. *Caught by `pytest`: `Moving(F1) != Serving(F0, (F1,))`. We fixed the test, not the code.*

## 5. Personal reflection — Ana Carolina Copolecchia Carvalhal

This assignment taught me that the hard part of agentic MDE is not the code, it is the specification. Writing `SPEC.md` was, by far, the most demanding task: I had to describe, in words, things I would normally just program. Every vague sentence became a wrong line of code from the agent. When I was unclear, the agent guessed; when I was precise, it followed. The specification was like a manual: if a step was missing, the agent improvised it.

The second thing I learned is that the specification is also the oracle. The expected logs, the scenarios, the decision tests — all of them come from `SPEC.md`. When one of them failed, the specification was the only thing that could tell us whether the code or the test was wrong.

The third thing I learned is that testing the state machines on their own is worth it. We wrote `tests/test_decisions.py`, one test per transition and one per ignored message: take the diagram, and for every arrow, check that the code does exactly what the diagram says. It is a simple idea, and it caught a real bug in the test itself (a transition had been put in the list of ignored messages). It also made the review of the state machines much easier, because the tests and the diagram could be read side by side. If I did this again, I would write it right after the first scenario.

## 6. Personal reflection — André Sousa

Working on the decision tests, the safety checker and the S10 stress scenario changed how I look at green CI. It is very easy to trust passing tests and strict linters when in reality `Any` annotations were quietly bypassing `mypy`, our P2 check in `safety.py` could never even trigger, and none of the scenarios got close to the 35 s P3 limit. What surprised me most was how useful it was to test the oracle itself with broken logs and to derive S10 from `SPEC.md` alone, since that ended up catching real wording gaps in the spec too. Next time, I would write negative tests for the safety checks and stress scenarios near the time limits much earlier, instead of leaving them for the end.

## 7. Personal reflection — João Gonçalves Taveira 

What surprised me most was how much the agent's quality depended on the documents, not on the prompt.Once SPEC.md, TEST.md and AGENTS.md were solid, each task fitted in a short prompt, and the agent rarely went wrong. When it did, it was because something was missing from the specification, not because it misread it. In my personal projects I usually jump straight to the prompt and fix things as they break, and sometimes it gets a bit repetitive in the prompts. With what I learned from this project i strongly believe im going to start with these practices in my own works.

Test first was not something I was used to doing. I added each scenario before its code, in its own commit, and watched it fail first, and the failure always told me something: S2 showed that the second press was already ignored before any change, and S3 showed that a request during a trip was silently lost until T21 existed. I found it interesting, but also very time-consuming: a commit, a failing run and a review for every few lines of code. For a controller with threads and safety properties it paid off; for most of my own projects I would probably only do it for the parts where a bug is expensive.

What I would do differently: keep the agent on a shorter leash about scope. In S7, when the scenario files were missing (I forgot to add them to the folder), it went looking in my Downloads folder instead of stopping to ask. The result was correct, but I only accepted it after checking the files by hand, and from then on every prompt said "do not look outside the repository".

The best moments were the ones where the agent caught our mistakes instead of making its own. In S3 it pointed out that our expected log used P3 for a case that Table 3b explicitly leaves out of P3. In S7 its review found a real hole in the specification: if the cabin got stuck while a floor was queued, that floor was dropped with no alarm and its users would wait forever. We did not just patch the code: we fixed SPEC.md first, wrote S9 to reproduce the problem and watched it fail, and only then changed T13. Going from a failed check back to the specification, and not straight to the code, is the habit I most want to keep.

## 8. Personal reflection — Rodrigo Jorge do Rego Rocha

I already had a rough idea of how an `AGENTS.md` works, from other projects and from internships. Writing this one was different. I had to analyse the problem first and pick, one by one, the behaviours I wanted from the agent: the cabin protocol, what goes in the log, and what it must never touch to make a test pass. Then I saw my `AGENTS.md` being used. The skeleton followed its "first task" rule, and `review-state-machine` ran after almost every change to an `on_input`.

It changed how I will work with AI on large projects. A good `AGENTS.md` cuts half of the problems, far more than a good prompt does. You think about how you would approach the problem yourself, turn that into rules, and write them down once. I would rather write one rule too many than one too few, as long as each one is checked against the specification: when I asked the agent to review its own draft, it found six problems, including a rule that contradicted Table 4. Looking back, I would not change how I did it, and on the next large project I will write the rules down before the first prompt.
