"""Writes the scoreboard into README.md so it shows on the repo's home page."""
import os
from zoneinfo import ZoneInfo

from .weather import parse

START, END = "<!-- status:start -->", "<!-- status:end -->"


def _show(g, v):
    if g.yes_no:
        return "yes" if v in (True, "True") else "no"
    return f"{float(v):.1f}"


def _score(g, m):
    v = m.get()
    if g.yes_no:
        return f"{v:.0%} right"
    return f"off by {v:.1f}"


def write_report(root, cfg, goals, states, rows, log):
    tz = ZoneInfo(cfg["location"].get("timezone", "UTC"))
    local = lambda t: parse(t).astimezone(tz).strftime("%a %b %-d, %-I %p")
    now = rows[-1]
    lines = [
        f"### {cfg['location']['name']} — updated {local(now['time'])}",
        "",
        f"Now: **{now['temperature_2m']:.0f}°F**, wind {now['wind_speed_10m']:.0f} mph, "
        f"gusts {now['wind_gusts_10m']:.0f} mph, clouds {now['cloud_cover']:.0f}%. "
        f"History: {len(rows):,} hours.",
        "",
        "| Goal | Robot says | Dumb guess | Robot, last 7 days | Dumb guess, last 7 days | Winning? |",
        "|---|---|---|---|---|---|",
    ]
    for g in goals:
        st = states[g.name]
        f = st.get("forecast") or {}
        ms, bs = st["model_score"], st["base_score"]
        if g.yes_no:
            win = ms.get() > bs.get()
        else:
            win = ms.get() < bs.get()
        lines.append(
            f"| {g.what} | **{_show(g, f.get('guess', 0))}** | {_show(g, f.get('baseline', 0))} | "
            f"{_score(g, ms)} | {_score(g, bs)} | {'🤖 yes' if win else '🪨 not yet'} |")

    done = [p for p in log if p["actual"] != ""][-8:]
    if done:
        by = {g.name: g for g in goals}
        lines += ["", "**Recent checked forecasts**", "",
                  "| Made | Goal | Robot | Dumb | Actual |", "|---|---|---|---|---|"]
        for p in reversed(done):
            g = by.get(p["goal"])
            if g:
                lines.append(f"| {local(p['made_at'])} | {p['goal']} | {_show(g, p['guess'])} | "
                             f"{_show(g, p['baseline'])} | {_show(g, p['actual'])} |")

    path = os.path.join(root, "README.md")
    text = open(path).read()
    a, b = text.index(START) + len(START), text.index(END)
    with open(path, "w") as fh:
        fh.write(text[:a] + "\n" + "\n".join(lines) + "\n" + text[b:])
