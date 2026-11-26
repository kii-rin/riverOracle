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
    """RESULTS.md: compact page. What the robot guesses, and its guesses vs real."""
    tz = ZoneInfo(cfg["location"].get("timezone", "UTC"))
    loc = lambda t: parse(t).astimezone(tz)
    yes = lambda v: v in (True, "True")
    label = lambda g, t: (f"{_pick(ICONS, g.target, '📍')} {g.cfg.get('short', g.what)} "
                          + ("by " if g.how != "at" else "")
                          + loc(t).strftime("%a %-I%p" if g.h >= 12 else "%-I%p"))
    miss = lambda g, p: ("✅" if yes(p["guess"]) == yes(p["actual"]) else "❌") if g.yes_no \
        else f"{abs(float(p['guess']) - float(p['actual'])):.1f}"
    checked = {g.name: [p for p in log if p["goal"] == g.name and p["actual"] != ""][-24:]
               for g in goals}
    now = rows[-1]
    out = [f"# 🌾 {cfg['location']['name']} · {loc(now['time']).strftime('%a %-I %p')} · "
           f"{now['temperature_2m']:.0f}°F", "",
           "**🔮 Robot's guesses**", "", "| | Guess |", "|---|---|"]
    for g in goals:
        f = states[g.name].get("forecast")
        if f:
            end = (parse(f["made_at"]) + timedelta(hours=g.h)).strftime("%Y-%m-%dT%H:%M")
            out.append(f"| {label(g, end)} | **{_val(g, f['guess'])}** |")

    out += ["", "**✅ Latest guesses vs real**", "", "| | Guessed | Real | Miss |", "|---|---|---|---|"]
    avg = []
    for g in goals:
        ps = checked[g.name]
        if not ps:
            continue
        p = ps[-1]
        out.append(f"| {label(g, p['for_time'])} | {_val(g, p['guess'])} | **{_val(g, p['actual'])}** | {miss(g, p)} |")
        if g.yes_no:
            avg.append(f"{g.cfg.get('short', g.name)} {sum(yes(p['guess']) == yes(p['actual']) for p in ps)}/{len(ps)} right")
        else:
            m = sum(abs(float(p["guess"]) - float(p["actual"])) for p in ps) / len(ps)
            avg.append(f"{g.cfg.get('short', g.name)} {g.h}h ahead: off {m:.1f}{_pick(UNITS, g.target)}")
    if avg:
        out += ["", "<sub>Last 24 guesses: " + " · ".join(avg) + "</sub>"]

    g = next((g for g in goals if not g.yes_no and checked[g.name]), None)
    if g:
        ps = checked[g.name]
        out += ["", f"**🌡️ {g.cfg.get('short', g.what)} each hour: 🔵 guessed vs 🟠 real**", ""]
        out += _chart(g, ps, tz)[:-2] + [""]
        out += ["| Time | Guessed | Real | Miss |", "|---|---|---|---|"]
        for p in reversed(ps[-6:]):
            out.append(f"| {loc(p['for_time']).strftime('%-I %p')} | {_val(g, p['guess'])} | "
                       f"**{_val(g, p['actual'])}** | {miss(g, p)} |")
    with open(os.path.join(root, "RESULTS.md"), "w") as fh:
        fh.write("\n".join(out) + "\n")
