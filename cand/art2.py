src=open("cand/fetch.py").read().split("T=json.load")[0]; exec(src)
full={}
for n in 'Afghan|Uzbek|Uyghur|Kazakh|Mongolian|Lebanese|Syrian|Palestinian|Jordanian|Iraqi|Yemeni|Saudi Arabian|Iranian|Turkish|Kurdish|Israeli|Egyptian|Moroccan|Tunisian|Armenian|Azerbaijani|Ethiopian|Eritrean|Somali|Sudanese|Kenyan|Nigerian|Ghanaian|Senegalese|Ivorian|Liberian|Cameroonian|South African|Italian|Sicilian|Roman|Greek|French|Spanish|Basque|Portuguese|German|British|Irish|Swedish|Swiss|Belgian|Polish|Ukrainian|Russian|Hungarian|Czech|Romanian|Bulgarian|Bosnia and Herzegovina|Serbian|Albanian|Lithuanian|Georgian|Mexican|Oaxacan|Yucatecan|Tex-Mex|New Mexican|Salvadoran|Guatemalan|Honduran|Nicaraguan|Costa Rican|Belizean|Peruvian|Brazilian|Colombian|Venezuelan|Ecuadorian|Bolivian|Argentine|Uruguayan|Chilean|Cuban|Puerto Rican|Dominican Republic|Jamaican|Haitian|Trinidad and Tobago|Guyanese|Barbadian|Bahamian|Chamorro|Fijian|Louisiana Creole|Cajun|Soul food'.split("|"):
    for t in (n,) if n in("Tex-Mex","Soul food") else (n+" cuisine","Cuisine of "+n):
        q=api("en.wikipedia.org",titles=t,redirects=1,prop="extracts",explaintext=1).get("query",{})
        x="".join(p.get("extract","") for p in q.get("pages",{}).values())
        if len(x)>800: full[n]=x; break
    time.sleep(.2)
json.dump(full,open("cand/articles2.json","w"),ensure_ascii=False,indent=0); print(len(full))
