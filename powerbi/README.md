# Build the Power BI Desktop report

1. In Reports clear filters, apply and download Power BI tables. Extract the ZIP. In Desktop use Get data → Text/CSV → Transform Data on each file. Keep the names Buildings, Monthly and Hourly.
2. In Power Query promote the first row once. Use US locale, UTF-8 and comma separators. Set IDs, area, counts and year to Whole Number, date to Date, timestamp to Date/Time (UTC), period and labels to Text, costs to Fixed Decimal and volumes to Decimal. Leave null readings blank. Reference Monthly as Utilities, keep only utility and remove duplicates. Close & Apply.
3. Add a calculated table `Calendar = CALENDAR(DATE(2025,1,1), DATE(2025,12,31))`. Mark it as a date table on Date. Add `Month = FORMAT('Calendar'[Date], "yyyy-MM")`. Disable automatic relationships if they interfere.
4. Create one-to-many, single-direction relationships from Buildings[building_id], Utilities[utility] and Calendar[Date] to the same keys in **both** facts. Monthly has one row per meter-month dated the first day. Hourly has one row per meter-hour. Do not join facts together. Use complete months for shared date filters. Use Buildings fields for location slicers and Utilities for utility slicers.
5. Add each expression from [measures.dax](measures.dax) separately with New measure. Format USD and percentage measures appropriately. Avoid implicit sums of volume across utilities. Use one month per point for prior-month comparisons.

## Pages

- **Executive Overview** — cards for electricity, expense, peak and variance. Plot consumption by Month and total cost by utility.
- **Building Performance** — rank Buildings[name] by electricity and kWh/ft². Slice by category. Plot monthly change as a percentage.
- **Operations Monitoring** — filter to electricity. Plot sum of Hourly[volume] by raw timestamp, add a peak card and a table of timestamp, meter_id and flag. This is historical.
- **Financial Analysis** — cluster cost and budget by Month. Show building, period, billed, expected and gap in a matrix with conditional formatting on nonzero gaps.
- **Data Quality** — show completeness and anomaly count by building, plus missing, invalid, estimated and duplicates by Monthly[meter_id].

Check the full selection against the dashboard before saving as PBIX. Refresh by replacing the three files at their configured paths. Desktop execution and a PBIX are outside this repository.
