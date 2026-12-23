"""Extract coordinate candidates from the public SEMAS 2026-09 store ZIP.
Usage: python -m app.parcel_source source.zip candidates.csv
Preserve legal village names, exact lot numbers and coordinate provenance."""
import argparse,csv,io,zipfile

def extract(source,out):
    count=0
    with zipfile.ZipFile(source) as z, open(out,"w",encoding="utf-8",newline="") as fp:
        w=csv.writer(fp); w.writerow(["code","dong","emd","jibun","lon","lat"])
        for name in z.namelist():
            if not name.endswith(".csv"): continue
            r=csv.reader(io.TextIOWrapper(z.open(name),encoding="utf-8-sig"))
            for row in r:
                if len(row)!=39 or not row[19].isdigit() or len(row[19])!=19 or not row[13].isdigit(): continue
                try:
                    lon,lat=float(row[37]),float(row[38]); main=int(row[22]); sub=int(row[23] or 0)
                except ValueError: continue
                if not (124<lon<132 and 32<lat<39 and main>0): continue
                jibun=("산" if row[19][10]=="2" else "")+str(main)+("-"+str(sub) if sub else "")
                addr=row[24].strip().split()
                emd=row[18].strip(); dong=emd
                if emd.endswith(("읍","면")):
                    if len(addr)<3 or not addr[-2].endswith("리"): continue
                    dong=emd+" "+addr[-2]
                if dong: w.writerow([row[13],dong,emd,jibun,lon,lat]); count+=1
    return count

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("source");p.add_argument("out");a=p.parse_args()
    print("parcel candidates",extract(a.source,a.out))