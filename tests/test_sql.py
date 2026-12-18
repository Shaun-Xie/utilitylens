"""Run explicitly after loading a SQL Server demo database."""

import os

import pytest

from app.database import ROOT, connect


@pytest.mark.skipif(os.getenv("CHECK_SQL") != "1", reason="Requires seeded SQL Server")
def test_sql_reports():
    with connect() as db:
        cur = db.cursor()
        cur.execute(
            "SELECT COUNT(*),SUM(slots),SUM(valid),SUM(anomalies),SUM(billed) FROM dbo.monthly"
        )
        rows, slots, valid, flags, cost = cur.fetchone()
        assert (rows, slots, valid, flags) == (300, 217200, 216950, 2613)
        assert float(cost) == pytest.approx(1659267.92, abs=0.01)
        cur.execute((ROOT / "sql/queries.sql").read_text())
        result_sets = 0
        while True:
            assert cur.fetchall()
            result_sets += 1
            if not cur.nextset():
                break
        assert result_sets == 9
