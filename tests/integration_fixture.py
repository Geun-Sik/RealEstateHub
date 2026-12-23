import os, tempfile, pathlib, datetime, psycopg2
from app import pipeline as p
from urllib.parse import urlsplit
admin=p.db(); admin.autocommit=True
with admin.cursor() as c:
 c.execute("CREATE DATABASE estate_etl_check")
admin.close()
os.environ["ESTATE_DSN"]=os.environ["ESTATE_DSN"].rsplit("/",1)[0]+"/estate_etl_check"
os.environ["MOLIT_API_KEY"]="fixture-only"
p.DATA=pathlib.Path(tempfile.mkdtemp())
with p.db() as con, con.cursor() as c:
 c.execute(open("/srv/sql/init.sql").read().split(";",1)[1])
 c.execute("insert into silver.region(code,province,district,lon,lat) values ('11110','fixture','fixture',127,37.5)")
class Result:
 status_code=200
 def __init__(self,content): self.content=content
def xml(items,total):
 rows="".join("<item>"+"".join("<"+k+">"+str(v)+"</"+k+">" for k,v in x.items())+"</item>" for x in items)
 return ("<response><header><resultCode>000</resultCode></header><body><totalCount>"+str(total)+"</totalCount><items>"+rows+"</items></body></response>").encode()
class Session:
 def __init__(self,raw):self.raw=raw
 def get(self,*a,**k):return Result(self.raw)
base={"dealYear":2026,"dealMonth":11,"dealDay":10,"sggCd":"11110","dealAmount":"90,000","excluUseAr":"84","floor":2,"aptNm":"fixture"}
cancel=dict(base,cdealType="O",cdealDay="26.11.20")
live=Session(xml([base,base,cancel],3))
p.collect("11110","202611",live); p.collect("11110","202611",live)
with p.db() as con,con.cursor() as c:
 c.execute("select trades,cancelled_count,median_manwon from mart.region_month")
 assert c.fetchone()==(2,1,90000.0)
 c.execute("select count(*) from silver.trade")
 assert c.fetchone()==(3,)
try:p.collect("11110","202611",Session(xml([],3)))
except ValueError:pass
else:raise AssertionError("Expected failure")
with p.db() as con,con.cursor() as c:
 c.execute("select count(*) from silver.trade")
 assert c.fetchone()==(3,)
print("PASS: exact source cardinality, cancellation exclusion, duplicate occurrence preservation, repeat idempotence, failed refresh preserves three rows")
