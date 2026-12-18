# UtilityLens · Campus Utility Analytics

UtilityLens turns hourly meter records into operating, billing and equipment decisions for a fictional campus. The January–June 2025 demo covers ten buildings, five utilities and 217,200 meter-hours. **All data is synthetic.** Riverbend University has no connection to Ohio University or the University of Iowa.

![UtilityLens overview with synthetic demo metrics](docs/overview.png)

## Run locally

Use Python 3.11+ (tested with 3.12), Docker with Compose v2 and an x86-64 host suitable for SQL Server 2022 Developer. Allow at least 4 GB for Docker. Run these Bash commands in the repository root.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### SQL Server (default)

Review [Microsoft's SQL Server container terms](https://learn.microsoft.com/sql/linux/quickstart-install-connect-docker). Starting Compose accepts the SQL Server EULA for local Developer use. The next command creates a random local password on first setup. Keep .env private and retain it with the database volume.

```bash
test -e .env || (umask 077 && python -c 'import secrets; print("MSSQL_SA_PASSWORD=Aa7!"+secrets.token_hex(20))' > .env)
docker compose up -d
python -m etl.pipeline --generate
CHECK_SQL=1 python -m pytest -q
python -m uvicorn app.main:app --port 3000
```

Open **http://127.0.0.1:3000**. Stop Uvicorn with Ctrl+C and use `docker compose down` to stop SQL Server while keeping its named volume. On restart use `docker compose up -d` and start Uvicorn again. Check `docker compose logs db` for startup errors. See [.env.example](.env.example) for host, port and mode. The local demo uses sa for setup and reading. Keep it private. A shared deployment needs separate least-privilege credentials and access controls.

The independent loader waits for SQL Server, creates UtilityLens if absent, then **replaces the demo table contents** in a transaction. Only use a dedicated demo database. Omit `--generate` to reprocess existing CSVs under data/raw. Generating again replaces those input files. Restart the web app after a refresh because it caches this small dataset in memory.

### Offline preview

With Python packages installed, these commands exercise the same screens and exports from processed CSVs without running SQL Server. No alternate database is required.

```bash
python -m etl.pipeline --generate --files-only
python -m pytest -q
UTILITY_CSV=1 python -m uvicorn app.main:app --port 3000
```

Cloud validation used this path. The Microsoft image download returned HTTP 403. The SQL schema, loader and queries require verification on a host with container access. The SQL test runs only with CHECK_SQL=1 after loading the unchanged demo.

## Explore

- **Overview** shows coincident peak demand, cost mix, electricity trends and alerts. Apply inclusive month and building filters. The change compares the last two selected months.
- **Building Performance** compares kWh, floor-area intensity, building types and average hourly use in 5 °C bins.
- **Operations** shows historical values, hourly profiles, a 24-hour trailing mean and a simulated clock. Start, pause or reset replay at one hour per second.
- **Financial Analysis** compares invoices to budgets and recalculated charges. A positive variance means overspending. Sort by clicking column headings.
- **Capital Investment** compares three campus scenarios. Edit annual savings, upfront cost, useful life and discount rate to see simple payback, lifetime ROI, NPV and cumulative cash flow.
- **Data Quality** separates missing and invalid slots, duplicate inputs, estimates and measured outliers. Filter events by reason.
- **Reports** downloads monthly, building, billing and quality CSVs, an eight-sheet Excel workbook and a ZIP of three Power BI tables. Apply filters before downloading. Project scenarios are campus-wide.

## Architecture and schema

Python, NumPy and Pandas generate and clean CSVs. The loader uses pymssql to populate [SQL Server](sql/schema.sql). FastAPI reads the tables on first use. Shared Pandas aggregations feed server-rendered Jinja2 pages, local Chart.js charts, the replay API and OpenPyXL. No frontend build is required.

- Buildings own meters. A unique building/utility pair identifies one meter. Each meter has a native unit and one constant tariff per utility for the study period.
- Readings use a meter/time primary key. Quality events reference that key. Campus weather joins by UTC timestamp. Projects store the installation year of the equipment under review.
- Bills and budgets use meter/month keys. [Reporting views](sql/views.sql) provide hourly and monthly facts. Run [ten business questions](sql/queries.sql) in SSMS against UtilityLens after ETL.
- In Excel edit blue capital assumptions and allow recalculation. To create a pivot, select the MonthlyUtilityCosts table → Insert → PivotTable. Put name on rows, period on columns, billed and budget in Values (Sum), and utility in Filters. Restrict physical volume to one utility. No native pivot is embedded.
- For Desktop import the ZIP contents using the [Power BI model and DAX instructions](powerbi/README.md). No PBIX is included.

## Data and calculations

[Building Data Genome 2](https://github.com/buds-lab/building-data-genome-project-2) by Miller et al. was considered (CC BY-SA 4.0). Its Git LFS files were inaccessible here. No external observations or building metadata were used. The original [generator](etl/extract.py) uses seeds 2027 for operations and 81 for financial assumptions. Generated demo data is available under the repository license. Chart.js 4.4.9 retains its [MIT license](app/static/chart-LICENSE.md).

Every hour from January 1 through June 30 UTC is included. Inputs cover building name, type, area in ft² and construction year, meter ID, utility and unit, interval consumption, temperature in °C and relative humidity in percent. Season, daytime, occupancy schedules, June slowdown, building size and type affect loads. Humidity is illustrative. Water and sewer are in thousand gallons, heating in MMBtu, cooling in ton-hours and electricity in kWh. Utility totals combine only USD across types.

- First duplicate wins. Negative, nonnumeric or mismatched readings are invalid. A zero remains measured. Missing and invalid values keep their flags and may receive a separate estimate. Totals use measurements first, then estimates. Completeness counts valid original measurements / expected slots.
- The baseline uses up to four prior weeks at the same weekday and hour, requiring three valid values. The alert band is ±6 sample standard deviations with a floor of 8% of the mean for the deviation. Adjust threshold in [clean](etl/transform.py). High readings before 06:00 UTC are overnight alerts. Extremes remain in totals. Unestimated gaps do not contribute to sums.
- Hourly electricity divided by one hour gives mean kW. The dashboard takes the maximum of coincident sums. Billing uses each meter's own monthly peak. Expected cost = volume × rate + fixed monthly fee + peak kW × demand rate. Only electricity has demand charges. No taxes, tiers or ratchets. Gaps of at least one cent trigger review. Budgets vary around modeled costs with a deliberate shortfall at Atlas.
- Annual savings combine energy and maintenance dollars. Payback divides investment by positive annual savings. Lifetime net = annual savings × years less investment. Simple ROI divides that net by investment. NPV discounts equal year-end savings then subtracts initial cost. No escalation, financing, replacement cycles or salvage value.

## Findings and limitations

The demo consumed 5.91 million kWh and exceeded its combined budget by $16,092.06. Two invoice exceptions netted $1,525. Read the [analyst memo](docs/analysis.md) for evidence and follow-up.

Hourly history and replay illustrate historian concepts associated with AVEVA PI System. Time-based displays resemble the monitoring tasks served by PI Vision. Bill reconciliation and budgeting illustrate workflows associated with EnergyCAP. These are conceptual parallels only. There are no proprietary integrations or live facility connections.

The short synthetic window and weather-sensitive baseline limit generalization. Future work could validate tariffs against real invoices, calibrate alerts by weather regime and query preaggregated SQL views for larger datasets.
