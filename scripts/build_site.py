"""Build the parts of the site that are made from the maps and the guides:
  food/<id>/index.html   one guide page per cuisine
  data/regions.json      a small map of each part of the country for the Cities page
  data/explore.json      what the home page shows and searches: cuisines and dishes
  img/usa.svg            the outline map on the Stories pages
  credits.html           every photo and its license
Run after build_scores.py and build_cities.py. Needs only numpy.
"""
import hashlib
from urllib.parse import quote
from stories import stories
import html
import json
import math
import re
import shutil
import unicodedata
from pathlib import Path

import pandas as pd

import guides

ROOT = Path(__file__).resolve().parent.parent
e = lambda s: html.escape(str(s), quote=True)
read = lambda p: json.loads((ROOT / p).read_text())
SHOWN = [("spicy", "Spicy"), ("sour", "Sour"), ("sweet", "Sweet"), ("savory", "Umami"), ("rich", "Rich"), ("aromatic", "Fragrant")]

# The photo that stands for a cuisine, where the first dish is not the best picture
HERO = {"chinese": "Mapo tofu", "korean": "Bibimbap", "vietnamese": "Cơm tấm", "taiwanese": "Beef noodle soup",
        "malaysian-singaporean-and-indonesian": "Nasi lemak", "burmese-cambodian-and-lao": "Lahpet",
        "indian": "Thali", "other-south-asian": "Momo (food)", "pakistani": "Nihari", "nepali": "Nepalese cuisine", "sri-lankan": "Lamprais",
        "bangladeshi": "Kala bhuna", "filipino": "Philippine adobo", "beijing-and-shandong": "Zhajiangmian",
        "cantonese-and-hong-kong": "Har gow",
        "viet-cajun": "Crayfish as food", "northeastern": "Di san xian", "hmong": "Larb", "kerala": "Sadhya",
        "hakka": "Abacus seeds", "teochew": "Kway chap", "isan": "Green papaya salad", "lao": "Khao poon",
        "central-asian": "Kabuli palaw", "afghan": "Kabuli palaw", "uzbek": "Samsa (food)", "middle-eastern": "Hummus",
        "lebanese": "Tabbouleh", "syrian": "Muhammara", "palestinian": "Maqluba", "yemeni": "Saltah",
        "persian": "Ghormeh sabzi", "turkish": "Lahmacun", "israeli": "Shakshouka", "egyptian": "Koshary",
        "moroccan": "Tajine", "armenian": "Khorovats", "north-african": "Tajine", "georgian-armenian-and-azerbaijani": "Khachapuri", "ethiopian-and-east-african": "Injera", "ethiopian": "Doro wat",
        "west-and-central-african": "Jollof rice", "nigerian": "Jollof rice", "senegalese-and-gambian": "Yassa (food)", "ghanaian": "Waakye",
        "italian": "Lasagna", "neapolitan": "Neapolitan pizza", "greek": "Greek salad",
        "french": "Steak frites", "spanish": "Paella", "portuguese": "Pastel de nata",
        "british-and-irish": "Fish and chips", "german-and-northern-european": "Bratwurst", "german": "Bratwurst", "british": "Fish and chips", "irish": "Irish stew",
        "scandinavian-and-finnish": "Gravlax", "austrian-and-swiss": "Wiener schnitzel", "eastern-european": "Borscht", "polish": "Pierogi",
        "ukrainian": "Borscht", "russian": "Pelmeni", "hungarian": "Goulash", "czech-and-slovak": "Svíčková",
        "georgian": "Khachapuri", "jewish-deli": "Pastrami on rye", "mexican": "Taco", "oaxacan": "Tlayuda",
        "guerrero": "Pozole", "central-american": "Pupusa", "salvadoran": "Pupusa", "guatemalan": "Kak'ik",
        "honduran": "Baleada", "nicaraguan": "Vigorón", "costa-rican-and-panamanian": "Casado", "peruvian": "Ceviche",
        "brazilian": "Feijoada", "other-south-american": "Bandeja paisa", "colombian": "Bandeja paisa", "venezuelan": "Pabellón criollo",
        "ecuadorian": "Encebollado", "argentine": "Empanada", "cuban-puerto-rican-and-dominican": "Mofongo", "cuban": "Ropa vieja",
        "puerto-rican": "Mofongo", "dominican": "Mangú", "jamaican-haitian-and-trinidadian": "Jerk (cooking)", "jamaican": "Jerk (cooking)",
        "haitian": "Griot (food)", "trinidadian": "Doubles (food)", "bajan-and-eastern-caribbean": "Cou-cou", "pacific": "Kokoda (dish)",
        "hawaiian": "Poke (dish)", "chinese-american": "General Tso's chicken", "japanese-american": "Teriyaki", "american": "Spare ribs", "soul-food": "Mac and cheese", "cajun-and-creole": "Gumbo",
        "kurdish": "Dolma", "iraqi": "Masgouf", "jordanian": "Mansaf", "gulf-and-saudi": "Kabsa",
        "uyghur": "Dapanji", "mongolian": "Buuz", "azerbaijani": "Qutab",
        "algerian-and-tunisian": "Chorba", "eritrean": "Zigni", "somali": "Sambusa", "sudanese": "Ful medames",
        "kenyan-and-east-african": "Ugali", "ivorian-guinean-and-malian": "Attiéké", "liberian-and-sierra-leonean": "Groundnut stew", "cameroonian": "Ndolé",
        "congolese": "Saka-saka", "cape-verdean": "Cachupa", "south-african": "Bobotie", "sicilian": "Arancini",
        "northern-italian": "Risotto", "italian-american": "Spaghetti and meatballs", "basque": "Basque cheesecake", "dutch-and-belgian": "Moules-frites",
        "romanian-and-moldovan": "Mititei", "bulgarian-and-macedonian": "Shopska salad", "bosnian": "Ćevapi", "serbian-and-croatian": "Pljeskavica",
        "albanian-and-kosovar": "Tavë kosi", "lithuanian-and-latvian": "Šaltibarščiai", "pueblan": "Mole poblano", "jaliscan": "Birria",
        "michoacan": "Carnitas", "sinaloan-and-mariscos": "Taco gobernador", "sonoran": "Sonoran hot dog", "yucatecan": "Papadzul",
        "veracruz": "Huachinango a la Veracruzana", "mexico-city": "Chilaquiles", "northern-and-norteno": "Burrito", "baja": "Fish taco",
        "tex-mex": "Fajita", "new-mexican": "Carne adovada", "belizean": "Rice and beans",
        "chifa-and-nikkei": "Arroz chaufa", "bolivian": "Silpancho", "uruguayan-and-paraguayan": "Chivito (sandwich)",
        "chilean": "Pastel de choclo", "guyanese-and-surinamese": "Pepperpot", "bahamian": "Conch fritter",
        "samoan-and-tongan": "Oka iʻa", "chamorro": "Kelaguen", "fijian": "Kokoda (dish)", "marshallese-and-micronesian": "Breadfruit",
        "australian-and-new-zealand": "Meat pie (Australia and New Zealand)",
       
        "okinawan": "Okinawa soba",
       
        "southern-vietnamese": "Bánh xèo",
        "mineiro": "Feijão tropeiro", "southern-brazilian": "Picanha",
        "barbecue": "Brisket (beef)",
        }
# Which script to show a dish name in
LANG = {"chinese": "zh", "taiwanese": "zh", "japanese": "ja", "korean": "ko", "thai": "th", "burmese": "my", "cambodian": "km",
        "lao": "lo", "pakistani": "ur", "bangladeshi": "bn", "bengali": "bn", "gujarati": "gu", "tamil-and-chettinad": "ta",
        "telugu-andhra-and-hyderabadi": "te", "kerala": "ml", "karnataka-and-udupi": "kn", "sri-lankan": "si", "tibetan": "bo",
        "nepali": "hi", "indian": "hi"}
