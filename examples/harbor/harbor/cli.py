"""The command line."""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .experiments import compare, tune
from .optimize import anneal, branch_and_bound, cost, exhaustive, first_ships, gantt
from .policies import POLICIES
from .report import Table, as_json, ship_table, ships_csv, summary
from .roads import NoWay
from .scenario import ScenarioError, load
from .simulation import Port
from .units import UnitError, minutes, span


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="harbor", description="Simulates a container port.")
    top.add_argument("--version", action="version", version=f"harbor {__version__}")
    commands = top.add_subparsers(dest="command", required=True, metavar="COMMAND")

    run = commands.add_parser("run", help="simulate once")
    run.add_argument("scenario", type=Path)
    run.add_argument("--policy", choices=sorted(POLICIES))
    run.add_argument("--seed", type=int)
    run.add_argument("--length", help="such as '3 days'")
    run.add_argument("--trace", nargs="*", metavar="TOPIC", help="show what happens")
    run.add_argument("--format", choices=["text", "json", "csv", "ships"], default="text")
    run.set_defaults(func=cmd_run)

    many = commands.add_parser("compare", help="compare the policies")
    many.add_argument("scenario", type=Path)
    many.add_argument("-n", "--runs", type=int, default=5)
    many.add_argument("-j", "--workers", type=int, default=4)
    many.add_argument("--tune", action="store_true", help="look for the best weight")
    many.set_defaults(func=cmd_compare)

    plan = commands.add_parser("plan", help="plan the first ships")
    plan.add_argument("scenario", type=Path)
    plan.add_argument("-n", "--ships", type=int, default=7)
    plan.add_argument("--exact", action="store_true")
    plan.set_defaults(func=cmd_plan)

    way = commands.add_parser("way", help="the shortest way between two places")
    way.add_argument("scenario", type=Path)
    way.add_argument("start")
    way.add_argument("goal")
    way.add_argument("--close", action="append", default=[], metavar="A-B")
    way.set_defaults(func=cmd_way)

    check = commands.add_parser("check", help="look for mistakes in scenarios")
    check.add_argument("scenarios", type=Path, nargs="+")
    check.set_defaults(func=cmd_check)
    return top


def cmd_run(args: argparse.Namespace) -> int:
    scenario = load(args.scenario)
    if args.length:
        scenario.length = minutes(args.length)
    port = Port(scenario, seed=args.seed, policy=args.policy)
    if args.trace is None:
        result = port.run()
    else:
        with port.trace.printing(sys.stdout, *args.trace):
            result = port.run()
        print(port.trace.topics())
    match args.format:
        case "json":
            print(json.dumps(as_json(result), indent=2))
        case "csv":
            print(ships_csv(result.ships), end="")
        case "ships":
            print(ship_table(result.ships))
        case _:
            print(summary(result, scenario.length))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    scenario = load(args.scenario)
    finished = []
    rows = compare(scenario, POLICIES, args.runs, args.workers, lambda done, total: finished.append(done / total))
    table = Table("policy", "wait", "+/-", "income", "late")
    for row in rows:
        mean, half = row.wait
        table.add(row.policy, mean, half, sum(row.incomes) / len(row.incomes), f"{row.late:.1%}")
    print(table)
    print(f"{len(finished)} runs, {finished[-1]:.0%}")
    if args.tune:
        patience, wait = tune(scenario, args.runs)
        print(f"best patience {patience:.3f}: {span(wait)}")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    scenario = load(args.scenario)
    rng = random.Random(scenario.seed)
    quays = scenario.new_quays()
    ships = first_ships(scenario.ships(rng), quays, args.ships)
    for step, price, plan in anneal(ships, quays, rng):
        print(f"step {step:>4}: {price:10.2f}")
    print(gantt(plan))
    for slot in plan:
        print(f"  {slot.ship.name:<16} {slot.quay.name:<8} {slot.start:8.1f} {slot.end:8.1f}")
    if args.exact:
        best, looked = branch_and_bound(ships, quays)
        print(f"best possible {cost(best):.2f}, {looked} orders looked at")
        if len(ships) <= 6:
            assert abs(cost(exhaustive(ships, quays)) - cost(best)) < 1e-6
    return 0


def cmd_way(args: argparse.Namespace) -> int:
    roads = load(args.scenario).new_map()
    for pair in args.close:
        roads.close(*pair.split("-", 1))
    length, way = roads.way(args.start, args.goal)
    print(f"{' > '.join(way)}: {length:.1f} m")
    info = roads.way.cache_info()
    print(f"asked {info.hits + info.misses} times")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    bad = 0
    for path in args.scenarios:
        try:
            scenario = load(path)
        except ScenarioError as e:
            bad += 1
            print(e)
            for problem in e.problems:
                print("  -", problem)
        else:
            print(f"{path.name}: {scenario.name}, {len(scenario.quays)} quays, fine")
    return 1 if bad else 0


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except ScenarioError as e:
        print(e, *e.problems, sep="\n  ", file=sys.stderr)
    except (OSError, UnitError, NoWay, KeyError) as e:
        print(f"harbor: {type(e).__name__}: {e}", file=sys.stderr)
    return 2
