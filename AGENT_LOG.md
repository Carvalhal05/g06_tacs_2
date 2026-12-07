# Agent log

One row per task done with an AI agent (AGENTS.md, "Conventions"). The agent
proposes the first five columns; the student adds the last three.

| Tool and model | Skill used | Goal | Context | Prompt summary | Accepted | Wrong | How it was noticed |
|---|---|---|---|---|---|---|---|
| Claude Code (manual mode), OPUS 5.5 extra high | none | Build the skeleton: system, log, test driver, CI (AGENTS.md, first task) | AGENTS.md, SPEC.md, TEST.md; S1's scenario and expected log already in scenarios/ | All modules of Table 5 complete except behaviour: on_input of the floor and the coordinator a stub (`case _` only); fakes complete (M3, stuck doors); scenario_runner, safety, test_goods_lift; pyproject, CI, README, AGENT_LOG | Everything: S1 fails only at tracecheck (line 3, `Out(F0, Request)` missing; log holds just `In(F0, Button)`), stable over 3 runs; ruff and mypy --strict clean. Checked by hand: bounded queues with timeouts, StartTimer logged before the deadline, hardware not logging and not sending `Moving`, one `Passed` per group | Nothing that breaks a rule. Minor: in cabin_hardware.py the trip's deadline stays set after T19 (harmless, Stuck ignores Timeout) | Code review against AGENTS.md and M3; ran pytest, ruff and mypy on a copy |