# The language of each cuisine's name for itself, so a screen reader says it right. English names have none
NAMED = {k: v for v, ks in {
    "zh": "chinese taiwanese beijing-and-shandong cantonese-and-hong-kong fuzhou guizhou-and-guangxi hakka hokkien hunan northeastern shanghainese-and-jiangnan sichuan teochew xian-and-northwestern yunnan",
    "ja": "japanese okinawan", "ko": "korean", "th": "thai isan northern-thai southern-thai", "lo": "lao", "km": "cambodian", "my": "burmese",
    "vi": "vietnamese hue-and-central-vietnamese northern-vietnamese southern-vietnamese", "tl": "filipino", "ilo": "ilocano", "ceb": "visayan", "hmn": "hmong",
    "id": "indonesian", "ms": "malaysian", "hi": "indian mughlai-and-awadhi", "ne": "nepali", "mr": "mumbai-and-maharashtrian", "kok": "goan-and-konkani", "pa": "punjabi-and-north-indian",
    "bn": "bangladeshi bengali", "gu": "gujarati", "ta": "tamil-and-chettinad", "te": "telugu-andhra-and-hyderabadi", "ml": "kerala", "kn": "karnataka-and-udupi", "si": "sri-lankan",
    "ur": "pakistani", "bo": "tibetan", "dz": "bhutanese", "fa": "persian afghan", "ckb": "kurdish", "ug": "uyghur", "mn": "mongolian",
    "ar": "algerian-and-tunisian egyptian gulf-and-saudi iraqi jordanian lebanese moroccan palestinian sudanese syrian yemeni", "he": "israeli", "tr": "turkish", "az": "azerbaijani", "hy": "armenian", "ka": "georgian",
    "am": "ethiopian", "ti": "eritrean", "so": "somali", "sw": "kenyan-and-east-african", "af": "south-african", "fr": "french cajun-and-creole cameroonian congolese ivorian-guinean-and-malian senegalese-and-gambian", "ht": "haitian",
    "es": "argentine bolivian chifa-and-nikkei chilean colombian cuban dominican ecuadorian guatemalan guerrero honduran jaliscan mexican mexico-city michoacan nicaraguan northern-and-norteno oaxacan peruvian pueblan puerto-rican salvadoran sinaloan-and-mariscos sonoran spanish venezuelan veracruz yucatecan",
    "pt": "brazilian cape-verdean mineiro portuguese southern-brazilian", "eu": "basque", "it": "italian neapolitan northern-italian sicilian", "de": "german austrian-and-swiss", "ga": "irish", "el": "greek",
    "pl": "polish", "cs": "czech-and-slovak", "hu": "hungarian", "ro": "romanian-and-moldovan", "bg": "bulgarian-and-macedonian", "sr-Latn": "serbian-and-croatian", "bs": "bosnian", "sq": "albanian-and-kosovar", "ru": "russian", "uk": "ukrainian",
    "ch": "chamorro", "sm": "samoan-and-tongan", "fj": "fijian",
}.items() for k in ks.split()}
CRAVINGS = {
    "Noodles and pasta": "Lo mein|Dandan noodles|Lanzhou beef noodle soup|Wonton noodles|Zhajiangmian|Biangbiang noodles|Liangpi|Hokkien mee|Misua|Kway chap|Crossing-the-bridge noodles|Mixian (noodle)|Luosifen|Guangxi cuisine|Beef noodle soup|Oyster vermicelli|Danzai noodles|Ramen|Tonkotsu ramen|Tsukemen|Udon|Soba|Sanuki udon|Japchae|Naengmyeon|Jajangmyeon|Jjamppong|Pho|Bún thịt nướng|Bún bò Huế|Mì Quảng|Cao lầu|Bún chả|Pad thai|Khao soi|Boat noodles|Nam ngiao|Pancit|La Paz Batchoy|Laksa|Char kway teow|Mie goreng|Mohinga|Kuyteav|Ohn no khao swè|Nan gyi thoke|Khao piak sen|Khao poon|Thukpa|Lasagna|Carbonara|Spaghetti alla puttanesca|Erkuai|Laghman (food)|Tsuivan|Beshbarmak|Ash reshteh|Tallarín saltado|Sapasui|Saimin|Cacio e pepe|Amatriciana sauce|Pasta alla Norma|Pasta con le sarde|Tortellini|Tagliatelle|Bolognese sauce|Spaghetti and meatballs|Baked ziti|Pastitsio|Spätzle|Miso ramen|Kitakata ramen|Wanko soba|Kishimen|Miso-nikomi udon|Kitsune udon|Champon|Okinawa soba|Milmyeon|Makguksu|Gogi-guksu|Hủ tiếu|Bún mắm|Pad see ew|Spaghetti alle vongole",
    "Soup and stew": "Hot pot|Lanzhou beef noodle soup|Wonton noodles|Instant-boiled mutton|Paomo|Buddha Jumps Over the Wall|Suan cai|Miso soup|Kimchi-jjigae|Doenjang-jjigae|Samgyetang|Sundubu-jjigae|Seolleongtang|Gamjatang|Haejang-guk|Pho|Bún bò Huế|Canh chua|Tom yum|Sinigang|Bulalo|Dinengdeng|Papaitan|Bak kut teh|Soto ayam|Rawon|Samlar machu|Samlar kako|Or lam|Nihari|Haleem|Hyderabadi haleem|Manchow soup|Thukpa|Sambar (dish)|Saltah|Doro wat|Mafé|Ghormeh sabzi|Coq au vin|Caldo verde|Irish stew|Borscht|Goulash|Matzah ball soup|Pozole|Pepián|Feijoada|Moqueca|Encebollado|Sancocho|Gumbo|Tajine|Étouffée|Ramen|Mansaf|Chuchvara|Fahsa|Harira|Chorba|Mulukhiyah|Piti (food)|Zigni|Shiro (food)|Egusi|Groundnut stew|Peppersoup|Palm butter|Ndolé|Cachupa|Kedjenou|Saka-saka|Osso buco|Avgolemono|French onion soup|Beef bourguignon|Bouillabaisse|Cassoulet|Gazpacho|Marmitako|Carbonade flamande|Żurek|Shchi|Halászlé|Chicken paprikash|Šaltibarščiai|Kharcho|Tafelspitz|Birria|Carne en su jugo|Sopa de lima|Caldo de queso|Chilpachole|Chili con carne|Posole|Kak'ik|Sopa de caracol|Hudut|Ajiaco|Sopa de maní|Cazuela|Pepperpot|Oxtail|Soup joumou|Callaloo|Oil down|Cioppino|Tashrib|Begova čorba|Ciorbă de burtă|Tarator|Soup curry|Ishikari nabe|Imoni|Kiritanpo|Chankonabe|Motsunabe|Budae-jjigae|Sinseollo|Dwaeji-gukbap|Mandu-guk|Chupe de camarones|Inchicapi|Tacacá|Bobó de camarão",
    "Dumplings": "Crab rangoon|Xiaolongbao|Jiaozi|Har gow|Dim sum|Shengjian mantou|Momo (food)|Bánh bột lọc|Manti (food)|Pierogi|Pelmeni|Khinkali|Yanpi|Mantu (food)|Aushak|Chuchvara|Buuz|Khuushuur|Varenyky|Cepelinai|Tortellini|Samsa (food)|Mandu-guk",
    "Rice": "Claypot rice|Congee|Teochew porridge|Cifantuan|Minced pork rice|Donburi|Unadon|Japanese curry|Bibimbap|Cơm tấm|Cơm hến|Phat kaphrao|Khao yam|Tapsilog|Bringhe|Nasi goreng|Hainanese chicken rice|Nasi lemak|Nasi kandar|Nasi padang|Nam khao|Biryani|Sindhi biryani|Kacchi biryani|Nepalese cuisine|Lamprais|Pongal (dish)|Hyderabadi biryani|Pulihora|Sadhya|Bisi bele bath|Kolkata biryani|Kabuli palaw|Pilaf|Maqluba|Mandi (food)|Tahdig|Koshary|Jollof rice|Paella|Gallo pinto|Arroz con gandules|Jambalaya|Bandeja paisa|Pabellón criollo|Plate lunch|Loco moco|Bariis|Pilau (food)|Kabsa|Machboos|Quzi|Zereshk polo|Polu|Waakye|Thieboudienne|Risotto|Arroz a la tumbada|Rice and beans|Casado|Arroz con pato|Arroz chaufa|Moros y cristianos|Pelau|Cook-up rice|Diri ak djon djon|Red beans and rice|Morisqueta|Chifrijo|Spam musubi|Kaisendon|Hitsumabushi|Fukagawa-meshi|Taimeshi|Taco rice|Jeonju bibimbap|Jeonbok-juk|Tacu tacu|Juane|Arroz carreteiro|Baião de dois",
    "Curry": "Japanese curry|Green curry|Massaman curry|Kaeng hang le|Kaeng som|Kaeng tai pla|Khua kling|Khao soi|Laksa|Roti canai|Rendang|Nasi kandar|Fish amok|Butter chicken|Chana masala|Palak paneer|Rogan josh|Chicken karahi|Shorshe ilish|Dal makhani|Sarson ka saag|Korma|Kosha mangsho|Machher jhol|Vindaloo|Xacuti|Chicken Chettinad|Dal|Curry goat|Doubles (food)|Kare-kare|Bunny chow|Roti|Curry|Dhalpuri|Poulet à la moambe|Soup curry|Phanaeng",
    "Grilled food": "Teriyaki|Teppanyaki|Peking duck|Char siu|Yakitori|Korean barbecue|Galbi|Samgyeopsal|Bulgogi|Bún thịt nướng|Bún chả|Kai yang|Sai oua|Chicken inasal|Satay|Tandoori chicken|Seekh kebab|Chapli kebab|Galouti kebab|Sajji|Sekuwa|Shashlik|Chelow kabab|İskender kebap|Khorovats|Suya|Souvlaki|Gyros|Steak frites|Bratwurst|Asado|Jerk (cooking)|Tocino|Shawarma|Kebab|Masgouf|Merguez|Nyama choma|Boerewors|Tibs|Mititei|Kebapche|Ćevapi|Pljeskavica|Qofte|Mtsvadi|Carne asada|Al pastor|Pescado zarandeado|Poc chuc|Cabrito|Discada|Fajita|Pollo a la brasa|Anticucho|Churrasco|Provoleta|Barbecue in the United States|Jerusalem mixed grill|Piri piri|Kielbasa|Kālua|Jingisukan|Gyūtan|Suwon galbi|Dak-galbi|Tteok-galbi|Makchang|Jeju black pork|Picanha|Brisket (beef)|Pulled pork|Spare ribs|Burnt ends|Hot link (sausage)",
    "Seafood": "California roll|Spicy tuna roll|Philadelphia roll|Dragon roll|Spider roll|Crab rangoon|Fish ball|Oyster omelette|Oyster vermicelli|Sushi|Sashimi|Unadon|Chả cá Lã Vọng|Crayfish as food|Kaeng som|Kinilaw|Chilli crab|Black pepper crab|Fish amok|Mohinga|Shorshe ilish|Machher jhol|Fish and chips|Gravlax|Bacalhau à Brás|Paella|Ceviche|Moqueca|Encebollado|Ackee and saltfish|Poke (dish)|Étouffée|Har gow|Gỏi cuốn|Banku (dish)|Garba (food)|Taramasalata|Pulpo a la gallega|Gambas al ajillo|Bacalhau|Carne de porco à alentejana|Moules-frites|Crni rižot|Aguachile|Taco gobernador|Fish taco|Huachinango a la Veracruzana|Hudut|Tiradito|Conch fritter|Conch salad|Lomi salmon|Kokoda (dish)|Oka iʻa|Shrimp and grits|Lobster roll|Po' boy|Cioppino|Pickled herring|Acarajé|Vatapá|Cou-cou|Gefilte fish|Pasta con le sarde|Kaisendon|Edomae sushi|Sabazushi|Katsuo no tataki|Hongeohoe|Galchi-jorim|Ojingeo-sundae|Cá kho|Patarashca|Bobó de camarão|Spaghetti alle vongole|Chupe de camarones",
    "Bread and wraps": "Jianbing|Roujiamo|Gua bao|Popiah|Guangbing|Bánh mì|Bánh xèo|Roti canai|Kaya toast|Naan|Dosa (food)|Chatamari|Kottu roti|Appam|Chole bhature|Kulcha|Thepla|Vada pav|Pav bhaji|Pesarattu|Parotta|Masala dosa|Neer dosa|Kati roll|Lahmacun|Ful medames|Injera|Neapolitan pizza|Gyros|Smørrebrød|Khachapuri|Pastrami on rye|Bagel and cream cheese|Taco|Pupusa|Baleada|Arepa|Cuban sandwich|Doubles (food)|Shakshouka|Bolani|Tandoor bread|Nan (bread)|Manakish|Pide|Qutab|Feteer meshaltet|Falafel|Shawarma|Canjeero|Kisra|Pizza marinara|Calzone|Quesadilla|Tlayuda|Memela|Cemita|Torta ahogada|Huarache (food)|Tlacoyo|Pambazo|Burrito|Breakfast taco|Puffy taco|Panucho|Cachapa|Pandebono|Chipa|Sopa paraguaya|Chivito (sandwich)|Completo|Francesinha|Pincho|Soda bread|Pretzel|Reuben sandwich|Cornbread|Po' boy|Lobster roll|Bake and shark|Börek|Byrek|Johnnycake|Sonoran hot dog|Boxty|Lefse",
    "Fried and crispy": "General Tso's chicken|Orange chicken|Egg roll|Crab rangoon|Cashew chicken|Laziji|Shengjian mantou|Stinky tofu|Chai tow kway|Ngo hiang|Taiwanese fried chicken|Tempura|Tonkatsu|Karaage|Kushikatsu|Agedashi dofu|Korean fried chicken|Yangnyeom chicken|Padak|Pajeon|Kkanpunggi|Tangsuyuk|Chả giò|Bánh xèo|Lumpiang Shanghai|Sisig|Bagnet|Samosa|Panipuri|Sel roti|Sha phaley|Kerala beef fry|Gobi manchurian|Chilli chicken|Kibbeh|Schnitzel|Wiener schnitzel|Patatas bravas|Fish and chips|Milanesa|Empanada|Griot (food)|Fried chicken|Vigorón|Falafel|Samsa (food)|Khuushuur|Brik|Sambusa|Akara|Kelewele|Alloco|Arancini|Pizza fritta|Carciofi alla giudia|Chicken parmesan|Spanakopita|Croquette|Smažený sýr|Lángos|Chicken Kiev|Pirozhki|Potato pancake|Carnitas|Nachos|Pollo con tajadas|Fry jack|Coxinha|Acarajé|Tequeño|Tostones|Alcapurria|Vaca frita|Chicharrón|Pholourie|Conch fritter|French fries|Rösti|Fish taco|Silpancho|Tahdig|Banitsa|Tebasaki|Misokatsu|Takoyaki|Chicken nanban|Gamja-jeon|Bindae-tteok",
    "Sweets": "Fortune cookie|Tanghulu|Bubble tea|Red tortoise cake|Vietnamese iced coffee|Egg coffee|Mango sticky rice|Halo-halo|Cendol|Kaya toast|Masala chai|Pitha|Puran poli|Mysore pak|Rasgulla|Mishti doi|Bebinca|Knafeh|Pastel de nata|Kolach (cake)|Croissant|Baklava|Baursak|Loukoumades|Tiramisu|Cannoli|Crêpe|Churro|Basque cheesecake|Sticky toffee pudding|Cinnamon roll|Apple strudel|Belgian waffle|Pannenkoek|Stroopwafel|Pączki|Kürtőskalács|Papanași|Tufahija|Churchkhela|Mandazi|Melktert|Uchepo|Sopaipilla|Biscochito|Picarones|Brigadeiro|Alfajor|Torta frita|Flan|Tembleque|Habichuelas con dulce|Guava duff|Shave ice|Malasada|Haupia|Pavlova (dessert)|Lamington|Beignet|Sweet potato pie|Candied sweet potatoes|Yatsuhashi|Momiji manjū|Sata andagi|Ssiat hotteok|Omegi-tteok|Suspiro de limeña|Romeu e Julieta|Açaí na tigela|Sfogliatella|Banana pudding",
}
# What each dish type has in common, for its own page. The order here is the order on the Cuisines tab
FAMILIES = [("Dumplings", "Momo", "Dough around a filling, from Nepal to Poland."), ("Noodles and pasta", "Pho", "Pulled, cut, rolled or pressed."), ("Bread and wraps", "Tacos", "Baked, folded, stuffed or topped."),
            ("Soup and stew", "Pozole", "One pot, simmered."), ("Rice", "Biryani", "Steamed, fried, or cooked with everything in it."), ("Curry", "Green curry", "Spices cooked into a sauce, from India to the Caribbean."),
            ("Grilled food", "Satay", "Cooked over fire."), ("Seafood", "Paella", "Raw, cured, fried or in the pot."), ("Fried and crispy", "Samosa", "Straight from the hot oil."), ("Sweets", "Baklava", "Desserts, pastries and sweet drinks.")]  # name, the dish in its photo, one line
