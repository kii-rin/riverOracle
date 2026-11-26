"""One hourly step: get new weather, learn from it, make fresh forecasts, write the report.

    python -m lab.run                 # normal hourly run
    BACKFILL_DAYS=730 python -m lab.run   # how much history to grab on the very first run
"""
import csv
import os
import pickle
import sys
from datetime import datetime, timedelta, timezone

import yaml

from . import weather
from .goals import HISTORY, load_goals
from .report import write_report, write_results

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "weather.csv")
PRED = os.path.join(ROOT, "data", "predictions.csv")
STATE = os.path.join(ROOT, "state")
PRED_FIELDS = ["made_at", "goal", "for_time", "guess", "baseline", "actual"]


def load_state(goal):
    path = os.path.join(STATE, f"{goal.name}.pkl")
    if os.path.exists(path):
        with open(path, "rb") as f:
            st = pickle.load(f)
        if st.get("model_id") == goal.model_id():
            return st
        print(f"{goal.name}: goal or model changed, retraining from all history")
    return goal.new_state()


def save_state(goal, st):
    os.makedirs(STATE, exist_ok=True)
    tmp = os.path.join(STATE, f"{goal.name}.pkl.tmp")
    with open(tmp, "wb") as f:
        pickle.dump(st, f)
    os.replace(tmp, os.path.join(STATE, f"{goal.name}.pkl"))


def update_predictions(goals, rows, fresh, now):
    log = []
    if os.path.exists(PRED):
        with open(PRED, newline="") as f:
            log = list(csv.DictReader(f))
    index = {r["time"]: i for i, r in enumerate(rows)}
    by_name = {g.name: g for g in goals}
    for p in log:  # fill in answers that are now known
        g, i = by_name.get(p["goal"]), index.get(p["made_at"])
        if p["actual"] == "" and g and i is not None and i + g.h < len(rows):
            p["actual"] = g.actual(rows, i)
    log += fresh
    cutoff = weather.fmt(now - timedelta(days=30))
    log = [p for p in log if p["made_at"] >= cutoff]
    with open(PRED, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PRED_FIELDS)
        w.writeheader()
        w.writerows(log)
    return log


def main(now=None, get=None):
    now = now or datetime.now(timezone.utc)
    with open(os.path.join(ROOT, "goals.yaml")) as f:
        cfg = yaml.safe_load(f)
    loc = cfg["location"]
    goals = load_goals(cfg)

    rows = weather.load(DATA)
    if rows:
        start = weather.parse(rows[-1]["time"]) + timedelta(hours=1)
    else:
        days = int(os.environ.get("BACKFILL_DAYS") or 365)
        start = (now - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
        print(f"First run: downloading {days} days of history")
    new = weather.fetch(loc["latitude"], loc["longitude"], start, now,
                        **({"get": get} if get else {}))
    weather.append(DATA, new)
    rows += new
    print(f"{len(new)} new hours, {len(rows)} total (latest {rows[-1]['time'] if rows else '-'} UTC)")
    if len(rows) <= HISTORY + 1:
        print("Not enough data yet")
        return 0

    index = {r["time"]: i for i, r in enumerate(rows)}
    fresh = []
    for g in goals:
        st = load_state(g)
        first = HISTORY if st["last"] is None else index[st["last"]] + 1
        n = 0
        for i in range(max(first, HISTORY), len(rows) - g.h):
            g.learn(st, rows, i)
            n += 1
        guess, base = g.forecast(st, rows)
        st["forecast"] = {"made_at": rows[-1]["time"], "guess": guess, "baseline": base}
        save_state(g, st)
        made = rows[-1]["time"]
        fresh.append({"made_at": made, "goal": g.name, "baseline": base if g.yes_no else round(base, 2), "actual": "",
                      "for_time": weather.fmt(weather.parse(made) + timedelta(hours=g.h)),
                      "guess": round(guess, 2) if not g.yes_no else guess})
        print(f"{g.name}: learned {n} new examples ({st['learned']} total) -> forecast {guess}")
    log = update_predictions(goals, rows, fresh, now)
    write_report(ROOT, cfg, goals, {g.name: load_state(g) for g in goals}, rows, log)
    write_results(ROOT, cfg, goals, log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
