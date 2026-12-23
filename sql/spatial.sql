-- Legal-dong polygons (source snapshot) and public parcel-coordinate proxies.
ALTER TABLE silver.trade ADD COLUMN IF NOT EXISTS jibun text;
CREATE TABLE IF NOT EXISTS silver.dong_boundary(
 code text PRIMARY KEY, sig_code text NOT NULL, name text NOT NULL, full_name text NOT NULL,
 geom geometry(MultiPolygon,5179) NOT NULL
);
CREATE INDEX IF NOT EXISTS dong_boundary_geom ON silver.dong_boundary USING gist(geom);
CREATE INDEX IF NOT EXISTS dong_boundary_name ON silver.dong_boundary(name);
CREATE TABLE IF NOT EXISTS silver.parcel_location(
 code text NOT NULL, dong text NOT NULL, jibun text NOT NULL,
 x double precision NOT NULL, y double precision NOT NULL, samples bigint NOT NULL,
 PRIMARY KEY(code,dong,jibun)
);
CREATE TABLE IF NOT EXISTS silver.dong_location(
 code text NOT NULL, dong text NOT NULL, x double precision NOT NULL, y double precision NOT NULL,
 PRIMARY KEY(code,dong)
);
CREATE TABLE IF NOT EXISTS silver.grid_label(
 size_m integer NOT NULL, gx integer NOT NULL, gy integer NOT NULL,
 dong_code text NOT NULL, name text NOT NULL, full_name text NOT NULL,
 overlap_m2 double precision NOT NULL,
 PRIMARY KEY(size_m,gx,gy)
);
CREATE OR REPLACE VIEW silver.trade_position AS
 SELECT t.*,
 COALESCE(p.x,d.x,ST_X(ST_Transform(r.geom,5179))) AS x,
 COALESCE(p.y,d.y,ST_Y(ST_Transform(r.geom,5179))) AS y,
 CASE WHEN p.code IS NOT NULL THEN 'parcel' WHEN d.code IS NOT NULL THEN 'dong' ELSE 'district' END AS precision
 FROM silver.trade t JOIN silver.region r ON r.code=t.code
 LEFT JOIN silver.parcel_location p ON p.code=t.code AND p.dong=t.district_name AND p.jibun=t.jibun
 LEFT JOIN silver.dong_location d ON d.code=t.code AND d.dong=t.district_name;