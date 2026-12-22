"""How data/taste/recipes.csv was made. Needs the two public recipe files, which are not kept here."""
import json,re,collections,pandas as pd
KW={
"spicy":r"chil[ei]|chilli|jalape|serrano|cayenne|thai pepper|bird'?s? eye|sriracha|gochu|red pepper flake|hot pepper|hot sauce|sambal|crushed red pepper|szechwan pepper|sichuan pepper|sichuan peppercorn|red pepper powder|green chil|mirch|doubanjiang|chili bean|wasabi|korean chile",
"sour":r"\blimes?\b|lemon(?!grass| grass)|vinegar|tamarind|kalamansi|calamansi|ponzu|yuzu|yogurt|yoghurt|curd|kimchi|sauerkraut|pickled|kokum|amchur|dry mango|sour cream|sour orange|raw mango|buttermilk",
"sweet":r"sugar|honey|mirin|jaggery|syrup|hoisin|sweetened|molasses|pineapple|oyster sauce|kecap manis|sweet soy|teriyaki|ketchup|coconut cream|mango(?! powder)|dates?\b",
"savory":r"soy sauce|soya sauce|tamari|fish sauce|shrimp paste|miso|dashi|oyster sauce|bean paste|bean sauce|fermented|kombu|konbu|bonito|anchov|doenjang|gochujang|hoisin|dried shrimp|bagoong|shoyu|dried fish|shiitake|parmes|parmig|pecorino|romano cheese|asiago|worcestershire|prosciutto|pancetta|bacon|\bham\b|chorizo|salami|andouille|sausage|porcini|dried mushroom|tomato paste|sun-dried|stock\b|broth|bouillon",
"rich":r"coconut (milk|cream)|cream\b|ghee|butter\b|cashew|peanut butter|cheese|paneer|pork belly|lard|mayonnaise|condensed milk|tahini|almond|sesame paste|coconut\b|bacon|khoya|egg yolk",
"aromatic":r"cumin|coriander|cilantro|cardamom|cinnamon|clove(?!s? garlic)|star anise|five.spice|turmeric|garam masala|basil|mint|lemon ?grass|galangal|kaffir|lime lea|curry (powder|paste|lea)|fennel|fenugreek|nutmeg|mace\b|mustard seed|bay lea|shiso|perilla|asafoetida|masala|saffron|pandan|dill"}
def score(R):
    n=len(R); return {k:round(sum(bool(re.search(v,r)) for r in R)/n,2) for k,v in KW.items()}|{"n":n}
if __name__=="__main__":
    K=json.load(open("/tmp/rec/food2vec/dat/train.json")); by=collections.defaultdict(list)
    for x in K: by[x["cuisine"]].append(" ; ".join(x["ingredients"]).lower())
    # desserts and drinks say little about a meal
    out={c:score([r for r in by[c] if not re.search(r"\bflour\b.*(baking|yeast)|baking powder",r)]) for c in by}
    d=pd.read_csv("/tmp/rec/Indian-Food/IndianFoodDataset.csv"); d["c"]=d.Cuisine.str.replace("\ufeff","").str.replace(" Recipes","").str.strip()
    d=d[~d.Course.fillna("").str.contains("Dessert")]
    for c,g in d.groupby("c"):
        R=[x.lower() for x in g.TranslatedIngredients.dropna()]
        if len(R)>=10: out["IN "+c]=score(R)
    t=pd.DataFrame(out).T; t["n"]=t.n.astype(int); print(t.sort_index().to_string()); t.to_csv("data/taste/recipes.csv")
