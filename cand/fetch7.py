import html,io,json,re,time,unicodedata,requests
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image,ImageOps
S=requests.Session(); S.headers["User-Agent"]="usa-food-map/1.0 (https://github.com/alvinyu20/usa-food-map; personal project)"
FREE=re.compile(r"^(CC0|CC BY(-SA)? \d|Public domain|PDM|No restrictions|Attribution)",re.I)
def api(host,**p):
    for i in range(6):
        r=S.get(f"https://{host}/w/api.php",params={"format":"json","action":"query",**p},timeout=60)
        if r.ok and "error" not in r.json(): return r.json()
        time.sleep(3*(i+1))
    return {}
Q={"General Tso's chicken": "General Tso's chicken", 'Orange chicken': 'orange chicken Chinese American', 'Crab rangoon': 'crab rangoon', 'Egg foo young': 'egg foo young', 'Chop suey': 'chop suey', 'Fortune cookie': 'fortune cookie', 'Sesame chicken': 'sesame chicken Chinese', 'Lo mein': 'lo mein', 'Egg roll': 'egg roll American Chinese', 'Cashew chicken': 'Springfield style cashew chicken', 'St. Paul sandwich': 'St. Paul sandwich egg foo young', 'Beef with broccoli': 'beef and broccoli Chinese', 'Sweet and sour pork': 'sweet and sour pork American Chinese', 'Teriyaki': 'chicken teriyaki Seattle rice salad', 'California roll': 'California roll sushi', 'Teppanyaki': 'hibachi teppanyaki onion volcano', 'Spicy tuna roll': 'spicy tuna roll', 'Philadelphia roll': 'Philadelphia roll sushi', 'Dragon roll': 'dragon roll sushi avocado eel', 'Spider roll': 'spider roll sushi', 'Sushi burrito': 'sushi burrito'}
out={}; meta={}
def info(p):
    n=p["imageinfo"][0]; e={k:re.sub(r"\s+"," ",html.unescape(re.sub("<[^>]+>","",str(v["value"])))).strip() for k,v in n.get("extmetadata",{}).items()}
    meta[p["title"][5:]]={"author":e.get("Artist","Unknown")[:120],"licence":e.get("LicenseShortName",""),"licence_url":e.get("LicenseUrl"),"source":n["descriptionurl"],"url":n.get("thumburl") or n["url"]}


for t,w in Q.items():
    names=[]
    p=next(iter(api("en.wikipedia.org",titles=t,redirects=1,prop="pageimages",piprop="name").get("query",{}).get("pages",{}).values()),{})
    if p.get("pageimage"):
        for x in api("commons.wikimedia.org",titles="File:"+p["pageimage"],prop="imageinfo",iiprop="url|extmetadata",iiurlwidth=960).get("query",{}).get("pages",{}).values():
            if "imageinfo" in x: info(x); names.append(x["title"][5:])
    for x in sorted(api("commons.wikimedia.org",generator="search",gsrsearch=w+" filetype:bitmap",gsrnamespace=6,gsrlimit=7,prop="imageinfo",iiprop="url|extmetadata",iiurlwidth=960).get("query",{}).get("pages",{}).values(),key=lambda x:x.get("index",9)):
        if "imageinfo" in x and x["title"][5:] not in names: info(x); names.append(x["title"][5:])
    out[t]={"title":p.get("title",""),"files":names}
A={}
slug=lambda s:re.sub(r"[^a-z0-9]+","-",unicodedata.normalize("NFKD",s.replace("đ","d")).encode("ascii","ignore").decode().lower()).strip("-")
Path("cand/img4").mkdir(exist_ok=True)
def get(f):
    m=meta[f]; m["name"]=None
    if not FREE.match(m["licence"]): return
    n=slug(f.rsplit(".",1)[0])[:60]
    if len(n)<3: n="x"+re.sub(r"\D","",m["source"])[-6:]+str(abs(sum(map(ord,f))))
    for i in range(6):
        r=S.get(m["url"],timeout=90)
        if r.ok: break
        time.sleep(4*(i+1))
    if not r.ok: return
    try: im=ImageOps.exif_transpose(Image.open(io.BytesIO(r.content))).convert("RGB")
    except Exception: return
    im.thumbnail((960,960)); im.save(f"cand/img4/{n}.webp",quality=78,method=4); m["name"],m["size"]=n,im.size
with ThreadPoolExecutor(3) as ex: list(ex.map(get,meta))
json.dump({"pages":out,"files":meta,"articles":A},open("cand/wiki7.json","w"),ensure_ascii=False,indent=0)
print(len(out),[t for t,v in out.items() if not v["title"]],len(meta),{k:len(v) for k,v in A.items()})
