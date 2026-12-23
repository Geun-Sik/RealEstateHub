"""Load reproducible public boundary/parcel references and backfill original trade addresses.
Run as owner, never expose the parcel table through the public API."""
import argparse, csv, gzip, hashlib, json, pathlib
from psycopg2.extras import execute_values
from app.pipeline import DATA, db, decode_page, normalize, normalized_jibun

def seed(boundary, parcels):
    with open(boundary,encoding="utf-8") as fp:
        features=json.load(fp)["features"]
    with db() as con, con.cursor() as c:
        c.execute("TRUNCATE silver.dong_boundary,silver.parcel_location,silver.dong_location,silver.grid_label")
        rows=[]
        for f in features:
            p=f["properties"]
            rows.append((p["EMD_CD"],p["SIG_CD"],p["EMD_KOR_NM"],p["FULL_NM"],json.dumps(f["geometry"])))
        execute_values(c,"""insert into silver.dong_boundary(code,sig_code,name,full_name,geom) values %s""",rows,
            template="(%s,%s,%s,%s,ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s),4326),5179)),3)))",page_size=100)
        c.execute("create temp table stage_parcel(code text,dong text,emd text,jibun text,lon double precision,lat double precision) on commit drop")
        with open(parcels,encoding="utf-8") as fp:
            c.copy_expert("copy stage_parcel from stdin with (format csv,header true)",fp)
        c.execute("""create temp table pts on commit drop as
          select code,dong,emd,jibun,lon,lat,ST_Transform(ST_SetSRID(ST_MakePoint(lon,lat),4326),5179) as geom
          from stage_parcel""")
        c.execute("""insert into silver.parcel_location
          select code,dong,jibun,avg(ST_X(geom)),avg(ST_Y(geom)),count(*)
          from pts group by code,dong,jibun
          having max(ST_X(geom))-min(ST_X(geom))<=120 and max(ST_Y(geom))-min(ST_Y(geom))<=120""")
        # Exact-code/label polygon representative point preferred for urban legal dongs.
        # Newly reorganized codes use same-name polygon nearest source shop centroid, within 15 km.
        # Ri-level records use source shop mean when no ri polygon is provided.
        c.execute("""create temp table dong_ref on commit drop as
           select code,dong,emd,ST_SetSRID(ST_MakePoint(avg(ST_X(geom)),avg(ST_Y(geom))),5179) as geom
           from pts group by code,dong,emd""")
        c.execute("""insert into silver.dong_location
          select a.code,a.dong,
           ST_X(coalesce(case when a.dong=a.emd then b.rep end,a.geom)),
           ST_Y(coalesce(case when a.dong=a.emd then b.rep end,a.geom))
          from dong_ref a left join lateral (
           select ST_PointOnSurface(d.geom) as rep from silver.dong_boundary d
           where d.name=a.emd and (d.sig_code=a.code or ST_DWithin(d.geom,a.geom,15000))
           order by (d.sig_code=a.code) desc,ST_Distance(d.geom,a.geom),d.code limit 1
          ) b on true on conflict do nothing""")
        c.execute("""insert into silver.dong_location
          select sig_code,name,ST_X(ST_PointOnSurface(geom)),ST_Y(ST_PointOnSurface(geom))
          from silver.dong_boundary where not ST_IsEmpty(geom) on conflict do nothing""")
        c.execute("analyze silver.dong_boundary; analyze silver.parcel_location; analyze silver.dong_location")
        for size in [64000,32000,16000,8000,4000,2000,1000]:
            c.execute("""insert into silver.grid_label
              with areas as materialized (
                select g.i gx,g.j gy,b.code,b.name,b.full_name,
                 ST_Area(ST_Intersection(b.geom,g.geom)) as area
                from silver.dong_boundary b cross join lateral ST_SquareGrid(%s,b.geom) g
                where not ST_IsEmpty(b.geom) and ST_Intersects(b.geom,g.geom)
              ), winners as (
                 select distinct on(gx,gy) gx,gy,code,name,full_name,area
                 from areas where area>0 order by gx,gy,area desc,code
              ), names as (
                 select *,count(*) over(partition by code) as n,
                 row_number() over(partition by code order by gy desc,gx) as ord from winners
              )
              select %s,gx,gy,code,name||case when n>1 then ' '||ord::text else '' end,full_name,area
              from names""",(size,size))
            print("grid labels",size,c.rowcount,flush=True)
        c.execute("select count(*) from silver.parcel_location"); print("parcel references",c.fetchone()[0],flush=True)
        c.execute("select count(*) from silver.dong_location"); print("dong references",c.fetchone()[0],flush=True)

def backfill():
    with db() as con, con.cursor() as c:
        c.execute("select code,month,raw_sha256,source_count from audit.partition")
        partitions=c.fetchall()
        c.execute("create temp table jibun_stage(code char(5),month char(6),fingerprint char(64),jibun text, primary key(code,month,fingerprint)) on commit drop")
        for code,month,sha,count in partitions:
            path=DATA/"raw"/month.strip()/code.strip()/(sha.strip()+".json.gz")
            with gzip.open(path,"rb") as f: payload=f.read()
            if hashlib.sha256(payload).hexdigest()!=sha.strip(): raise ValueError("Raw checksum mismatch")
            items=[]
            for page in json.loads(payload):
                _,rows=decode_page(page.encode());items.extend(rows)
            if len(items)!=count: raise ValueError("Raw row count mismatch")
            keys={normalize(i,code.strip(),month.strip())[0]:normalized_jibun(i.get("jibun","")) for i in items}
            if keys: execute_values(c,"insert into jibun_stage values %s",[(code,month,k,v) for k,v in keys.items()])
        c.execute("""update silver.trade t set jibun=s.jibun from jibun_stage s
         where t.code=s.code and t.month=s.month and t.fingerprint=s.fingerprint and t.jibun is distinct from s.jibun""")
        print("backfilled",c.rowcount,flush=True)
        c.execute("select count(*) from silver.trade t left join jibun_stage s using(code,month,fingerprint) where s.fingerprint is null")
        if c.fetchone()[0]: raise ValueError("Raw-to-silver mismatch")
        c.execute("select precision,count(*) from silver.trade_position where not cancelled group by precision order by precision")
        print("location precision",c.fetchall(),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--boundary",type=pathlib.Path)
    p.add_argument("--parcels",type=pathlib.Path)
    p.add_argument("--backfill",action="store_true")
    a=p.parse_args()
    if a.boundary and a.parcels: seed(a.boundary,a.parcels)
    if a.backfill: backfill()