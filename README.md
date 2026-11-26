# RiverOracle 🌾

A little robot that learns Gorham, KS weather **one hour at a time** with
[River](https://riverml.xyz) (online machine learning). Every hour a GitHub
Action grabs the newest weather, checks how its old forecasts did, learns from
the answer, and makes new forecasts. The scoreboard below updates itself.

The real challenge: beat the **dumb guess** ("it'll be the same as now").
That's harder than it sounds.

## Scoreboard

📒 **[RESULTS.md](RESULTS.md)** — every forecast vs. what really happened, day by day.

<!-- status:start -->
### Gorham, KS — updated Thu Nov 26, 4 PM

Now: **48°F**, wind 3 mph, gusts 7 mph, clouds 2%. History: 8,783 hours.

| Goal | Robot says | Dumb guess | Robot, last 7 days | Dumb guess, last 7 days | Winning? |
|---|---|---|---|---|---|
| Temperature in 1 hour (°F) | **46.2** | 48.1 | off by 0.9 | off by 1.4 | 🤖 yes |
| Temperature this time tomorrow (°F) | **51.3** | 48.1 | off by 6.5 | off by 6.3 | 🪨 not yet |
| Strongest wind gust in next 3 hours (mph) | **3.3** | 9.2 | off by 2.3 | off by 2.8 | 🤖 yes |
| Any rain/snow in next 6 hours? | **no** | no | 92% right | 93% right | 🪨 not yet |

**Recent checked forecasts**

| Made | Goal | Robot | Dumb | Actual |
|---|---|---|---|---|
| Thu Nov 26, 3 PM | temp_next_hour | 47.8 | 48.6 | 48.1 |
| Thu Nov 26, 2 PM | temp_next_hour | 47.0 | 47.6 | 48.6 |
| Thu Nov 26, 1 PM | temp_next_hour | 47.0 | 46.7 | 47.6 |
| Thu Nov 26, 1 PM | gust_next_3h | 11.2 | 13.6 | 9.2 |
| Thu Nov 26, 12 PM | temp_next_hour | 47.8 | 44.8 | 46.7 |
| Thu Nov 26, 12 PM | gust_next_3h | 11.2 | 13.6 | 9.2 |
| Thu Nov 26, 11 AM | temp_next_hour | 45.0 | 40.1 | 44.8 |
| Thu Nov 26, 11 AM | gust_next_3h | 15.9 | 13.6 | 11.6 |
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
