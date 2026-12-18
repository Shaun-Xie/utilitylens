from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

MONEY = '"$"#,##0.00;[Red]("$"#,##0.00)'
CURRENCY = "billed budget expected variance gap investment energy maintenance annual net npv".split()


def workbook(monthly, readings, buildings, bills, projects, quality):
    wb = Workbook()
    wb.remove(wb.active)

    def sheet(name, frame):
        ws = wb.create_sheet(name)
        ws.freeze_panes = "B2"
        ws.append(list(frame.columns))
        for cell in ws[1]:
            cell.fill = PatternFill("solid", fgColor="123459")
            cell.font = Font(bold=True, color="FFFFFF")
            ws.column_dimensions[cell.column_letter].width = max(
                18, len(cell.value) + 4
            )
        for row in frame.itertuples(index=False, name=None):
            ws.append(tuple(None if pd.isna(x) else x for x in row))
        for i, key in enumerate(frame.columns, 1):
            fmt = None
            if key in CURRENCY:
                fmt = MONEY
            elif key == "timestamp":
                fmt = "yyyy-mm-dd hh:mm"
                ws.column_dimensions[get_column_letter(i)].width = 24
            elif key == "date":
                fmt = "mmm yyyy"
            elif key in ("roi", "discount"):
                fmt = "0.0%"
            elif key.endswith("_pct"):
                fmt = '0.00"%"'
            elif key in ("volume", "per_ft2", "payback", "peak_kw"):
                fmt = "#,##0.00"
            if fmt:
                for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    row[0].number_format = fmt
            if key in ("gap", "variance"):
                col = get_column_letter(i)
                ws.conditional_formatting.add(
                    f"{col}2:{col}{ws.max_row}",
                    CellIsRule(
                        operator="notEqual" if key == "gap" else "greaterThan",
                        formula=["0"],
                        fill=PatternFill("solid", fgColor="FFDAD0"),
                    ),
                )
        tab = Table(displayName=name.replace(" ", ""), ref=ws.dimensions)
        tab.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2", showRowStripes=True
        )
        ws.add_table(tab)
        return ws

    summary = (
        monthly.groupby("period")[["billed", "budget", "variance"]].sum().reset_index()
    )
    summary["electricity kWh"] = [
        f'=SUMIFS(MonthlyUtilityCosts[volume],MonthlyUtilityCosts[period],A{i},MonthlyUtilityCosts[utility],"Electricity")'
        for i in range(2, len(summary) + 2)
    ]
    summary["bills to review"] = [
        f"=COUNTIFS(BillingReconciliation[period],A{i},BillingReconciliation[review],TRUE)"
        for i in range(2, len(summary) + 2)
    ]
    summary["mean bill"] = [
        f"=IFERROR(AVERAGEIFS(MonthlyUtilityCosts[billed],MonthlyUtilityCosts[period],A{i}),0)"
        for i in range(2, len(summary) + 2)
    ]
    ws = sheet("Executive Summary", summary)
    for cell in ws["G"][1:]:
        cell.number_format = MONEY
    chart = BarChart()
    chart.title = "Monthly expenses vs budget · USD"
    chart.add_data(
        Reference(ws, min_col=2, max_col=3, min_row=1, max_row=ws.max_row),
        titles_from_data=True,
    )
    chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=ws.max_row))
    ws.add_chart(chart, "A10")
    sheet(
        "Meter Readings",
        readings[
            ["meter_id", "timestamp", "usage", "estimate", "flag", "volume", "unit"]
        ],
    )
    sheet("Building Performance", buildings)
    sheet(
        "Monthly Utility Costs",
        monthly[
            [
                "meter_id",
                "name",
                "period",
                "date",
                "utility",
                "unit",
                "volume",
                "peak_kw",
                "billed",
                "budget",
            ]
        ],
    )
    sheet(
        "Budget Variance",
        monthly[
            [
                "name",
                "period",
                "utility",
                "billed",
                "budget",
                "variance",
                "variance_pct",
            ]
        ],
    )
    sheet("Billing Reconciliation", bills)
    cap = projects[["project", "investment", "energy", "maintenance", "years"]].copy()
    cap["discount"] = 0.05
    for col, formula in {
        "annual": "=C@+D@",
        "payback": '=IF(G@>0,B@/G@,"Never")',
        "net": "=G@*E@-B@",
        "roi": '=IFERROR(I@/B@,"Invalid")',
        "npv": "=PV(F@,E@,-G@)-B@",
    }.items():
        cap[col] = [formula.replace("@", str(i)) for i in range(2, len(cap) + 2)]
    ws = sheet("Capital Investment", cap)
    ws.column_dimensions["A"].width = 28
    for row in ws.iter_rows(min_row=2, min_col=2, max_col=6):
        for cell in row:
            cell.font = Font(color="1761C0")
    ws["A7"] = "Edit blue assumptions above. Enter a project in A9 to look up NPV."
    ws["A9"] = cap.iloc[0, 0]
    ws["B9"] = '=IFERROR(VLOOKUP(A9,CapitalInvestment,11,FALSE),"Unknown")'
    ws["B9"].number_format = MONEY
    sheet("Data Quality", quality)
    stream = BytesIO()
    wb.save(stream)
    return stream.getvalue()
