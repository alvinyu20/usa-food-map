import io,re,json,time,requests,pandas as pd
from pathlib import Path
from PIL import Image,ImageOps
from concurrent.futures import ThreadPoolExecutor
src=open("cand/fetch.py").read().split("T=json.load")[0]; exec(src)
r=S.get("https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/2023/delineation-files/list1_2023.xlsx",timeout=90); r.raise_for_status(); Path("cand/list1.xlsx").write_bytes(r.content)
d=pd.read_excel("cand/list1.xlsx",header=2,dtype=str); d=d[d["CBSA Code"].str.fullmatch(r"\d{5}",na=False)]
m=d.drop_duplicates("CBSA Code")
ST=dict(x.split(" ",1) for x in "AL Alabama|AK Alaska|AZ Arizona|AR Arkansas|CA California|CO Colorado|CT Connecticut|DE Delaware|DC D.C.|FL Florida|GA Georgia|HI Hawaii|ID Idaho|IL Illinois|IN Indiana|IA Iowa|KS Kansas|KY Kentucky|LA Louisiana|ME Maine|MD Maryland|MA Massachusetts|MI Michigan|MN Minnesota|MS Mississippi|MO Missouri|MT Montana|NE Nebraska|NV Nevada|NH New Hampshire|NJ New Jersey|NM New Mexico|NY New York|NC North Carolina|ND North Dakota|OH Ohio|OK Oklahoma|OR Oregon|PA Pennsylvania|RI Rhode Island|SC South Carolina|SD South Dakota|TN Tennessee|TX Texas|UT Utah|VT Vermont|VA Virginia|WA Washington|WV West Virginia|WI Wisconsin|WY Wyoming|PR Puerto Rico".split("|"))
SP={"Urban Honolulu":"Honolulu","Boise City":"Boise","Winston":"Winston-Salem","Louisville/Jefferson County":"Louisville","Nashville":"Nashville","Barnstable Town":"Barnstable","Amherst Town":"Amherst","Lexington":"Lexington","Kahului":"Kahului"}
FIX={"New York":"New York City","Washington":"Washington, D.C.","Lexington":"Lexington, Kentucky","Boston":"Boston"}
C={}
for _,x in m.iterrows():
    if not x["Metropolitan/Micropolitan Statistical Area"].startswith("Metropolitan"): continue
    t,st=x["CBSA Title"].rsplit(", ",1); st=st.split("-")[0]
    if st=="PR": continue
    n=re.split(r"--?",t)[0].strip(); n=SP.get(n,n)
    C[x["CBSA Code"]]={"title":x["CBSA Title"],"name":n,"state":st,"wiki":FIX.get(n,f"{n}, {ST[st]}")}
print(len(C))
keys=list(C)
for i in range(0,len(keys),40):
    ch=keys[i:i+40]; q=api("en.wikipedia.org",titles="|".join(C[k]["wiki"] for k in ch),redirects=1,prop="pageprops",ppprop="wikibase_item").get("query",{})
    mp={}
    for k in ("normalized","redirects"):
        for x in q.get(k,[]): mp[x["from"]]=x["to"]
    pg={p["title"]:p.get("pageprops",{}).get("wikibase_item") for p in q.get("pages",{}).values()}
    for k in ch:
        t=C[k]["wiki"]
        for _ in range(3): t=mp.get(t,t)
        C[k]["item"]=pg.get(t)
items=[v["item"] for v in C.values() if v["item"]]
for i in range(0,len(items),50):
    for a in range(5):
        r=S.get("https://www.wikidata.org/w/api.php",params={"action":"wbgetentities","ids":"|".join(items[i:i+50]),"props":"claims","format":"json"},timeout=90)
        if r.ok: break
        time.sleep(5)
    E=r.json()["entities"]
    for v in C.values():
        if v["item"] in E:
            for p,k in (("P948","banner"),("P18","image")):
                cl=E[v["item"]].get("claims",{}).get(p,[]); 
                if cl and "datavalue" in cl[0]["mainsnak"]: v[k]=cl[0]["mainsnak"]["datavalue"]["value"]
    time.sleep(1)
files=sorted({v[k] for v in C.values() for k in ("banner","image") if v.get(k)}); print(len(files),sum("banner" in v for v in C.values()))
meta={}
body=open("cand/fetch.py").read(); a=body.index("meta={}\nfor i in range(0,len(files),40)"); b=body.index('json.dump({"pages":out')
exec(body[a:b].replace("meta={}\n","",1).replace("cand/img","cand/city").replace("iiurlwidth=960","iiurlwidth=1280").replace("(960,960)","(1280,1280)"))
json.dump({"cities":C,"files":meta},open("cand/cities.json","w"),ensure_ascii=False,indent=0); print(len(meta))
# log errors
