from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, HTTPException, Response

from app.data import dataset, performance, quality_summary, reconciliation, select

from .excel import workbook

router = APIRouter()
FILES = {
    "monthly.csv": "Monthly utility performance",
    "buildings.csv": "Building performance",
    "billing.csv": "Billing reconciliation",
    "quality.csv": "Data quality summary",
    "utilitylens.xlsx": "Excel analysis workbook",
    "powerbi.zip": "Power BI tables",
}


@router.get("/reports/{file}")
def download(
    file: str,
    start: str = "2025-01",
    end: str = "2025-06",
    building: str = "",
    utility: str = "",
):
    m, r, e = select(start, end, building, utility)
    if file not in FILES or m.empty:
        raise HTTPException(404, "No matching report data")
    frames = {
        "monthly.csv": m,
        "buildings.csv": performance(m),
        "billing.csv": reconciliation(m),
        "quality.csv": quality_summary(m),
    }
    mime = "text/csv"
    if file in frames:
        payload = frames[file].round(6).to_csv(index=False)
    else:
        d = dataset()
        hourly = r.merge(d["meters"][["meter_id", "unit", "building_id", "utility"]])
        if file.endswith("xlsx"):
            payload = workbook(
                m,
                hourly,
                frames["buildings.csv"],
                frames["billing.csv"],
                d["projects"],
                frames["quality.csv"],
            )
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            stream = BytesIO()
            with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
                hourly["date"] = hourly.timestamp.dt.normalize()
                for name, frame in {
                    "Monthly": m,
                    "Hourly": hourly,
                    "Buildings": d["buildings"][
                        d["buildings"].building_id.isin(m.building_id)
                    ],
                }.items():
                    archive.writestr(name + ".csv", frame.round(6).to_csv(index=False))
            mime = "application/zip"
            payload = stream.getvalue()
    return Response(
        payload,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{file}"'},
    )