slug = lambda t: re.sub(r"[^a-z]+", "-", t.lower())
MOVED = {"indian-and-south-asian": "indian", "spanish-and-portuguese": "spanish", "ethiopian-and-eritrean": "ethiopian-and-east-african", "other-african": "west-and-central-african",
         "british-german-and-nordic": "german-and-northern-european", "kazakh-and-kyrgyz": "uzbek"}  # app.js has the same list
INDEX = {c["id"]: c for c in read("data/map/index.json")}
PHOTOS = read("data/pages/photos.json")
PAGES = guides.load()
TASTE = guides.profiles(PAGES)
img = lambda wiki: PHOTOS.get(wiki, {}).get("img")
kids = lambda i: [p for p in PAGES.values() if p["parent"] == i]


def dishes(i):
    return PAGES[i]["popular"] + PAGES[i]["deeper"] if i in PAGES else []


def hero(i):
    return next((w for w in [HERO.get(i), *(d["wiki"] for d in dishes(i))] if w and img(w)), None)


def native(i, wiki):
    while i and i not in LANG:
        i = PAGES[i]["parent"] if i in PAGES else None
    lang = LANG.get(i)
    text = PHOTOS.get(wiki, {}).get("native", {}).get(lang)
    return f'<span class="native" lang="{lang}">{e(text)}</span>' if text else ""


whole = lambda v: math.floor(v + .5)  # a .5 goes up, as it does in the browser


def best(i):
    """The places that lead a cuisine's map, each with the metro area it is part of. The whole site names these as best."""
    d = read(f"data/map/{i}.json")
    return [{**h, "around": h.get("in") or ""} for h in d["hubs"] or d["metros"]]


# ---------- guide pages ----------
def step(level):
    return min(5, max(1, round(level / 25) + 1))


def taste_words(i):
    """Plain words for the shape of the profile, strongest first."""
    lv = dict(zip(guides.TASTES, TASTE[i]["levels"]))
    top = [n for k, n in sorted(SHOWN, key=lambda s: -lv[s[0]]) if step(lv[k]) >= 4][:3]
    return top


def bars(i):
    lv, where = dict(zip(guides.TASTES, TASTE[i]["levels"])), {{"umami": "savory", "fragrant": "aromatic"}.get(k.lower(), k.lower()): v for k, v in PAGES[i]["from"]}
    rows = ""
    for k, name in SHOWN:
        n = step(lv[k])
        rows += (f'<div class="bar"><b>{name}</b><span class="seg" role="img" aria-label="{n} out of 5">'
                 + "".join(f'<i{" class=on" if j < n else ""}></i>' for j in range(5)) + f'</span><small>{e(where.get(k, ""))}</small></div>')
    return f'<div class="bars{"" if where else " two"}">{rows}</div>'


def photo(wiki, name, cls="", size="dishes", eager=False):
    n = img(wiki)
    return f'<img class="{cls}" src="../../img/{size}/{n}.webp" alt="{e(name)}"{"" if eager else " loading=lazy"}>' if n else ""


