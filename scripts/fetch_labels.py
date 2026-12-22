"""Cuisine labels other people have already given restaurants, for the ones whose names don't say.

Usage: python scripts/fetch_labels.py FOURSQUARE.parquet OSM.parquet     writes data/labels/places.parquet
Foursquare: an open copy of its Open Source Places from November 2024 (huggingface.co/datasets/do-me/foursquare_places_100M,
Apache-2.0). OpenStreetMap: every place in the US with a "cuisine" tag, from the Overpass API (ODbL).
build_scores.py uses a label only when it finds the same restaurant in the current data, so closed places drop out.
"""
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
# Our cuisine: Foursquare's labels | OpenStreetMap's tags
SAME = {k: [set(filter(None, x.split(","))) for x in v.split("|")] for k, v in {
    "cantonese-and-hong-kong": "Cantonese,Hong Kong,Dim Sum,Cha Chaan Teng|cantonese,hong_kong,dim_sum,dimsum", "sichuan": "Szechuan|sichuan,szechuan",
    "hunan": "Hunan|hunan,hunanese", "shanghainese-and-jiangnan": "Shanghai,Jiangsu,Zhejiang|shanghai,shanghainese", "beijing-and-shandong": "Beijing,Peking Duck,Shandong,Tianjin,Imperial|beijing,peking,shandong,peking_duck",
    "northeastern": "Dongbei,Manchu|dongbei,northeastern_chinese", "xian-and-northwestern": "Shaanxi|shaanxi,xian,xi'an,lanzhou", "fuzhou": "Fujian|fujian,fujianese,fuzhou,fuzhounese", "hokkien": "|hokkien",
    "teochew": "Chaozhou|teochew,chaozhou,chiu_chow", "hakka": "Hakka|hakka", "yunnan": "Yunnan|yunnan,yunnanese", "guizhou-and-guangxi": "Guizhou,Guangxi|guizhou,guangxi,guilin", "taiwanese": "Taiwanese|taiwanese",
    "okinawan": "Okinawa|okinawan,okinawa", "malaysian": "Malay|malaysian,malay", "singaporean": "Singaporean|singaporean,singapore", "indonesian": "Indonesian,Javanese,Padangnese,Satay,Manadonese,Acehnese,Balinese|indonesian,balinese",
    "burmese": "Burmese|burmese,myanmar", "cambodian": "Cambodian|cambodian,khmer", "lao": "|lao,laotian,laos", "hmong": "Hmong|hmong", "filipino": "Filipino|filipino", "pakistani": "Pakistani|pakistani", "bangladeshi": "Bangladeshi|bangladeshi",
    "nepali": "|nepali,nepalese,nepal,himalayan", "sri-lankan": "Sri Lankan|sri_lankan", "tibetan": "Tibetan|tibetan", "bhutanese": "|bhutanese", "punjabi-and-north-indian": "Punjabi,North Indian|punjabi,north_indian", "mughlai-and-awadhi": "Mughlai,Awadhi|mughlai,awadhi",
    "gujarati": "Gujarati|gujarati", "mumbai-and-maharashtrian": "Maharashtrian,Parsi|maharashtrian,mumbai", "tamil-and-chettinad": "Chettinad|tamil,chettinad", "telugu-andhra-and-hyderabadi": "Andhra,Hyderabadi|andhra,hyderabadi,telugu", "kerala": "Kerala|kerala,malabar",
    "karnataka-and-udupi": "Karnataka,Udupi|udupi,karnataka", "bengali": "Bengali|bengali", "goan-and-konkani": "Goan|goan", "indo-chinese": "Indian Chinese|indo-chinese,indian_chinese,indo_chinese",
    "afghan": "Afghan|afghan", "uzbek": "Uzbek|uzbek", "uyghur": "Xinjiang|uyghur,uighur,xinjiang", "kazakh-and-kyrgyz": "Kazakh|kazakh,kyrgyz", "mongolian": "|", "lebanese": "Lebanese|lebanese", "syrian": "Syrian|syrian", "palestinian": "|palestinian", "jordanian": "|jordanian",
    "iraqi": "Iraqi|iraqi", "yemeni": "Yemeni|yemeni,yemen", "gulf-and-saudi": "|saudi,kuwaiti,emirati", "persian": "Persian|persian,iranian", "turkish": "Turkish,Turkish Home Cooking,Doner,Pide,Kofte,Meyhane,Kokoreç|turkish", "kurdish": "Kurdish|kurdish", "israeli": "Israeli|israeli",
    "egyptian": "Egyptian|egyptian", "moroccan": "Moroccan|moroccan", "algerian-and-tunisian": "|algerian,tunisian", "armenian": "Armenian|armenian", "azerbaijani": "Azerbaijani|azerbaijani,azeri", "ethiopian": "Ethiopian|ethiopian", "eritrean": "|eritrean", "somali": "|somali,somalian",
    "sudanese": "|sudanese", "kenyan-and-east-african": "|kenyan,east_african,tanzanian,ugandan", "nigerian": "|nigerian", "ghanaian": "|ghanaian", "senegalese-and-gambian": "|senegalese,gambian", "ivorian-guinean-and-malian": "|ivorian,guinean,malian", "liberian-and-sierra-leonean": "|liberian,sierra_leonean",
    "cameroonian": "|cameroonian", "congolese": "|congolese", "cape-verdean": "|cape_verdean", "south-african": "|south_african", "neapolitan": "|neapolitan,neapolitan_pizza", "sicilian": "Sicilian|sicilian", "northern-italian": "Emilia,Veneto,Piedmontese,Lombard,Romagna|northern_italian", "basque": "Basque|basque",
    "german": "German,Bavarian|german,bavarian", "british": "English,Scottish|british,english,scottish", "irish": "|irish", "scandinavian-and-finnish": "Scandinavian|scandinavian,swedish,norwegian,danish,finnish,nordic", "austrian-and-swiss": "Austrian,Swiss,Fondue|austrian,swiss,fondue", "dutch-and-belgian": "Belgian,Dutch|belgian,dutch",
    "polish": "Polish|polish", "ukrainian": "Ukrainian,West-Ukrainian,Varenyky|ukrainian", "russian": "Russian,Pelmeni,Blini|russian", "hungarian": "Hungarian|hungarian", "czech-and-slovak": "Czech,Slovak|czech,slovak", "romanian-and-moldovan": "Romanian|romanian,moldovan", "bulgarian-and-macedonian": "Bulgarian|bulgarian,macedonian",
    "bosnian": "Bosnian|bosnian", "serbian-and-croatian": "|serbian,croatian,balkan", "albanian-and-kosovar": "|albanian,kosovan", "lithuanian-and-latvian": "|lithuanian,latvian", "georgian": "|georgian",
    "oaxacan": "|oaxacan,oaxaquena", "pueblan": "|poblano", "jaliscan": "|birria", "sinaloan-and-mariscos": "|mariscos,sinaloan", "sonoran": "|sonoran", "yucatecan": "Yucatecan|yucatecan,yucatan", "baja": "|baja", "michoacan": "|michoacan",
    "salvadoran": "Salvadoran|salvadoran,salvadorian,salvadorean,pupusa,pupusas", "guatemalan": "|guatemalan", "honduran": "Honduran|honduran", "nicaraguan": "|nicaraguan", "costa-rican-and-panamanian": "|costa_rican,panamanian", "belizean": "|belizean", "chifa-and-nikkei": "|chifa,nikkei", "mineiro": "Mineiro|", "southern-brazilian": "Churrascaria|churrascaria",
    "colombian": "Colombian|colombian", "venezuelan": "Venezuelan|venezuelan", "ecuadorian": "|ecuadorian", "bolivian": "|bolivian", "argentine": "Argentinian|argentinian,argentine", "uruguayan-and-paraguayan": "|uruguayan,paraguayan", "chilean": "|chilean",
    "cuban": "Cuban|cuban", "puerto-rican": "Puerto Rican|puerto_rican", "dominican": "|dominican", "jamaican": "|jamaican", "haitian": "|haitian", "trinidadian": "|trinidadian,trinidad", "guyanese-and-surinamese": "|guyanese", "bajan-and-eastern-caribbean": "|barbadian,bajan", "bahamian": "|bahamian",
    "hawaiian": "Hawaiian,Poke|hawaiian,poke", "samoan-and-tongan": "Samoan|samoan,tongan,polynesian", "chamorro": "|chamorro,guamanian", "fijian": "|fijian", "marshallese-and-micronesian": "|marshallese,micronesian",
    "barbecue": "|", "soul-food": "|soul_food,soul", "cajun-and-creole": "Cajun and Creole|cajun,creole", "tex-mex": "Tex-Mex|tex-mex,texmex,tex_mex", "new-mexican": "|new_mexican", "jewish-deli": "Jewish|jewish,jewish_deli", "japanese-american": "|teriyaki,hibachi,teppanyaki", "chinese-american": "|chinese_american,american_chinese",
    "isan": "|isan", "northern-thai": "|northern_thai", "northern-vietnamese": "|northern_vietnamese", "portuguese": "Portuguese,Pastelaria|portuguese", "spanish": "Spanish,Tapas,Paella,Catalan|spanish,tapas", "peruvian": "Peruvian,Peruvian Roast Chicken Joint|peruvian", "brazilian": "Brazilian|brazilian"}.items()}


