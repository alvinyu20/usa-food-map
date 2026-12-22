src=open("cand/fetch.py").read().split("T=json.load")[0]; exec(src)
A=[l.strip().split("|") for l in open("cand/alt.txt") if "|" in l]; found={}
for t,q in A:
    r=api("commons.wikimedia.org",list="search",srsearch=q+" filetype:bitmap",srnamespace=6,srlimit=12,srinfo="",srprop="")
    found[t]=[x["title"][5:] for x in r.get("query",{}).get("search",[]) if re.search(r"\.(jpe?g|png|webp)$",x["title"],re.I)][:5]
    time.sleep(1.2)
files=sorted({f for v in found.values() for f in v}); print(len(files),[t for t in found if not found[t]])
body=open("cand/fetch.py").read(); a=body.index("meta={}\nfor i in range(0,len(files),40)"); b=body.index('json.dump({"pages":out')
exec(body[a:b].replace("cand/img","cand/alt"))
json.dump({"found":found,"files":meta},open("cand/alt.json","w"),ensure_ascii=False,indent=0)