def story(i):
    """How this food got to the US as a short line of years, then the places where it took root for a reason of their own. Tapping either one opens the whole story."""
    path = ROOT / f"data/map/{i}.json"
    if not path.exists():
        return ""
    d = json.loads(path.read_text())
    link = lambda s: f' <a href="{s[1] if s[1].startswith("http") else "https://en.wikipedia.org/wiki/" + quote(s[1].replace(" ", "_"))}">Source</a>' if len(s) > 1 and s[1] else ""
    arrow = '<svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9.500l6 6 6-6"/></svg>'
    when = lambda w: f"<b>{e(w[0])}</b> " if w[0] else ""
    waves = "".join(f"<li>{when(w)}<span>{e(w[1])}</span></li>" for w in WAVES[d["story"][0]])
    cards, seen = "", set()
    for h in d["hubs"]:
        if h.get("story") and h["story"][0] not in seen and len(seen) < 3 and h["score"] >= 30:
            seen.add(h["story"][0])
            photo = CITY_PHOTO.get(h["id"])
            pic = f"../../img/cities/{photo}.webp" if photo else f"../../img/plates/{img(hero(i))}.webp"
            cards += (f'<article class="fold">{f"""<img src="{pic}" alt="" loading="lazy">""" if pic else ""}<div><h3><button class="cover" type="button" data-fold="guide/{h["id"]}" aria-expanded="false">{e(h["name"])}, {h["state"]}</button></h3>'
                      f'<p class="brief">{when(SHORT[h["story"][0]])}{e(SHORT[h["story"][0]][1])}</p>{arrow}'
                      f'<div class="full" hidden><p>{e(h["story"][0])}{link(h["story"])}</p><a class="visit" href="../../#{i}/{h["id"]}">See {e(h["name"])}</a></div></div></article>')
    follow = "".join(f'<a class="follow" href="../../#stories/{j["id"]}">Follow the {e(j["words"][0])} journey</a>' for j in JOURNEYS if i in j["links"])
    return (f'<section class="came" id="came"><h2>{"Where it comes from" if d.get("home") else "How it came to the US"}</h2>'
            f'<div class="fold us"><ol class="waves">{waves}</ol><button class="open" type="button" data-fold="guide/us" aria-expanded="false">Full story{arrow}</button><div class="full" hidden><p>{e(d["story"][0])}{link(d["story"])}</p></div></div>'
            f'{f"""<div class="took">{cards}</div>""" if cards else ""}{follow}</section>')


MENU = """<nav id="menu" aria-label="Main"><a class="brand" href="../../#">USA World Food Map</a>
  <a href="../../#" data-menu="map"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.500"/><path d="M3.500 12h17M12 3.500c3 2.600 3.800 5.400 3.800 8.500s-.8 5.900-3.800 8.500c-3-2.600-3.800-5.400-3.800-8.500s.8-5.900 3.800-8.500z"/></svg>Map</a>
  <a href="../../#cuisines" data-menu="cuisines" aria-current="page"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 11h17a8.5 8.5 0 0 1-17 0z"/><path d="M9 7.5c-1.200-1.200 1.200-2 0-3.5M14 7.5c-1.200-1.200 1.200-2 0-3.5"/></svg>Cuisines</a>
  <a href="../../#cities" data-menu="cities"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20V9l5-3v14M9 20V4h6v16M15 20v-9h5v9M2.5 20h19"/></svg>Cities</a>
  <a href="../../#stories" data-menu="stories"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 6.5C10 5 7 4.5 3.5 4.5v13c3.5 0 6.5.5 8.5 2 2-1.5 5-2 8.5-2v-13C17 4.5 14 5 12 6.5zM12 6.5v13"/></svg>Stories</a>
  <button data-how>How it works</button></nav>"""


SITE = "https://alvinyu20.github.io/usa-food-map/"


def shared(title, say, path="", picture="img/share/home.jpg"):
    """What a link looks like when someone texts it, and the icon for a phone's home screen. scripts/share_images.py makes the pictures."""
    base = "../" * path.count("/")
    return f"""<meta property="og:type" content="website">
<meta property="og:site_name" content="USA World Food Map">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(say)}">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{SITE}{picture}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="apple-touch-icon" href="{base}img/icon-180.png">
<link rel="icon" type="image/png" sizes="192x192" href="{base}img/icon-192.png">
<link rel="manifest" href="{base}manifest.webmanifest">"""


