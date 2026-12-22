import html,io,json,re,time,requests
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
T=json.load(open("cand/titles.json"))["titles"]; out={}
for i in range(0,len(T),20):
    ch=T[i:i+20]; q=api("en.wikipedia.org",titles="|".join(ch),redirects=1,prop="extracts|pageimages|images",exintro=1,explaintext=1,exlimit=20,piprop="name",pilimit=50,imlimit=500).get("query",{})
    m={}
    for k in ("normalized","redirects"):
        for x in q.get(k,[]): m[x["from"]]=x["to"]
    pages={p["title"]:p for p in q.get("pages",{}).values()}
    for t in ch:
        a=t
        for _ in range(3): a=m.get(a,a)
        p=pages.get(a,{})
        if "missing" in p or not p: out[t]=None; continue
        out[t]={"title":a,"text":p.get("extract","")[:1100],"image":p.get("pageimage"),"images":[x["title"][5:] for x in p.get("images",[]) if re.search(r"\.(jpe?g|png|webp)$",x["title"],re.I)][:14]}
    time.sleep(.5)
files=sorted({v["image"].replace("_"," ") for v in out.values() if v and v["image"]})
meta={}
for i in range(0,len(files),40):
    q=api("commons.wikimedia.org",titles="|".join("File:"+f for f in files[i:i+40]),prop="imageinfo",iiprop="url|size|extmetadata",iiurlwidth=960).get("query",{})
    for p in q.get("pages",{}).values():
        if "imageinfo" in p:
            n=p["imageinfo"][0]; e={k:re.sub(r"\s+"," ",html.unescape(re.sub("<[^>]+>","",str(v["value"])))).strip() for k,v in n["extmetadata"].items()}
            meta[p["title"][5:]]={"author":e.get("Artist","Unknown")[:120],"licence":e.get("LicenseShortName",""),"licence_url":e.get("LicenseUrl"),"source":n["descriptionurl"],"url":n.get("thumburl") or n["url"]}
slug=lambda s:re.sub(r"[^a-z0-9]+","-",__import__("unicodedata").normalize("NFKD",s.replace("đ","d")).encode("ascii","ignore").decode().lower()).strip("-")
Path("cand/img").mkdir(exist_ok=True); names={}
def get(f):
    m=meta[f]
    if not FREE.match(m["licence"]): return
    n=slug(f.rsplit(".",1)[0])[:60] or "x"+str(abs(hash(f)))
    p=Path(f"cand/img/{n}.webp"); m["name"]=n
    for i in range(6):
        r=S.get(m["url"],timeout=90)
        if r.ok: break
        time.sleep(4*(i+1))
    if not r.ok: m["name"]=None; return
    im=ImageOps.exif_transpose(Image.open(io.BytesIO(r.content))).convert("RGB"); im.thumbnail((960,960)); im.save(p,quality=78,method=5); m["size"]=im.size
with ThreadPoolExecutor(3) as ex: list(ex.map(get,meta))
json.dump({"pages":out,"files":meta},open("cand/wiki.json","w"),ensure_ascii=False,indent=0)
print(len(out),"titles",sum(v is None for v in out.values()),"missing",len(meta),"files")
