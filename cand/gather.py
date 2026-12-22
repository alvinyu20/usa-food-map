import duckdb,requests,time,json,re,sys,collections
import pandas as pd
from pathlib import Path
O=Path("cand/out"); O.mkdir(exist_ok=True)
S=requests.Session(); S.headers["User-Agent"]="usa-food-map/1.0 (https://github.com/alvinyu20/usa-food-map; personal project)"
def step(f):
    t=time.time()
    try: f()
    except Exception as e: print("!!",f.__name__,type(e).__name__,str(e)[:500],flush=True)
    print("##",f.__name__,round(time.time()-t),"s",flush=True)
def fsq():
    c=duckdb.connect(); c.execute("install httpfs; load httpfs;")
    u="https://huggingface.co/datasets/do-me/foursquare_places_100M/resolve/main/foursquare_places.parquet"
    print(c.execute(f"describe select * from read_parquet('{u}')").fetchall())
    cols=[x[0] for x in c.execute(f"describe select * from read_parquet('{u}')").fetchall()]
    lab="fsq_category_labels" if "fsq_category_labels" in cols else "level1_category_name"
    lat,lon=("latitude","longitude") if "latitude" in cols else ("lat","lon")
    d=c.execute(f"select name,{lat} lat,{lon} lon,locality,region,date_closed,{lab} labels from read_parquet('{u}') where country='US' and array_to_string({lab},'|') like '%Dining and Drinking%'").df()
    d["labels"]=d.labels.map(lambda x:[y.split(" > ")[-1] for y in x if y.startswith("Dining")])
    n=collections.Counter(y for x in d.labels for y in x); print(len(d),json.dumps(n.most_common(400)))
    d["labels"]=d.labels.map("|".join); d=d[d.date_closed.isna()].drop(columns="date_closed")
    d.to_parquet("cand/fsq_all.parquet",compression="zstd")
    plain={"Restaurant","Bar","Café","Coffee Shop","Pizzeria","Fast Food Restaurant","American Restaurant","Bakery","Diner","Burger Joint","Sandwich Spot","Ice Cream Parlor","Dessert Shop","Breakfast Spot","Pub","Sports Bar","Deli","Snack Place","Food Truck","Steakhouse","Seafood Restaurant","Cocktail Bar","Winery","Wine Bar","Brewery","Dive Bar","Lounge","Donut Shop","Wings Joint","Fried Chicken Joint","Hot Dog Joint","Juice Bar","Tea Room","Night Club","Cafeteria","Food Court","Bagel Shop","Salad Restaurant","Beer Bar","Beer Garden","Whisky Bar","Bistro","Dining and Drinking","Asian Restaurant","Mexican Restaurant","Chinese Restaurant","Italian Restaurant"}
    k=d[d.labels.map(lambda s:any(x not in plain for x in s.split("|")))]; k.to_parquet(O/"fsq.parquet",compression="zstd"); print("kept",len(k))
def osm():
    st="AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split(); rows=[]
    for s in st:
        q=f'[out:json][timeout:300];area["ISO3166-2"="US-{s}"]->.a;nwr["cuisine"]["name"](area.a);out center tags;'
        for i in range(8):
            try:
                r=S.post(["https://overpass-api.de/api/interpreter","https://overpass.kumi.systems/api/interpreter"][i%2],data={"data":q},timeout=400)
                if r.ok and r.text[0]=="{": break
            except Exception as e: pass
            time.sleep(20+15*i)
        else: print("missed",s); continue
        for e in r.json()["elements"]:
            p=e.get("center",e); t=e["tags"]; rows.append((t["name"],p["lat"],p["lon"],t["cuisine"],t.get("website") or t.get("contact:website")))
        time.sleep(4)
    d=pd.DataFrame(rows,columns=["name","lat","lon","cuisine","web"]); d.to_parquet(O/"osm.parquet",compression="zstd")
    n=collections.Counter(y.strip().lower() for x in d.cuisine for y in x.split(";")); print(len(d),json.dumps(n.most_common(500),ensure_ascii=False))
step(fsq); step(osm)
