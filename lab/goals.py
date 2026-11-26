"""A goal = a question about the future + an online model learning to answer it."""
import math
from zoneinfo import ZoneInfo

from river import forest, linear_model, metrics, optim, preprocessing, tree, utils

from .weather import parse

HISTORY = 24  # hours of past data the features look at
WEEK = 24 * 7
VERSION = 2  # bump to make every goal retrain from scratch


def features(rows, i, tz):
    """What the model sees at hour i: the weather now + how it has been changing."""
    r, r1, r3, r24 = rows[i], rows[i - 1], rows[i - 3], rows[i - 24]
    local = parse(r["time"]).astimezone(tz)
    hour = 2 * math.pi * local.hour / 24
    day = 2 * math.pi * local.timetuple().tm_yday / 365.25
    wd = math.radians(r["wind_direction_10m"])
    x = {
        "temp": r["temperature_2m"], "dew": r["dew_point_2m"],
        "humidity": r["relative_humidity_2m"], "pressure": r["pressure_msl"],
        "clouds": r["cloud_cover"], "precip": r["precipitation"],
        "wind": r["wind_speed_10m"], "gust": r["wind_gusts_10m"],
        "wind_n": r["wind_speed_10m"] * math.cos(wd),  # wind from north (+) / south (-)
        "wind_e": r["wind_speed_10m"] * math.sin(wd),
        "temp_chg_1h": r["temperature_2m"] - r1["temperature_2m"],
        "temp_chg_3h": r["temperature_2m"] - r3["temperature_2m"],
        "temp_chg_24h": r["temperature_2m"] - r24["temperature_2m"],
        "pressure_chg_3h": r["pressure_msl"] - r3["pressure_msl"],
        "pressure_chg_24h": r["pressure_msl"] - r24["pressure_msl"],
        "precip_24h": sum(rows[j]["precipitation"] for j in range(i - 23, i + 1)),
        "hour_sin": math.sin(hour), "hour_cos": math.cos(hour),
        "season_sin": math.sin(day), "season_cos": math.cos(day),
    }
    return x


def _agg(values, how):
    return {"at": values[-1], "max": max(values), "sum": sum(values)}[how]


class Goal:
    def __init__(self, cfg, tz):
        self.cfg = cfg
        self.name = cfg["name"]
        self.what = cfg.get("what", self.name)
        self.target = cfg["target"]
        self.h = int(cfg["hours_ahead"])
        self.how = cfg.get("agg", "at")
        self.above = cfg.get("above")
        self.yes_no = self.above is not None
        self.tz = tz

    # --- what's being predicted -------------------------------------------
    def actual(self, rows, i):
        """The true answer for a prediction made at hour i (needs rows up to i+h)."""
        v = _agg([rows[j][self.target] for j in range(i + 1, i + self.h + 1)], self.how)
        return v > self.above if self.yes_no else v

    def baseline(self, rows, i):
        """Dumb guess: 'same as the last hours_ahead hours'."""
        if self.how == "at":
            v = rows[i][self.target]
        else:
            v = _agg([rows[j][self.target] for j in range(i - self.h + 1, i + 1)], self.how)
        return v > self.above if self.yes_no else v

    # --- the learner --------------------------------------------------------
    def new_model(self):
        kind = self.cfg.get("model", "linear")
        if self.yes_no:
            model = {
                "linear": lambda: preprocessing.StandardScaler() | linear_model.LogisticRegression(),
                "tree": lambda: tree.HoeffdingAdaptiveTreeClassifier(seed=42),
                "forest": lambda: forest.ARFClassifier(n_models=5, seed=42),
            }[kind]()
        else:
            model = {
                # Huber loss + small steps: plain SGD blows up on real weather
                "linear": lambda: preprocessing.StandardScaler() | linear_model.LinearRegression(
                    optimizer=optim.SGD(0.01), loss=optim.losses.Huber(epsilon=2)),
                "tree": lambda: preprocessing.StandardScaler() | tree.HoeffdingAdaptiveTreeRegressor(seed=42),
                "forest": lambda: forest.ARFRegressor(n_models=5, seed=42),
            }[kind]()
        return model

    def new_state(self):
        metric = metrics.Accuracy if self.yes_no else metrics.MAE
        m = lambda: utils.Rolling(metric, window_size=WEEK)
        return {"model": self.new_model(), "model_score": m(), "base_score": m(),
                "all_time": metrics.Accuracy() if self.yes_no else metrics.MAE(),
                "learned": 0, "last": None, "model_id": self.model_id()}

    def model_id(self):
        """Changes whenever the goal or its model settings change -> retrain."""
        return f"v{VERSION}" + repr(self.new_model()) + repr(sorted(self.cfg.items()))

    def predict(self, state, x, base):
        p = state["model"].predict_one(x)
        if self.yes_no:
            return base if p is None else bool(p)
        # numbers: the model learns the *correction* to the baseline
        return base + (p or 0.0)

    def learn(self, state, rows, i):
        """Score the prediction we'd have made at hour i, then learn from the answer."""
        x, base, y = features(rows, i, self.tz), self.baseline(rows, i), self.actual(rows, i)
        guess = self.predict(state, x, base)
        state["model_score"].update(y, guess)
        state["base_score"].update(y, base)
        state["all_time"].update(y, guess)
        state["model"].learn_one(x, y if self.yes_no else y - base)
        state["learned"] += 1
        state["last"] = rows[i]["time"]
        return guess, base, y

    def forecast(self, state, rows):
        i = len(rows) - 1
        x, base = features(rows, i, self.tz), self.baseline(rows, i)
        return self.predict(state, x, base), base


def load_goals(cfg):
    tz = ZoneInfo(cfg["location"].get("timezone", "UTC"))
    return [Goal(g, tz) for g in cfg["goals"]]
