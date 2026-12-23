import os, re
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
import psycopg2
from psycopg2.extras import RealDictCursor
app=FastAPI(title="RealEstateHub")
def query(sql,args=()):
    with psycopg2.connect(os.environ["ESTATE_DSN"]) as con, con.cursor(cursor_factory=RealDictCursor) as c:
        c.execute(sql,args); return [dict(x) for x in c.fetchall()]
@app.get("/api/meta")
def meta():
    months=query("select month,count(*) as covered,sum(source_count-cancelled_count) as active,sum(cancelled_count) as cancelled,max(observed_at) as observed_at from audit.partition group by month order by month desc")
    return {"months":months,"regions":query("select count(*) as count from silver.region")[0]["count"],"source":"MOLIT apartment trade API","region_source":"2026-09 public store district code snapshot; point is store-weighted representative location, not property location"}
@app.get("/api/regions")
def regions(month:str=Query(pattern=r"^[0-9]{6}$")):
    return query("""select r.code,r.province,r.district,r.lon,r.lat,m.trades,m.median_manwon,m.median_manwon_m2,m.cancelled_count,m.observed_at
       from silver.region r left join mart.region_month m on m.code=r.code and m.month=%s order by r.code""",(month,))
@app.get("/api/grid")
def grid(month:str=Query(pattern=r"^[0-9]{6}$"),size_m:int=Query(default=32000),province:str=Query(default="",max_length=30)):
    if size_m not in {64000,32000,16000,8000,4000,2000,1000}:
        raise HTTPException(status_code=422,detail="Unsupported grid size")
    return query("select * from mart.grid_month(%s,%s,%s)",(month,size_m,province))

@app.get("/api/trend")
def trend(code:str=Query(pattern=r"^[0-9]{5}$")):
    return query("""select month,trades,median_manwon,median_manwon_m2,cancelled_count,observed_at from mart.region_month where code=%s order by month""",(code,))
@app.get("/api/health")
def health():
    return {"ok":query("select 1 as ok")[0]["ok"]==1}
app.mount("/",StaticFiles(directory="/srv/frontend",html=True),name="site")
