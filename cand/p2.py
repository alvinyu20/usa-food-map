src=open("cand/fetch.py").read().split("T=json.load")[0]; exec(src)
J=json.load(open("cand/p2.json")); info={}
for t,L in J["titles"].items():
    for x in L:
        lang,ti=x.split(":",1)
        q=api(lang+".wikipedia.org",titles=ti,redirects=1,prop="pageimages|images",piprop="name",imlimit=200).get("query",{})
        for p in q.get("pages",{}).values():
            if "missing" in p: continue
            info.setdefault(t,[]).append({"src":x,"title":p["title"],"image":p.get("pageimage"),"images":[y["title"].split(":",1)[1] for y in p.get("images",[]) if re.search(r"\.(jpe?g|png|webp)$",y["title"],re.I)]})
        time.sleep(.15)
print("found",len(info),"none",[t for t in J["titles"] if t not in info])
files=set(J["files"].values())
for v in info.values():
    for e in v:
        if e["image"]: files.add(e["image"].replace("_"," "))
files=sorted(files); print(len(files))
body=open("cand/fetch.py").read(); a=body.index("meta={}\nfor i in range(0,len(files),40)"); b=body.index('json.dump({"pages":out')
exec(body[a:b].replace("cand/img","cand/p2"))
json.dump({"info":info,"files":meta},open("cand/p2out.json","w"),ensure_ascii=False,indent=0)
