"""Transparent Medini-inspired feature engine for Gold MCX.

This is a research heuristic, NOT a validated market model. Classical graha drishti,
sign dignity and transit-to-reference-chart contacts are represented as measurable
features. Directional signs/weights are exposed below so they can be backtested;
they are not claimed to be canonical or proven financial rules.
"""
from math import fabs

# Traditional sign dignity. Values are relative feature strengths, not price forecasts.
OWN = {
    "Sun": [4], "Moon": [3], "Mars": [0, 7], "Mercury": [2, 5],
    "Jupiter": [8, 11], "Venus": [1, 6], "Saturn": [9, 10],
}
EXALT = {"Sun": 0, "Moon": 1, "Mars": 9, "Mercury": 5,
         "Jupiter": 3, "Venus": 11, "Saturn": 6}
DEBIL = {"Sun": 6, "Moon": 7, "Mars": 3, "Mercury": 11,
         "Jupiter": 9, "Venus": 5, "Saturn": 0}

# Exploratory directional hypothesis, kept explicit for audit/backtesting.
NATURE = {"Sun": 0.10, "Moon": 0.05, "Mars": -0.30, "Mercury": 0.05,
          "Jupiter": 0.30, "Venus": 0.25, "Saturn": -0.30,
          "Rahu": -0.10, "Ketu": -0.10}
ORB = 3.0
ASPECTS = {
    "Sun": (0, 180), "Moon": (0, 180), "Mercury": (0, 180),
    "Venus": (0, 180), "Mars": (0, 90, 180, 210),
    "Jupiter": (0, 120, 180, 240), "Saturn": (0, 60, 180, 270),
    "Rahu": (0, 180), "Ketu": (0, 180),
}
# Target grahas are given a slightly higher feature relevance than chart angles.
TARGET_WEIGHT = {"Ascendant": 1.15, "Sun": 1.0, "Moon": 1.15,
                 "Mars": 0.9, "Mercury": 0.9, "Jupiter": 1.1,
                 "Venus": 1.0, "Saturn": 1.0, "Rahu": 0.8, "Ketu": 0.8}

def _distance(a, b):
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)

def _dignity(name, longitude):
    sign = int((longitude % 360.0) // 30)
    if EXALT.get(name) == sign:
        return 1.25
    if DEBIL.get(name) == sign:
        return 0.75
    if sign in OWN.get(name, []):
        return 1.10
    return 1.0

def score_transits(transits, natal):
    """Return bounded directional hypothesis score and auditable components."""
    raw = 0.0
    detail = []
    for planet, pdata in transits.items():
        if planet not in NATURE:
            continue
        lon = float(pdata["lon"])
        base = NATURE[planet] * _dignity(planet, lon)
        if pdata.get("retro"):
            # Retrograde is a separate volatility/uncertainty feature; do not flip direction.
            base *= 0.85
        for target, target_lon in natal.items():
            if target in ("Uranus", "Neptune", "Pluto"):
                continue
            candidates = ASPECTS.get(planet, (0, 180))
            best = min((_distance(lon, float(target_lon) + a), a) for a in candidates)
            orb, angle = best
            if orb > ORB:
                continue
            strength = (1.0 - orb / ORB) * TARGET_WEIGHT.get(target, 0.8)
            # A tighter aspect matters more; applying/separating status is not guessed
            # because natal target speed is not available in the reference data.
            contribution = base * strength
            raw += contribution
            detail.append({"transit": planet, "target": target, "aspect": angle,
                           "orb": round(orb, 3), "contribution": round(contribution, 4)})
    # Scale to a readable bounded index; preserve sign and relative magnitude.
    score = max(-10.0, min(10.0, raw * 3.0))
    return score, detail

def directional_windows(points, threshold=0.35):
    """Group consecutive samples into non-overlapping, half-open bias windows.

    Each sample represents the interval beginning at its timestamp and ending
    at the next sample timestamp. The final sample uses the last observed
    cadence. Thus a 09:00 sample followed by 09:15 belongs to [09:00, 09:15).
    """
    if not points:
        return [], []
    if len(points) > 1:
        cadence = points[-1][0] - points[-2][0]
    else:
        from datetime import timedelta
        cadence = timedelta(minutes=15)
    if cadence.total_seconds() <= 0:
        raise ValueError("Sample timestamps must be strictly increasing")

    buy, sell = [], []
    active = None
    start = None
    values = []

    def finish(end_time):
        nonlocal active, start, values
        if active and values:
            item = (sum(values) / len(values), start, end_time)
            (buy if active == "BUY" else sell).append(item)
        active, start, values = None, None, []

    previous_time = None
    for timestamp, score in points:
        if previous_time is not None and timestamp <= previous_time:
            raise ValueError("Sample timestamps must be strictly increasing")
        side = "BUY" if score >= threshold else "SELL" if score <= -threshold else None
        if side != active:
            finish(timestamp)
            if side:
                active, start, values = side, timestamp, [score]
        elif side:
            values.append(score)
        previous_time = timestamp

    finish(points[-1][0] + cadence)
    return buy, sell
