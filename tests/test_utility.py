from io import BytesIO, StringIO

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from analytics.financial import charges, investment
from app import data
from app.main import app
from etl.extract import generate
from etl.pipeline import prepare
from etl.transform import clean


@pytest.fixture
def sample():
    hours = pd.date_range("2025-01-01", periods=5, freq="7D")
    meters = pd.DataFrame({"meter_id": [10], "unit": ["kWh"]})
    raw = pd.DataFrame(
        {
            "meter_id": 10,
            "timestamp": hours,
            "usage": [10, 10, 10, 10, 0],
            "unit": "kWh",
        }
    )
    return raw, meters, hours


def test_invalid_units_and_values(sample):
    raw, meters, hours = sample
    raw.loc[0, "unit"] = "kW"
    raw.loc[1, "usage"] = -1
    r, _ = clean(raw, meters, hours)
    assert r.flag.tolist()[:2] == ["Invalid", "Invalid"]
    assert r.usage.isna().sum() == 2


def test_duplicate_first_wins(sample):
    raw, meters, hours = sample
    r, e = clean(pd.concat([raw, raw.iloc[:1].assign(usage=99)]), meters, hours)
    assert len(r) == 5 and r.usage.iloc[0] == 10
    assert (e.event == "Duplicate").sum() == 1


def test_missing_is_not_zero(sample):
    raw, meters, hours = sample
    r, _ = clean(raw.iloc[:-1], meters, hours)
    assert r.flag.iloc[-1] == "Missing" and pd.isna(r.usage.iloc[-1])
    assert r.estimate.iloc[-1] == 10
    r, _ = clean(raw, meters, hours)
    assert r.usage.iloc[-1] == 0 and r.flag.iloc[-1] == "Low"


def test_peak_charge():
    assert charges(200, 12, 0.1, 25, 9) == 153
    assert charges(200, 12, 0.1, 25, 0) == 45


def test_capital():
    scenario = investment(100, 50, 10, 2, 0)
    assert scenario["payback"] == pytest.approx(100 / 60)
    assert scenario["roi"] == scenario["npv"] == 20
    assert investment(100, 50, 10, 2, 5)["npv"] < 20


def test_unprofitable():
    assert investment(10, 0, 0, 1, 2)["payback"] is None
    assert investment(10, -1, 0, 1, 2)["net"] == -11
    with pytest.raises(ValueError):
        investment(0, 0, 0, 1, 2)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp("demo")
    with pytest.MonkeyPatch.context() as patch:
        for module in ("extract", "transform"):
            patch.setattr("etl." + module + ".RAW", root / "raw")
        patch.setattr("etl.pipeline.DATA", root / "processed")
        patch.setattr(data, "DATA", root / "processed")
        patch.setattr(data, "PREVIEW", True)
        data.dataset.cache_clear()
        generate()
        prepare()
        yield TestClient(app)
        data.dataset.cache_clear()


def test_replay(client):
    row = client.get("/api/replay?cursor=1&building=Cedar+Hall").json()
    assert len(row) == 1 and row[0]["timestamp"].endswith("01:00:00")
    assert row[0]["unit"] == "kWh"


def test_reports(client):
    params = dict(start="2025-06", building="Atlas Research", utility="Electricity")
    for file in ("monthly", "buildings", "quality", "billing"):
        response = client.get(f"/reports/{file}.csv", params=params)
        frame = pd.read_csv(StringIO(response.text))
        assert len(frame) == 1 and frame.name.iloc[0] == "Atlas Research"
    book = load_workbook(
        BytesIO(client.get("/reports/utilitylens.xlsx", params=params).content)
    )
    assert len(book.sheetnames) == 8 and book["Meter Readings"].max_row == 721
    assert book["Executive Summary"]["E2"].value.startswith("=SUMIFS")
    assert f"{frame.volume.iloc[0]:,.0f} kWh" in client.get("/", params=params).text
