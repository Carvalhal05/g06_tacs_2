# Goods lift between two floors

A controller for a goods lift that serves two floors with a single cabin, in
Python, using the standard library only. Each component runs on its own
thread and talks to the others only through bounded message queues. The two
floor controllers share the cabin through a coordinator, so that a landing
door opens only where the cabin is stopped, and only one door is open at a
time. The door motors, the sensors and the cabin are fakes, also on threads.
The tests play the users.

- [SPEC.md](SPEC.md): requirements and design: journeys, properties, state
  machines, and design decisions.
- [TEST.md](TEST.md): the test plan: scenarios, expected logs, and how the
  tests are built.
- [AGENTS.md](AGENTS.md): the rules for AI agents working on this repository,
  and [AGENT_LOG.md](AGENT_LOG.md), the record of their tasks.

## Setup

Python 3.12 or later. Install the tools once, in `.venv`, and activate it in
every new shell:

```
python3.12 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install pytest ruff mypy
```

## Checks

```
pytest && ruff check . && mypy .
```

`pytest` runs every scenario in `scenarios/` on the real threads, 10 times
faster than real time. It writes each run's log to
`build/scenarios/<name>.actual.txt`, checks the safety properties over the
whole log, and compares the log with `<name>.expected.txt` using
[tracecheck](tracecheck/README.md). `REPEAT=n pytest` runs each scenario `n`
times. The expected logs can also be checked by hand, after a run:

```
python tracecheck/tracecheck.py --slack 1000 --dir scenarios build/scenarios
```

`ruff check .` and `mypy .` must report nothing. CI runs the one command
(`pytest && ruff check . && mypy .`) on every push and pull request.
