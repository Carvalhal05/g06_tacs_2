"""The system test (TEST.md, sections 3.1 and 3.3).

One case per scenario file in scenarios/: it runs the scenario through the
test driver, writes the actual log to build/scenarios/, checks the safety
properties over the whole log, and has tracecheck compare the actual log with
the expected log. A scenario whose expected log has alternatives (`or`) runs
`RUNS_WITH_ALTERNATIVES` times, the others once; `REPEAT=n pytest` runs each
`n` times. The scenarios run one after the other.
"""

import os
from collections import Counter
from pathlib import Path

import pytest

from tests import scenario_runner
from tests.safety import Violation, check_safety
from tracecheck import tracecheck  # the teachers' tool, used as it is

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = ROOT / "scenarios"
ACTUALS = ROOT / "build" / "scenarios"

# Test values (TEST.md, sections 3.3 and 3.4).
SPEED = 10  # how much faster than real time the tests run
SLACK = 1_000  # ms: how late a line may be beyond a `within` bound
RUNS_WITH_ALTERNATIVES = 10  # runs of a scenario whose outcome is a race (D17)


def scenario_files() -> list[Path]:
    """Every scenario file: `<name>.txt`, next to its `<name>.expected.txt`."""
    return sorted(
        path
        for path in SCENARIOS.glob("*.txt")
        if not path.name.endswith(".expected.txt")
    )


# Implements: D17
def runs(alternatives: int) -> int:
    """How many times to run a scenario whose expected log has `alternatives`."""
    repeat = os.environ.get("REPEAT")
    if repeat is not None:
        if not repeat.isdigit() or int(repeat) < 1:
            raise ValueError(f"REPEAT={repeat}: give a whole number from 1 on")
        return int(repeat)
    return RUNS_WITH_ALTERNATIVES if alternatives > 1 else 1


# Verifies: T1, T2, T3, T4, T5, T6, T7, T8, T9, T10, T11, T12, T13, T14, T15, T16,
#   T17, T18, T19, T20, T21, J1, J2, J3, J4, J5, A1, A2, E1, E2, E3,
#   P1, P2, P3, P4, P5, P6, P7, P8, P9, P10, P11,
#   D2, D5, D6, D7, D8, D9, D10, D11, D12, D14, D15, D16
# Through each expected log: the ids its scenario names in its first comment, and
# the transitions TEST.md, section 2, gives it; P1, P2, P8, P10 and P11 also over
# every whole log, with check_safety.
@pytest.mark.parametrize("path", scenario_files(), ids=lambda path: path.stem)
def test_every_scenario_file(path: Path) -> None:
    name = path.stem
    expected = path.with_name(f"{name}.expected.txt")
    if not expected.exists():
        pytest.fail(f"{path.name} has no expected log, {expected.name}")
    scenario = scenario_runner.read(path)
    alternatives = len(tracecheck.read_expected(expected))
    actual = ACTUALS / f"{name}.actual.txt"
    ACTUALS.mkdir(parents=True, exist_ok=True)
    total = runs(alternatives)
    matched: list[int] = []  # the alternative each run matched
    for run in range(1, total + 1):
        log = scenario_runner.run(scenario, SPEED)
        header = f"# {name}, run {run} of {total}, in the lift's time\n"
        actual.write_text(header + "".join(f"{entry}\n" for entry in log), "utf-8")
        where = f"{name}, run {run} of {total} ({actual.relative_to(ROOT)})"
        try:
            check_safety(log)
        except Violation as violation:
            pytest.fail(f"{where}: {violation}", pytrace=False)
        alternative, problems = tracecheck.check(expected, actual, SLACK)
        if problems is not None:
            details = "\n".join(f"  {problem}" for problem in problems)
            pytest.fail(
                f"{where} does not match {expected.name}:\n{details}", pytrace=False
            )
        matched.append(alternative)
    if alternatives > 1:
        counts = Counter(matched)
        print(f"{name}: {total} runs, the alternative each matched: {matched}")
        for n in range(1, alternatives + 1):
            print(f"  alternative {n} of {alternatives}: {counts[n]} runs")
