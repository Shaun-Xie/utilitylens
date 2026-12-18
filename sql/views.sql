CREATE OR ALTER VIEW dbo.hourly AS
SELECT r.*, m.building_id,m.utility,m.unit,COALESCE(r.[usage],r.estimate) AS volume,
 CONVERT(char(7),r.[timestamp],126) AS period,
 CASE WHEN flag IN ('Low','Spike','Overnight') THEN 1 ELSE 0 END AS anomaly
FROM readings r INNER JOIN meters m ON m.meter_id=r.meter_id
GO
CREATE OR ALTER VIEW dbo.monthly AS
WITH totals AS (
 SELECT meter_id,period,building_id,utility,unit,SUM(volume) volume,
 MAX(CASE WHEN utility='Electricity' THEN volume ELSE 0 END) peak_kw,
 COUNT(*) slots, COUNT([usage]) valid, SUM(anomaly) anomalies
 FROM dbo.hourly GROUP BY meter_id,period,building_id,utility,unit
)
SELECT t.*,b.billed,b.billed_volume,g.budget,b.billed-g.budget variance,
 ROUND(t.volume*r.rate+r.fixed+t.peak_kw*r.demand,2) expected
FROM totals t JOIN rates r ON t.utility=r.utility
LEFT JOIN bills b ON t.meter_id=b.meter_id AND t.period=b.period
LEFT JOIN budgets g ON t.meter_id=g.meter_id AND t.period=g.period
