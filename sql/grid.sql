-- Full-cell aggregation of geocoded or explicitly approximate trade positions.
-- The labels are independent of month, filter and viewport.
BEGIN;
DROP FUNCTION IF EXISTS mart.grid_month(text,integer,text);
CREATE FUNCTION mart.grid_month(p_month text,p_size integer,p_province text DEFAULT '')
RETURNS TABLE(cell_id text, size_m integer, geometry jsonb, region_codes text[], districts bigint, covered bigint,
 trades bigint, cancelled_count bigint, median_manwon double precision, median_manwon_m2 double precision,
 label_name text,label_full text,center_lon double precision,center_lat double precision,
 parcel_count bigint,dong_count bigint,district_count bigint,region_breakdown jsonb)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public
AS $grid$
WITH points AS MATERIALIZED (
 SELECT t.code,t.amount_manwon,t.area_m2,t.cancelled,t.precision,
 floor(t.x/nullif(p_size,0))::integer AS gx,
 floor(t.y/nullif(p_size,0))::integer AS gy,
 r.district
 FROM silver.trade_position t JOIN silver.region r ON r.code=t.code
 WHERE p_size IN (64000,32000,16000,8000,4000,2000,1000) AND p_month ~ '^[0-9]{6}$'
 AND t.month=p_month AND (p_province='' OR r.province=p_province)
),
counts AS (
 SELECT gx,gy,code::text AS code,count(*) FILTER(WHERE NOT cancelled) AS n
 FROM points GROUP BY gx,gy,code
), breakdown AS (
 SELECT gx,gy,array_agg(code ORDER BY code) AS codes,jsonb_object_agg(code,n) AS by_region,count(*) AS districts
 FROM counts GROUP BY gx,gy
), cells AS (
 SELECT gx,gy,count(*) FILTER(WHERE NOT cancelled) AS trades,count(*) FILTER(WHERE cancelled) AS cancelled,
 percentile_cont(.5) WITHIN GROUP(ORDER BY amount_manwon) FILTER(WHERE NOT cancelled) AS median,
 percentile_cont(.5) WITHIN GROUP(ORDER BY amount_manwon/area_m2) FILTER(WHERE NOT cancelled) AS median_m2,
 count(*) FILTER(WHERE NOT cancelled AND precision='parcel') AS parcel_count,
 count(*) FILTER(WHERE NOT cancelled AND precision='dong') AS dong_count,
 count(*) FILTER(WHERE NOT cancelled AND precision='district') AS district_count,
 min(district) AS fallback
 FROM points GROUP BY gx,gy
)
SELECT c.gx::text||':'||c.gy::text,p_size,
 ST_AsGeoJSON(ST_Transform(ST_MakeEnvelope(c.gx*p_size,c.gy*p_size,(c.gx+1)*p_size,(c.gy+1)*p_size,5179),4326))::jsonb,
 b.codes,b.districts,b.districts,c.trades,c.cancelled,c.median,c.median_m2,
 coalesce(l.name,c.fallback||' '||c.gx::text||':'||c.gy::text),coalesce(l.full_name,c.fallback),
 ST_X(mid.geom),ST_Y(mid.geom),c.parcel_count,c.dong_count,c.district_count,b.by_region
 FROM cells c JOIN breakdown b USING(gx,gy)
 LEFT JOIN silver.grid_label l ON l.size_m=p_size AND l.gx=c.gx AND l.gy=c.gy
 CROSS JOIN LATERAL (SELECT ST_Transform(ST_SetSRID(ST_MakePoint((c.gx+.5)*p_size,(c.gy+.5)*p_size),5179),4326) AS geom) mid
 ORDER BY c.gx,c.gy
$grid$;
REVOKE ALL ON FUNCTION mart.grid_month(text,integer,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mart.grid_month(text,integer,text) TO estate_reader;
COMMIT;