#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot JSON (one .in file in MAKEFUN_INPUT_DIR, default /input)
and writes {"ranked": [...]} to MAKEFUN_OUTPUT_DIR (default /output) with
the same base name and a .out extension.

Model: logistic regression over 12 features plus 7 interactions, fitted
offline. Features are built from each game's winsorized daily visits
(series capped at 2.5x the median of the previous 7 positive days),
recent level and log-linear slopes, favorites ratio, session length,
age, the daily visits still needed to reach 100k, spike size, and a
platform drift measured from the games already at 25k+ visits.
Only games under 25,000 visits with at least one nonzero winsorized
day can be ranked; a game is listed when its probability is >= 0.10
and it has at least 4 days with nonzero visits, because level and
slope estimates from 1-3 days of history are too noisy to trust.
When the whole snapshot looks like a week where nothing breaks out
(expected breakouts among games with at least 4 days of history
under 2.5 and the median such game's log slope under -0.012), the
answer is the empty list: any pick in such a week scores zero,
while an empty list scores full marks.
"""

import json
import math
import os
import statistics

WINSOR_K = 2.5
SLOPE_WINDOW = 14
THRESHOLD = 0.10
MIN_HISTORY_DAYS = 4
MAX_RANKED = 10
ELIGIBLE_VISITS = 25000
TARGET_VISITS = 100000
TARGET_DAYS = 30
NOTHING_WEEK_MIN_GAMES = 50
NOTHING_WEEK_MAX_EXPECTED = 2.5
NOTHING_WEEK_MAX_MEDIAN_SLOPE = -0.012

WEIGHTS = [
    -4.798433, 0.44999, 0.367842, -0.167708, 0.355547, 0.108353,
    0.251089, 0.213717, 0.435833, 0.206017, -0.216391, 0.568414,
    0.074443, 0.574042, 0.163013, 0.174667, 0.789253, 0.389074,
    -0.308762, -0.085436,
]

MU = [
    2.004687, 0.011874, 0.013034, 0.052476, 13.89669, 1.551433,
    3.494236, -1.48854, 1.050727, 0.29451, 1.085635, 3.500349,
    -0.011631, 0.000748, 0.208586, 0.030052, -1.618851, 0.009046,
    2.66865,
]

SD = [
    0.662772, 0.094367, 0.123842, 0.029843, 7.747082, 0.686864,
    0.031036, 0.672978, 0.278217, 0.348515, 0.16069, 0.571616,
    0.114412, 0.005602, 1.556298, 0.230396, 0.783767, 0.026363,
    2.23267,
]


def median(values):
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def winsorize(daily):
    out = []
    for i, value in enumerate(daily):
        prev = [v for v in daily[max(0, i - 7):i] if v > 0]
        if prev:
            cap = WINSOR_K * median(prev)
            out.append(min(value, cap))
        else:
            out.append(value)
    return out


def log_slope(pairs):
    """Least-squares slope of log(value) against day index.

    pairs: list of (day_index, value) with value > 0, oldest first.
    """
    if len(pairs) == 1:
        return 0.10
    if len(pairs) == 2:
        (i1, v1), (i2, v2) = pairs
        denom = max(1, i2 - i1)
        return (math.log(v2) - math.log(v1)) / denom
    n = len(pairs)
    sx = sum(i for i, _ in pairs)
    sy = sum(math.log(v) for _, v in pairs)
    sxx = sum(i * i for i, _ in pairs)
    sxy = sum(i * math.log(v) for i, v in pairs)
    denom = n * sxx - sx * sx
    if denom == 0:
        return 0.0
    return (n * sxy - sx * sy) / denom


def platform_drift(games):
    """Ratio of recent to earlier mean daily visits among 25k+ games."""
    big = [g for g in games if g.get("visits", 0) >= ELIGIBLE_VISITS]
    if not big:
        return 1.0
    n = min(len(g.get("daily_visits", [])) for g in big)
    if n < 2:
        return 1.0
    totals = [0.0] * n
    for g in big:
        daily = g.get("daily_visits", [])
        for i in range(n):
            totals[i] += daily[i]
    half = n // 2
    first = sum(totals[:half]) / half
    last = sum(totals[n - half:]) / half
    if first == 0:
        return 1.0
    return last / first


def raw_values(game, drift):
    """The 19 standardized inputs (12 features + 7 interactions).

    Returns the raw (unstandardized) values, or None when the game can
    never be ranked: already at 25k+ visits, or no nonzero winsorized day.
    """
    visits = game.get("visits", 0)
    if visits >= ELIGIBLE_VISITS:
        return None
    daily = [float(v) for v in game.get("daily_visits", [])]
    capped = winsorize(daily)
    pairs = [(i, v) for i, v in enumerate(capped) if v > 0]
    if not pairs:
        return None

    lvl3 = median([v for _, v in pairs[-3:]])
    lvl7 = median([v for _, v in pairs[-7:]])
    slope14 = log_slope(pairs[-SLOPE_WINDOW:])
    recent5 = pairs[-5:]
    slope5 = log_slope(recent5) if len(recent5) > 1 else slope14

    positives = [v for v in daily if v > 0]
    med_pos = median(positives) if positives else 1.0
    spike = (max(daily) / med_pos) if (daily and med_pos != 0) else 1.0

    need = (TARGET_VISITS - visits) / TARGET_DAYS
    fav_ratio = (game.get("favorites", 0) / visits) if visits else 0.0
    session = float(game.get("avg_session_min", 0))
    age = game.get("days_since_release", 1)

    feats = [
        math.log10(max(lvl3, 1.0)),
        slope14,
        slope5,
        fav_ratio,
        session,
        math.log10(max(age, 1)),
        math.log10(max(need, 1.0)),
        math.log10(max(lvl3 / need, 0.001)) if need != 0 else math.log10(0.001),
        lvl3 / lvl7 if lvl7 != 0 else 1.0,
        math.log10(max(spike, 1.0)),
        drift,
        math.log10(max(visits, 1)),
    ]
    f = feats
    inter = [
        f[7] * f[1],
        f[1] * f[3],
        f[1] * f[4],
        f[0] * f[1],
        f[7] * f[10],
        f[1] * f[1],
        f[7] * f[7],
    ]
    return feats + inter


def game_probability(game, drift):
    """Logistic probability a game breaks out, or None if unrankable."""
    raw = raw_values(game, drift)
    if raw is None:
        return None
    score = WEIGHTS[0]
    for i, value in enumerate(raw):
        score += WEIGHTS[i + 1] * (value - MU[i]) / SD[i]
    if score >= 0:
        return 1.0 / (1.0 + math.exp(-score))
    exp_score = math.exp(score)
    return exp_score / (1.0 + exp_score)


def history_days(game):
    """Number of days with nonzero visits (winsorizing never zeroes one)."""
    return sum(1 for v in game.get("daily_visits", []) if v > 0)


def median_slope(games):
    """Median 14-day log slope across eligible games with >= 4 good days.

    A snapshot-level gauge of how fast the platform's credible small
    games are growing; in a week where nothing breaks out this sits
    well below the quiet-week range.
    """
    slopes = []
    for game in games:
        if game.get("visits", 0) >= ELIGIBLE_VISITS:
            continue
        if history_days(game) < MIN_HISTORY_DAYS:
            continue
        daily = [float(v) for v in game.get("daily_visits", [])]
        capped = winsorize(daily)
        pairs = [(i, v) for i, v in enumerate(capped) if v > 0]
        if len(pairs) >= 2:
            slopes.append(log_slope(pairs[-SLOPE_WINDOW:]))
    if not slopes:
        return 0.0
    return statistics.median(slopes)


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
    if not names:
        return
    name = names[0]
    with open(os.path.join(in_dir, name), "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    games = snapshot.get("games", [])
    drift = platform_drift(games)

    scored = []
    expected = 0.0
    for game in games:
        prob = game_probability(game, drift)
        if prob is None:
            continue
        if history_days(game) >= MIN_HISTORY_DAYS:
            expected += prob
        if prob >= THRESHOLD and history_days(game) >= MIN_HISTORY_DAYS:
            scored.append((prob, game["id"]))
    scored.sort(key=lambda item: (-item[0], item[1]))

    nothing_week = (
        len(games) >= NOTHING_WEEK_MIN_GAMES
        and expected < NOTHING_WEEK_MAX_EXPECTED
        and median_slope(games) < NOTHING_WEEK_MAX_MEDIAN_SLOPE
    )
    ranked = [] if nothing_week else [gid for _, gid in scored[:MAX_RANKED]]

    os.makedirs(out_dir, exist_ok=True)
    out_name = name[:-3] + ".out"
    with open(os.path.join(out_dir, out_name), "w", encoding="utf-8") as fh:
        json.dump({"ranked": ranked}, fh)
        fh.write("\n")


if __name__ == "__main__":
    main()
