IF OBJECT_ID('dbo.buildings') IS NULL
BEGIN
CREATE TABLE buildings (
 building_id int PRIMARY KEY, name varchar(80) NOT NULL UNIQUE,
 category varchar(40) NOT NULL, area int NOT NULL CHECK(area>0), built int NOT NULL
);
CREATE TABLE rates (
 utility varchar(24) PRIMARY KEY, rate float NOT NULL CHECK(rate>=0),
 fixed float NOT NULL, demand float NOT NULL
);
CREATE TABLE meters (
 meter_id int PRIMARY KEY, building_id int NOT NULL REFERENCES buildings,
 utility varchar(24) NOT NULL REFERENCES rates, unit varchar(12) NOT NULL,
 UNIQUE(building_id,utility)
);
CREATE TABLE weather (
 [timestamp] datetime2(0) PRIMARY KEY, temperature float NOT NULL,
 humidity int CHECK(humidity BETWEEN 0 AND 100)
);
CREATE TABLE readings (
 meter_id int NOT NULL REFERENCES meters, [timestamp] datetime2(0) NOT NULL,
 [usage] float CHECK([usage]>=0), flag varchar(20) NOT NULL, estimate float,
 PRIMARY KEY(meter_id,[timestamp]), CHECK([usage] IS NULL OR estimate IS NULL)
);
CREATE INDEX by_hour ON readings([timestamp]) INCLUDE ([usage],estimate);
CREATE TABLE events (
 event_id int IDENTITY PRIMARY KEY, meter_id int NOT NULL, [timestamp] datetime2(0) NOT NULL,
 event varchar(20) NOT NULL, description varchar(160) NOT NULL,
 FOREIGN KEY(meter_id,[timestamp]) REFERENCES readings
);
CREATE INDEX recent_events ON events([timestamp] DESC);
CREATE TABLE bills (
 meter_id int NOT NULL REFERENCES meters, period char(7) NOT NULL,
 billed_volume float NOT NULL, billed decimal(14,2) NOT NULL, PRIMARY KEY(meter_id,period)
);
CREATE TABLE budgets (
 meter_id int NOT NULL REFERENCES meters, period char(7) NOT NULL,
 budget decimal(14,2) NOT NULL CHECK(budget>=0), PRIMARY KEY(meter_id,period)
);
CREATE TABLE projects (
 project_id int IDENTITY PRIMARY KEY, building_id int NOT NULL REFERENCES buildings,
 project varchar(80) NOT NULL UNIQUE, installed int NOT NULL,
 investment int NOT NULL CHECK(investment>0), energy int NOT NULL,
 maintenance int NOT NULL, years int NOT NULL CHECK(years>0)
);
END
