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


def _judge(g, p):
    """(robot result, dumb result, winner) for one checked forecast."""
    if g.yes_no:
        truth = p["actual"] in (True, "True")
        r = (p["guess"] in (True, "True")) == truth
        d = (p["baseline"] in (True, "True")) == truth
        return ("✅ right" if r else "❌ wrong"), ("✅ right" if d else "❌ wrong"), \
            ("tie" if r == d else "🤖" if r else "🪨")
    a = float(p["actual"])
    r, d = abs(float(p["guess"]) - a), abs(float(p["baseline"]) - a)
    win = "tie" if abs(r - d) < 0.05 else "🤖" if r < d else "🪨"
    return f"off {r:.1f}", f"off {d:.1f}", win


def write_results(root, cfg, goals, log):
    """RESULTS.md: a plain diary of every checked forecast, newest first."""
    tz = ZoneInfo(cfg["location"].get("timezone", "UTC"))
    by = {g.name: g for g in goals}
    done = [p for p in log if p["actual"] != "" and p["goal"] in by]
    days = {}
    for p in done:
        days.setdefault(parse(p["made_at"]).astimezone(tz).date(), []).append(p)

    out = ["# Results diary", "",
           "Every forecast the robot made, once the answer was known. Newest first.",
           "",
           "- **For** = the time being predicted. **Really** = what actually happened",
           "- **Robot** = RiverOracle, **Dumb** = the \"same as now\" guess",
           "- **off 2.1** = missed by 2.1 (°F or mph). Smaller is better.",
           "- 🤖 = robot was closer, 🪨 = dumb guess was closer",
           ""]
    if not done:
        out.append("_Nothing checked yet. The first answers arrive within an hour._")
    for day in sorted(days, reverse=True):
        ps = days[day]
        wins = [_judge(by[p["goal"]], p)[2] for p in ps]
        out += [f"## {day.strftime('%A %b %-d')}",
                "",
                f"**Robot won {wins.count('🤖')}, dumb guess won {wins.count('🪨')}, "
                f"ties {wins.count('tie')}**",
                ""]
        for g in goals:
            gp = sorted((p for p in ps if p["goal"] == g.name),
                        key=lambda p: p["made_at"], reverse=True)
            if not gp:
                continue
            out += [f"### {g.what}", "",
                    "| For | Robot said | Dumb said | Really | Robot | Dumb | Winner |",
                    "|---|---|---|---|---|---|---|"]
            for p in gp:
                r, d, w = _judge(g, p)
                when = parse(p["for_time"]).astimezone(tz).strftime("%-I %p")
                out.append(f"| {when} | {_show(g, p['guess'])} | {_show(g, p['baseline'])} | "
                           f"**{_show(g, p['actual'])}** | {r} | {d} | {w} |")
            out.append("")
    with open(os.path.join(root, "RESULTS.md"), "w") as fh:
        fh.write("\n".join(out) + "\n")
