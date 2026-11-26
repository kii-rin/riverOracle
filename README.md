# RiverOracle 🌾

A little robot that learns Gorham, KS weather **one hour at a time** with
[River](https://riverml.xyz) (online machine learning). Every hour a GitHub
Action grabs the newest weather, checks how its old forecasts did, learns from
the answer, and makes new forecasts. The scoreboard below updates itself.

The real challenge: beat the **dumb guess** ("it'll be the same as now").
That's harder than it sounds.

## Scoreboard

<!-- status:start -->
_Waiting for the first run._
<!-- status:end -->

## How it works

1. **Data**: free hourly weather from [Open-Meteo](https://open-meteo.com) for
   Gorham's spot on the map (it's model data for that grid point, not a
   physical weather station). Stored in `data/weather.csv`.
2. **First run**: downloads a year of history and learns from it hour by hour,
   exactly as if it had been running live all year.
3. **Every hour after**: learns the new hours, forecasts again, commits.
4. **Memory**: each goal's trained model is saved on the `brain` branch
   (overwritten each hour, so the repo doesn't balloon), so it never forgets.
5. **Forecast log**: `data/predictions.csv` (last 30 days) — every forecast
   and, once known, what actually happened.

## Add your own goal

Open `goals.yaml` and add a block, e.g. "will it be over 90°F 6 hours from now?":

```yaml
  - name: hot_in_6h
    what: Over 90°F in 6 hours?
    target: temperature_2m
    hours_ahead: 6
    agg: at
    above: 90
    model: forest
```

Next run it trains on all stored history, then joins the scoreboard.
Change a goal's `model` and it starts over; delete `<goal>.pkl` from the `brain` branch to reset it.

## Run it yourself

```
pip install -r requirements.txt
python -m lab.run
pytest
```

Actions tab → **Learn** → **Run workflow** runs it right away. On the very
first run you can pick how many days of history to grab.
