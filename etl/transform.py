import numpy as np
import pandas as pd

from .extract import HOURS, RAW


def read(name, columns):
    df = pd.read_csv(RAW / f"{name}.csv")
    if list(df) != columns.split():
        raise ValueError(f"Unexpected columns in {name}")
    for key in ["meter_id", "building_id"]:
        if key in df:
            df[key] = df[key].astype(str).str.strip().astype(int)
    if "timestamp" in df:
        df.timestamp = pd.to_datetime(df.timestamp, utc=True).dt.tz_localize(None)
        if not df.timestamp.isin(HOURS).all():
            raise ValueError("Expected hourly readings in demo window")
    return df


def clean(raw, meters, hours=HOURS, threshold=6):
    keys = ["meter_id", "timestamp"]
    units = meters.set_index("meter_id").unit
    if not raw.meter_id.isin(units.index).all():
        raise ValueError("Unknown meter")
    dup = raw.duplicated(keys)
    duplicates = raw.loc[dup, keys].assign(
        event="Duplicate", description="First row retained"
    )
    grid = pd.MultiIndex.from_product([units.index, hours], names=keys)
    r = raw[~dup].set_index(keys).reindex(grid).reset_index()
    x = pd.to_numeric(r.usage, errors="coerce")
    invalid = (r.usage.notna() & (~np.isfinite(x) | (x < 0))) | (
        (r.unit.notna() | r.usage.notna()) & r.unit.ne(r.meter_id.map(units))
    )
    x = x.mask(invalid)
    # Compare the same hour of the week over the previous four weeks.
    groups = [r.meter_id, r.timestamp.dt.dayofweek, r.timestamp.dt.hour]
    history = x.groupby(groups).rolling(4, min_periods=3)

    def previous(stat):
        return (
            stat.groupby(level=[0, 1, 2]).shift().droplevel([0, 1, 2]).reindex(x.index)
        )

    baseline = previous(history.mean())
    spread = previous(history.std()).clip(lower=baseline * 0.08)
    high = x > baseline + threshold * spread
    low = x < baseline - threshold * spread
    r["flag"] = np.select(
        [invalid, x.isna(), high & (r.timestamp.dt.hour < 6), high, low],
        ["Invalid", "Missing", "Overnight", "Spike", "Low"],
        default="Measured",
    )
    r = r.drop(columns="unit")
    r["usage"] = x
    r["estimate"] = baseline.where(x.isna()).round(4)
    events = r.loc[r.flag != "Measured", keys + ["flag"]].rename(
        columns={"flag": "event"}
    )
    events["description"] = events.event.map(
        {
            "Missing": "Absent or blank interval",
            "Invalid": "Negative, nonnumeric or wrong unit",
        }
    )
    events.description = events.description.fillna(
        "Outside same-hour band · baseline "
        + baseline.round(3).astype(str)
        + " "
        + r.meter_id.map(units)
    )
    return r, pd.concat([events, duplicates], ignore_index=True)
