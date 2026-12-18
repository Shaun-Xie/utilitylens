import pandas as pd
from fastapi import FastAPI, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from .database import ROOT
from .data import dataset, select, demand, performance, PREVIEW

app = FastAPI(title="UtilityLens")
app.mount("/static", StaticFiles(directory=ROOT / "app/static"))
templates = Jinja2Templates(directory=ROOT / "app/templates")
PAGES = {
    "overview": "Overview",
    "buildings": "Building Performance",
    "operations": "Operations",
    "quality": "Data Quality",
}


def fmt(x, prefix="", digits=0):
    return "—" if pd.isna(x) else f"{prefix}{x:,.{digits}f}"


def chart(title, frame, kind="line", unit=""):
    if isinstance(frame, pd.Series):
        frame = frame.to_frame()
    return dict(
        title=title,
        labels=list(map(str, frame.index)),
        series={
            k: v.round(3).astype(object).where(v.notna(), None).tolist()
            for k, v in frame.items()
        },
        kind=kind,
        unit=unit,
    )


def table(title, frame):
    return title, list(frame.columns), list(frame.itertuples(index=False, name=None))


def overview(m, r, e, ctx):
    electric = m[m.utility == "Electricity"]
    kw = demand(m, r)
    monthly = m.groupby("period")[["billed", "budget"]].sum()
    variance = m.variance.sum()
    ctx["metrics"] = [
        ("Electricity", fmt(electric.volume.sum()) + " kWh", "Total consumption", "ϟ"),
        ("Utility expenses", fmt(m.billed.sum(), "$"), "All utilities", "$"),
        (
            "Peak demand",
            fmt(kw.max()) + " kW",
            kw.idxmax().strftime("%b %d · %H:%M UTC"),
            "∿",
        ),
        (
            "Budget variance",
            fmt(variance, "$"),
            f"{abs(variance / monthly.budget.sum()):.1%} "
            + ("over budget" if variance > 0 else "under budget"),
            "↗",
        ),
        ("Anomalies", fmt(m.anomalies.sum()), "Intervals flagged", "⚠"),
    ]
    trend = (
        electric.groupby("period")
        .volume.sum()
        .rename(index=lambda p: pd.Timestamp(p).strftime("%b"))
    )
    delta = trend.pct_change().iloc[-1]
    ctx.update(
        delta=f"{delta:+.1%} last month vs prior" if pd.notna(delta) else "",
        charts=[
            chart("Electricity consumption", trend.rename("Electricity"), unit="kWh"),
            chart(
                "Utility cost breakdown",
                m.groupby("utility")
                .billed.sum()
                .sort_values(ascending=False)
                .rename("Cost"),
                "doughnut",
                "$",
            ),
            chart(
                "Highest electricity use",
                electric.groupby("name").volume.sum().nlargest(5).rename("Electricity"),
                "horizontal",
                "kWh",
            ),
            chart(
                "Monthly expenses",
                monthly.rename(columns={"billed": "Actual", "budget": "Budget"}),
                "bar",
                "$",
            ),
        ],
        tables=[
            table(
                "Recent alerts",
                e.head(8)[["timestamp", "name", "utility", "event", "description"]],
            )
        ],
    )


@app.get("/")
@app.get("/dashboard/{page}")
def dashboard(
    request: Request,
    page: str = "overview",
    start: str = "2025-01",
    end: str = "2025-06",
    building: str = "",
    utility: str = "",
    event: str = "",
):
    if page not in PAGES:
        raise HTTPException(404)
    d = dataset()
    if page == "operations" and not utility:
        utility = "Electricity"
    if page in ("overview", "buildings"):
        utility = "" if page == "overview" else "Electricity"
    ctx = dict(
        page=page,
        pages=PAGES,
        preview=PREVIEW,
        months=sorted(d["monthly"].period.unique()),
        buildings=sorted(d["buildings"].name),
        utilities=list(d["rates"].utility),
        start=start,
        end=end,
        building=building,
        utility=utility,
        event=event,
    )
    m, r, e = select(start, end, building, utility)
    ctx["empty"] = m.empty
    if not m.empty:
        HANDLERS[page](m, r, e, ctx)
    return templates.TemplateResponse(
        request=request, name="dashboard.html", context=ctx
    )