def page(i):
    p, sub = PAGES[i], kids(i)
    up = PAGES.get(p["parent"])
    top = best(i)[:5]
    h = hero(i)
    tabs = [i, *(s["id"] for s in sub)]
    taste = "".join(f'<div class="taste" id="taste-{t}"{"" if t == i else " hidden"}>'
                    + (f'<p class="say">{e(PAGES[t]["intro"])}</p>' if t != i else "") + bars(t) + "</div>" for t in tabs)
    pick = (f'<div class="tabs" role="group" aria-label="Compare by region">' + "".join(
        f'<button data-taste="{t}" aria-pressed="{str(t == i).lower()}">{"Overall" if t == i else e(PAGES[t]["name"])}</button>' for t in tabs) + "</div>") if sub else ""
    words = taste_words(i)[:2]
    alike = f'<a class="alike" href="../../#cuisines/taste/{"+".join(w.lower() for w in words)}">More {" and ".join(w.lower() for w in words)} food</a>' if words else ""
    # Every dish looks the same, whichever group it is in
    both = p["popular"] and p["deeper"]
    tag = "h4" if both else "h3"
    dishes = lambda some: '<div class="dishes">' + "".join(f'<article>{photo(d["wiki"], d["name"]) or "<span class=blank></span>"}<div><{tag}>{e(d["name"])} {native(i, d["wiki"])}</{tag}><p>{e(d["line"])}</p></div></article>' for d in some) + "</div>"
    order = (f'<section class="order"><h2>What to order</h2>' + (f'<h3>Start with these</h3>{dishes(p["popular"])}<h3>Then try</h3>{dishes(p["deeper"])}' if both else dishes(p["popular"] or p["deeper"])) + "</section>") if p["popular"] or p["deeper"] else ""
    points = "".join(f"<div><h3>{e(a)}</h3><p>{e(b)}</p></div>" for a, b in p["points"])
    row = lambda some: '<div class="plates">' + "".join(f'<a href="../{s["id"]}/">{photo(hero(s["id"]), "", "plate", "plates")}<b>{e(s["name"])}</b></a>' for s in some if hero(s["id"])) + "</div>"
    plates = f"<section><h2>Styles of {e(p["name"])} food</h2>{row(sub)}</section>" if sub else ""
    where = "".join(f'<li><a href="../../#{i}/{x["id"]}"><b>{e(x["name"])}</b>, {e(x["state"])}{f"<small>{e(x['around'])}</small>" if x["around"] else ""}</a><em>{whole(x["score"])}</em></li>' for x in top)
    used = {d["wiki"] for d in p["popular"] + p["deeper"] if img(d["wiki"])} | {hero(s["id"]) for s in sub if hero(s["id"])} | ({h} if h else set())
    credit = "".join(
        f'<li><a href="{e(c["source"])}">{e(w)}</a> by {e(c["author"])}, ' + (f'<a href="{e(c["licence_url"])}">{e(c["licence"])}</a>' if c.get("licence_url") else e(c["licence"])) + "</li>"
        for w in sorted(used) for c in [PHOTOS[w]])
    siblings = [s for s in kids(p["parent"]) if s["id"] != i and hero(s["id"])] if up else []
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#141b2e">
<title>{e(p["name"])} food guide</title>
<meta name="description" content="{e(p["intro"])}">
{shared(f'{p["name"]} food, and where it is best in the US', p["intro"], f"food/{i}/", f"img/share/{i}.jpg")}
<link rel="stylesheet" href="../../quick.css?v={version("quick.css")}">
<link rel="stylesheet" href="../guide.css?v={version("food/guide.css")}">
{import_map("../../")}
</head>
<body class="flat">
<a class="skip" href="#content">Skip to content</a>
{MENU}
<div id="quick" role="search"></div>
<main id="content" tabindex="-1">
<div class="crumb"><nav class="trail" aria-label="Where you are">{f'<a href="../{up["id"]}/">{e(up["name"])}</a>' if up else '<a href="../../#cuisines">Cuisines</a>'}<b>{e(p["name"])}</b></nav><nav class="ctabs" aria-label="This cuisine"><a href="../../#{i}">Top places</a><a href="./" aria-current="page">Guide</a>{f'<a href="../../#cuisines/{i}">Styles</a>' if up or sub else ""}</nav></div>
<section class="hero">
<div>{f'<p class="local"{f' lang="{NAMED[i]}"' if i in NAMED else ""}>{e(p["local"])}</p>' if p["local"] and p["local"] != p["name"] else ""}<h1{' class="long"' if len(p["name"]) > 13 else ""} style="--n:{max(len(w) for w in re.split(r"[ ]", p["name"]))}">{e(p["name"])}</h1><p class="intro">{e(p["intro"])}</p></div>
{photo(h, p["name"] + " food", "plate", "dishes", True) if h else ""}
</section>
{f'<section class="points"><h2 class="sr">What sets it apart</h2>{points}</section>' if points else ""}
<section class="band"><div><h2>What it tastes like</h2>{pick}{taste}{alike}</div></section>
{order}
{plates}
{f'<section class="eat"><h2>How to eat it</h2><ul>{"".join(f"<li>{e(x)}</li>" for x in p["eat"])}</ul></section>' if p["eat"] else ""}
{story(i)}
{f'<section class="where"><h2>Where to find it</h2><ol>{where}</ol></section>' if where else ""}
{f'<section><h2>Other {e(up["name"])} styles</h2><div class="plates">' + "".join(f'<a href="../{s["id"]}/">{photo(hero(s["id"]), "", "plate", "plates")}<b>{e(s["name"])}</b></a>' for s in siblings) + "</div></section>" if siblings else ""}
</main>
<footer>
<details><summary>How the taste bars were made</summary><p>Each typical dish gets a mark for how spicy, sour, sweet, umami, rich and fragrant it is, based on what goes into it. The bars are the average, leaving desserts out. Umami means the deep savoriness of soy sauce, fish sauce, broth and fermented pastes. The marks are our own judgment. Where a labeled recipe collection exists, the share of its recipes that use chilies, something sour and so on counts for a third. This page used {TASTE[i]["dishes"]} dishes{f' and {TASTE[i]["recipes"]:,} recipes' if TASTE[i]["recipes"] else ""}.</p><p>As a check, we compared 134 cuisines with their encyclopedia articles. Those whose articles talk more about heat and sourness do tend to score higher here for both. Sweetness hardly lined up, and richness only loosely matched the recipes, so trust those two bars least. Every cook and every dish is different.</p></details>
<details><summary>Photo credits</summary><ul>{credit}{"".join(f'<li>{e(PHOTOS[hero(s["id"])]["img"])}: <a href="{e(PHOTOS[hero(s["id"])]["source"])}">{e(PHOTOS[hero(s["id"])]["author"])}</a>, {e(PHOTOS[hero(s["id"])]["licence"])}</li>' for s in siblings if hero(s["id"]) not in used)}</ul><p>Photos are resized, and round ones are cropped.</p></details>
</footer>
<script type="module">
import {{ cuisinePage, quick, track, trail }} from "../../quick.js";
quick(document.querySelector("#quick"), {{ base: "../../", here: () => ({{ id: "{i}", name: "", find: () => [] }}) }});
const nav = document.querySelector(".trail"), steps = nav.innerHTML;
const back = () => {{ nav.innerHTML = trail([], "../../", track(cuisinePage({{ id: "{i}", short: {json.dumps(p["name"], ensure_ascii=False)} }}, {json.dumps({"id": up["id"], "short": up["name"]}, ensure_ascii=False) if up else "null"}, "food/{i}/"))) + steps; }};
document.addEventListener("click", (e) => {{ if (e.target.closest("[data-how]")) import("../../about.js").then((m) => m.tellAll()); }});
back(); addEventListener("pageshow", (e) => {{ if (e.persisted) back(); }});
</script>
<script>
document.querySelectorAll("[data-taste]").forEach((b) => b.onclick = () => {{
  document.querySelectorAll("[data-taste]").forEach((x) => x.setAttribute("aria-pressed", x === b));
  document.querySelectorAll(".taste").forEach((t) => t.hidden = t.id !== "taste-" + b.dataset.taste);
}});
// On a phone a long list of dishes starts short
const lists = [...document.querySelectorAll(".dishes")], list = lists[lists.length - 1], first = lists.length > 1 ? 3 : 5, extra = list ? list.children.length - first : 0;
if (extra > 1) {{
  list.classList.add("short");
  [...list.children].slice(first).forEach((a) => a.classList.add("later"));
  list.insertAdjacentHTML("afterend", `<button class="rest" type="button">Show ${{extra}} more</button>`);
  list.nextElementSibling.onclick = (e) => {{ list.classList.remove("short"); e.target.remove(); const a = list.children[first]; a.tabIndex = -1; a.focus({{ preventScroll: true }}); }};
}}
</script>
</body>
</html>
"""


# ---------- home page ----------
def lead(i):
    m = (best(i) or [None])[0]
    return {"top": f'{m["name"]}, {m["state"]}', "spot": m["id"], "in": m["around"], "score": whole(m["score"])} if m else {"top": None}


def explore():
    cuisines, by_dish = [], {}
    everything = {}
    for c in INDEX.values():
        if c.get("parent"):
            continue
        everything[c["id"]] = (c["name"], c["region"], None)
        for p in c.get("parts", []):
            everything[p["id"]] = (p["name"], c["region"], c["id"])
    for i, p in PAGES.items():
        everything.setdefault(i, (p["name"], None, p["parent"]))
    # Mixed cuisines go after the regions they grew out of
    for i in ("viet-cajun", "indo-chinese"):
        everything[i] = everything.pop(i)
    for i, (name, region, parent) in everything.items():
        h = hero(i)
        cuisines.append({"id": i, "name": name, "short": PAGES[i]["name"] if i in PAGES else name, "region": region or everything[parent][1], "parent": parent, 
                         "img": img(h) if h else None, "dish": next((d["name"] for d in dishes(i) if d["wiki"] == h), None),
                         "guide": i in PAGES, "say": PAGES[i]["intro"] if i in PAGES else "", "brief": BRIEFS[i] if i in PAGES else "", **lead(i), **{k: True for k in ("est", "group") if INDEX[i].get(k)}, "also": sorted({x for q in (INDEX.get(i), *(z for z in INDEX.values() for z in z.get("parts", []) if z["id"] == i)) if q for x in q.get("dishes", [])})})
    tags = {}
    for t, names in CRAVINGS.items():
        for w in names.split("|"):
            tags.setdefault(w, []).append(t)
    for i in everything:
        for d in dishes(i):
            if not img(d["wiki"]):
                continue
            # a dish belongs to the most specific cuisine that lists it
            deeper = by_dish.get(d["wiki"])
            if deeper is None or (everything[i][2] == deeper["c"] and d["name"] == deeper["n"]):
                by_dish[d["wiki"]] = {"n": d["name"], "c": i, "i": img(d["wiki"]), "t": tags.get(d["wiki"], [])}
    lost = set(tags) - set(by_dish)
    if lost:
        print("cravings without a dish:", sorted(lost))
    tags = {t: slug(t) for t in CRAVINGS}
    assert set(tags) == {t for t, _, _ in FAMILIES}, "CRAVINGS and FAMILIES name different dish types"
    for d in by_dish.values():
        d["t"] = [tags[t] for t in d["t"]]
    # Where the lists on the Cities tab have a place, its own page links back to them
    for c in cuisines:
        for key, rows in (("only", ONLY), ("uneven", UNEVEN)):
            if at := [p["at"] for r in rows if r["c"] == c["id"] for p in r.get("spots", [r])]:
                c[key] = at
        if c["id"] in TASTE:
            c["taste"] = [step(dict(zip(guides.TASTES, TASTE[c["id"]]["levels"]))[k]) for k, _ in SHOWN]
            c["level"] = [round(dict(zip(guides.TASTES, TASTE[c["id"]]["levels"]))[k]) for k, _ in SHOWN]
    return {"families": [{"id": tags[t], "name": t, "say": say, "img": next(d["i"] for d in by_dish.values() if d["n"] == n)} for t, n, say in FAMILIES], "cuisines": cuisines, "dishes": list(by_dish.values()), "trails": [[i, name] for i, name, _ in TRAILS], "journeys": [{k: j[k] for k in ("id", "name", "links", "words")} for j in journeys()]}


def credits():
    rows = "".join(f'<li><a href="{e(c["source"])}">{e(w)}</a> by {e(c["author"])}, ' + (f'<a href="{e(c["licence_url"])}">{e(c["licence"])}</a>' if c.get("licence_url") else e(c["licence"])) + "</li>"
                   for w, c in [*sorted(PHOTOS.items()), *((v["img"].replace("-", " ").title(), v) for v in read("data/pages/city-photos.json").values()), *((v["name"], v) for v in read("data/pages/journey-photos.json").values())] if c.get("img"))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><title>Photo credits</title><link rel="stylesheet" href="food/guide.css"></head>
<body><header class="top"><a href="./">USA World Food Map</a></header><main><section><h1 class="plain">Photo credits</h1><p>All photos come from Wikimedia Commons. They are resized, and round ones are cropped.</p><ul>{rows}</ul></section></main><footer></footer></body></html>
"""


def cone(lat0, lat1, turn, center, scale, at):
    """Equal-area conic projection, set up the way d3's geoAlbersUsa does it."""
    s0, s1 = math.sin(math.radians(lat0)), math.sin(math.radians(lat1))
    n, c = (s0 + s1) / 2, 1 + s0 * (s0 + s1 - s0)
    r0 = math.sqrt(c) / n

    def raw(lon, lat):
        r, x = math.sqrt(max(0, c - 2 * n * math.sin(math.radians(lat)))) / n, math.radians(lon) * n
        return r * math.sin(x), r0 - r * math.cos(x)
    cx, cy = raw(*center)

    def project(lon, lat):
        x, y = raw((lon + turn + 540) % 360 - 180, lat)
        return at[0] + scale * (x - cx), at[1] - scale * (y - cy)
    return project


K, X, Y = 1200, 480, 280
LOWER = cone(29.5, 45.5, 96, (-.6, 38.7), K, (X, Y))
ALASKA = cone(55, 65, 154, (-2, 58.5), K * .3, (X - .307 * K, Y + .201 * K))
HAWAII = cone(8, 18, 157, (-3, 19.9), K, (X - .19 * K, Y + .212 * K))


