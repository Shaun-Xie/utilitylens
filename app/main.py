import pandas as pd
from fastapi import FastAPI, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from .database import ROOT
from .data import dataset, select, demand, performance, PREVIEW

app = FastAPI(title="UtilityLens")
app.mount("/static", StaticFiles(directory=ROOT / "app/static"))
templates = Jinja2Templates(directory=ROOT / "app/templates")
PAGES = {"overview": "Overview"}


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
        overview(m, r, e, ctx)
    return templates.TemplateResponse(
        request=request, name="dashboard.html", context=ctx
    )