def main(four, osm=None):
    fsq, tag = {}, {}
    for k, (a, b) in SAME.items():
        fsq.update({x: k for x in a})
        tag.update({x: k for x in b})
    f = pd.read_parquet(four)
    f["ids"] = [sorted({fsq[y] for x in s.split("|") for y in [x if x in fsq else re.sub(r" (Restaurant|Joint|Place|House|Shop)$", "", x)] if y in fsq}) for s in f.labels]
    o = pd.read_parquet(osm) if osm else pd.DataFrame(columns=["name", "lat", "lon", "cuisine"])
    o["ids"] = [sorted({tag[x.strip()] for x in (y.strip("_ ") for y in s.lower().replace(" ", "_").split(";")) if x in tag}) for s in o.cuisine]
    d = pd.concat([x[x.ids.map(len) > 0][["name", "lat", "lon", "ids"]].assign(src=s) for x, s in ((f, "f"), (o, "o"))], ignore_index=True)
    d["ids"] = d.ids.map("|".join)
    d["lat"], d["lon"] = d.lat.round(5).astype("float32"), d.lon.round(5).astype("float32")
    d.to_parquet(ROOT / "data/labels/places.parquet", compression="zstd")
    print(len(d), "labels"); print(d.ids.str.split("|").explode().value_counts().to_string())


if __name__ == "__main__":
    main(*sys.argv[1:])