def spot(lon, lat):
    return (ALASKA if lat > 50 else HAWAII if lat < 24 and lon < -140 else LOWER)(lon, lat)


def shapes():
    """State outlines as (code, rings of longitude and latitude), from the same file the map uses."""
    t = read("data/map/states-10m.json")
    (kx, ky), (tx, ty) = t["transform"]["scale"], t["transform"]["translate"]
    arcs = []
    for arc in t["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            pts.append((x * kx + tx, y * ky + ty))
        arcs.append(pts)
    for g in t["objects"]["states"]["geometries"]:
        if g["id"] in ("60", "66", "69", "72", "78"):
            continue
        rings = [[p for a in ring for p in (arcs[a] if a >= 0 else arcs[~a][::-1])]
                 for poly in (g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]) for ring in poly]
        yield g["id"], [r for r in rings if not (any(lon > 0 for lon, _ in r) or g["id"] == "15" and max(lon for lon, _ in r) < -161)]


def draw(rings, at, step, digits=0):
    d = []
    for line in rings:
        out = []
        for p in (at(*q) for q in line):
            if not out or abs(p[0] - out[-1][0]) + abs(p[1] - out[-1][1]) > step:
                out.append(p)
        if len(out) > 3:
            d.append("M" + "L".join(f"{x:.{digits}f} {y:.{digits}f}" for x, y in out) + "Z")
    return "".join(d)


def outline():
    """img/usa.svg, the map on the home page."""
    d = "".join(draw(rings, spot, 1.6) for _, rings in shapes())
    (ROOT / "img/usa.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 610"><path d="{d}" fill="#26314f" stroke="#141b2e" stroke-width="1.4" stroke-linejoin="round"/></svg>')


# What each part of the country does best, on its card. Picked by hand from foods most people know, among those that are both
# more common there than in the rest of the US and strong there. data/region-food.json has the rarer specialties
FAMILIAR = {"West": ["mexican", "vietnamese", "thai", "hawaiian"], "Midwest": ["polish", "lebanese", "somali", "hmong"],
            "South": ["barbecue", "cajun-and-creole", "tex-mex", "cuban"], "Northeast": ["italian", "chinese", "dominican", "jamaican"]}


def regions():
    """A map per part of the country for the Cities page: each state's outline and label, the cities as dots, and what stands out."""
    cities, land = read("data/cities.json"), {}
    for fips, rings in shapes():
        land.setdefault(REGION[FIPS[fips]], {})[FIPS[fips]] = rings
    out = {}
    for name in ("West", "Midwest", "South", "Northeast"):
        pts = [spot(*p) for rings in land[name].values() for r in rings for p in r]
        x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
        k = 100 / max(max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0)
        at = lambda lon, lat: tuple((v - o) * k for v, o in zip(spot(lon, lat), (x0, y0)))
        states = {}
        for code, rings in sorted(land[name].items()):
            main = max(([at(*p) for p in r] for r in rings), key=lambda r: abs(area(r)))
            size = abs(area(main))
            states[code] = {"d": draw(rings, at, .3, 1), **({"at": [round(v, 1) for v in middle(main)]} if size > 38 else {})}
        out[name] = {"box": [round(max((p[i] - o) * k for p in pts), 1) for i, o in ((0, x0), (1, y0))], "food": FAMILIAR[name], "states": states,
                     "dots": {c["id"]: [round(v, 1) for v in at(c["lon"], c["lat"])] for c in cities if c["region"] == name}}
    return out


def area(r):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1])) / 2


def middle(r):
    k = [a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1])]
    return [sum((a[i] + b[i]) * w for a, b, w in zip(r, r[1:] + r[:1], k)) / (3 * sum(k)) for i in (0, 1)]


