import pandas as pd
import pymssql
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from reports.exports import FILES, router

from .data import (
    PREVIEW,
    dataset,
    demand,
    performance,
    quality_summary,
    reconciliation,
    select,
)
from .database import ROOT

app = FastAPI(title="UtilityLens")
app.include_router(router)
app.mount("/static", StaticFiles(directory=ROOT / "app/static"))
templates = Jinja2Templates(directory=ROOT / "app/templates")
PAGES = {
    "overview": "Overview",
    "buildings": "Building Performance",
    "operations": "Operations",
    "financial": "Financial Analysis",
    "capital": "Capital Investment",
    "quality": "Data Quality",
    "reports": "Reports",
}


@app.exception_handler(pymssql.Error)
@app.exception_handler(FileNotFoundError)
async def unavailable(request, exc):
    return PlainTextResponse(
        "Data unavailable. Check SQL Server or the preview files and run the ETL command in README.md.",
        status_code=503,
    )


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
            "operations",
        ),
        (
            "Budget variance",
            fmt(variance, "$"),
            f"{abs(variance / monthly.budget.sum()):.1%} "
            + ("over budget" if variance > 0 else "under budget"),
            "capital",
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
    if page == "capital":
        capital(d, request.query_params, ctx)
        return templates.TemplateResponse(
            request=request, name="dashboard.html", context=ctx
        )
    m, r, e = select(start, end, building, utility)
    ctx["empty"] = m.empty
    if page == "reports":
        ctx.update(files=FILES, query=request.url.query)
    elif not m.empty:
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
    months = d["monthly"].period.unique()
    if start not in months or end not in months or not 0 <= cursor < 24 * 366:
        raise HTTPException(
            422, "Choose a demo month and an hourly cursor within one year"
        )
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


def financial(m, r, e, ctx):
    by = m.groupby("name", as_index=False)[["billed", "budget", "variance"]].sum()
    by["variance_pct"] = 100 * by.variance / by.budget
    ctx["metrics"] = [
        ("Expenses", fmt(m.billed.sum(), "$"), "Billed", "$"),
        ("Budget", fmt(m.budget.sum(), "$"), "Allocated", "$"),
        (
            "Variance",
            fmt(m.variance.sum(), "$"),
            f"{m.variance.sum() / m.budget.sum():+.2%} of budget",
            "capital",
        ),
        ("Review", fmt((m.gap.abs() >= 0.01).sum()), "Bills off by ≥ $0.01", "⚠"),
    ]
    ctx["charts"] = [
        chart(
            "Actual vs budget",
            m.groupby("period")[["billed", "budget"]].sum(),
            "bar",
            "$",
        ),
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
            "Expenses by building",
            m.pivot_table(
                index="period", columns="name", values="billed", aggfunc="sum"
            ),
            unit="$",
        ),
    ]
    ctx["tables"] = [
        table(
            "Building variance · positive is over budget",
            by.sort_values("variance", ascending=False),
        ),
        table("Billing reconciliation · billed less expected ($)", reconciliation(m)),
        table(
            "Monthly rates · USD per unit, per meter and per peak kW",
            m[["utility", "unit", "rate", "fixed", "demand"]].drop_duplicates(),
        ),
    ]


def capital(d, params, ctx):
    from analytics.financial import investment

    examples = d["projects"].merge(d["buildings"])
    examples["payback"] = examples.investment / (examples.energy + examples.maintenance)
    ctx["tables"] = [
        table(
            "Proposed upgrades · annual savings in USD",
            examples[
                [
                    "name",
                    "project",
                    "installed",
                    "investment",
                    "energy",
                    "maintenance",
                    "years",
                    "payback",
                ]
            ],
        )
    ]
    base = examples.iloc[0]
    defaults = [base.investment, base.energy, base.maintenance, base.years, 5]
    labels = [
        "Initial investment ($)",
        "Annual energy savings ($)",
        "Annual maintenance savings ($)",
        "Lifetime (years)",
        "Discount (%)",
    ]
    values = [
        params.get(k, v)
        for k, v in zip(
            ["cost", "energy", "maintenance", "years", "discount"], defaults
        )
    ]
    ctx["inputs"] = list(
        zip(["cost", "energy", "maintenance", "years", "discount"], labels, values)
    )
    try:
        cost, energy, maintenance, years, discount = map(float, values)
        if max(abs(cost), abs(energy), abs(maintenance)) > 1e12 or cost < 0.01:
            raise ValueError(
                "Use at least one cent of investment and amounts within ±1 trillion."
            )
        res = investment(cost, energy, maintenance, years, discount)
    except ValueError as exc:
        ctx["error"] = str(exc)
        return
    ctx["metrics"] = [
        ("Annual savings", fmt(res["annual"], "$"), "Combined", "$"),
        (
            "Payback",
            fmt(res["payback"], digits=2) if res["payback"] else "Never",
            "Years · simple",
            "capital",
        ),
        ("Net savings", fmt(res["net"], "$"), "Lifetime", "$"),
        ("Simple ROI", fmt(res["roi"], digits=1) + "%", "Lifetime", "capital"),
        ("NPV", fmt(res["npv"], "$"), "Discounted", "$"),
    ]
    ctx["charts"] = [
        chart(
            "Cumulative cash flow by year",
            pd.Series(
                [res["annual"] * t - cost for t in range(int(years) + 1)],
                name="Undiscounted",
            ),
            unit="$",
        )
    ]


HANDLERS["financial"] = financial
