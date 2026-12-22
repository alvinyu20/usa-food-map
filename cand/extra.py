import sys,json,re,time
src=open("cand/fetch.py").read().split("T=json.load")[0]; exec(src)
from urllib.parse import quote
A="""Chinese cuisine|Cantonese cuisine|Sichuan cuisine|Hunan cuisine|Shanghai cuisine|Jiangsu cuisine|Beijing cuisine|Shandong cuisine|Northeastern Chinese cuisine|Shaanxi cuisine|Fujian cuisine|Teochew cuisine|Hakka cuisine|Yunnan cuisine|Guizhou cuisine|Taiwanese cuisine|Japanese cuisine|Korean cuisine|Vietnamese cuisine|Thai cuisine|Isan cuisine|Northern Thai cuisine|Southern Thai cuisine|Filipino cuisine|Kapampangan cuisine|Malaysian cuisine|Singaporean cuisine|Indonesian cuisine|Burmese cuisine|Cambodian cuisine|Lao cuisine|Hmong cuisine|Indian cuisine|Punjabi cuisine|Mughlai cuisine|Gujarati cuisine|Maharashtrian cuisine|Tamil cuisine|Chettinad cuisine|Telugu cuisine|Kerala cuisine|Cuisine of Karnataka|Bengali cuisine|Goan cuisine|Pakistani cuisine|Bangladeshi cuisine|Nepalese cuisine|Sri Lankan cuisine|Bhutanese cuisine|Tibetan cuisine""".split("|")
full={}
for t in A:
    q=api("en.wikipedia.org",titles=t,redirects=1,prop="extracts",explaintext=1).get("query",{})
    for p in q.get("pages",{}).values(): full[t]=p.get("extract","")
    time.sleep(.3)
json.dump(full,open("cand/articles.json","w"),ensure_ascii=False,indent=0)
files=["Korean stew-Kimchi jjigae-05.jpg","Tuna kimchi-jjigae.jpg","Roti Canai Curry Chicken PappaRich Auckland.jpg","YosriRotiCanai.jpg","Philippine Food.jpg","Dal Tadka 01 (36779549481).jpg","Dal tadka and naan.jpg","Nepali dal-bhat-tarkari.jpg","Dal bhat Birethani.jpg","Tapioca, aka boba.jpg","Taiwanese cuisine.jpg","Som tam thai.JPG"]
for c in ("Lechon in the Philippines","Lechon","Philippine lechon","Meicai kourou","Mei cai kou rou","Kou rou","Mei cai","Khichdi","Bubble tea","Bun cha","Rendang"):
    q=api("commons.wikimedia.org",list="categorymembers",cmtitle="Category:"+c,cmtype="file",cmlimit=14).get("query",{})
    files+=[x["title"][5:] for x in q.get("categorymembers",[]) if re.search(r"\.jpe?g$",x["title"],re.I)]
meta={}

files=list(dict.fromkeys(files))
for i in range(0,len(files),40):
    q=api("commons.wikimedia.org",titles="|".join("File:"+f for f in files[i:i+40]),prop="imageinfo",iiprop="url|size|extmetadata",iiurlwidth=960).get("query",{})
    for p in q.get("pages",{}).values():
        if "imageinfo" in p:
            n=p["imageinfo"][0]; e={k:re.sub(r"\s+"," ",html.unescape(re.sub("<[^>]+>","",str(v["value"])))).strip() for k,v in n["extmetadata"].items()}
            meta[p["title"][5:]]={"author":e.get("Artist","Unknown")[:120],"licence":e.get("LicenseShortName",""),"licence_url":e.get("LicenseUrl"),"source":n["descriptionurl"],"url":n.get("thumburl") or n["url"]}
slug=lambda s:re.sub(r"[^a-z0-9]+","-",__import__("unicodedata").normalize("NFKD",s.replace("đ","d")).encode("ascii","ignore").decode().lower()).strip("-")
Path("cand/img2").mkdir(exist_ok=True); names={}
def get(f):
    m=meta[f]
    if not FREE.match(m["licence"]): return
    n=slug(f.rsplit(".",1)[0])[:60] or "x"+str(abs(hash(f)))
    p=Path(f"cand/img2/{n}.webp"); m["name"]=n
    for i in range(6):
        r=S.get(m["url"],timeout=90)
        if r.ok: break
        time.sleep(4*(i+1))
    if not r.ok: m["name"]=None; return
    im=ImageOps.exif_transpose(Image.open(io.BytesIO(r.content))).convert("RGB"); im.thumbnail((960,960)); im.save(p,quality=78,method=5); m["size"]=im.size
with ThreadPoolExecutor(3) as ex: list(ex.map(get,meta))
json.dump(meta,open("cand/extra.json","w"),ensure_ascii=False,indent=0)
print(len(full),len(meta))
