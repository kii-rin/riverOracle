"""Writes the scoreboard into README.md so it shows on the repo's home page."""
import os
from datetime import timedelta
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


ICONS = {"temperature": "🌡️", "wind": "💨", "precip": "🌧️", "cloud": "☁️", "humid": "💧"}
UNITS = {"temperature": "°F", "dew": "°F", "wind": " mph", "precip": " in", "cloud": "%", "humid": "%"}


def _pick(table, target, default=""):
    return next((v for k, v in table.items() if k in target), default)


def _val(g, v):
    if g.yes_no:
        return "Yes" if v in (True, "True") else "No"
    return f"{float(v):.0f}{_pick(UNITS, g.target)}"


def _chart(g, ps, tz):
    """GitHub draws this Mermaid block as a line chart: blue expected, orange real."""
    ps = ps[-24:]
    labels = ", ".join('"' + parse(p["for_time"]).astimezone(tz).strftime("%-I%p").lower()[:-1] + '"'
                       for p in ps)
    exp = [float(p["guess"]) for p in ps]
    real = [float(p["actual"]) for p in ps]
    lo, hi = int(min(exp + real)) - 2, int(max(exp + real)) + 3
    return ["```mermaid",
            "---",
            "config:",
            "  themeVariables:",
            "    xyChart:",
            '      plotColorPalette: "#2563eb, #f97316"',
            "---",
            "xychart-beta",
            f'  x-axis [{labels}]',
            f'  y-axis "{_pick(UNITS, g.target).strip() or g.target}" {lo} --> {hi}',
            f"  line [{', '.join(f'{v:.1f}' for v in exp)}]",
            f"  line [{', '.join(f'{v:.1f}' for v in real)}]",
            "```",
            "🔵 expected &nbsp; 🟠 real", ""]


def write_results(root, cfg, goals, log, states, rows):
    """RESULTS.md: a simple forecast page. What it expects, and how it did."""
    tz = ZoneInfo(cfg["location"].get("timezone", "UTC"))
    hour = lambda t: parse(t).astimezone(tz).strftime("%-I %p")
    day_hour = lambda t: parse(t).astimezone(tz).strftime("%a %-I %p")
    now = rows[-1]
    out = [f"# 🌾 {cfg['location']['name']} — RiverOracle forecast", "",
           f"_Updated {parse(now['time']).astimezone(tz).strftime('%A %b %-d, %-I %p')} · "
           f"learns from every hour · right now {now['temperature_2m']:.0f}°F, "
           f"wind {now['wind_speed_10m']:.0f} mph_", "",
           "## 🔮 What it expects", "",
           "| | Expected | Time |", "|---|---|---|"]
    for g in goals:
        f = states[g.name].get("forecast")
        if not f:
            continue
        end = parse(f["made_at"]) + timedelta(hours=g.h)
        when = ("by " if g.how != "at" else "") + end.astimezone(tz).strftime(
            "%a %-I %p" if g.h >= 12 else "%-I %p")
        out.append(f"| {_pick(ICONS, g.target, '📍')} {g.what} | **{_val(g, f['guess'])}** | {when} |")

    checked = {g.name: [p for p in log if p["goal"] == g.name and p["actual"] != ""] for g in goals}
    out += ["", "## ✅ How close it's been (last 24 forecasts)", ""]
    for g in goals:
        ps = checked[g.name][-24:]
        if not ps:
            continue
        if g.yes_no:
            hit = lambda k: sum((p[k] in (True, "True")) == (p["actual"] in (True, "True")) for p in ps)
            r, d = hit("guess"), hit("baseline")
            line = f"right **{r} of {len(ps)}** times (dumb guess: {d})"
            won = None if r == d else r > d
        else:
            off = lambda k: sum(abs(float(p[k]) - float(p["actual"])) for p in ps) / len(ps)
            r, d = off("guess"), off("baseline")
            u = _pick(UNITS, g.target)
            line = f"off by **{r:.1f}{u}** on average (dumb \"same as now\" guess: {d:.1f}{u})"
            won = r < d
        out.append(f"- {_pick(ICONS, g.target, '📍')} **{g.what}**: {line} {'🤝' if won is None else '🤖' if won else '🪨'}")
    out += ["", "_🤖 = beating the dumb guess, 🪨 = not yet, 🤝 = tie_", ""]

    for g in goals:
        ps = checked[g.name]
        if not ps:
            continue
        out += [f"## {_pick(ICONS, g.target, '📍')} {g.what}", ""]
        if not g.yes_no:
            out += _chart(g, ps, tz)
        out += ["| Time | Expected | Real | |", "|---|---|---|---|"]
        for p in reversed(ps[-12:]):
            if g.yes_no:
                ok = (p["guess"] in (True, "True")) == (p["actual"] in (True, "True"))
                mark = "✅" if ok else "❌"
            else:
                mark = f"off {abs(float(p['guess']) - float(p['actual'])):.1f}"
            out.append(f"| {day_hour(p['for_time'])} | {_val(g, p['guess'])} | "
                       f"**{_val(g, p['actual'])}** | {mark} |")
        out.append("")
    with open(os.path.join(root, "RESULTS.md"), "w") as fh:
        fh.write("\n".join(out) + "\n")
