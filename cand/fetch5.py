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
Q={"Miso ramen":"Sapporo miso ramen","Edomae sushi":"Edomae nigiri sushi","Suwon galbi":"수원 갈비","Jeju black pork":"제주 흑돼지 구이","Jeju":"Jeju","Chodang sundubu":"초당 순두부","Abai-sundae":"아바이순대","Ssiat hotteok":"씨앗호떡","Gamja-jeon":"감자전","Mandu-guk":"만둣국","Gungjung-tteokbokki":"궁중떡볶이","Jeonju bibimbap":"전주비빔밥","Galchi-jorim":"갈치조림","Hongeohoe":"홍어회","Gogi-guksu":"고기국수","Omegi-tteok":"오메기떡","Milmyeon":"밀면","Kongnamul-gukbap":"콩나물국밥","Eobok-jaengban":"어복쟁반","Makchang":"막창","Jeonbok-juk":"전복죽","Hanjeongsik":"한정식","Tteok-galbi":"떡갈비","Suspiro de limeña":"Suspiro limeño","Seco (food)":"Seco de res peruano","Cuy":"Cuy chactado","Hot link (sausage)":"hot links barbecue","Brisket (beef)":"smoked brisket sliced barbecue","Spare ribs":"barbecue ribs smoked","Neapolitan ragù":"ragù napoletano","Parmigiana":"Parmigiana di melanzane","Hiroshima-style okonomiyaki":"広島風お好み焼き","Katsuo no tataki":"カツオのたたき","Taimeshi":"鯛めし","Obanzai":"おばんざい","Fukagawa-meshi":"深川めし","Miso-nikomi udon":"味噌煮込みうどん","Misokatsu":"味噌カツ","Kaisendon":"海鮮丼","Kitakata ramen":"喜多方ラーメン","Imoni":"芋煮","Sabazushi":"鯖寿司","Pad see ew":"Phat si io","Phanaeng":"Phanaeng curry","Bún mắm":"Bún mắm","Cá kho":"cá kho tộ","Romeu e Julieta":"Romeu e Julieta goiabada queijo","Alabama white sauce":"Alabama white sauce chicken"}
out={}; meta={}
def info(p):
    n=p["imageinfo"][0]; e={k:re.sub(r"\s+"," ",html.unescape(re.sub("<[^>]+>","",str(v["value"])))).strip() for k,v in n.get("extmetadata",{}).items()}
    meta[p["title"][5:]]={"author":e.get("Artist","Unknown")[:120],"licence":e.get("LicenseShortName",""),"licence_url":e.get("LicenseUrl"),"source":n["descriptionurl"],"url":n.get("thumburl") or n["url"]}

MORE={"Brisket (beef)":["Texas barbecue brisket","smoked brisket slices","barbecue platter brisket Lockhart","Franklin Barbecue brisket"],"Edomae sushi":["nigiri sushi omakase","nigirizushi tuna","Tsukiji sushi nigiri"],"Oshizushi":["Oshizushi","battera sushi","押し寿司"],"Hoi thot":["Hoi thot","หอยทอด","Thai mussel omelette"],"Jeju black pork":["Jeju black pork","흑돼지","Korean pork belly grill charcoal"],"Kongnamul-gukbap":["콩나물국밥","kongnamul gukbap","kongnamul-guk"],"Seco (food)":["seco de carne Peru","seco de cabrito","seco de cordero"],"Abai-sundae":["순대 sundae Korean blood sausage","sundae Korean food sausage","Sokcho sundae"],"Eobok-jaengban":["어복쟁반","Korean brass tray beef noodles"],"Chodang sundubu":["초당순두부","Gangneung sundubu","sundubu white tofu bowl"],"Hot link (sausage)":["smoked sausage barbecue Texas","hot links barbecue Chicago","barbecue sausage links"],"Suwon galbi":["Suwon galbi","galbi grilled ribs Korea","왕갈비"],"Barbecue":["Texas barbecue tray","Kansas City barbecue plate","barbecue platter ribs brisket"],"Hu tieu":["hủ tiếu Nam Vang","hu tieu Saigon"],"Wanko soba":["わんこそば"]}
for t,qs in MORE.items():
    names=[]
    for w in qs:
        q=api("commons.wikimedia.org",generator="search",gsrsearch=w+" filetype:bitmap",gsrnamespace=6,gsrlimit=6,prop="imageinfo",iiprop="url|extmetadata",iiurlwidth=960)
        for x in sorted(q.get("query",{}).get("pages",{}).values(),key=lambda x:x.get("index",9)):
            if "imageinfo" in x and x["title"][5:] not in names: info(x); names.append(x["title"][5:])
    out[t]={"title":"","files":names}
STATE=dict(x.split("=") for x in "AL=Alabama|AK=Alaska|AZ=Arizona|AR=Arkansas|CA=California|CO=Colorado|FL=Florida|GA=Georgia|HI=Hawaii|KY=Kentucky|LA=Louisiana|MI=Michigan|MO=Missouri|NC=North Carolina|NJ=New Jersey|NM=New Mexico|NY=New York|PA=Pennsylvania|SC=South Carolina|TN=Tennessee|TX=Texas|VA=Virginia|WA=Washington".split("|"))
for i,n,st in json.load(open("cand/towns.json")):
    names=[]
    for w in (f"{n}, {STATE.get(st,st)}",):
        p=next(iter(api("en.wikipedia.org",titles=w,redirects=1,prop="pageimages",piprop="name").get("query",{}).get("pages",{}).values()),{})
        if p.get("pageimage"):
            for x in api("commons.wikimedia.org",titles="File:"+p["pageimage"],prop="imageinfo",iiprop="url|extmetadata",iiurlwidth=960).get("query",{}).get("pages",{}).values():
                if "imageinfo" in x: info(x); names.append(x["title"][5:])
        for x in sorted(api("commons.wikimedia.org",generator="search",gsrsearch=w+" downtown filetype:bitmap",gsrnamespace=6,gsrlimit=6,prop="imageinfo",iiprop="url|extmetadata",iiurlwidth=960).get("query",{}).get("pages",{}).values(),key=lambda x:x.get("index",9)):
            if "imageinfo" in x and x["title"][5:] not in names: info(x); names.append(x["title"][5:])
    out["CITY "+i]={"title":"","files":names}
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
json.dump({"pages":out,"files":meta,"articles":A},open("cand/wiki5.json","w"),ensure_ascii=False,indent=0)
print(len(out),[t for t,v in out.items() if not v["title"]],len(meta),{k:len(v) for k,v in A.items()})
