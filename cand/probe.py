import requests,re,json
S=requests.Session(); S.headers["User-Agent"]="usa-food-map/1.0 (https://github.com/alvinyu20/usa-food-map; personal project)"
def t(n,u,**k):
    try:
        r=S.get(u,timeout=60,**k); print("##",n,r.status_code,len(r.content)); return r
    except Exception as e: print("##",n,"ERR",str(e)[:200])
r=t("fsq s3 list","https://fsq-os-places-us-east-1.s3.amazonaws.com/?list-type=2&delimiter=/&prefix=release/"); print(r.text[:1500] if r is not None else "")
r=t("hf do-me","https://huggingface.co/api/datasets/do-me/foursquare_places_100M"); print(json.dumps({k:v for k,v in r.json().items() if k in("gated","private","siblings","lastModified")})[:900] if r is not None and r.ok else r and r.text[:300])
r=t("source coop","https://data.source.coop/fused/fsq-os-places/?prefix=fused/fsq-os-places/2024-11-19/&delimiter=/&list-type=2"); print(r.text[:900] if r is not None else "")
r=t("geofabrik","https://download.geofabrik.de/north-america/index-v1.json"); 
for x in("us-west","us-midwest","us-south","us-northeast","us-pacific"):
    try: h=S.head(f"https://download.geofabrik.de/north-america/{x}-latest.osm.pbf",timeout=60,allow_redirects=True); print(x,h.status_code,h.headers.get("content-length"))
    except Exception as e: print(x,e)
