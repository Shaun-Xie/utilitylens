import os
from functools import lru_cache

import pandas as pd

from analytics.financial import charges

from .database import DATA, connect

PREVIEW = os.getenv("UTILITY_CSV") == "1"
TABLES = "buildings meters rates weather readings bills budgets projects events".split()


@lru_cache(maxsize=1)
def dataset():
    if PREVIEW:
        d = {k: pd.read_csv(DATA / f"{k}.csv") for k in TABLES}
    else:
        with connect() as db:
            cur = db.cursor()
            d = {}
            for k in TABLES:
                cur.execute(f"SELECT * FROM [{k}]")
                d[k] = pd.DataFrame.from_records(
                    cur.fetchall(),
                    columns=[c[0] for c in cur.description],
                    coerce_float=True,
                )
    for key in ("readings", "events", "weather"):
        d[key]["timestamp"] = pd.to_datetime(d[key]["timestamp"])
    meters = d["meters"].merge(d["buildings"])
    r = d["readings"]
    r["period"] = r.timestamp.dt.strftime("%Y-%m")
    r["volume"] = r.usage.fillna(r.estimate)
    r["anomaly"] = r.flag.isin(["Low", "Spike", "Overnight"]).astype(int)
    r["missing"] = r.flag.eq("Missing")
    r["invalid"] = r.flag.eq("Invalid")
    keys = ["meter_id", "period"]
    m = (
        r.groupby(keys)
        .agg(
            volume=("volume", "sum"),
            peak_kw=("volume", "max"),
            slots=("flag", "size"),
            valid=("usage", "count"),
            estimated=("estimate", "count"),
            missing=("missing", "sum"),
            invalid=("invalid", "sum"),
            anomalies=("anomaly", "sum"),
        )
        .reset_index()
    )
    events = d["events"].merge(meters)
    events["period"] = events.timestamp.dt.strftime("%Y-%m")
    duplicates = (
        events[events.event == "Duplicate"].groupby(keys).size().rename("duplicates")
    )
    m = (
        m.join(duplicates, on=keys)
        .fillna({"duplicates": 0})
        .merge(meters)
        .merge(d["rates"])
        .merge(d["bills"], on=keys)
        .merge(d["budgets"], on=keys)
    )
    m.loc[m.utility != "Electricity", "peak_kw"] = 0
    m["expected"] = charges(m.volume, m.peak_kw, m.rate, m.fixed, m.demand)
    m["gap"] = (m.billed - m.expected).round(2)
    m["variance"] = (m.billed - m.budget).round(2)
    m["variance_pct"] = 100 * m.variance / m.budget.replace(0, float("nan"))
    m["date"] = pd.to_datetime(m.period + "-01")
    d.update(
        monthly=m,
        events=events.sort_values("timestamp", ascending=False),
        readings=r,
        meters=meters,
    )
    return d


def select(start, end, building, utility):
    d = dataset()
    m = d["monthly"]
    m = m[m.period.between(start, end)]
    if building:
        m = m[m.name == building]
    if utility:
        m = m[m.utility == utility]
    ids = m.meter_id.unique()

    def subset(frame):
        return frame[frame.period.between(start, end) & frame.meter_id.isin(ids)]

    return m, subset(d["readings"]), subset(d["events"])


def performance(m):
    by = m.groupby(["name", "category", "area", "utility", "unit"], as_index=False)[
        ["volume", "billed", "budget", "variance"]
    ].sum()
    by["per_ft2"] = by.volume / by.area
    by["variance_pct"] = 100 * by.variance / by.budget.replace(0, float("nan"))
    return by


def demand(m, r):
    ids = m.loc[m.utility == "Electricity", "meter_id"]
    return r[r.meter_id.isin(ids)].groupby("timestamp").volume.sum(min_count=1)


def quality_summary(m):
    q = m.groupby(["name", "meter_id", "utility"], as_index=False)[
        ["slots", "valid", "estimated", "missing", "invalid", "duplicates", "anomalies"]
    ].sum()
    q["completeness_pct"] = 100 * q.valid / q.slots
    return q


def reconciliation(m):
    result = m[
        [
            "period",
            "name",
            "utility",
            "unit",
            "volume",
            "billed_volume",
            "expected",
            "billed",
            "gap",
        ]
    ].copy()
    result["review"] = result.gap.abs() >= 0.01
    return result.sort_values("gap", key=lambda s: s.abs(), ascending=False)
