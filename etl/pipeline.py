import argparse

import numpy as np
import pandas as pd

from analytics.financial import charges
from app.database import DATA

from .extract import HOURS, RATES, generate
from .transform import clean, read


def prepare():
    buildings = read("buildings", "building_id name category area built")
    meters = read("meters", "meter_id building_id utility unit")
    weather = read("weather", "timestamp temperature humidity")
    if (
        not weather.timestamp.sort_values()
        .reset_index(drop=True)
        .equals(pd.Series(HOURS))
    ):
        raise ValueError("Weather must cover every hour once")
    if not meters.building_id.isin(buildings.building_id).all() or any(
        RATES[u][0] != v for u, v in zip(meters.utility, meters.unit)
    ):
        raise ValueError("Invalid meter metadata")
    raw = read("readings", "meter_id timestamp unit usage")
    readings, events = clean(raw, meters)
    rates = pd.DataFrame(
        [(u, *v[1:]) for u, v in RATES.items()],
        columns=["utility", "rate", "fixed", "demand"],
    )
    values = readings.usage.fillna(readings.estimate)
    monthly = (
        values.groupby([readings.meter_id, readings.timestamp.dt.strftime("%Y-%m")])
        .agg(["sum", "max"])
        .reset_index()
    )
    monthly.columns = ["meter_id", "period", "volume", "peak"]
    m = monthly.merge(meters).merge(rates)
    expected = charges(m.volume, m.peak, m.rate, m.fixed, m.demand)
    rng = np.random.default_rng(81)
    keys = ["meter_id", "period"]
    bills = m[keys].assign(billed_volume=m.volume.round(4), billed=expected.copy())
    bills.loc[(m.meter_id == 10) & (m.period == "2025-05"), "billed"] += 1950
    bills.loc[(m.meter_id == 31) & (m.period == "2025-02"), "billed"] -= 425
    budgets = m[keys].assign(
        budget=(
            expected
            * rng.uniform(0.91, 1.12, len(m))
            * np.where(m.building_id == 1, 0.91, 1)
        ).round(2)
    )
    projects = pd.DataFrame(
        [
            (1, "Air handler controls", 1992, 78000, 15400, 2600, 12),
            (3, "LED retrofit", 2002, 44000, 9800, 1400, 10),
            (6, "Boiler replacement", 1999, 168000, 18500, 4200, 20),
        ],
        columns=[
            "building_id",
            "project",
            "installed",
            "investment",
            "energy",
            "maintenance",
            "years",
        ],
    )
    frames = dict(
        buildings=buildings,
        rates=rates,
        meters=meters,
        weather=weather,
        readings=readings,
        events=events,
        bills=bills,
        budgets=budgets,
        projects=projects,
    )
    DATA.mkdir(parents=True, exist_ok=True)
    for name, frame in frames.items():
        frame.to_csv(DATA / f"{name}.csv", index=False)
    print("Input rows", len(raw))
    print(
        "Valid",
        values.size - readings.usage.isna().sum(),
        "Estimated",
        readings.estimate.count(),
    )
    print(events.event.value_counts())
    return frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--files-only", action="store_true")
    args = parser.parse_args()
    if args.generate:
        generate()
    tables = prepare()
    if not args.files_only:
        from .load import load

        load(tables)
