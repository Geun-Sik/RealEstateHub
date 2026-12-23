-- Grid cells are based on publicly documented district representative points, NOT apartment coordinates.
-- Compute medians using every actual trade assigned to the cell, never medians of medians.
CREATE OR REPLACE FUNCTION mart.grid_month(p_month text,p_size integer,p_province text DEFAULT '')
RETURNS TABLE(cell_id text, size_m integer, geometry jsonb, region_codes text[], districts bigint, covered bigint,
 trades bigint, cancelled_count bigint, median_manwon double precision, median_manwon_m2 double precision)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public
AS $grid$
WITH points AS MATERIALIZED (
 SELECT r.code, floor(ST_X(ST_Transform(r.geom,5179))/p_size)::integer AS gx,
 floor(ST_Y(ST_Transform(r.geom,5179))/p_size)::integer AS gy
 FROM silver.region r
 WHERE p_size IN (64000,32000,16000,8000,4000) AND p_month ~ '^[0-9]{6}$'
 AND (p_province='' OR r.province=p_province)
),
cells AS (
 SELECT x.gx,x.gy,array_agg(x.code::text ORDER BY x.code) AS codes,
 count(*) AS districts,count(a.code) AS covered,coalesce(sum(a.cancelled_count),0)::bigint AS cancelled
 FROM points x LEFT JOIN audit.partition a ON a.code=x.code AND a.month=p_month
 GROUP BY x.gx,x.gy
),
amounts AS (
 SELECT x.gx,x.gy,count(t.fingerprint) AS trades,
 percentile_cont(0.5) WITHIN GROUP (ORDER BY t.amount_manwon) AS median_manwon,
 percentile_cont(0.5) WITHIN GROUP (ORDER BY t.amount_manwon/t.area_m2) AS median_manwon_m2
 FROM points x JOIN silver.trade t ON t.code=x.code AND t.month=p_month AND NOT t.cancelled
 GROUP BY x.gx,x.gy
)
SELECT c.gx::text||':'||c.gy::text,p_size,
 ST_AsGeoJSON(ST_Transform(ST_MakeEnvelope(c.gx*p_size,c.gy*p_size,(c.gx+1)*p_size,(c.gy+1)*p_size,5179),4326))::jsonb,
 c.codes,c.districts,c.covered,
 CASE WHEN c.covered>0 THEN coalesce(a.trades,0) ELSE NULL END,
 CASE WHEN c.covered>0 THEN c.cancelled ELSE NULL END,
 a.median_manwon,a.median_manwon_m2
 FROM cells c LEFT JOIN amounts a USING(gx,gy) ORDER BY c.gx,c.gy
$grid$;
REVOKE ALL ON FUNCTION mart.grid_month(text,integer,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mart.grid_month(text,integer,text) TO estate_reader;