FIPS = dict(zip("01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 "
                "36 37 38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56".split(),
                "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM "
                "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()))
REGION = {s: r for r, l in {
    "Northeast": "CT ME MA NH RI VT NJ NY PA", "Midwest": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "South": "DE FL GA MD NC SC VA DC WV AL KY MS TN AR LA OK TX", "West": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items() for s in l.split()}
LOCAL = {"basque", "sonoran", "hmong", "samoan-and-tongan", "somali"}  # few restaurants anywhere, but clearly tied to a place
SKIP = {"Flushing", "Astoria", "Elmhurst", "Bronx", "Saint Albans", "Jacksonville"}  # parts of a bigger city


TRAILS = [  # how people came, in the order the Stories page shows them. Places are matched up in data/stories.txt
    ("mills", "Mill and factory towns", "Factories hired, and whole families followed."),
    ("refuge", "Refugee cities", "Places where people fleeing war and persecution started over."),
    ("fields", "Fields and plantations", "Sugar, tobacco, orchards and sheep. The work was hard, and many stayed."),
    ("sea", "Ships, docks and nets", "Whalers, sponge divers, sailors, shrimpers and banana boats."),
    ("mines", "Gold, silver and coal", "Miners came for what was in the ground and brought lunch with them."),
    ("revolution", "After the revolution", "When a government fell, a whole community landed in one city."),
    ("little", "Little somewheres", "Neighborhoods that newcomers made their own."),
    ("school", "Jobs and classrooms", "It started with a degree, an exchange program or a job offer."),
    ("border", "Here before the border", "The land changed countries. The cooks stayed put."),
    ("towns", "Old World towns", "Some were founded by settlers. Others were remade for visitors."),
    ("home", "Whole new cuisines", "New food from people who moved, met and cooked with what they had."),
]

COVERS = {  # the place whose photo stands for each reason, and what to call its food. It has to be one of the reason's own stops
    "mills": ("cambodian/lowell-ma", "Cambodian"), "refuge": ("bosnian/st-louis-mo", "Bosnian"), "fields": ("filipino/waipahu-hi", "Filipino"),
    "sea": ("greek/tarpon-springs-fl", "Greek"), "mines": ("italian-american/scranton-pa", "Italian American"), "revolution": ("cuban/hialeah-fl", "Cuban"),
    "little": ("greek/astoria-ny", "Greek"), "school": ("brazilian/framingham-ma", "Brazilian"), "border": ("sonoran/tucson-az", "Sonoran"),
    "towns": ("scandinavian-and-finnish/solvang-ca", "Danish"), "home": ("cajun-and-creole/new-orleans-la", "Creole"),
}

def trails():
    """Every place with a story of its own, sorted by how people came there."""
    found = {}
    for k in INDEX:
        d = read(f"data/map/{k}.json")
        for h in d["hubs"]:
            for t in h.get("story", [])[2:]:
                key = (t, h["story"][0])
                # One stop per story, where that food is strongest. The country or style comes before a mixed group
                rank = (bool(INDEX[k].get("group")), -h["score"])
                if key not in found or rank < found[key][0]:
                    x, y = spot(h["lon"], h["lat"])
                    found[key] = (rank, {"c": k, "at": h["id"], "name": h["name"], "state": h["state"], "score": round(h["score"]), "short": SHORT[h["story"][0]], "text": h["story"][0], "source": h["story"][1], "x": round(x, 1), "y": round(y, 1)})
    photos = {c["id"]: c["photo"] for c in read("data/cities.json")}

    def cover(i, stops):
        at, food = COVERS[i]
        s = next(s for s in stops if f"{s['c']}/{s['at']}" == at)
        return {"c": s["c"], "food": food, "name": s["name"], "photo": photos[s["at"]]}
    by = {i: sorted((v[1] for (t, _), v in found.items() if t == i), key=lambda s: -s["score"]) for i, _, _ in TRAILS}
    return [{"id": i, "name": name, "say": say, "cover": cover(i, by[i]), "stops": by[i]} for i, name, say in TRAILS]


def born():
    """Foods that were invented or reshaped here, for the Stories page."""
    out = []
    for line in (ROOT / "data/born.txt").read_text().splitlines():
        if not line.strip() or line[0] == "#":
            continue
        name, photo, at, when, text, claim, source = [x.strip() for x in line.split(" | ")]
        c, area = at.split("/")
        d = read(f"data/map/{c}.json")
        h = next(h for h in d["metros"] + d["hubs"] if h["id"] == area)
        assert img(photo), f"{name}: no photo called {photo}"
        out.append({"id": re.sub(r"[^a-z]+", "-", name.lower().replace("'", "")), "name": name, "img": img(photo), "c": c, "at": area, "place": h["name"], "score": round(h["score"]),
                    "when": when, "text": text, "claim": "" if claim == "-" else claim, "source": source})
    return out


def journeys():
    """One food's trip in a few steps, from data/journeys.txt."""
    out, names = [], {k: c["name"] for k, c in INDEX.items()}
    photos = read("data/pages/journey-photos.json")
    for line in (ROOT / "data/journeys.txt").read_text().splitlines():
        if not line.strip() or line[0] == "#":
            continue
        parts = [x.strip() for x in line.split(" | ")]
        if line[0] == "=":
            i, name, photo, cover, to, links, words = parts
            c, area = to.split("/")
            d = {"hubs": read("data/cities.json"), "metros": []} if c == "city" else read(f"data/map/{c}.json")
            h = next(h for h in d["hubs"] + d["metros"] if h["id"] == area)
            dish = f"journeys/{photo}" if photo in photos else f"dishes/{img(photo)}"
            assert (ROOT / f"img/{dish}.webp").exists() and cover in photos, f"{name}: a photo is missing"
            for k, _, a in (x.partition("/") for x in links.split(", ")):
                assert k == "city" and any(x["id"] == a for x in read("data/cities.json")) or k in INDEX and (a in ("", "*") or any(x["id"] == a for m in [read(f"data/map/{k}.json")] for x in m["hubs"] + m["metros"])), f"{name}: no page {k}/{a}"
            out.append({"id": i.lstrip("= "), "name": name, "dish": dish, "plate": next((x for x in ("plates/" + dish.split("/")[1], dish) if (ROOT / f"img/{x}.webp").exists())), "cover": cover, "to": to, "c": c, "place": h["name"], "links": links.split(", "), "food": words.split(", ")[0][0].upper() + words.split(", ")[0][1:], "words": words.split(", "), "steps": []})
        else:
            when, where, title, text, photo, shows, source = ("" if x == "-" else x for x in parts)
            photo, _, focus = photo.partition("@")
            where = re.sub(r"^(The|Across|Around|From)\b", lambda m: m[0].lower(), where)  # it follows the year
            photo = out[-1]["dish"] if photo == "dish" else f"journeys/{photo}"
            assert (ROOT / f"img/{photo}.webp").exists() and photo.split("/")[1] in {*photos, *(p.get("img") for p in PHOTOS.values())}, f"no journey photo called {photo}"
            out[-1]["steps"].append({"when": ", ".join(x for x in (when, where) if x), "title": title, "text": text, "pic": photo, "shows": shows, **({"focus": focus} if focus else {}), "sources": source.split("; ")})
    return out


def rising(most=12, twice=2):
    """Metro areas where one community grew fast in ten years and the food already scores well.
    Small counts jump around from survey to survey, so growth is measured as if every place started 1,000 people bigger."""
    found = []
    for k, c in INDEX.items():
        d = read(f"data/map/{k}.json")
        who = d.get("change_of")
        if not who or c.get("group") or "these countries" in who:
            continue
        if c.get("parent") and read(f"data/map/{c['parent']}.json").get("change_of") == who:
            continue  # a regional style shares its country's count
        for m in d["metros"]:
            then, now, way = m.get("change") or (0, 0, 0)
            if way > 0 and now - then >= 4000 and now >= 1.8 * then and m["score"] >= 50:
                found.append(((now + 1000) / (then + 1000), k, m, who, then, now))
    out, seen, used = [], set(), {}
    for _, k, m, who, then, now in sorted(found, key=lambda f: -f[0]):
        if m["id"] in seen or used.get(k, 0) >= twice:
            continue
        seen.add(m["id"])
        used[k] = used.get(k, 0) + 1
        out.append({"c": k, "at": m["id"], "name": m["name"], "state": m["state"], "score": round(m["score"]), "who": who, "then": then, "now": now})
    return out[:most]


STORIES = stories()
JOURNEYS = journeys()
WAVES = {s["text"]: s["short"] for s in STORIES}
CITY_PHOTO = {c["id"]: c["photo"] for c in json.loads((ROOT / "data/cities.json").read_text()) if c.get("photo")}
BRIEFS = dict(x.strip().split(" | ") for x in (ROOT / "data/pages/briefs.txt").read_text().splitlines() if x.strip() and x[0] != "#")  # one line for the Styles tab
assert not (long := {i: len(b) for i, b in BRIEFS.items() if len(b) > 38}), f"too long for one line on a phone: {long}"
SHORT = {s["text"]: s["short"][0] for s in STORIES}  # the first wave, for lists


def only(good=40):
    """Cuisines with one or two neighborhoods or towns that score 40 or more, for the "Only here" page. Best first within each part of the country."""
    out = []
    for k, c in INDEX.items():
        if c.get("group") or k == "american":
            continue
        d = read(f"data/map/{k}.json")
        spots = [h for h in d["hubs"] if whole(h["score"]) >= good]
        if 1 <= len(spots) <= 2:
            out.append({"c": k, "est": bool(d.get("estimate")), "spots": [{"at": h["id"], "name": h["name"], "state": h["state"], "score": whole(h["score"]), **dict(zip(("text", "source"), h.get("story") or d["story"])), "short": SHORT[(h.get("story") or d["story"])[0]]} for h in spots]})
    return sorted(out, key=lambda r: (-r["spots"][0]["score"], r["c"]))


def uneven(most=12):
    """Metro areas with far more restaurants than usual for a small community, such as Thai in Portland.
    "usual" compares restaurants per resident with the average for that cuisine. 2 is twice as many as usual.
    There is no list the other way around (Alvin, 2026-12-26). A restaurant is only counted when its name, label or menu
    gives it away, so finding many proves something and finding few doesn't.
    Regional styles and American food are left out, because nobody counts who belongs to them. So are estimates.
    It takes a score of 60 or more, 20 restaurants, at least 1.4 times the usual, and a community of at most 1 in 200 people there."""
    regional = {"chinese", "japanese", "vietnamese", "thai", "filipino", "indian", "italian", "mexican", "brazilian", "american"}
    found = []
    for k, c in INDEX.items():
        d = read(f"data/map/{k}.json")
        if c.get("group") or k in ("american", "chifa-and-nikkei") or c.get("parent") in regional or d.get("home") or d.get("estimate") or not d.get("counted"):
            continue
        places = [h for h in d["metros"] if h.get("residents")]
        number = lambda h: h["restaurants"] if h.get("likely") is None else h["likely"]
        people, food = sum(h["residents"] for h in places), sum(map(number, places))
        if not people or not food:
            continue
        for h in places:
            n = number(h)
            if h.get("likely") is not None and (h.get("named") or 0) < .6 * n:
                continue  # mostly a guess
            usual = (n + 1) / (h["residents"] * food / people + 1)
            if usual >= 1.4 and h["score"] >= 60 and n >= 20 and h["residents"] <= .005 * h["population"]:
                found.append({"c": k, "at": h["id"], "name": h["name"], "state": h["state"], "score": whole(h["score"]), "people": h["residents"], "food": whole(n), "usual": round(usual, 2)})
    out, foods = [], {}
    for r in sorted(found, key=lambda r: -r["usual"]):
        # One place per cuisine, or two when the second is worth the trip
        if not foods.get(r["c"]) or (foods[r["c"]] == 1 and r["score"] >= 80):
            foods[r["c"]] = foods.get(r["c"], 0) + 1
            out.append(r)
    return out[:most]


ONLY, UNEVEN = only(), uneven()  # explore() needs them too


def top_places(most=10, best=25, good=40):
    """The best food cities and metro areas, half for diversity and half for quality.
    Diversity: how many cuisines score 40 or more, out of the place that has most. Regional styles such as Sichuan count, broad groups don't.
    Quality: the average of its 25 best scores, one per country or American style so that ten kinds of Chinese food can't fill it. Also out of the best place."""
    every = [k for k, c in INDEX.items() if not c.get("group") and k != "american"]
    whole = {k for k in every if not INDEX[k].get("parent") or INDEX[INDEX[k]["parent"]].get("group") or INDEX[k]["parent"] == "american"}
    towns, names = {(c["name"], c["state"]): c["id"] for c in read("data/cities.json")}, read("data/city-names.json")
    metros = {}
    for k in every:
        for m in read(f"data/map/{k}.json")["metros"]:
            metros.setdefault(m["id"], {"name": m["name"], "state": m["state"], "scores": {}})["scores"][k] = m["score"]
    cities = read("data/city-scores.json")

    def rank(places):
        lead = {k: max(p["scores"].get(k, 0) for p in places) for k in every}
        for p in places:
            s = p["scores"]
            p["n"] = sum(s.get(k, 0) >= good - .5 for k in every)
            p["q"] = sum(sorted((s.get(k, 0) for k in whole), reverse=True)[:best]) / best
        n, q = max(p["n"] for p in places), max(p["q"] for p in places)
        out = []
        for p in sorted(places, key=lambda p: -(p["n"] / n + p["q"] / q))[:most]:
            # What to name it for: foods that are strong here and close to the best anywhere
            eat = sorted((k for k in every if k in whole and p["scores"].get(k, 0) >= 60), key=lambda k: (-round(p["scores"][k] / lead[k], 1), -p["scores"][k]))[:3]
            out.append({"id": towns.get((p["name"], p["state"])) or names.get(f"{p['name']}, {p['state']}"), "name": p["name"], "state": p["state"], "n": p["n"], "q": round(p["q"]), "eat": eat,
                        "points": round(50 * (p["n"] / n + p["q"] / q))})
        return out
    return {"cities": rank(cities), "metros": rank(list(metros.values()))}


DECADES = [  # what was happening, for the timeline on the Stories page. The first one holds everything before the 1840s
    (0, "Before 1840", "Native, Spanish, African and French cooking was already here."),
    (1840, "1840s", "Famine empties Ireland. The border moves south, and gold turns up in California."),
    (1850, "1850s", "Ships bring workers to Hawaii's sugar fields and crews to New England."),
    (1860, "1860s", "Railroads and mines need hands."),
    (1870, "1870s", "Farmers from Central Europe settle the Midwest and Texas."),
    (1880, "1880s", "Steamships bring southern and eastern Europe. In 1882 the US shuts out Chinese workers."),
    (1890, "1890s", "Ellis Island opens in 1892."),
    (1900, "1900s", "The busiest decade yet. More than 8 million people arrive."),
    (1910, "1910s", "War slows the ships. Black families start moving north."),
    (1920, "1920s", "A 1924 law nearly closes the door."),
    (1930, "1930s", "The Depression. Few people come."),
    (1940, "1940s", "World War II needs workers. Mexico sends many of them."),
    (1950, "1950s", "The Cold War begins to send refugees."),
    (1960, "1960s", "In 1965 a new law ends the old quotas. The world starts to arrive."),
    (1970, "1970s", "Saigon falls in 1975. Refugees come from Vietnam, Cambodia and Laos."),
    (1980, "1980s", "Wars in Central America and hard times in South America push people north."),
    (1990, "1990s", "The Soviet Union falls in 1991. Bosnia and Somalia go to war."),
    (2000, "2000s", "Some come for tech jobs, others for safety."),
    (2010, "2010s", "Bhutan, Syria and Venezuela send families abroad."),
    (2020, "2020s", "Kabul falls in 2021. Russia invades Ukraine in 2022."),
]


def timeline():
    """Every story by the decades it belongs to. A story about the whole US sits at the best place for that food."""
    homes = {}
    for line in (ROOT / "data/homes.txt").read_text().splitlines():
        if line.strip() and line[0] != "#":
            who, _, at = [x.strip() for x in line.split(" | ")]
            homes[who] = [float(v) for v in at.split(",")]
    maps, stops = {}, []
    for told in STORIES:
        who, text, us = told["who"], told["text"], told["places"] == ["*"]
        if not told["years"]:
            continue
        foods = [k for k in who if not INDEX[k].get("group")] or [k for k in who if k == "american"]
        found = []
        for k in foods:
            maps[k] = maps.get(k) or read(f"data/map/{k}.json")
            hubs = maps[k]["hubs"]
            found += [(-h["score"], k, h) for h in (hubs[:1] if us else hubs) if us or h.get("story", [None])[0] == text]
            if us and found:
                break  # the first food named is the one the story is about
        if not found:
            continue
        _, k, h = min(found, key=lambda f: f[0])
        x, y = spot(*[float(v) for v in told["where"].split(",")][::-1]) if told["where"] else spot(h["lon"], h["lat"])
        lat, lon = homes.get(k, (None, None))
        # which side of the map the dish comes in from
        side = [0, 0] if lat is None else [-1, .1] if lon > 60 or lon < -140 else [1, -.5 if lat > 35 else .35] if lon > -30 else [.25 if lon > -85 else -.2, 1]
        era, short = [max((d[0] for d in DECADES if d[0] <= y), default=0) for y in told["years"]], {}
        for d, words in zip(era, told["short"]):  # each decade gets the words for its own wave
            short.setdefault(d, words)
        stops.append({"c": k, "at": h["id"], "name": h["name"], "state": h["state"], "score": round(h["score"]), "x": round(x, 1), "y": round(y, 1), "from": side, "when": sorted(short), "short": short, "text": text, "source": told["source"], "us": us})
    return {"decades": DECADES, "stops": stops}


def part(spots, gap=1.2):
    """Two foods worth the trip can share one spot, such as Chinese and Sichuan in Monterey Park, and zooming in would never
    separate them. So on the globe the weaker one moves to the closest free spot on land, a mile or two away. An area is
    miles wide, so its middle is a rough point anyway. Place pages keep the real one."""
    tracts = pd.read_parquet(ROOT / "data/census/tracts.parquet", columns=["lat", "lon"]).to_numpy(float)
    far = lambda la, lo, b: math.hypot((la - b[0]) * 69, (lo - b[1]) * 69 * math.cos(math.radians(la)))
    placed = []
    for s in sorted((s for s in spots if s[6] >= 80), key=lambda s: -s[6]):
        la, lo = s[5], s[4]
        tries = [(la, lo)] + [(la + r * math.sin(a) / 69, lo + r * math.cos(a) / 69 / math.cos(math.radians(la)))
                              for r in (gap, gap * 1.5, gap * 2, gap * 3) for a in [math.pi * k / 6 for k in range(12)]]
        here = tracts[(abs(tracts[:, 0] - la) < .15) & (abs(tracts[:, 1] - lo) < .2)]
        for i, (y, x) in enumerate(tries):
            if all(far(y, x, p) >= gap * .98 for p in placed) and (i == 0 or min(far(y, x, t) for t in here) < .5):
                s[5], s[4] = round(y, 4), round(x, 4)
                break
        placed.append((s[5], s[4]))


def world(most=14):
    """The globe on the Map tab: where each food comes from, how it got here, and the best places in the US for it.
    foods: {cuisine: [name after "from", lon, lat, story, source]}, spots: [cuisine, id, place, state, lon, lat, score, rank, own story, its source]"""
    homes = {}
    for line in (ROOT / "data/homes.txt").read_text().splitlines():
        if line.strip() and line[0] != "#":
            who, name, at = [x.strip() for x in line.split(" | ")]
            homes[who] = [name, *[float(v) for v in at.split(",")][::-1]]
    assert not set(homes) - set(INDEX), set(homes) - set(INDEX)
    foods, spots, rest = {}, [], []
    for k, c in INDEX.items():
        if c.get("group") or k == "american":
            continue  # its parts are on the map instead
        d = read(f"data/map/{k}.json")
        foods[k] = [*homes.get(k, [None, None, None]), *d["story"][:2]]
        for n, h in enumerate(d["hubs"][:most]):
            if n > 2 and h["score"] < 40:
                break
            own = h.get("story", [None, None])[:2]
            spots.append([k, h["id"], h["name"], h["state"], round(h["lon"], 3), round(h["lat"], 3), round(h["score"]), h["rank"], *(own if own[0] else [])])
        rest += [[k, h["id"], h["name"], h["state"], round(h["lon"], 3), round(h["lat"], 3), round(h["score"]), h["rank"],
                  *(h["story"][:2] if h.get("story") else [])] for h in d["hubs"][most:] if h["score"] >= 40]
    # Zoomed in, the map shows what an area does best, even if 14 places elsewhere do it better: its three strongest foods
    near = lambda a, b: math.hypot((a[5] - b[5]) * 69, (a[4] - b[4]) * 69 * math.cos(math.radians(a[5]))) < 25
    known, nation = [], {(s[0], s[1]) for s in spots}
    for s in sorted(spots + rest, key=lambda s: -s[6]):
        around = [x for x in known if near(s, x)]
        if len(around) < 3 and s[0] not in {x[0] for x in around}:
            known.append(s)
    spots += [s for s in known if (s[0], s[1]) not in nation]
    part(spots)
    return {"foods": foods, "spots": spots}


MODULES = ["about.js", "cities.js", "explore.js", "journey.js", "quick.js", "search.js", "timeline.js", "world.js"]


def version(path):
    return hashlib.sha1((ROOT / path).read_bytes()).hexdigest()[:8]


def import_map(base="./"):
    """Browsers keep a script for ten minutes. A new address for every new version stops them mixing old scripts with a new page."""
    return '<script type="importmap">' + json.dumps({"imports": {f"{base}{m}": f"{base}{m}?v={version(m)}" for m in MODULES}}) + "</script>"


def stamp_index():
    path = ROOT / "index.html"
    html = re.sub(r'<script type="importmap">.*?</script>\n', "", path.read_text())
    html = html.replace('<script type="module"', import_map() + '\n<script type="module"', 1)
    html = re.sub(r'(href|src)="((?:quick|style)\.css|app\.js)(?:\?v=\w+)?"', lambda m: f'{m[1]}="{m[2]}?v={version(m[2])}"', html)
    html = re.sub(r"<!-- shared -->.*?<!-- /shared -->", lambda m: "<!-- shared -->\n" + shared("USA World Food Map", "Where every world cuisine is best in the US. Our picks follow immigrant communities and where cuisines cluster, not reviews.") + "\n<!-- /shared -->", html, flags=re.S)
    path.write_text(html)


def main():
    food = ROOT / "food"
    css = (food / "guide.css").read_text() if (food / "guide.css").exists() else ""
    shutil.rmtree(food, ignore_errors=True)
    food.mkdir()
    (food / "guide.css").write_text(css)
    for i in PAGES:
        (food / i).mkdir()
        (food / i / "index.html").write_text(page(i))
    for old, new in MOVED.items():  # keep old links working
        (food / old).mkdir()
        (food / old / "index.html").write_text(f'<!DOCTYPE html><meta charset="utf-8"><title>Moved</title><meta http-equiv="refresh" content="0;url=../{new}/"><a href="../{new}/">This guide moved</a>')
    dump = lambda p, d: (ROOT / p).write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    (ROOT / "credits.html").write_text(credits())
    outline()
    x = explore()
    dump("data/explore.json", x)
    dump("data/regions.json", regions())
    dump("data/trails.json", trails())
    dump("data/timeline.json", timeline())
    dump("data/born.json", born())
    dump("data/journeys.json", [{k: v for k, v in j.items() if k not in ("links", "words")} for j in journeys()])
    dump("data/rising.json", rising())
    dump("data/scenes.json", {"only": ONLY, "uneven": UNEVEN})
    dump("data/top.json", top_places())
    dump("data/world.json", world())
    print(len(PAGES), "guides,", len(x["cuisines"]), "cuisines,", len(x["dishes"]), "dishes")
    print("cuisines without a photo:", [c["id"] for c in x["cuisines"] if not c["img"]])
    stamp_index()


if __name__ == "__main__":
    main()
