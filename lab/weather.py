"""Hourly weather from Open-Meteo (free, no key), stored in a CSV.

Times are UTC. Old hours come from the archive API; the last few days from the
forecast API's past_days (the archive lags a couple of days).
"""
import csv
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

COLUMNS = [
    "temperature_2m", "relative_humidity_2m", "dew_point_2m", "pressure_msl",
    "cloud_cover", "precipitation", "wind_speed_10m", "wind_direction_10m",
    "wind_gusts_10m",
]
UNITS = {"temperature_unit": "fahrenheit", "wind_speed_unit": "mph",
         "precipitation_unit": "inch", "timezone": "GMT"}
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST = "https://api.open-meteo.com/v1/forecast"
FMT = "%Y-%m-%dT%H:%M"


def parse(t):
    return datetime.strptime(t, FMT).replace(tzinfo=timezone.utc)


def fmt(dt):
    return dt.strftime(FMT)


def _get(url, params):
    full = url + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(full, timeout=60) as r:
        return json.load(r)


def _rows(payload):
    h = payload.get("hourly") or {}
    out = {}
    for i, t in enumerate(h.get("time", [])):
        row = {c: (h.get(c) or [None] * (i + 1))[i] for c in COLUMNS}
        if row["temperature_2m"] is not None:
            out[t] = row
    return out


def fetch(lat, lon, start, now, get=_get):
    """All complete hours from `start` (UTC datetime) up to the last full hour."""
    base = {"latitude": lat, "longitude": lon, "hourly": ",".join(COLUMNS), **UNITS}
    got = {}
    yesterday = (now - timedelta(days=1)).date()
    if start.date() <= yesterday:
        got.update(_rows(get(ARCHIVE, {**base, "start_date": start.date().isoformat(),
                                       "end_date": yesterday.isoformat()})))
    past_days = min(92, max(1, (now.date() - start.date()).days + 1))
    for t, row in _rows(get(FORECAST, {**base, "past_days": past_days,
                                       "forecast_days": 1})).items():
        got.setdefault(t, row)  # archive wins where it has data

    last_full = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    rows, t, prev = [], start, None
    while t <= last_full:
        row = got.get(fmt(t))
        if row is None:
            break  # gap: stop here, next run will retry from this hour
        row = dict(row)
        for c in COLUMNS:  # patch odd missing values
            if row[c] is None:
                row[c] = 0.0 if c == "precipitation" or prev is None else prev[c]
        rows.append({"time": fmt(t), **row})
        prev, t = row, t + timedelta(hours=1)
    return rows


def load(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return [{"time": r["time"], **{c: float(r[c]) for c in COLUMNS}}
                for r in csv.DictReader(f)]


def append(path, rows):
    new = not os.path.exists(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["time"] + COLUMNS)
        if new:
            w.writeheader()
        w.writerows(rows)
