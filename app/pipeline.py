"""MOLIT apartment contracts: immutable raw pages, atomic district-month replace."""
import argparse, collections, csv, datetime as dt, decimal, gzip, hashlib, json, os, pathlib, re, time
import requests
import xml.etree.ElementTree as ET
import psycopg2
from psycopg2.extras import execute_values

BASE="https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"
DATA=pathlib.Path("/srv/data")
def db():
    return psycopg2.connect(os.environ["ESTATE_DSN"])
def digest(v):
    return hashlib.sha256(v).hexdigest()
def decode_page(raw):
    try:
        root=ET.fromstring(raw)
    except ET.ParseError:
        raise ValueError("Invalid source XML") from None
    code=(root.findtext("./header/resultCode") or "").strip()
    if code not in {"00","0","000","0000"}:
        # Never log URL or key; gateway codes are short numeric strings.
        safe=code if re.fullmatch(r"[0-9]{1,5}",code) else "missing"
        raise ValueError("MOLIT gateway resultCode="+safe)
    total=root.findtext("./body/totalCount")
    if total is None or not total.strip().isdigit():
        raise ValueError("Missing totalCount")
    items=[{child.tag:(child.text or "").strip() for child in item} for item in root.findall("./body/items/item")]
    return int(total),items

def normalized_jibun(value):
    value=re.sub(r"\s+","",value or "")
    m=re.fullmatch(r"(산)?(\d+)(?:-(\d+))?",value)
    if not m: return None
    return (m[1] or "")+str(int(m[2]))+("-"+str(int(m[3])) if m[3] and int(m[3]) else "")

