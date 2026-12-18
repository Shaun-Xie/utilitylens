-- 1 and 2: absolute use and intensity
SELECT name,SUM(volume) kWh,SUM(volume)/area kWh_per_ft2,
 RANK() OVER(ORDER BY SUM(volume)/area DESC) intensity_rank
FROM dbo.monthly m JOIN buildings b ON b.building_id=m.building_id
WHERE utility='Electricity' GROUP BY name,area ORDER BY kWh DESC;

-- 3: positive variance means overspend
SELECT name,SUM(variance) excess FROM dbo.monthly m JOIN buildings b
 ON b.building_id=m.building_id GROUP BY name HAVING SUM(variance)>0;

-- 4: coincident one-hour average power
SELECT TOP 10 [timestamp],SUM(volume)/1.0 kW FROM dbo.hourly WHERE utility='Electricity'
GROUP BY [timestamp] ORDER BY kW DESC;

-- 5: Pearson correlation with hourly temperature
WITH pairs AS (
 SELECT w.[timestamp],temperature x,SUM(volume) y
 FROM dbo.hourly h JOIN weather w ON h.[timestamp]=w.[timestamp]
 WHERE utility='Heating' GROUP BY w.[timestamp],temperature HAVING COUNT(volume)>0
)
SELECT (AVG(x*y)-AVG(x)*AVG(y))/NULLIF(STDEVP(x)*STDEVP(y),0) AS correlation FROM pairs;

-- 6: quality by meter
SELECT meter_id,SUM(CASE WHEN flag='Missing' THEN 1 ELSE 0 END) missing,
 SUM(anomaly) unusual FROM dbo.hourly GROUP BY meter_id;

-- 7: monthly change in each native unit
WITH trend AS (
 SELECT meter_id,period,volume,LAG(volume) OVER(PARTITION BY meter_id ORDER BY period) prior,
 AVG(volume) OVER(PARTITION BY meter_id ORDER BY period ROWS 2 PRECEDING) rolling_3
 FROM dbo.monthly
)
SELECT *,volume-prior change_amount FROM trend;

-- 8 and 9: expense mix and absolute reconciliation gaps
SELECT utility,SUM(billed) expense FROM dbo.monthly GROUP BY utility ORDER BY expense DESC;
SELECT name,SUM(ABS(billed-expected)) gap FROM dbo.monthly m JOIN buildings b
 ON b.building_id=m.building_id GROUP BY name ORDER BY gap DESC;

-- 10: simple payback
SELECT project,investment*1.0/(energy+maintenance) payback FROM projects
WHERE energy+maintenance>0 ORDER BY payback;
