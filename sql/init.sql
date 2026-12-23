CREATE DATABASE airflow;
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA audit; CREATE SCHEMA silver; CREATE SCHEMA mart;
CREATE TABLE silver.region (
 code char(5) PRIMARY KEY, province text NOT NULL, district text NOT NULL,
 lon double precision NOT NULL, lat double precision NOT NULL,
 geom geometry(Point,4326) GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(lon,lat),4326)) STORED
);
CREATE INDEX region_geom_idx ON silver.region USING gist(geom);
CREATE TABLE audit.partition (
 code char(5) NOT NULL REFERENCES silver.region(code), month char(6) NOT NULL,
 observed_at timestamptz NOT NULL DEFAULT now(), source_count integer NOT NULL CHECK(source_count>=0),
 cancelled_count integer NOT NULL CHECK(cancelled_count>=0 AND cancelled_count<=source_count),
 pages integer NOT NULL CHECK(pages>0), raw_sha256 char(64) NOT NULL, normalized_sha256 char(64) NOT NULL,
 PRIMARY KEY(code,month)
);
CREATE TABLE silver.trade (
 code char(5) NOT NULL REFERENCES silver.region(code), month char(6) NOT NULL,
 fingerprint char(64) NOT NULL, occurrence integer NOT NULL CHECK(occurrence>0),
 deal_date date NOT NULL, amount_manwon bigint NOT NULL CHECK(amount_manwon>0),
 area_m2 numeric NOT NULL CHECK(area_m2>0), build_year integer, district_name text,
 apt_name text, floor integer, jibun text, cancelled boolean NOT NULL, cancel_date text,
 PRIMARY KEY(code,month,fingerprint,occurrence)
);
CREATE INDEX trade_month_region ON silver.trade(month,code) WHERE NOT cancelled;
CREATE VIEW mart.region_month AS SELECT p.code,p.month,p.observed_at,p.source_count,p.cancelled_count,
 count(t.fingerprint) FILTER (WHERE NOT t.cancelled) AS trades,
 percentile_cont(0.5) WITHIN GROUP (ORDER BY t.amount_manwon) FILTER(WHERE NOT t.cancelled) AS median_manwon,
 percentile_cont(0.5) WITHIN GROUP (ORDER BY t.amount_manwon/t.area_m2) FILTER(WHERE NOT t.cancelled) AS median_manwon_m2,
 avg(t.area_m2) FILTER (WHERE NOT t.cancelled) AS avg_area_m2
 FROM audit.partition p LEFT JOIN silver.trade t ON t.code=p.code AND t.month=p.month
 GROUP BY p.code,p.month,p.observed_at,p.source_count,p.cancelled_count;