def normalize(item,code,month):
    if item.get("sggCd") and item["sggCd"]!=code:
        raise ValueError("Wrong region")
    date=dt.date(int(item["dealYear"]),int(item["dealMonth"]),int(item["dealDay"]))
    if date.strftime("%Y%m")!=month:
        raise ValueError("Wrong contract month")
    amount=int(item["dealAmount"].replace(",","").replace(" ",""))
    area=decimal.Decimal(item["excluUseAr"])
    if amount<=0 or not area.is_finite() or area<=0:
        raise ValueError("Invalid amount or exclusive area")
    cancel_date=item.get("cdealDay","")
    cancelled=bool(cancel_date and cancel_date not in {"-","0"}) or item.get("cdealType","") not in {"","-","0"}
    f=digest(json.dumps(item,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode())
    return (f,date,amount,area,int(item["buildYear"]) if item.get("buildYear","").isdigit() else None,
            item.get("umdNm",""),item.get("aptNm",""),int(item["floor"]) if re.fullmatch(r"-?\d+",item.get("floor","")) else None,
            normalized_jibun(item.get("jibun","")),cancelled,cancel_date or None)

def collect(code,month,session=None):
    key=os.environ.get("MOLIT_API_KEY","").strip()
    if not key: raise RuntimeError("MOLIT_API_KEY missing; request API approval first")
    if not re.fullmatch(r"\d{5}",code) or not re.fullmatch(r"\d{6}",month):
        raise ValueError("Invalid partition")
    dt.datetime.strptime(month,"%Y%m")
    session=session or requests.Session()
    expected=None; items=[]; raw_pages=[]; page=1; per_page=1000
    while True:
        try:
            response=session.get(BASE,params={"serviceKey":key,"LAWD_CD":code,"DEAL_YMD":month,"pageNo":page,"numOfRows":per_page},timeout=(10,90))
            if response.status_code!=200:
                raise ValueError("MOLIT HTTP "+str(response.status_code))
            raw=response.content
        except requests.RequestException:
            raise RuntimeError("MOLIT request failed (URL suppressed)") from None
        total,rows=decode_page(raw)
        if expected is None: expected=total
        if total!=expected or (not rows and len(items)<expected):
            raise ValueError("Pagination drift/incomplete source; retry later")
        if page>1 and digest(raw) in [digest(p) for p in raw_pages] and rows:
            raise ValueError("Repeated page")
        items.extend(rows); raw_pages.append(raw)
        if len(items)>=expected: break
        page+=1
        if page>100: raise ValueError("Page cap")
        time.sleep(.08)
    if len(items)!=expected: raise ValueError("Source count mismatch")
    rows=[]; occurrences=collections.Counter()
    for item in items:
        row=normalize(item,code,month); occurrences[row[0]]+=1
        rows.append((code,month,row[0],occurrences[row[0]],*row[1:]))
    total_cancelled=sum(r[-2] for r in rows)
    canonical=json.dumps(sorted(occurrences.items()),separators=(",",":")).encode()
    normalized_sha=digest(canonical)
    raw_payload=json.dumps([p.decode("utf-8-sig") for p in raw_pages],ensure_ascii=False,separators=(",",":")).encode()
    raw_sha=digest(raw_payload)
    folder=DATA/"raw"/month/code; folder.mkdir(parents=True,exist_ok=True)
    path=folder/(raw_sha+".json.gz")
    if not path.exists():
        with gzip.open(path,"wb") as stream: stream.write(raw_payload)
    with db() as con, con.cursor() as c:
        c.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",(code+month,))
        c.execute("select normalized_sha256 from audit.partition where code=%s and month=%s",(code,month))
        prior=c.fetchone()
        if not prior or prior[0].strip()!=normalized_sha:
            c.execute("delete from silver.trade where code=%s and month=%s",(code,month))
            if rows:
                execute_values(c,"insert into silver.trade(code,month,fingerprint,occurrence,deal_date,amount_manwon,area_m2,build_year,district_name,apt_name,floor,jibun,cancelled,cancel_date) values %s",rows)
        c.execute("""insert into audit.partition(code,month,source_count,cancelled_count,pages,raw_sha256,normalized_sha256)
          values(%s,%s,%s,%s,%s,%s,%s) on conflict(code,month) do update set
          observed_at=now(),source_count=excluded.source_count,cancelled_count=excluded.cancelled_count,
          pages=excluded.pages,raw_sha256=excluded.raw_sha256,normalized_sha256=excluded.normalized_sha256""",
          (code,month,len(rows),total_cancelled,page,raw_sha,normalized_sha))
        c.execute("select count(*),count(*) filter(where cancelled) from silver.trade where code=%s and month=%s",(code,month))
        if c.fetchone()!=(len(rows),total_cancelled): raise ValueError("Database reconciliation failed")
    print(json.dumps({"region":code,"month":month,"received":len(rows),"cancelled":total_cancelled,"pages":page,"unchanged":bool(prior and prior[0].strip()==normalized_sha)},ensure_ascii=False),flush=True)

def seed_regions():
    with (DATA/"regions.csv").open(encoding="utf-8-sig",newline="") as fp:
        rows=[(r["code"],r["province"],r["district"],float(r["lon"]),float(r["lat"])) for r in csv.DictReader(fp)]
    if len(rows)!=len(set(r[0] for r in rows)) or not rows: raise ValueError("Duplicate or empty region dimension")
    with db() as con, con.cursor() as c:
        execute_values(c,"insert into silver.region(code,province,district,lon,lat) values %s on conflict(code) do update set province=excluded.province,district=excluded.district,lon=excluded.lon,lat=excluded.lat",rows)
    print("Region dimension:",len(rows))

def codes():
    with db() as con, con.cursor() as c:
        c.execute("select code from silver.region order by code"); return [x[0].strip() for x in c.fetchall()]

def collect_many(month,regions):
    failures=[]
    with requests.Session() as s:
        for code in regions:
            try: collect(code,month,s)
            except Exception as e:
                # Error types only, no request URLs or key.
                print("FAILED",code,month,type(e).__name__,flush=True)
                failures.append(code)
                if len(failures)>=5 and len(failures)==len(regions[:5]): break
    if failures: raise RuntimeError(f"{len(failures)} partitions failed; prior committed data retained")
def rolling_months():
    today=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
    prev=today.replace(day=1)-dt.timedelta(days=1)
    return [prev.strftime("%Y%m"),today.strftime("%Y%m")]
def main():
    p=argparse.ArgumentParser(); p.add_argument("--seed",action="store_true"); p.add_argument("--month"); p.add_argument("--code",action="append"); p.add_argument("--all",action="store_true")
    a=p.parse_args()
    if a.seed: seed_regions()
    if a.month:
        if a.all: collect_many(a.month,codes())
        elif a.code:
            for code in a.code: collect(code,a.month)
        else: p.error("--code or --all required")
if __name__=="__main__": main()
