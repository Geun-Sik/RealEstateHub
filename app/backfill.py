import argparse, concurrent.futures, collections, time
from app.pipeline import codes, collect, db
p=argparse.ArgumentParser();p.add_argument("months",nargs="+");p.add_argument("--workers",type=int,default=3);a=p.parse_args()
regions=codes()
jobs=[(c,m) for m in a.months for c in regions]
def run(job):
 c,m=job
 for i in range(2):
  try:
   collect(c,m);return (c,m,None)
  except Exception as e:
   err=type(e).__name__+":"+str(e) if str(e).startswith(("MOLIT HTTP","MOLIT gateway","Wrong region","Wrong contract month","Pagination","Invalid","Source count mismatch")) else type(e).__name__
   if i==0:time.sleep(1)
 return (c,m,err)
fails=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=min(4,max(1,a.workers))) as pool:
 for c,m,err in pool.map(run,jobs):
  if err:fails.append((c,m,err));print("FAILED",c,m,err,flush=True)
print("FAILED PARTITIONS",fails,flush=True)
with db() as con,con.cursor() as cur:
 cur.execute("select month,count(*),sum(source_count),sum(cancelled_count) from audit.partition group by month order by month")
 print("COVERAGE",cur.fetchall(),flush=True)
if fails:raise SystemExit(1)
