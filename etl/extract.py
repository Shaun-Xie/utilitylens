"""Generate a fictional six-month campus, in hourly UTC intervals."""

import numpy as np
import pandas as pd

from app.database import ROOT

RAW = ROOT / "data/raw"
HOURS = pd.date_range("2025-01-01", "2025-07-01", freq="h", inclusive="left")
RATES = {
    "Electricity": ("kWh", 0.106, 65, 12),
    "Heating": ("MMBtu", 10, 40, 0),
    "Cooling": ("ton-h", 0.12, 50, 0),
    "Water": ("kgal", 5, 25, 0),
    "Sewer": ("kgal", 7, 25, 0),
}
BUILDINGS = [
    ("Atlas Research", "Laboratory", 118000, 1992),
    ("Cedar Hall", "Residence", 94000, 1967),
    ("North Library", "Academic", 126000, 2002),
    ("Elm Commons", "Dining", 48000, 1989),
    ("West Pavilion", "Athletics", 85000, 2008),
    ("Linden Hall", "Residence", 112000, 1973),
    ("Foster Center", "Academic", 72000, 1999),
    ("Union House", "Dining", 55000, 1984),
    ("Meridian Labs", "Laboratory", 75000, 2016),
    ("Stone Hall", "Academic", 62000, 1955),
]


def generate():
    RAW.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(2027)
    t = HOURS
    temp = np.asarray(
        11
        - 14 * np.cos((t.dayofyear - 20) * 2 * np.pi / 365)
        + 5 * np.sin((t.hour - 9) * np.pi / 12)
        + rng.normal(0, 2, len(t))
    )
    pd.DataFrame(
        dict(
            timestamp=t,
            temperature=temp.round(2),
            humidity=rng.integers(35, 95, len(t)),
        )
    ).to_csv(RAW / "weather.csv", index=False)
    buildings = pd.DataFrame(BUILDINGS, columns=["name", "category", "area", "built"])
    buildings.insert(0, "building_id", range(1, 11))
    buildings.to_csv(RAW / "buildings.csv", index=False)
    meters, readings = [], []
    for b in buildings.itertuples():
        busy = (t.hour >= 8) & (t.hour < 19) & (t.dayofweek < 5)
        if b.category == "Residence":
            busy = (t.hour >= 16) | (t.hour < 9)
        load = (0.48 + 0.52 * busy) * np.where(t.month == 6, 0.82, 1)
        size = b.area / 100000
        base = {"Laboratory": 420, "Dining": 300, "Residence": 140}.get(b.category, 182)
        water = size * load * (0.95 if b.category in ["Residence", "Dining"] else 0.32)
        profiles = [
            size * load * (base + 4 * np.maximum(temp - 20, 0)),
            size * (0.15 + 0.18 * np.maximum(17 - temp, 0)) * (0.5 + 0.5 * load),
            size * (3 + 8 * np.maximum(temp - 16, 0)) * load,
            water,
            water * 0.9,
        ]
        for j, (utility, (unit, *_)) in enumerate(RATES.items()):
            meter = b.building_id * 10 + j
            meters.append([meter, b.building_id, utility, unit])
            values = profiles[j] * rng.normal(1, 0.045, len(t))
            if meter == 10:
                values[(t.month == 5) & (t.hour < 6)] *= 1.6
            idx = rng.choice(np.arange(800, len(t)), 8, replace=False)
            values[idx[:4]] = [np.nan, -1, 0, values[idx[3]] * 3]
            values[idx[4:7]] = np.nan
            frame = pd.DataFrame(
                dict(meter_id=meter, timestamp=t, unit=unit, usage=values.round(4))
            )
            readings.extend([frame.drop(idx[0]), frame.iloc[[idx[7]]]])
    pd.DataFrame(meters, columns=["meter_id", "building_id", "utility", "unit"]).to_csv(
        RAW / "meters.csv", index=False
    )
    pd.concat(readings).to_csv(RAW / "readings.csv", index=False)
