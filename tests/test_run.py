import math
import os
import shutil
from datetime import datetime, timedelta, timezone

from lab import run, weather

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fake_get(url, params):
    """Pretend Open-Meteo: a daily temperature cycle, rain every few days."""
    if "start_date" in params:
        t = datetime.fromisoformat(params["start_date"]).replace(tzinfo=timezone.utc)
        end = datetime.fromisoformat(params["end_date"]).replace(tzinfo=timezone.utc) + timedelta(days=1)
    else:
        today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        t = FAKE_NOW.replace(hour=0, minute=0) - timedelta(days=params["past_days"])
        end = FAKE_NOW.replace(hour=0, minute=0) + timedelta(days=params["forecast_days"])
    h = {"time": []}
    for c in weather.COLUMNS:
        h[c] = []
    while t < end:
        k = t.timestamp() / 3600
        h["time"].append(weather.fmt(t))
        h["temperature_2m"].append(50 + 15 * math.sin(2 * math.pi * (k - 15) / 24))
        h["relative_humidity_2m"].append(60.0)
        h["dew_point_2m"].append(35.0)
        h["pressure_msl"].append(1013 + 5 * math.sin(k / 50))
        h["cloud_cover"].append(40.0)
        h["precipitation"].append(0.05 if int(k) % 100 < 5 else 0.0)
        h["wind_speed_10m"].append(10 + 5 * math.sin(k / 7))
        h["wind_direction_10m"].append(180.0)
        h["wind_gusts_10m"].append(None if int(k) % 37 == 0 else 20 + 5 * math.sin(k / 7))
        t += timedelta(hours=1)
    return {"hourly": h}


FAKE_NOW = datetime(2026, 11, 26, 18, 20, tzinfo=timezone.utc)


def setup(tmp_path, monkeypatch):
    for f in ("goals.yaml", "README.md"):
        shutil.copy(os.path.join(REPO, f), tmp_path / f)
    monkeypatch.setattr(run, "ROOT", str(tmp_path))
    monkeypatch.setattr(run, "DATA", str(tmp_path / "data" / "weather.csv"))
    monkeypatch.setattr(run, "PRED", str(tmp_path / "data" / "predictions.csv"))
    monkeypatch.setattr(run, "STATE", str(tmp_path / "state"))
    monkeypatch.setenv("BACKFILL_DAYS", "30")


def test_backfill_then_hourly(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    assert run.main(now=FAKE_NOW, get=fake_get) == 0
    rows = weather.load(run.DATA)
    assert rows[-1]["time"] == "2026-11-26T17:00"
    assert len(rows) == 30 * 24 + 18
    st = run.load_state(run.load_goals(__import__("yaml").safe_load(open(tmp_path / "goals.yaml")))[0])
    assert st["learned"] == len(rows) - 24 - 1
    # smooth fake weather: the 1-hour temp model should beat "same as now"
    assert st["model_score"].get() < st["base_score"].get()

    # next hours: only new data is learned, old forecasts get checked
    for extra in (1, 2, 3):
        run.main(now=FAKE_NOW + timedelta(hours=extra), get=fake_get)
    rows = weather.load(run.DATA)
    assert rows[-1]["time"] == "2026-11-26T20:00"
    assert len({r["time"] for r in rows}) == len(rows)
    readme = open(tmp_path / "README.md").read()
    assert "Recent checked forecasts" in readme and "Waiting" not in readme
    results = open(tmp_path / "RESULTS.md").read()
    assert "Guessed" in results and "xychart-beta" in results and "dumb" not in results.lower()
    preds = open(run.PRED).read()
    assert "temp_next_hour" in preds


def test_gap_stops_and_retries(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)

    def gappy(url, params):
        p = fake_get(url, params)
        i = p["hourly"]["time"].index("2026-11-20T05:00") if "2026-11-20T05:00" in p["hourly"]["time"] else None
        if i is not None:
            p["hourly"]["temperature_2m"][i] = None
        return p

    run.main(now=FAKE_NOW, get=gappy)
    assert weather.load(run.DATA)[-1]["time"] == "2026-11-20T04:00"
    run.main(now=FAKE_NOW, get=fake_get)  # data shows up later: carries on
    assert weather.load(run.DATA)[-1]["time"] == "2026-11-26T17:00"


def test_models_beat_dumb_guess_on_real_data():
    """Uses the real Gorham history in the repo (skipped before the first run)."""
    import pytest, yaml
    from lab.goals import HISTORY, load_goals
    path = os.path.join(REPO, "data", "weather.csv")
    if not os.path.exists(path):
        pytest.skip("no real data yet")
    rows = weather.load(path)[:3000]
    goals = load_goals(yaml.safe_load(open(os.path.join(REPO, "goals.yaml"))))
    g = next(g for g in goals if g.name == "temp_next_hour")
    st = g.new_state()
    for i in range(HISTORY, len(rows) - g.h):
        g.learn(st, rows, i)
    assert st["model_score"].get() < st["base_score"].get()


def test_model_id_is_stable():
    import yaml
    from lab.goals import load_goals
    cfg = yaml.safe_load(open(os.path.join(REPO, "goals.yaml")))
    a, b = load_goals(cfg), load_goals(cfg)
    assert [g.model_id() for g in a] == [g.model_id() for g in b]
    assert "0x" not in a[0].model_id()