def buildings(m, r, e, ctx):
    by = performance(m).sort_values("volume", ascending=False)
    weather = dataset()["weather"].set_index("timestamp")
    hourly = weather.join(demand(m, r).rename("kWh"), how="inner")
    buckets = (hourly.temperature / 5).round() * 5
    ctx["charts"] = [
        chart(
            "Electricity by building",
            by.set_index("name").volume.rename("Total"),
            "horizontal",
            "kWh",
        ),
        chart(
            "Electricity per square foot",
            by.set_index("name").per_ft2.rename("Intensity"),
            "horizontal",
            "kWh/ft²",
        ),
        chart(
            "Monthly electricity",
            m.pivot(index="period", columns="name", values="volume"),
            unit="kWh",
        ),
        chart(
            "Mean hourly use by temperature",
            hourly.groupby(buckets).kWh.mean(),
            "bar",
            "kWh · °C bins",
        ),
        chart(
            "Building type totals",
            by.groupby("category").volume.sum().rename("Total"),
            "bar",
            "kWh",
        ),
    ]
    ctx["tables"] = [table("Building comparison · electricity", by)]


EVENTS = ["Spike", "Overnight", "Low", "Missing", "Invalid", "Duplicate"]
EVENT_COLS = ["timestamp", "name", "meter_id", "utility", "event", "description"]


def quality_summary(m):
    q = m.groupby(["name", "meter_id", "utility"], as_index=False)[
        ["slots", "valid", "estimated", "missing", "invalid", "duplicates", "anomalies"]
    ].sum()
    q["completeness_pct"] = 100 * q.valid / q.slots
    return q


def quality(m, r, e, ctx):
    q = quality_summary(m)
    ctx["metrics"] = [
        ("Hourly slots", fmt(q.slots.sum()), "Expected records", "#"),
        (
            "Completeness",
            f"{q.valid.sum() / q.slots.sum():.2%}",
            fmt(q.valid.sum()) + " valid",
            "✓",
        ),
        (
            "Missing",
            fmt(q.missing.sum()),
            fmt(q.estimated.sum()) + " estimates overall",
            "∅",
        ),
        ("Duplicates", fmt(q.duplicates.sum()), "First retained", "≡"),
        ("Invalid", fmt(q.invalid.sum()), "Excluded from valid", "×"),
        ("Anomalies", fmt(q.anomalies.sum()), "Kept for review", "⚠"),
    ]
    ctx["events"] = EVENTS
    if ctx["event"]:
        e = e[e.event == ctx["event"]]
    ctx["tables"] = [
        table("Validation events · latest 200", e[EVENT_COLS].head(200)),
        table("Meter quality", q),
    ]


def operations(m, r, e, ctx):
    unit = m.unit.iloc[0]
    hourly = r.groupby("timestamp").volume.sum(min_count=1)
    recent = hourly.tail(168).rename(unit).to_frame()
    recent["24-hour mean"] = hourly.rolling(24).mean()
    ctx["charts"] = [
        chart("Last seven days", recent, unit=unit),
        chart(
            "Average by hour · UTC",
            hourly.groupby(hourly.index.hour).mean().rename(unit),
            "bar",
            unit,
        ),
    ]
    ctx["tables"] = [
        table(
            "Top hourly demand · kW" if unit == "kWh" else "Peak hourly usage",
            hourly.nlargest(10).rename("kW" if unit == "kWh" else unit).reset_index(),
        ),
        table("Recent alerts", e[EVENT_COLS].head(30)),
        table(
            "Last 24 hours · " + unit,
            r[r.timestamp > hourly.index.max() - pd.Timedelta(hours=24)]
            .sort_values("timestamp", ascending=False)[
                ["timestamp", "meter_id", "usage", "estimate", "flag"]
            ]
            .fillna("—"),
        ),
    ]


@app.get("/api/replay")
def replay(
    start: str = "2025-01",
    end: str = "2025-06",
    building: str = "",
    utility: str = "Electricity",
    cursor: int = 0,
):
    d = dataset()
    t = pd.Timestamp(start + "-01") + pd.Timedelta(hours=cursor)
    if cursor < 0 or t.strftime("%Y-%m") > end:
        return []
    rows = d["readings"].loc[lambda x: x.timestamp == t].merge(d["meters"])
    rows = rows[rows.utility == (utility or "Electricity")]
    if building:
        rows = rows[rows.name == building]
    return (
        rows[["timestamp", "name", "meter_id", "volume", "unit", "flag"]]
        .fillna("—")
        .to_dict("records")
    )


HANDLERS = {
    "overview": overview,
    "buildings": buildings,
    "operations": operations,
    "quality": quality,
}
