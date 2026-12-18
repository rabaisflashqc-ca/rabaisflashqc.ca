#!/usr/bin/env python3
"""Génère le site statique rabaisflashqc.ca à partir de data.json."""
from zoneinfo import ZoneInfo
import re, json, html, os, sys, datetime, pathlib, urllib.parse
import seo_pages

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "docs"
DOMAIN = "https://rabaisflashqc.ca"
TAG = "coupdecoeurqc-20"
FB = "https://www.facebook.com/rabaisflashqc"
MS = "https://m.me/61566039092981"
FORM = "https://docs.google.com/forms/d/e/1FAIpQLSflLZ8uNV-v-UzYztAYJg_UUUuve1J1gkusRetR-FmSH8RSAw/viewform"  # inscription courriel (formulaire Google d'Alex, 9 nov. 2026)
NEWSLETTER_ACTION = ""  # URL du formulaire MailerLite, à remplir
DISCLOSURE = "En tant que Partenaire Amazon, je réalise un bénéfice sur les achats remplissant les conditions requises."

data = json.loads((ROOT / "data.json").read_text())
DEALS, STORES, LUXE = data["deals"], data["stores"], set(data["luxe"])
STORE_CAT = data.get("store_cat", {})
HOME_STORES = ["Clarins","Lancôme","Kérastase","Ninja","Nespresso","Shark","Apple","Sony","Bose","LEGO","Yupik","La Roche-Posay"]
_today = datetime.date.today()
def _age(d):
    try: return (_today - datetime.date.fromisoformat(d.get("added", ""))).days
    except ValueError: return 0
_keep = []
for _d in DEALS:
    if _d.get("until") and datetime.datetime.fromisoformat(_d["until"].replace("Z", "+00:00")) < datetime.datetime.now(datetime.timezone.utc):
        continue  # offre éclair terminée
    if _age(_d) > 7:
        continue  # plus de 7 jours : retiré
    if _age(_d) > 5 and _d.get("live"):
        _d = {k: v for k, v in _d.items() if k not in ("live", "pct", "amzPct", "flag", "vsAvg")}  # rabais non revérifié : coup de cœur
    _keep.append(_d)
DEALS = _keep

# --- Prix vérifiés dans Chrome (tâche « vérification des prix » sur l'ordi d'Alex) ---
# suivi/prix_verifies.json : {"ASIN": {"price": 25.99, "was": 35.99, "dispo": true, "seen": "2026-11-02T08:35-05:00"}}
# Dès qu'une vérification de moins de 36 h existe, le site passe en mode strict : seuls les deals vérifiés restent.
try: VERIF = json.loads((ROOT / "suivi" / "prix_verifies.json").read_text())
except Exception: VERIF = {}
def _vok(v):
    try: return (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(v["seen"])).total_seconds() < 36 * 3600
    except Exception: return False
VERIF = {a: v for a, v in VERIF.items() if isinstance(v, dict) and _vok(v)}
STRICT = bool(VERIF)
def _verifie(d):
    """Applique le prix vérifié à un deal (catalogue ou scan). None = à retirer."""
    v = VERIF.get(d.get("asin"))
    if not v: return None if (STRICT and d.get("price")) else d
    if not v.get("dispo", True) or not v.get("price"): return None
    p, w = float(v["price"]), (float(v["was"]) if v.get("was") else None)
    pct = round((1 - p / w) * 100) if w and w > p else 0
    if pct < 5: return None  # plus de rabais : on retire
    return {**d, "price": p, "was": w, "pct": pct, "amzPct": pct, "live": True, "verifie": v["seen"], "added": v["seen"][:10]}
DEALS = [x for x in (_verifie(d) for d in DEALS) if x]

# --- Règle du 3 nov. : un prix n'est affiché que pour un deal Keepa lu dans les dernières 72 h ---
RETIRES = {"B000634MH8", "B0BXSXF81R", "B0CW1PK5QT"}  # ASIN erronés ou prix faux (incident du 2 nov.), à retirer tant qu'ils ne repassent pas par Keepa
def _keepa_frais():
    out = {}
    try:
        for x in json.loads((ROOT / "suivi" / "deals_chrome.json").read_text()):
            try:
                _n = datetime.datetime.now(datetime.timezone.utc)
                if x.get("until") and datetime.datetime.fromisoformat(x["until"]) < _n: continue  # offre éclair ou prix expiré
                if (_n - datetime.datetime.fromisoformat(x["seen"])).total_seconds() < 72 * 3600:
                    out[x["asin"]] = x
            except Exception: pass
    except Exception: pass
    return out
KEEPA_FRAIS = _keepa_frais()
def _sans_prix(d):
    return {k: v for k, v in d.items() if k not in ("price", "was", "pct", "amzPct", "live", "flag", "vsAvg", "verifie")}
def _appliquer_keepa(d):
    k = KEEPA_FRAIS.get(d.get("asin"))
    if not k:
        # 8 déc. (accord d'Alex) : le prix lu par l'API Amazon au scan du jour est un prix officiel, il reste affiché 2 jours
        if d.get("source") == "api" and d.get("price") and 5 <= (d.get("pct") or 0) <= 80 and _age(d) <= 2:
            return {**d, "live": True, "amzPct": d.get("amzPct") or d["pct"], "verifie": d["added"] + "T06:30:00-05:00"}
        return _sans_prix(d)
    p, w = float(k["price"]), (float(k["was"]) if k.get("was") else None)
    pct = round((1 - p / w) * 100) if w and w > p else 0
    if pct < 5: return _sans_prix(d)
    return {**d, "price": p, "was": w, "pct": pct, "amzPct": pct, "live": True, "verifie": k["seen"], "added": k["seen"][:10]}
DEALS = [_appliquer_keepa(d) for d in DEALS if d.get("asin") not in RETIRES]

def load_scan():
    """Deals scannés (éclaireur) + deals du jour trouvés dans Chrome (suivi/deals_chrome.json), avec les prix vérifiés appliqués."""
    L = []
    for f in ("suivi/deals_chrome.json",):  # seule source de prix affichables : Keepa lu dans les dernières 72 h
        try: L += [x for x in json.loads((ROOT / f).read_text()) if x.get("asin") in KEEPA_FRAIS and x["asin"] not in RETIRES]
        except Exception: pass
    vus, out = set(), []
    for x in L:
        if not x.get("asin") or x["asin"] in vus: continue
        vus.add(x["asin"]); y = _verifie(x)
        if y:
            if y.get("verifie"): y["seen"] = y["verifie"]
            out.append(y)
    return out
NOW = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-4)))
MOIS = ["janvier","février","mars","avril","mai","juin","juillet","août","septembre","octobre","novembre","décembre"]
TODAY = f"{NOW.day} {MOIS[NOW.month-1]} {NOW.year}"
e = html.escape


HWFLOAT = '<div class="fl" aria-hidden="true">' + "".join(f'<i style="left:{l};top:{t};animation-delay:{d}">{e_}</i>' for e_,l,t,d in [("🦇","6%","12%","0s"),("👻","86%","14%","-2s"),("🕸️","92%","62%","-4s"),("🎃","3%","70%","-6s"),("🦇","60%","6%","-3s"),("🍬","72%","80%","-5s")]) + '</div>'
HWCOUNT = '<div class="hwcount" id="hwc"></div><script>(function(){var d=Math.ceil((Date.parse("2026-10-31T04:00:00Z")-Date.now())/864e5),el=document.getElementById("hwc");el.innerHTML=d>1?"Plus que <b>"+d+"</b> jours avant l\'Halloween":d===1?"C\'est <b>demain</b>! 👻":d===0?"C\'est <b>aujourd\'hui</b>! 🎃":"À l\'an prochain! 🎃";})();</script>'
HWT = "&tag=" + TAG
HWTILES = [("👻","Déguisements","Enfants et adultes, livrés avec Prime","https://www.amazon.ca/s?k=halloween+d%C3%A9guisement&rh=p_85%3A5690392011"+HWT),
("🦇","Déco d'Halloween","Gonflables, toiles, lumières","https://www.amazon.ca/-/fr/s?k=halloween+decor&rh=p_85%3A5690392011"+HWT),
("🍬","Bonbons","Pour les petits monstres","https://www.amazon.ca/s?k=halloween+bonbons&rh=p_85%3A5690392011"+HWT),
("💄","Maquillage","Faux sang, peinture, faux cils","https://www.amazon.ca/-/fr/s?k=halloween+maquillage&rh=p_85%3A5690392011"+HWT),
("👕","Vêtements d'Halloween","Chandails, pyjamas, bas","https://www.amazon.ca/s?k=halloween+vetement"+HWT),
("🐶","Costumes pour chien","Le plus cute du quartier","https://www.amazon.ca/s?k=costume+halloween+chien"+HWT),
("🎃","Sculpter sa citrouille","Kits, pochoirs, lumières","https://www.amazon.ca/s?k=kit+sculpture+citrouille"+HWT),
("⚜️","Bonbons Yupik","Une entreprise d'ici","https://www.amazon.ca/stores/page/57352AFD-8FA7-4764-9A8F-E1C0C8CC4E3C/deals?linkCode=ll2"+HWT)]

PRIME = "p_85%3A5690392011"
def sp(q, hi=None, lo=None):
    """Recherche Amazon.ca avec Prime et, au besoin, une fourchette de prix (en dollars)."""
    rh = PRIME
    if hi or lo: rh += f"%2Cp_36%3A{int((lo or 0)*100) if lo else ''}-{int(hi*100) if hi else ''}"
    return f"https://www.amazon.ca/s?k={urllib.parse.quote_plus(q)}&rh={rh}&tag={TAG}"

# Guides cadeaux : (slug, <title>, H1, intro, tuiles [(emoji, idée, pourquoi, recherche, prix max)], filtre deals, marques)
GUIDES = [
 ("pour-elle", "Idées cadeaux pour elle 2026 : femme, maman, amie | Rabais Flash QC",
  "Idées cadeaux pour elle",
  "Pour ta blonde, ta mère, ta sœur ou une amie : des idées qui font plaisir à coup sûr, de la petite attention à 25 $ au cadeau qui impressionne. Des marques connues, livrées vite avec Prime.",
  [("💄","Coffret beauté de luxe","Clarins, Lancôme, Kiehl's : déjà emballé","coffret cadeau beauté luxe",None),
   ("🌸","Parfum","Le classique qui ne déçoit jamais","parfum femme",None),
   ("👜","Sac à main","Michael Kors, Coach, Kate Spade","sac à main femme Michael Kors Coach",None),
   ("🕯️","Bougie parfumée","Yankee Candle et compagnie","bougie parfumée cadeau",40),
   ("💍","Bijoux","Argent sterling, simples et élégants","bijoux argent sterling femme",80),
   ("🧣","Pyjama ou robe de chambre","Le confort du dimanche matin","pyjama femme doux",60),
   ("☕","Pour l'amatrice de café","Nespresso, tasses, mousseur","cadeau amateur café",None),
   ("🧖‍♀️","Soirée spa à la maison","Masques, sels de bain, peignoir","coffret spa femme",50)],
  lambda d: d["cat"] in ("beaute","femme") and (d.get("badge") == "gift" or d["brand"] in LUXE),
  ["Clarins","Lancôme","Kiehl's","Estée Lauder","Michael Kors","Coach","Kate Spade","UGG"]),
 ("pour-lui", "Idées cadeaux pour lui 2026 : homme, papa, chum | Rabais Flash QC",
  "Idées cadeaux pour lui",
  "Pour ton chum, ton père, ton frère ou un collègue : des cadeaux pratiques et des valeurs sûres, du gadget à 30 $ à la montre qui fait de l'effet.",
  [("⌚","Montre","Fossil, Timex, Casio","montre homme Fossil",None),
   ("🎧","Écouteurs ou casque","Sony, Bose, JBL","écouteurs sans fil Sony Bose",None),
   ("🧴","Coffret rasage et soins","Pour la barbe et la peau","coffret rasage homme",60),
   ("🍖","Pour le roi du BBQ","Thermomètre, outils, sauces","accessoires BBQ cadeau homme",60),
   ("🔧","Outils et gadgets","Le cadeau qu'il va vraiment utiliser","gadget outil cadeau homme",50),
   ("🧥","Manteau ou tuque d'hiver","Columbia, The North Face","manteau hiver homme Columbia",None),
   ("🥃","Ensemble à whisky","Verres et pierres à refroidir","ensemble verres whisky",50),
   ("🎮","Pour le gamer","Manettes, casques, cartes-cadeaux jeux","accessoires gamer cadeau",None)],
  lambda d: d["cat"] in ("homme","tech","plein-air") or d.get("for") == "lui",
  ["Sony","Bose","Apple","Samsung","Columbia","Fossil","adidas"]),
 ("ado", "Idées cadeaux pour ado 2026 : 12 à 17 ans, gars et filles | Rabais Flash QC",
  "Idées cadeaux pour ado (12 à 17 ans)",
  "Trouver un cadeau pour un ado, c'est un sport extrême. Voici les valeurs sûres de cette année : tech, soins de la peau, sport et déco de chambre.",
  [("🎧","Écouteurs sans fil","Le cadeau qu'ils réclament tous","écouteurs sans fil ado",None),
   ("💡","Lumières DEL pour la chambre","Bandes DEL et lampes d'ambiance","lumières DEL chambre",40),
   ("🧴","Soins de la peau","CeraVe, La Roche-Posay : la routine des ados","CeraVe coffret",50),
   ("🥤","Gourde tendance","Stanley, Owala","gourde Stanley Owala",60),
   ("📸","Appareil photo instantané","Instax : souvenirs à coller partout","Instax mini",None),
   ("🎮","Gaming","Manettes, casques, accessoires","accessoires gaming ado",None),
   ("🔊","Haut-parleur portable","JBL, pour la musique partout","JBL haut-parleur",None),
   ("🧸","Squishmallows","Même les grands en veulent","Squishmallows",40)],
  lambda d: d["cat"] == "tech" or d["brand"] in ("CeraVe","Stanley","JBL","Squishmallows"),
  ["Apple","JBL","Sony","CeraVe","La Roche-Posay","Stanley","Squishmallows","Skullcandy"]),
 ("enfants", "Idées cadeaux pour enfants 2026 : jouets par âge | Rabais Flash QC",
  "Idées cadeaux pour enfants",
  "Des jouets qui vont servir plus que deux jours : LEGO, jeux de société, bricolage et jouets éducatifs, classés pour te simplifier la vie.",
  [("🧱","LEGO","Le cadeau qui ne se démode pas","LEGO",None),
   ("🎲","Jeux de société famille","Pour les soirées sans écran","jeu de société famille",50),
   ("🎨","Bricolage et art","Pâte à modeler, peinture, perles","bricolage enfant",40),
   ("🔬","Jouets éducatifs","Science, robots, STEM","jouet éducatif STEM",None),
   ("🚗","Hot Wheels","Pistes et voitures","Hot Wheels piste",None),
   ("👶","Pour les tout-petits","Melissa & Doug, Fisher-Price","jouet bébé Melissa Doug",50),
   ("📚","Livres en français","Pour aimer lire","livre enfant français",30),
   ("🛷","Jouer dehors l'hiver","Traîneaux, jeux de neige","traîneau enfant",None)],
  lambda d: d["cat"] in ("enfants","jouets"),
  ["LEGO","Squishmallows"]),
 ("moins-de-25", "Cadeaux à moins de 25 $ sur Amazon.ca : 2026 | Rabais Flash QC",
  "Cadeaux à moins de 25 $",
  "Échange de cadeaux au bureau, voisin, prof, cadeau de dernière minute : de bonnes idées à moins de 25 $, qui ont l'air d'en valoir le double.",
  [("🕯️","Bougies","Petit prix, gros effet","bougie parfumée",25),
   ("🧦","Bas drôles","Le classique des échanges","bas drôles cadeau",25),
   ("☕","Tasse ou café","Pour le collègue accro","tasse cadeau drôle",25),
   ("🍫","Gourmandises","Chocolats et bonbons","coffret chocolat cadeau",25),
   ("🧴","Crème mains et baume","Burt's Bees, L'Occitane","coffret crème mains",25),
   ("🔌","Gadget tech","Chargeurs, supports, câbles","gadget tech cadeau",25),
   ("🎲","Petit jeu","Cartes, casse-têtes","jeu de cartes party",25),
   ("🧸","Jouet","Pour les petits","jouet enfant",25)],
  lambda d: d.get("price") and d["price"] <= 25,
  ["Yupik","NIVEA","e.l.f.","Maybelline"]),
 ("moins-de-50", "Cadeaux à moins de 50 $ sur Amazon.ca : 2026 | Rabais Flash QC",
  "Cadeaux à moins de 50 $",
  "Le budget parfait pour faire plaisir sans se ruiner : beauté, cuisine, tech et jouets, des marques connues entre 25 $ et 50 $.",
  [("💄","Coffret beauté","Des marques connues","coffret beauté",50),
   ("🎧","Écouteurs","Bons et pas chers","écouteurs sans fil",50),
   ("🥤","Gourde ou thermos","Stanley et compagnie","gourde isotherme",50),
   ("🧱","LEGO","Petits ensembles","LEGO",50),
   ("🍳","Cuisine","Gadgets et ustensiles","gadget cuisine cadeau",50),
   ("🕯️","Déco douillette","Couverture, bougies","couverture douce",50),
   ("🎲","Jeu de société","Pour toute la famille","jeu de société",50),
   ("🐾","Pour l'animal","Jouets et gâteries","jouet chien",50)],
  lambda d: d.get("price") and 25 < d["price"] <= 50,
  ["La Roche-Posay","CeraVe","Stanley","LEGO","JBL"]),
 ("bas-de-noel", "Idées pour le bas de Noël 2026 : petits cadeaux | Rabais Flash QC",
  "Idées pour le bas de Noël",
  "Les petites surprises qui remplissent le bas de Noël, pour les enfants comme pour les grands, presque toutes à moins de 15 $.",
  [("🍬","Bonbons et chocolats","L'incontournable","bonbons Noël",15),
   ("💋","Baume à lèvres et petits soins","Burt's Bees, Nivea","baume à lèvres coffret",15),
   ("🧦","Bas et mitaines","Doux et pratiques","bas Noël",15),
   ("🔋","Piles!","Pour que les jouets marchent le matin de Noël","piles AA",20),
   ("🎨","Petits bricolages","Autocollants, crayons","autocollants enfant",15),
   ("🧸","Mini peluches","Squishmallows format bas","Squishmallows mini",15),
   ("🔑","Porte-clés et gadgets","Le petit fun","porte-clés drôle",15),
   ("🎴","Cartes Pokémon","Les jeunes adorent","cartes Pokémon",20)],
  lambda d: d.get("price") and d["price"] <= 15,
  ["Yupik","NIVEA","Squishmallows"]),
 ("homme-qui-a-tout", "Cadeau pour un homme qui a tout : 2026 | Rabais Flash QC",
  "Cadeau pour quelqu'un qui a déjà tout",
  "Ton père, ton beau-frère, ton patron : il a déjà tout et ne veut rien. Voici des idées originales qui vont quand même le surprendre.",
  [("🧊","Pierres à whisky","Le petit luxe utile","pierres à whisky",50),
   ("🔥","Foyer de table","Ambiance instantanée","foyer de table",None),
   ("🌡️","Thermomètre à viande intelligent","Pour le BBQ parfait","thermomètre viande sans fil",None),
   ("🔦","Lampe frontale rechargeable","Il va s'en servir tout le temps","lampe frontale rechargeable",50),
   ("🎒","Sac de qualité","Pour le gym ou le voyage","sac de voyage homme",None),
   ("🧤","Gants chauffants","Le cadeau de l'hiver québécois","gants chauffants",None),
   ("🧩","Casse-tête 1000 morceaux","Pour décrocher","casse-tête 1000 morceaux",30),
   ("📷","Cadre photo numérique","Les photos de la famille","cadre photo numérique",None)],
  lambda d: d["cat"] in ("homme","maison","tech","plein-air") and d.get("badge") == "gift",
  ["Dyson","Ninja","Bose","Sony","Samsonite"]),
 ("de-50-a-150", "Cadeaux de 50 à 150 $ en rabais : idées Noël 2026 | Rabais Flash QC",
  "Cadeaux de 50 à 150 $",
  "Le vrai beau cadeau, celui qui fait dire wow sous le sapin, sans vider le compte. Friteuses à air, casques antibruit, brosses à dents électriques, coffrets de luxe : des grandes marques en vrai rabais.",
  [("🍟","Friteuse à air","Ninja, Philips, Instant","friteuse à air Ninja",150),
   ("🎧","Casque antibruit","JBL, Sony, Soundcore","casque antibruit sans fil",150),
   ("🪥","Brosse à dents électrique","Oral-B iO, Philips Sonicare","brosse à dents électrique Oral-B iO",150),
   ("🔊","Haut-parleur Bluetooth","Pour le party et le chalet","haut-parleur Bluetooth JBL",150),
   ("💄","Coffret de luxe","Lancôme, Clarins, Kiehl's","coffret beauté luxe",150),
   ("🥤","Mixeur haute puissance","Ninja, smoothies et soupes","mixeur Ninja",150),
   ("🔐","Serrure ou caméra intelligente","eufy, Ring","serrure intelligente eufy",150),
   ("⌚","Montre intelligente","Sport et santé","montre intelligente",150)],
  lambda d: d.get("price") and 50 < d["price"] <= 150,
  ["Ninja","JBL","Oral-B","Philips","Shark","eufy","Anker","Lancôme"]),
 ("gros-cadeaux", "Gros cadeaux de Noël 2026 en rabais : 150 $ et plus | Rabais Flash QC",
  "Gros cadeaux de 150 $ et plus",
  "Le cadeau de l'année, celui que toute la famille va utiliser. Aspirateurs robots, machines à espresso, gros électros : c'est là que le rabais fait la plus grosse différence en dollars.",
  [("🤖","Aspirateur robot","Shark, eufy, il fait le ménage tout seul","aspirateur robot Shark",None),
   ("☕","Machine à espresso","Philips, De'Longhi, Nespresso","machine à espresso automatique",None),
   ("🧹","Aspirateur sans fil","Shark, Dyson","aspirateur sans fil Shark",None),
   ("🔋","Station d'alimentation","Anker SOLIX, pour les pannes et le camping","station d'alimentation portable Anker",None),
   ("🍹","Machine à slush","Ninja SLUSHi","Ninja SLUSHi",None),
   ("🎧","Casque haut de gamme","Sony, Bose, JBL","casque Sony WH-1000XM",None),
   ("🍳","Multicuiseur","Ninja Foodi, Instant Pot","Ninja Foodi",None),
   ("📺","Écran ou projecteur","Pour les soirées cinéma","projecteur maison",None)],
  lambda d: d.get("price") and 150 < d["price"] <= 800,
  ["Shark","eufy","Ninja","Philips","Dyson","Sony","Bose","Anker"]),
]

MSKEY = {"beaute":("BEAUTÉ","beauté"),"mode":("MODE","mode"),"enfants":("ENFANTS","jouets et enfants"),"epicerie":("ÉPICERIE","épicerie"),
         "maison":("MAISON","maison et cuisine"),"tech":("TECH","tech"),"animaux":("ANIMAUX","animaux"),"plein-air":("PLEINAIR","plein air et outils"),"halloween":("HALLOWEEN","Halloween"),
         "idees-cadeaux":("CADEAUX","idées cadeaux"),"vendredi-fou":("VENDREDI FOU","Vendredi fou"),"":("DEALS","meilleurs deals")}
def msbtn(slug):
    k = MSKEY.get(slug.split("/")[0], MSKEY[""])
    return f'<a class="msa" href="{MS}?ref={slug.split('/')[0] or 'deals'}" target="_blank" rel="noopener">💬 Reçois les alertes {e(k[1])} : écris {e(k[0])} sur Messenger</a>'

BUDGET = """<div class="bud" role="group" aria-label="Filtrer par budget"><button aria-pressed="true" data-b="0-1e9">Tous les prix</button><button aria-pressed="false" data-b="0-25">Moins de 25 $</button><button aria-pressed="false" data-b="0-50">Moins de 50 $</button><button aria-pressed="false" data-b="50-100">50 à 100 $</button><button aria-pressed="false" data-b="100-1e9">100 $ et plus</button></div>
<script>document.addEventListener("click",function(ev){var b=ev.target.closest(".bud button");if(!b)return;var r=b.dataset.b.split("-").map(Number);b.parentNode.querySelectorAll("button").forEach(function(x){x.setAttribute("aria-pressed",x===b)});document.querySelectorAll("ul.deals>li").forEach(function(li){var p=parseFloat(li.dataset.price);li.hidden=r[0]===0&&r[1]>1e8?false:!(p>=r[0]&&p<=r[1]);});});</script>"""

def club():
    if NEWSLETTER_ACTION:
        form = (f'<form action="{NEWSLETTER_ACTION}" method="post" target="_blank"><label class="sr" for="em" hidden>Ton courriel</label>'
                '<input type="email" id="em" name="fields[email]" placeholder="Ton courriel" required autocomplete="email">'
                '<button type="submit">Je veux les alertes</button>'
                '<label class="ok"><input type="checkbox" name="consent" required> J\'accepte de recevoir les courriels de Rabais Flash QC. Je peux me désabonner en tout temps.</label></form>')
    else:
        form = f'<p><a class="nlb" href="{FORM}" target="_blank" rel="noopener">📬 Reçois les deals par courriel, c\'est gratuit 👉</a></p>'
    return ('<section class="club" aria-label="Rejoins la gang"><h2>🔔 Ne paie plus jamais le gros prix</h2>'
            '<p>Rejoins la gang et reçois <b>gratuitement</b> les meilleures aubaines avant tout le monde :</p>'
            '<ul><li>🎄 Les <b>rabais de Noël</b> en primeur</li><li>🎁 Le <b>Guide cadeaux</b> de Noël par budget</li><li>⚡ Les offres éclair avant qu\'elles disparaissent</li></ul>'
            + form + SPAM_NOTE +
            f'<div class="social"><a href="{FB}" target="_blank" rel="noopener"><b>👍</b>Aime la page</a>'
            f'<a href="{FB}" target="_blank" rel="noopener"><b>🔔</b>Active les notifs</a>'
            f'<a href="{TT}" target="_blank" rel="noopener"><b>🎵</b>TikTok</a>'
            f'<a class="ms" href="{MS}" target="_blank" rel="noopener"><b>💬</b>Alertes Messenger</a></div>'
            '<p class="small">Pour les notifications : sur notre page Facebook, touche « Suivre », puis la cloche, et choisis « Toutes les publications ». Zéro pourriel, promis.</p></section>')

def link(d):
    if d.get("url"): return d["url"]
    if d.get("q"): return f"https://www.amazon.ca/s?k={urllib.parse.quote_plus(d['q'])}&tag={TAG}"
    return f"https://www.amazon.ca/dp/{d['asin']}?tag={TAG}"

def search(q): return f"https://www.amazon.ca/s?k={urllib.parse.quote_plus(q)}&tag={TAG}"

ICON = {"gaming":"🎮","tech":"🎧","maison":"🏠","beaute":"💄","femme":"👗","homme":"👔","enfants":"🧸","jouets":"🧱","animaux":"🐾","plein-air":"🏕️","halloween":"🎃","epicerie":"🛒"}

PAGES = [
  # slug, titre <title>, H1, intro, filtre, recherches de secours
  ("", "Rabais Flash QC · Le site de référence québécois des aubaines · Rabais de Noël",
   "On a déjà fait le tri. Toi, tu choisis.",
   "Le site de référence québécois qui repère, vérifie et trie les aubaines des grandes marques. Les rabais de Noël qui valent le clic, pendant qu'ils sont encore là. Une entreprise du Québec.",
   lambda d: True, []),
  ("vendredi-fou", "Vendredi fou 2026 sur Amazon.ca · Les meilleurs deals triés | Rabais Flash QC",
   "Vendredi fou 2026 : les meilleurs deals d'Amazon.ca",
   "Le Vendredi fou tombe le 27 novembre 2026, et les premières offres d'Amazon.ca commencent souvent quelques jours avant. On trie les vrais rabais pour toi : cadeaux de Noël, beauté, maison, jouets, tech. Abonne-toi à notre page Facebook pour être averti dès que les deals sortent.",
   lambda d: d.get("live") and d.get("badge") == "gift", [("Offres du jour Amazon.ca","offres du jour")]),
  ("idees-cadeaux", "Idées cadeaux de Noël 2026 en rabais sur Amazon.ca | Rabais Flash QC",
   "Idées cadeaux de Noël 2026, à prix réduit",
   "Pour elle, pour lui, pour les enfants ou pour quelqu'un qui a déjà tout : nos idées cadeaux préférées, en rabais sur Amazon.ca. On choisit des marques connues, avec de bons avis, faciles à offrir.",
   lambda d: d.get("badge") == "gift", [("Cadeaux pour elle","cadeau pour femme"),("Cadeaux pour lui","cadeau pour homme"),("Cadeaux pour enfants","cadeau enfant")]),
  ("beaute", "Rabais beauté et beauté de luxe sur Amazon.ca | Rabais Flash QC",
   "Rabais beauté : maquillage, soins et beauté de luxe",
   "Maybelline, L'Oréal, Clarins, Kérastase, First Aid Beauty… Les meilleurs rabais beauté d'Amazon.ca, du maquillage de tous les jours aux soins de luxe. Les grandes marques de beauté baissent rarement leurs prix : quand c'est le cas, on te le montre ici.",
   lambda d: d["cat"] == "beaute" or d["brand"] in LUXE, [("Beauté de luxe","beauté de luxe")]),
  ("mode", "Rabais mode femme et homme sur Amazon.ca | Rabais Flash QC",
   "Rabais mode : femme et homme",
   "Bottes d'hiver, sacs, bijoux, montres, vêtements de tous les jours : nos coups de cœur mode en rabais sur Amazon.ca, avec une attention spéciale aux marques canadiennes et québécoises.",
   lambda d: d["cat"] in ("femme","homme"), [("Mode femme","vêtements femme"),("Mode homme","vêtements homme")]),
  ("enfants", "Rabais jouets, LEGO et articles pour enfants sur Amazon.ca | Rabais Flash QC",
   "Rabais jouets et articles pour enfants",
   "LEGO, jeux, jouets et essentiels pour les enfants, en rabais sur Amazon.ca. Parfait pour préparer Noël et les anniversaires sans faire exploser le budget.",
   lambda d: d["cat"] in ("enfants","jouets"), [("Meilleures ventes jouets","jouets")]),
  ("epicerie", "Rabais épicerie et essentiels sur Amazon.ca | Rabais Flash QC",
   "Épicerie et essentiels en rabais",
   "Le panier coûte cher? Voici les essentiels d'épicerie et du quotidien en rabais sur Amazon.ca : gros formats, collations, produits ménagers et marques d'ici. Astuce : Amazon offre souvent 5 % de plus quand tu prends 5 articles admissibles, et jusqu'à 15 % avec « Abonnez-vous et économisez ».",
   lambda d: d["cat"] == "epicerie", [("Meilleures ventes épicerie","épicerie")]),
  ("maison", "Rabais maison et cuisine sur Amazon.ca | Rabais Flash QC",
   "Rabais maison et cuisine",
   "Aspirateurs, friteuses à air, machines à café, mélangeurs : les meilleurs rabais maison et cuisine d'Amazon.ca, triés pour toi.",
   lambda d: d["cat"] == "maison", [("Meilleures ventes cuisine","cuisine")]),
  ("plein-air", "Rabais plein air, outils et jardin sur Amazon.ca | Rabais Flash QC",
   "Rabais plein air, outils et jardin",
   "Batteries d'outils, filtres à eau, bouteilles isothermes, souffleurs à feuilles : le matériel qui sert dehors, au chalet et dans le garage, en rabais sur Amazon.ca.",
   lambda d: d["cat"] == "plein-air", [("Meilleures ventes outils","outils"),("Camping et randonnée","camping randonnée")]),
  ("tech", "Rabais tech et audio sur Amazon.ca | Rabais Flash QC",
   "Rabais tech et audio",
   "Casques, écouteurs, haut-parleurs, accessoires : les meilleurs rabais tech d'Amazon.ca, de marques connues comme Sony, JBL, Bose et Logitech.",
   lambda d: d["cat"] == "tech", [("Meilleures ventes électronique","électronique")]),
  ("gaming", "Rabais gaming : consoles, manettes et accessoires sur Amazon.ca | Rabais Flash QC",
   "Rabais gaming : consoles, manettes et accessoires",
   "Consoles, manettes, casques et accessoires pour joueurs : les rabais gaming d'Amazon.ca, avec le prix vérifié sur chaque carte.",
   lambda d: d["cat"] == "gaming", [("Consoles","console de jeu"),("Manettes","manette de jeu"),("Casques gaming","casque gaming")]),
  ("animaux", "Rabais animaux : chiens et chats sur Amazon.ca | Rabais Flash QC",
   "Rabais pour chiens et chats",
   "Jouets, griffoirs, litière, gâteries : les essentiels pour tes animaux, en rabais sur Amazon.ca.",
   lambda d: d["cat"] == "animaux", [("Meilleures ventes animaux","animaux")]),
  ("halloween", "Halloween 2026 : costumes, déco et bonbons en rabais | Rabais Flash QC",
   "Halloween 2026 : costumes, déco et bonbons",
   "Tout pour être prêt le 31 octobre : costumes pour enfants et adultes, décorations, maquillage et bonbons en vrac, livrés vite avec Prime. Commande tôt, les tailles populaires partent vite!",
   lambda d: d["cat"] == "halloween" or d.get("hw"), [("Déguisements","halloween déguisement"),("Déco d'Halloween","halloween decor"),("Bonbons d'Halloween","halloween bonbons"),("Maquillage d'Halloween","halloween maquillage")]),
]
NAV = [("", "Accueil"), ("recherche","🔎 Chercher"), ("rabais","🏷️ Marques et produits"), ("idees-cadeaux","Cadeaux"), ("beaute","Beauté"), ("mode","Mode"), ("jouets","🧸 Jouets"), ("enfants","Enfants"), ("epicerie","Épicerie"), ("maison","Maison"), ("plein-air","Plein air"), ("tech","Tech"), ("gaming","Gaming"), ("animaux","Animaux")]

CSS = """
:root{--red:#C1121F;--deep:#8E0B16;--yel:#FFC72C;--ink:#1A1A1A;--muted:#5C5C5C;--line:#ECD7D9;--paper:#fff}
*{box-sizing:border-box}body{margin:0;font-family:'Barlow Semi Condensed','Helvetica Neue',Arial,sans-serif;font-size:18px;line-height:1.45;color:var(--ink);background:var(--paper)}
a{color:inherit}.wrap{max-width:760px;margin:0 auto;padding:0 18px}
header{background:var(--red);color:#fff;padding:16px 0 22px}
.logo{display:flex;align-items:center;gap:8px;font-family:Anton,Impact,sans-serif;font-size:22px;letter-spacing:1px;text-decoration:none;color:#fff}.logo b{color:var(--yel);font-weight:400}
h1{font-family:Anton,Impact,sans-serif;font-weight:400;font-size:clamp(34px,8vw,54px);line-height:1;margin:14px 0 10px;color:var(--yel)}
.intro{margin:0;font-size:18px;max-width:40em}.upd{font-size:14px;opacity:.85;margin-top:8px}
nav{display:flex;flex-wrap:wrap;gap:8px;padding:12px 0;border-bottom:1px solid var(--line)}@media (max-width:600px){nav{gap:6px}nav a{font-size:14px!important;padding:6px 11px!important}}
nav a{flex:none;text-decoration:none;font-weight:700;font-size:16px;padding:7px 14px;border-radius:999px;border:2px solid var(--red);color:var(--deep)}
nav a[aria-current]{background:var(--red);color:#fff}
.cta{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}
.btn{display:inline-block;text-decoration:none;font-weight:700;padding:10px 18px;border-radius:999px;background:var(--yel);color:var(--deep)}
.btn.alt{background:#fff;border:2px solid var(--deep)}
ul.deals{list-style:none;padding:0;margin:8px 0}
.deal{display:grid;grid-template-columns:84px 1fr;gap:16px;padding:18px 0;border-bottom:1px solid var(--line)}
.tag{width:84px;height:84px;border-radius:14px;background:var(--yel);color:var(--deep);display:flex;flex-direction:column;align-items:center;justify-content:center;font-family:Anton,Impact,sans-serif;font-size:30px;line-height:1}
.tag small{font-family:inherit;font-size:12px;font-weight:700;margin-top:4px}
.pic{position:relative;width:84px;height:84px;border-radius:14px;background:#fff;border:1px solid var(--line);overflow:hidden}.pic img{width:100%;height:100%;object-fit:contain}.pic b{position:absolute;left:4px;top:4px;background:var(--yel);color:var(--deep);font-family:Anton,Impact,sans-serif;font-weight:400;font-size:17px;padding:1px 6px;border-radius:8px}
.brand{margin:0;font-size:14px;font-weight:700;text-transform:uppercase;letter-spacing:.5px;color:var(--red)}
.tgs{display:grid;gap:14px;margin:14px 0}.tg{background:#FFF8E1;border:2px solid var(--yel);border-radius:16px;padding:12px 14px}.tg h3{margin:0 0 2px;color:var(--deep);font-size:21px}.tg .why{margin:0 0 8px;color:var(--muted);font-size:15px}.tps{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.tp{display:flex;flex-direction:column;gap:4px;text-decoration:none;color:var(--ink);background:#fff;border-radius:12px;padding:8px;font-size:14px;line-height:1.2}.tp img{width:100%;height:auto;aspect-ratio:1;object-fit:contain}.tp span{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}.tp b{color:var(--red);font-size:17px}.tmore{display:inline-block;margin-top:8px;font-weight:700;color:var(--deep)}@media (max-width:600px){.tps{grid-template-columns:repeat(3,1fr)}.tp{font-size:12px}}.stripw{overflow:hidden;margin:0 -2px}.top5.strip{display:flex!important;grid-template-columns:none;gap:0;width:max-content;padding:4px 0 12px;animation:marq 170s linear infinite;will-change:transform}.top5.strip .deal{flex:0 0 190px;margin-right:12px}.top5.strip .deal::before{display:none}.stripw:hover .strip,.stripw:active .strip,.stripw:focus-within .strip{animation-play-state:paused}@keyframes marq{from{transform:translateX(0)}to{transform:translateX(-50%)}}@media (min-width:700px){.top5.strip .deal{flex-basis:220px}}@media (prefers-reduced-motion:reduce){.stripw{overflow-x:auto}.top5.strip{animation:none}}.idg{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin:14px 0}@media (min-width:760px){.idg{grid-template-columns:repeat(4,1fr)}}.idg a{display:flex;flex-direction:column;gap:4px;padding:14px;border-radius:16px;text-decoration:none;color:var(--ink);background:#FFF8E1;border:2px solid var(--yel);min-height:96px}.idg a:hover{background:#FFEFC2}.idg b{font-size:30px;line-height:1}.idg span{font-weight:700;color:var(--deep)}.idg small{font-size:14px;color:var(--muted)}.bud{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}.bud button{font:inherit;font-weight:700;padding:8px 14px;border-radius:999px;border:2px solid var(--red);background:#fff;color:var(--red);cursor:pointer}.bud button[aria-pressed=true]{background:var(--red);color:#fff}.msa{display:inline-block;margin:6px 0 14px;padding:10px 16px;border-radius:999px;background:#0084FF;color:#fff;font-weight:700;text-decoration:none}@media (max-width:600px){header{padding-top:10px!important;padding-bottom:12px!important}header h1{font-size:30px!important;margin:6px 0 4px!important;line-height:1.05!important}header .intro{font-size:15px!important;margin:0 0 4px!important}header .upd{display:none}.hwcta strong,.seas strong{font-size:19px!important}.hwcta,.seas{padding:10px 14px!important;margin:8px 0!important}.hwcta span,.seas span{font-size:14px!important}.hwcta em,.seas em{font-size:28px!important}nav{padding:8px 0!important}}.clubbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:#FFF7DD;border:2px solid var(--yel);border-radius:14px;padding:8px 12px;margin:10px 0;font-weight:700;color:var(--deep);font-size:16px}.clubbar a{text-decoration:none;background:#fff;border:2px solid var(--deep);color:var(--deep);border-radius:999px;padding:5px 12px;font-size:15px}.seas{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:12px 0;padding:14px 16px;border-radius:16px;text-decoration:none;color:#fff;background:linear-gradient(120deg,#8E0B16,#C1121F);border:2px solid var(--yel)}.seas strong{font-family:Anton,Impact,sans-serif;font-weight:400;font-size:24px;line-height:1;color:var(--yel);display:block}.seas span{font-weight:600;font-size:16px}.seas em{font-style:normal;font-size:36px}.chiph{margin:14px 0 6px;font-weight:700;color:var(--deep)}.famc{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.famc a{font-size:14px;font-weight:700;text-decoration:none;color:var(--deep);background:#FFF8E1;border:2px solid var(--yel);border-radius:999px;padding:5px 10px}.famh{margin:16px 0 2px;font-size:22px;color:var(--deep);scroll-margin-top:12px}.topbox{background:#FFFDF5;border:2px solid var(--yel);border-radius:18px;padding:16px 16px 4px;margin:18px 0}.topbox h2{margin:0 0 4px;color:var(--deep);font-size:28px}.topsub{margin:0 0 6px;color:var(--muted)}.top5{counter-reset:t;list-style:none;margin:0;padding:0}.top5 .deal{grid-template-columns:120px 1fr}.top5 .pic{width:120px;height:120px;flex:none}.top5 .tag{width:120px;height:120px}.top5 .px b{font-size:26px;color:var(--red)}.top5 .px s{font-size:17px}.top5 .px span{background:var(--yel);color:#7A0A16;border-radius:8px;padding:2px 8px;font-weight:800}.top5 .deal{counter-increment:t;position:relative}.top5 .deal::before{content:counter(t);position:absolute;left:-6px;top:8px;z-index:1;background:var(--red);color:#fff;font-weight:800;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-size:16px}.top5 .deal:last-child{border-bottom:none}.note{font-size:15px;color:var(--muted);background:#F7F3EE;border-radius:10px;padding:10px 12px;margin:10px 0}.shop{background:#FFF8E1;border-radius:12px;padding-left:12px;padding-right:12px}.deal h3{margin:2px 0 6px;font-size:20px;line-height:1.2}.why{margin:0 0 8px;color:var(--muted)}
.badges span{display:inline-block;font-size:13px;font-weight:700;background:#FFF3D1;color:var(--deep);border-radius:6px;padding:2px 8px;margin:0 6px 6px 0}
.lea{display:flex;gap:18px;align-items:center;background:linear-gradient(135deg,#fff8e1,#ffe9a8);border:3px solid #C1121F;border-radius:20px;padding:18px;margin:16px 0;box-shadow:0 6px 18px rgba(193,18,31,.18)}.lea .ph{position:relative;flex:none}.lea img{width:132px;height:132px;border-radius:50%;object-fit:cover;display:block;border:4px solid #C1121F;box-shadow:0 4px 12px rgba(0,0,0,.25)}.lea .ia{position:absolute;left:50%;bottom:-8px;transform:translateX(-50%);background:#C1121F;color:#fff;font-size:11px;font-weight:700;padding:3px 9px;border-radius:999px;white-space:nowrap}.lea p{margin:0 0 8px;line-height:1.35;font-size:17px}.lea p b{font-size:20px;display:block;margin-bottom:4px}.lea a{display:inline-block;background:#C1121F;color:#fff;text-decoration:none;font-weight:700;padding:9px 14px;border-radius:10px;font-size:15px}@media (min-width:700px){.lea img{width:160px;height:160px}.lea p{font-size:19px}.lea p b{font-size:24px}}@media (max-width:380px){.lea{flex-direction:column;text-align:center}}
.cd{display:inline-block;margin:0 0 6px;padding:3px 10px;border-radius:999px;background:#FFE3E6;color:#8E0B16;font-weight:700;font-size:14px}.share{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:4px 0 12px;font-weight:700;color:var(--deep)}.share a,.share button{font:inherit;font-size:15px;font-weight:700;text-decoration:none;border-radius:999px;padding:6px 14px;border:2px solid var(--deep);background:#fff;color:var(--deep);cursor:pointer}
.art{list-style:none;margin:0;padding:0}.art .deal{display:block}
.nl{position:relative;margin:14px 0 12px;padding:18px 18px 14px;border-radius:22px;background:linear-gradient(160deg,#C1121F,#8E0B16);color:#fff;text-align:center;border:4px solid #FFC72C;box-shadow:0 8px 22px rgba(142,11,22,.3)}.nl .nlk{display:inline-block;margin:0 0 8px;padding:4px 12px;border-radius:999px;background:#FFC72C;color:#7A0A16;font-weight:700;font-size:14px;letter-spacing:.5px}.nl .nlh{margin:0;font-family:Anton,Impact,sans-serif;font-size:30px;line-height:1.08;color:#fff}.nl .nls{margin:8px 0 6px;font-size:17px;font-weight:500}.nl ul{list-style:none;padding:0;margin:6px auto 12px;max-width:420px;text-align:left;font-size:16.5px}.nl li{margin:4px 0}.nlb{display:inline-block;padding:14px 26px;border-radius:999px;background:#FFC72C;color:#7A0A16!important;font-family:Anton,Impact,sans-serif;font-size:23px;text-decoration:none;box-shadow:0 5px 0 #b8860b;transition:transform .15s}.nlb:hover,.nlb:focus{transform:scale(1.05)}@media (prefers-reduced-motion:no-preference){.nl .nlb{animation:nlp 2.6s ease-in-out infinite}}@keyframes nlp{0%,80%,100%{transform:scale(1)}88%{transform:scale(1.07)}}.nl .nlp{margin:10px 0 0;font-size:13px;opacity:.9}@media (max-width:420px){.nl .nls{display:none}.nl ul{font-size:15.5px;margin:4px auto 10px}.nl .nlh{font-size:25px}.nlb{font-size:20px;padding:12px 18px}}.follow{position:relative;margin:12px 0 14px;padding:14px 14px 10px;border-radius:20px;background:linear-gradient(135deg,#FFF3C4,#FFE08A);border:3px dashed #C1121F;text-align:center}.follow .fh{margin:0;font-family:Anton,Impact,sans-serif;font-size:24px;line-height:1.05;color:#8E0B16}.follow .fs{margin:4px 0 10px;font-weight:600;font-size:16px;color:#5a2a00}.fbtn{display:flex;gap:12px;justify-content:center;flex-wrap:wrap}.stk{display:flex;align-items:center;gap:10px;min-width:150px;flex:1 1 150px;max-width:260px;padding:12px 12px;border-radius:16px;color:#fff;text-decoration:none;text-align:left;box-shadow:0 4px 0 rgba(0,0,0,.25),0 8px 18px rgba(0,0,0,.18);transition:transform .15s}.stk svg{flex:none;width:30px;height:30px}.stk b{display:block;font-size:18px;line-height:1.05;white-space:nowrap}.stk small{display:block;font-size:13px;opacity:.95;font-weight:600}.stk.fb{background:#1877F2;transform:rotate(-2deg)}.stk.ig{background:linear-gradient(45deg,#F58529,#DD2A7B 45%,#8134AF 75%,#515BD4);transform:rotate(2deg)}.stk.tt{background:#000;box-shadow:-3px 0 0 #25F4EE,3px 4px 0 #FE2C55,0 8px 18px rgba(0,0,0,.18)}.stk:hover,.stk:focus{transform:rotate(0) scale(1.05)}@media (prefers-reduced-motion:no-preference){.stk.fb{animation:wob 3.5s ease-in-out infinite}.stk.ig{animation:wob2 3.5s 1.7s ease-in-out infinite}}@keyframes wob{0%,85%,100%{transform:rotate(-2deg)}90%{transform:rotate(-2deg) scale(1.07)}}@keyframes wob2{0%,85%,100%{transform:rotate(2deg)}90%{transform:rotate(2deg) scale(1.07)}}@media (max-width:420px){.stk{padding:11px 10px;gap:8px}.stk b{font-size:15.5px}.stk svg{width:26px;height:26px}}.shopb{display:block;width:fit-content;margin:12px auto 0;padding:8px 16px;border-radius:999px;background:#232F3E;color:#fff;font-weight:700;font-size:15px;text-decoration:none;border-bottom:3px solid #FF9900}.fms{display:block;margin-top:10px;font-weight:700;font-size:14px;color:#0067d6}
.brands{margin:18px 0;padding:16px;border-radius:20px;background:linear-gradient(135deg,#FFF0F5,#FFF7E0);border:2px solid #F7B6C8}.brands h2{margin:0 0 4px;color:#8E0B16}.btg{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin-top:10px}@media (max-width:420px){.bt span{font-size:13px;padding:4px 9px}.bt b{font-size:16px}}@media (min-width:760px){.btg{grid-template-columns:repeat(4,1fr)}}.bt{position:relative;display:flex;flex-direction:column;align-items:center;gap:2px;padding:14px 8px;border-radius:16px;background:#fff;text-decoration:none;color:var(--ink);box-shadow:0 3px 0 rgba(193,18,31,.18);border:2px solid #fff;transition:transform .15s,border-color .15s}.bt:hover,.bt:focus{transform:translateY(-3px);border-color:var(--red)}.bt i{font-style:normal;font-size:34px;line-height:1}.bt b{font-size:18px;text-align:center}.bt span{white-space:nowrap;margin-top:6px;font-size:14px;font-weight:700;color:#fff;background:var(--red);border-radius:999px;padding:4px 12px}.bt::after{content:'OFFRES';position:absolute;top:-8px;right:4px;background:#FFC72C;color:#8E0B16;font-size:11px;font-weight:800;padding:2px 7px;border-radius:999px;transform:rotate(8deg)}
.px{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 10px;margin:2px 0 6px}.px s{color:#8a8a8a;font-size:16px}.px b{color:#0F7A3D;font-size:24px;font-weight:800}.px span{background:#FFC72C;color:#8E0B16;font-weight:800;border-radius:8px;padding:1px 8px;font-size:15px}.px small{flex-basis:100%;color:var(--muted);font-size:13px}
[hidden]{display:none!important}
.go{display:inline-block;text-decoration:none;font-weight:700;background:var(--red);color:#fff;padding:9px 16px;border-radius:10px}@media (max-width:600px){.go{display:block;text-align:center;font-size:18px;padding:14px 16px;margin-top:6px;box-shadow:0 2px 0 rgba(0,0,0,.18)}}
h2{font-family:Anton,Impact,sans-serif;font-weight:400;font-size:28px;color:var(--red);margin:28px 0 8px}
.more{display:flex;flex-wrap:wrap;gap:8px}.more a{text-decoration:none;font-weight:700;padding:8px 14px;border-radius:999px;background:#FFF3D1;color:var(--deep)}
.gang{background:var(--yel);color:#4A0610;border-radius:18px;padding:18px;margin:28px 0}.gang h2{color:#4A0610;margin-top:0}
.gang .cta .btn{background:#fff}
footer{margin:30px 0 40px;font-size:15px;color:var(--muted)}footer a{margin-right:12px;display:inline-block}
.empty{padding:20px 0;color:var(--muted)}

body.hw{--paper:#140A1F;--ink:#F4ECFF;--muted:#CDBBE6;--line:#3B2356;--red:#FF7518;--deep:#3B1260;--yel:#FF9A3D;background:#140A1F}
body.hw header{position:relative;overflow:hidden;background:radial-gradient(120% 90% at 50% 0%,#5B1A8C 0%,#2A0F45 55%,#140A1F 100%)}
body.hw h1{color:#FF9A3D;text-shadow:0 0 18px rgba(255,117,24,.55)}
body.hw nav a{color:#FFD9B8;border-color:#FF7518}body.hw nav a[aria-current]{background:#FF7518;color:#1A0A28}
body.hw .tag{background:#FF7518;color:#1A0A28}body.hw .go{background:#FF7518;color:#1A0A28}
body.hw .badges span{background:#3B1260;color:#FFD9B8}body.hw .brand{color:#FF9A3D}body.hw h2{color:#FF9A3D}
body.hw .gang{background:linear-gradient(135deg,#FF7518,#FF9A3D);color:#1A0A28}body.hw .gang h2{color:#1A0A28}
body.hw .more a{background:#3B1260;color:#FFD9B8}body.hw footer{color:#CDBBE6}
.hwcta{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:18px 0 6px;padding:16px 18px;border-radius:18px;text-decoration:none;color:#fff;background:linear-gradient(120deg,#2A0F45 0%,#5B1A8C 55%,#FF7518 130%);border:2px solid #FF7518}.hwcta strong{display:block;font-family:Anton,Impact,sans-serif;font-weight:400;font-size:26px;color:#FF9A3D;line-height:1}.hwcta span{font-weight:700}.hwcta em{font-style:normal;font-size:40px}

.club{background:#FFF7DD;border:2px solid var(--yel);border-radius:18px;padding:18px;margin:18px 0 6px;color:#3A0A10}
.club h2{margin:0 0 4px;color:var(--deep);font-size:28px}.club p{margin:0 0 12px}
.club ul{margin:0 0 12px;padding-left:20px}.club li{margin:2px 0}
.club form{display:flex;flex-wrap:wrap;gap:8px}.club input[type=email]{flex:1 1 220px;min-width:0;font:inherit;padding:11px 14px;border-radius:12px;border:2px solid var(--deep)}
.club button{font:inherit;font-weight:700;padding:11px 18px;border-radius:12px;border:none;background:var(--red);color:#fff;cursor:pointer}
.club .ok{display:flex;gap:8px;align-items:flex-start;font-size:14px;margin-top:8px;width:100%}
.club .soon{font-weight:700;color:var(--deep)}
.social{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:14px}
.social a{display:flex;flex-direction:column;align-items:center;text-align:center;gap:2px;text-decoration:none;font-weight:700;font-size:15px;line-height:1.15;padding:10px 6px;border-radius:14px;background:#fff;border:2px solid var(--deep);color:var(--deep)}
.social a b{font-size:24px}.social a.ms{background:var(--deep);color:#fff}
.small{font-size:13px;color:#6A4A4E;margin-top:8px}
body.hw .club{background:#24123A;border-color:#FF7518;color:#F4ECFF}body.hw .club h2{color:#FF9A3D}body.hw .club .soon{color:#FF9A3D}
body.hw .social a{background:#140A1F;color:#FFD9B8;border-color:#FF7518}body.hw .social a.ms{background:#FF7518;color:#1A0A28}body.hw .small{color:#CDBBE6}
.fl i{position:absolute;font-style:normal;font-size:30px;opacity:.5;animation:fly 9s linear infinite;pointer-events:none}
@keyframes fly{0%,100%{transform:translate(0,20px) rotate(-10deg)}50%{transform:translate(16px,-12px) rotate(10deg)}}
.hwcount{display:inline-block;background:#FF7518;color:#1A0A28;border-radius:14px;padding:6px 14px;font-weight:700;margin-top:10px;transform:rotate(-2deg)}
.hwcount b{font-family:Anton,Impact,sans-serif;font-weight:400;font-size:30px}
.hwgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin:18px 0}@media(min-width:600px){.hwgrid{grid-template-columns:repeat(4,1fr)}}
.hwgrid a{display:flex;flex-direction:column;gap:4px;padding:14px;border-radius:16px;text-decoration:none;color:#fff;background:rgba(255,255,255,.07);border:2px solid rgba(255,154,61,.55);min-height:96px}
.hwgrid a:hover{background:rgba(255,117,24,.18)}.hwgrid b{font-size:32px;line-height:1}.hwgrid span{font-weight:700}.hwgrid small{font-size:14px;color:#E6D6FA}
@media (prefers-reduced-motion:reduce){.fl i{animation:none}}
@media (max-width:420px){.deal{grid-template-columns:70px 1fr}.tag{width:70px;height:70px;font-size:24px}}
/* --- UX nov. 2026 : cellulaire d'abord, puis tablette et ordi. Cartes en grille, carte entière cliquable, Vendredi fou en avant --- */
.wrap{max-width:1120px}
header{padding:10px 0 12px}header h1{font-size:clamp(24px,5.4vw,44px);margin:8px 0 4px;line-height:1.05}header .intro{font-size:16px}
@media (max-width:699px){header .intro,header .upd{display:none}header h1{font-size:23px!important;margin:6px 0 0!important}body{padding-bottom:calc(64px + env(safe-area-inset-bottom))}}
nav{position:sticky;top:0;z-index:30;background:var(--paper);flex-wrap:nowrap;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;margin:0 -18px;padding:8px 18px!important;gap:6px;box-shadow:0 2px 6px rgba(0,0,0,.06)}nav::-webkit-scrollbar{display:none}
nav a{white-space:nowrap;min-height:38px;display:inline-flex;align-items:center}
nav a.vf{background:var(--yel);border-color:var(--yel);color:#7A0A16}nav a.vf[aria-current]{background:var(--red);border-color:var(--red);color:#fff}
@media (min-width:1000px){nav{flex-wrap:wrap;overflow:visible;justify-content:center}}
.vfs{display:flex;align-items:center;gap:12px;margin:12px 0;padding:12px 14px;border-radius:16px;text-decoration:none;color:#fff;background:linear-gradient(120deg,#1A1A1A,#8E0B16 70%,#C1121F);border:2px solid var(--yel);box-shadow:0 4px 14px rgba(142,11,22,.25)}
.vfs>div{flex:1;min-width:0}.vfs strong{display:block;font-family:Anton,Impact,sans-serif;font-weight:400;font-size:clamp(20px,5vw,30px);line-height:1.05;color:var(--yel)}.vfs span{display:block;font-weight:600;font-size:15px;margin-top:2px}
.vfs i{flex:none;font-style:normal;font-weight:700;background:var(--yel);color:#7A0A16;border-radius:999px;padding:9px 14px;font-size:15px;white-space:nowrap}
ul.deals,ol.top5{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;list-style:none;padding:0;margin:10px 0 14px}
@media (min-width:700px){ul.deals,ol.top5{grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}}
@media (min-width:1000px){ul.deals{grid-template-columns:repeat(4,minmax(0,1fr))}ol.top5{grid-template-columns:repeat(5,minmax(0,1fr))}}
ul.deals>.empty{grid-column:1/-1}
.deals .deal,.top5 .deal{position:relative;display:flex;flex-direction:column;gap:8px;padding:10px;border:1px solid var(--line);border-radius:16px;background:#fff;box-shadow:0 1px 4px rgba(0,0,0,.07);transition:transform .15s,box-shadow .15s}
.deals .deal>div:last-child,.top5 .deal>div:last-child{display:flex;flex-direction:column;flex:1;min-width:0}
.deals .deal .pic,.top5 .deal .pic{width:100%;height:auto;aspect-ratio:1/1;border:none;border-radius:12px}
.deals .deal .tag,.top5 .deal .tag{width:100%;height:auto;aspect-ratio:2/1;font-size:34px}
.deal .pic b{font-size:19px;padding:2px 8px;left:6px;top:6px;box-shadow:0 1px 3px rgba(0,0,0,.2)}
.top5 .deal .pic b{left:auto;right:6px}.top5 .deal::before{left:4px;top:4px;width:30px;height:30px;z-index:2}
.deals .deal h3,.top5 .deal h3{font-size:15.5px;line-height:1.25;margin:0 0 4px;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.deals .deal .why{font-size:14px;line-height:1.3;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.deal .badges{margin:0}.deal .badges span{font-size:12px;padding:1px 7px;margin:0 4px 4px 0}.deal .brand{font-size:12px}
.deals .deal .px,.top5 .deal .px{gap:2px 8px;margin:0 0 8px}.deals .deal .px b,.top5 .deal .px b{font-size:22px;line-height:1.1}.deals .deal .px s,.top5 .deal .px s{font-size:14px}.deal .px span{font-size:13px}.deal .px small{font-size:12px}
.deal .cd{font-size:12.5px;padding:2px 8px;margin:0 0 4px;align-self:flex-start}
.deals .deal .go,.top5 .deal .go{display:block;margin-top:auto;text-align:center;padding:11px 6px;font-size:16px;border-radius:12px;box-shadow:0 2px 0 rgba(0,0,0,.18)}
.deals .deal .go::after,.top5 .deal .go::after{content:"";position:absolute;inset:0;border-radius:16px}
@media (hover:hover){.deals .deal:hover,.top5 .deal:hover{transform:translateY(-3px);box-shadow:0 8px 20px rgba(142,11,22,.18)}}
@media (min-width:700px){.deals .deal h3,.top5 .deal h3{font-size:17px}.deals .deal .px b,.top5 .deal .px b{font-size:24px}}
.topbox{padding:12px 10px 4px;margin:14px 0;scroll-margin-top:60px}.topbox h2{font-size:clamp(22px,5.5vw,30px);line-height:1.1}.topsub{font-size:15px}
@media (min-width:700px){.topbox{padding:18px 18px 6px}}
.famh{scroll-margin-top:64px;font-size:20px}.famc{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin:8px -10px;padding:0 10px}.famc::-webkit-scrollbar{display:none}.famc a{white-space:nowrap;padding:8px 12px}
@media (min-width:700px){.famc{flex-wrap:wrap;overflow:visible}}
.bud{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin:10px -18px;padding:0 18px}.bud::-webkit-scrollbar{display:none}.bud button{white-space:nowrap;min-height:40px}
.more a{min-height:40px;display:inline-flex;align-items:center}
.nl{max-width:720px;margin-left:auto;margin-right:auto}.follow,.club,.note,.gang{max-width:720px;margin-left:auto;margin-right:auto}
.tabbar{display:none}
@media (max-width:699px){.tabbar{display:grid;grid-template-columns:repeat(5,1fr);position:fixed;left:0;right:0;bottom:0;z-index:40;background:#fff;border-top:1px solid var(--line);box-shadow:0 -3px 12px rgba(0,0,0,.12);padding:4px 4px calc(4px + env(safe-area-inset-bottom))}
.tabbar a{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px;min-height:52px;text-decoration:none;font-size:12.5px;font-weight:700;color:var(--deep);border-radius:12px}.tabbar a b{font-size:21px;line-height:1}.tabbar a.vf{background:var(--red);color:#fff}}
@media (max-width:480px){.vfs{padding:10px 12px;gap:8px}.vfs strong{font-size:19px}.vfs span{font-size:13.5px}.vfs i{padding:8px 10px;font-size:13.5px}}
@media (min-width:700px){header h1{font-size:34px}header .intro{max-width:none}header .upd{display:none}}
body.hw nav{background:#140A1F}body.hw .deals .deal{background:#1E1030}
/* --- 16 nov. 2026 : « Les rabais qui valent vraiment le clic ». Hero de l'accueil, verdict et économie sur chaque carte --- */
.sig{margin:4px 0 0;font-weight:500;font-size:clamp(16px,4.2vw,20px);line-height:1.3;color:#fff;max-width:36em}.sig b{color:var(--yel)}
header.home{padding:14px 0 16px;background:radial-gradient(120% 120% at 0 0,#E01E2F 0,#C1121F 45%,#8E0B16 100%)}
header.home h1{font-size:clamp(32px,8.6vw,56px)!important;line-height:1!important;margin:8px 0 6px!important;text-wrap:balance}
.hk{display:inline-block;margin:10px 0 0;padding:4px 12px;border-radius:999px;background:#1A1A1A;color:var(--yel);font-weight:700;font-size:14px}
.hb{list-style:none;display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 0;padding:0}.hb li{background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.35);border-radius:999px;padding:4px 11px;font-weight:700;font-size:14.5px}
.hu{margin:8px 0 0;font-size:14px;font-weight:500;opacity:.95}
@media (max-width:699px){.hb{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin-right:-18px;padding-right:18px}.hb::-webkit-scrollbar{display:none}.hb li{white-space:nowrap;font-size:13.5px}.hu{display:none}.hk{font-size:12.5px;margin-top:6px;padding:3px 10px}header.home{padding:8px 0 12px}header.home h1{font-size:clamp(29px,8.4vw,36px)!important;margin:6px 0 4px!important}header.home .sig{font-size:15.5px;line-height:1.28}.hb{margin-top:8px}.hcta{margin:10px 0 0;padding:13px 16px;font-size:19px}header.home~main .vfs{display:none}#top5{margin-top:10px;padding-top:10px}#top5 .topsub{display:none}#top5 h2{margin:0 0 2px}}
header.home{background:#3D0A10!important;padding:0 0 18px!important}header.home .wrap{text-align:center}
header.home .logo{display:block;margin-top:12px}header.home .hk{background:#C1121F;color:#fff;font-size:13px;letter-spacing:.04em;margin:10px 0 0}
header.home h1{color:#FFC21A!important;max-width:16ch;margin:10px auto 6px!important}header.home .sig{margin:0 auto;color:#F6D9DC;font-size:clamp(15px,3.8vw,18px)}header.home .sig b{color:#fff}
header.home .cdg,header.home .hb{justify-content:center}header.home .rq{max-width:640px;margin:14px auto 4px;border:2px solid #FFC21A;text-align:left}
.mq{background:linear-gradient(90deg,#8f0f1c,#C1121F,#8f0f1c);color:#FFE27A;border-top:2px solid #FFC300;border-bottom:2px solid #FFC300;font-weight:700;font-size:13.5px;overflow:hidden;white-space:nowrap;padding:7px 0}.mqt{display:inline-block;animation:mqa 38s linear infinite}.mqt span{margin:0 26px}@keyframes mqa{to{transform:translateX(-50%)}}
@media(prefers-reduced-motion:reduce){.mqt{animation:none}}
.hst{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));max-width:640px;margin:14px auto 0;background:#FFF7E8;border-radius:12px;overflow:hidden}.hst div{padding:10px 4px;border-right:1px solid #E8D9BE}.hst div:last-child{border:0}
.hst b{display:block;font-size:clamp(17px,4.6vw,22px);color:#C1121F}.hst b.g{color:#0F7A3D}.hst span{font-size:12px;color:#444}
.hok{margin:10px 0 0;font-size:14px;color:#F6D9DC}header.home .hu2{max-width:640px;margin:12px auto 0;background:rgba(255,194,26,.14);border-radius:10px;padding:8px 12px}
.cdw{margin:12px 0 2px}.cdl{margin:0 0 6px;font-weight:700;font-size:15px;color:#FFD23F;text-transform:uppercase;letter-spacing:.04em}
.cdg{display:flex;gap:8px;justify-content:center}.cdg div{background:#fff;color:#C1121F;border-radius:10px;padding:6px 0;min-width:62px;text-align:center}.cdg b{display:block;font-size:26px;line-height:1.1;font-variant-numeric:tabular-nums}.cdg span{font-size:11.5px;color:#5C5C5C;font-weight:500}
.cdn{margin:6px 0 0;font-size:13.5px;opacity:.92}.hu2{margin:10px 0 0;font-size:15px;color:#fff}.hu2 b{color:#FFD23F}
.hcta2{display:inline-block;margin:10px 0 0;color:#fff;font-weight:700;font-size:16px;text-decoration:underline;text-underline-offset:3px}
.hcta{display:inline-block;margin:12px 0 2px;padding:12px 22px;border-radius:999px;background:var(--yel);color:#7A0A16;font-weight:700;font-size:18px;text-decoration:none;box-shadow:0 3px 0 rgba(0,0,0,.22)}
@media (max-width:699px){.hcta{display:block;text-align:center}}
.deal .badges span.v{background:#FFF3D1;color:var(--deep);font-size:12.5px}
.deal .badges span.v.hot{background:var(--red);color:#fff}.deal .badges span.v.rec{background:#1A1A1A;color:var(--yel)}
.deal .px em{flex-basis:100%;font-style:normal;font-weight:700;font-size:13.5px;color:#0F7A3D}
.tri{max-width:880px;margin:18px auto;padding:16px;border-radius:20px;background:#FFF8E1;border:2px solid var(--yel)}
.tri h2{margin:0 0 4px;font-size:clamp(22px,5.5vw,30px);line-height:1.1}.tri .trs{margin:0 0 10px;font-size:16px}
.tri ul{list-style:none;margin:0;padding:0;display:grid;gap:8px}@media (min-width:700px){.tri ul{grid-template-columns:repeat(3,1fr)}}
.tri li{background:#fff;border-radius:14px;padding:12px}.tri li b{display:block;color:var(--deep);font-size:18px}.tri li span{font-size:15px;color:var(--muted)}
.tri .trl{margin:10px 0 0;font-size:15px;font-weight:700}.tri .trl a{color:var(--deep)}
.sigf{font-weight:700;color:var(--deep)}
/* --- 18 nov. 2026 : palette B2 choisie par Alex (rouge franc + crème). Jaune = action, rouge = marque et urgence, vert = économie, crème = calme --- */
body{background:#FFF7E8}
header.home{background:#C1121F}header.home h1{color:#fff}header.home h1 .hl{color:#FFD23F;font-weight:400}
.hk{background:#FFD23F;color:#5A0A10}
.hst span{font-size:13.5px;color:#333}.rq .rq-ch span{font-size:15px;color:#444}.rq .rq-ch.mk span{color:#C1121F}.rq .rq-ch button{font-size:16px;padding:7px 13px}.xs span{font-size:14px}header.home .sig{font-size:clamp(16px,4vw,19px);color:#fff}
.hb li{background:none;border:0;padding:0 10px 0 0;font-weight:600;opacity:.95}
nav{background:#fff;border-bottom:1px solid #F1E3C8}
nav a{background:#FFF7E8;border:1px solid #F1DCB4;color:#5A0A10}
nav a[aria-current]{background:var(--red);border-color:var(--red);color:#fff}
nav a.vf{background:#FFC21A;border-color:#FFC21A;color:#2A0508}
.go,.deals .deal .go,.top5 .deal .go{background:#FFC21A;color:#2A0508}
.vfs{background:#3D0A10;border:0;box-shadow:0 4px 14px rgba(61,10,16,.25)}.vfs strong{color:#FFD23F}.vfs i{background:#FFC21A;color:#2A0508}
.topbox{background:transparent;border:0}
.deals .deal,.top5 .deal{border-color:#F1E3C8}
.deal:has(.pic b) .px span{display:none}
.deal .px em{color:#146C34}
.deal .badges span.v{background:#FFF7E8;color:#5A0A10}.deal .badges span.v.hot{background:#FFD23F;color:#5A0A10}
.tabbar{border-top-color:#F1E3C8}
.spamn{max-width:460px;margin:12px auto 4px;padding:10px 12px;border-radius:12px;background:#FFF7E8;color:#2A0508;font-size:15px;line-height:1.35;text-align:left}.spamn b{color:#8E0B16}
.spams{max-width:620px;margin:18px auto;padding:16px 18px;border-radius:16px;background:#fff;border:2px solid #FFC21A}.spams h2{margin:0 0 8px;font-size:22px;color:#8E0B16}.spams ol{margin:0;padding-left:22px}.spams li{margin:6px 0}
body.hw nav a{background:transparent}
"""

BOLT = '<svg width="16" height="26" viewBox="0 0 100 160" aria-hidden="true"><path d="M62 0 L8 92 L44 92 L28 160 L94 58 L58 58 L78 0 Z" fill="#FFC72C"/></svg>'

RECHERCHE = """<section class="rq" id="recherche" aria-label="Chercher un deal">
<p class="rq-t">🔎 <b>Le chercheur de rabais</b><span id="rq-n"></span></p>
<form id="rq-f" role="search" autocomplete="off" action="/" method="get"><input id="rq-q" name="q" type="search" placeholder="Ex. : casque Sony, LEGO sous 50 $, cadeau pour elle" aria-label="Chercher un produit, une marque ou un cadeau" enterkeyhint="search"><button type="submit">Trouve-moi un deal</button></form>
<div class="rq-ch mk"><span>Grandes marques :</span><span id="rq-mk"></span></div>
<div class="rq-ch"><span>En un clic :</span><button type="button" data-q="ça vaut le clic">🔥 Ça vaut le clic</button><button type="button" data-q="cadeau pour lui">🎁 Pour lui</button><button type="button" data-q="cadeau pour elle">🎁 Pour elle</button><button type="button" data-q="pour enfants">🧸 Enfants</button><button type="button" data-q="sous 50 $">💸 Sous 50 $</button><button type="button" data-q="aspirateur">Aspirateur</button><button type="button" data-q="casque">Casque</button><button type="button" data-q="friteuse">Friteuse à air</button><button type="button" data-q="café">Café</button><button type="button" data-q="brosse à dents">Brosse à dents</button></div>
<div id="rq-r" hidden><p id="rq-m"></p><ul id="rq-l" class="deals"></ul><button type="button" id="rq-more" hidden></button><a id="rq-b" class="rq-go" href="#" target="_blank" rel="sponsored nofollow noopener"></a><a id="rq-t" class="rq-all" href="#" target="_blank" rel="sponsored nofollow noopener"></a></div>
</section>
<style>.rq{margin:14px 0 4px;padding:14px;border-radius:20px;background:#fff;color:#1A1A1A;box-shadow:0 14px 34px rgba(80,0,8,.38);border:0}
.rq-t{margin:0 0 8px;font-size:17px}.rq-t b{color:#C1121F}#rq-n{display:block;font-size:14.5px;font-weight:700;color:#0F7A3D}
#rq-f{display:flex;gap:8px}#rq-q{flex:1;min-width:0;padding:15px 14px;font:inherit;font-size:17px;border:1px solid #D9D3CB;border-radius:14px;background:#fff}
#rq-q:focus{outline:3px solid #FFC72C;outline-offset:1px;border-color:#C1121F}
#rq-f button{flex:none;padding:14px 16px;font:inherit;font-size:17px;font-weight:700;color:#2A0508;background:#FFC21A;border:0;border-radius:14px;cursor:pointer;box-shadow:0 3px 0 rgba(0,0,0,.25)}
.rq-ch{display:flex;gap:6px;margin-top:10px;overflow-x:auto;scrollbar-width:none;align-items:center}.rq-ch::-webkit-scrollbar{display:none}.rq-ch span{flex:none;font-size:14px;font-weight:700;color:#5C5C5C}
.rq-ch button{flex:none;white-space:nowrap;font:inherit;font-size:15px;font-weight:700;padding:6px 12px;border-radius:999px;border:1px solid #F1DCB4;background:#FFF7E8;color:#5A0A10;cursor:pointer}
#rq-r{margin-top:12px;text-align:center}#rq-m{margin:0 0 10px;font-weight:700;font-size:18px}#rq-l{text-align:left;margin-bottom:12px}
.rq-go{display:block;padding:15px;font-size:18px;font-weight:700;color:#2A0508;background:#FFC21A;border-radius:14px;text-decoration:none}.rq-all{display:inline-block;margin-top:10px;font-size:15px;color:#5C5C5C}
@media (max-width:699px){#rq-f{flex-wrap:wrap}#rq-q{flex-basis:100%}#rq-f button{width:100%;padding:14px;font-size:18px}.rq{margin-top:10px;padding:12px}}.rq-ch button small{font-weight:500;color:#8a6a4a;margin-left:2px}.rq-ch.mk span{color:#C1121F}#rq-more{display:block;width:100%;margin:0 0 12px;padding:13px;font:inherit;font-size:16px;font-weight:700;border-radius:14px;border:2px solid #C1121F;background:#fff;color:#C1121F;cursor:pointer}</style>
<script src="/recherche.js?v=RQV" defer></script>
"""

FOUILLE = """<p class="fx">Tous les rabais vérifiés du site sont ici : <b><span id="ftot">…</span> produits</b>. Tape un mot (« Dyson », « pantoufles », « LEGO sous 30 »), choisis un rayon ou un prix, et trie comme tu veux. Ça va vite, promis.</p>
<form id="ff" role="search" autocomplete="off"><input id="fq" type="search" placeholder="Ex. : casque, Barbie, cadeau pour elle sous 50" aria-label="Chercher un rabais" enterkeyhint="search"><select id="ft" aria-label="Trier"><option value="best">Meilleurs deals d'abord</option><option value="pct">Plus gros %</option><option value="eco">Plus grosse économie $</option><option value="bas">Prix : du plus bas</option><option value="haut">Prix : du plus haut</option></select></form>
<div class="fch" id="fc"><button type="button" class="on" data-v="">Tout</button><button type="button" data-v="beaute">💄 Beauté</button><button type="button" data-v="maison">🏠 Maison</button><button type="button" data-v="tech">🎧 Tech</button><button type="button" data-v="gaming">🎮 Gaming</button><button type="button" data-v="enfants">🧸 Enfants et jouets</button><button type="button" data-v="femme">👩 Femme</button><button type="button" data-v="homme">👨 Homme</button><button type="button" data-v="animaux">🐶 Animaux</button><button type="button" data-v="plein-air">🏕️ Plein air</button></div>
<div class="fch" id="fm"><button type="button" class="on" data-v="0">Tous les prix</button><button type="button" data-v="25">Sous 25 $</button><button type="button" data-v="50">Sous 50 $</button><button type="button" data-v="100">Sous 100 $</button><button type="button" data-v="200">Sous 200 $</button><label class="fhh"><input type="checkbox" id="fh"> 🔥 Ça vaut le clic seulement</label></div>
<p id="fn" class="fn" aria-live="polite">Chargement des rabais…</p><ul id="fl" class="fl"></ul><button type="button" id="fp" class="fpb" hidden></button>
<p class="fx">Les prix viennent d'Amazon et peuvent changer à tout moment. Chaque carte dit quand le prix a été observé.</p>
<style>.fx{font-size:16px;line-height:1.45}#ff{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0 8px;position:sticky;top:52px;z-index:5;background:#FFF7E8;padding:8px 0}
#fq{flex:1 1 260px;min-width:0;padding:15px 14px;font:inherit;font-size:17px;border:2px solid #C1121F;border-radius:14px;background:#fff}#fq:focus{outline:3px solid #FFC21A}
#ft{flex:0 1 auto;padding:12px;font:inherit;font-size:15px;border:1px solid #D9D3CB;border-radius:12px;background:#fff}
.fch{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;margin:6px 0;align-items:center}.fch::-webkit-scrollbar{display:none}
.fch button,.fhh{flex:none;white-space:nowrap;font:inherit;font-size:15px;font-weight:700;padding:7px 12px;border-radius:999px;border:1px solid #F1DCB4;background:#fff;color:#5A0A10;cursor:pointer}
.fch button.on{background:#C1121F;color:#fff;border-color:#C1121F}.fhh input{margin-right:4px}
.fn{font-weight:700;font-size:18px;margin:12px 0 8px;color:#0F7A3D}
.fl{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}@media(min-width:700px){.fl{grid-template-columns:repeat(3,1fr)}}@media(min-width:1000px){.fl{grid-template-columns:repeat(4,1fr)}}
.fl li a{display:flex;flex-direction:column;height:100%;background:#fff;border-radius:16px;padding:10px;color:#1A1A1A;text-decoration:none;box-shadow:0 2px 8px rgba(0,0,0,.08)}
.fi{position:relative;aspect-ratio:1;display:flex;align-items:center;justify-content:center;background:#fff;border-radius:12px;overflow:hidden}.fi img{max-width:100%;max-height:100%;object-fit:contain}.fi span{font-size:44px}
.fi b{position:absolute;top:6px;left:6px;background:#C1121F;color:#fff;border-radius:999px;padding:3px 8px;font-size:14px}
.fl h3{font-size:15px;line-height:1.25;margin:8px 0 4px;font-weight:700}.fpx{margin:0}.fpx strong{color:#C1121F;font-size:20px}.fpx s{color:#6B6560;font-size:14px}
.fe{margin:2px 0;color:#0F7A3D;font-weight:700;font-size:14px}.fv{margin:2px 0;font-size:13.5px;font-weight:700}.fd{margin:2px 0 8px;font-size:12.5px;color:#6B6560}
.fb{margin-top:auto;display:block;text-align:center;background:#FFC21A;color:#2A0508;font-weight:700;border-radius:12px;padding:10px}.fz{grid-column:1/-1;padding:18px;background:#fff;border-radius:14px}
.fpb{display:block;width:100%;margin:14px 0;padding:14px;font:inherit;font-size:17px;font-weight:700;border-radius:14px;border:2px solid #C1121F;background:#fff;color:#C1121F;cursor:pointer}</style>
<script src="/fouille.js?v=FQV" defer></script>
"""

def store_html(b):
    off = "/deals" in STORES[b]
    return (f'<li class="deal shop"><div class="tag" aria-hidden="true">🏷️<small>boutique</small></div><div><p class="badges"><span>Boutique officielle</span></p>'
            f'<p class="brand">{e(b)}</p><h3>{"Tous les rabais " + e(b) + " en ce moment" if off else "Toute la collection " + e(b) + " sur Amazon.ca"}</h3>'
            f'<a class="go" href="{e(STORES[b])}" target="_blank" rel="sponsored nofollow noopener">{"Voir les rabais " + e(b) if off else "Voir la boutique " + e(b)}</a></div></li>')

def mix(items, brands, every=3):
    out, bi = [], 0
    for i, d in enumerate(items, 1):
        out.append(deal_html(d))
        if i % every == 0 and bi < len(brands):
            out.append(store_html(brands[bi])); bi += 1
    out += [store_html(b) for b in brands[bi:]]
    return "".join(out)

_MO = ["janv.","févr.","mars","avr.","mai","juin","juil.","août","sept.","oct.","nov.","déc."]
def _jour(iso):
    try: t = datetime.date.fromisoformat(iso); return f"{'1er' if t.day == 1 else t.day} {_MO[t.month-1]}"
    except Exception: return "récemment"
def _money(v): return f"{v:,.2f} $".replace(",", " ").replace(".", ",")
def _old_price(price, pct):
    """Prix d'avant recalculé depuis le prix et le % affichés par Amazon, arrondi au prix rond le plus proche (x,99 ou x,95)."""
    raw = price / (1 - pct / 100)
    for c in (0.99, 0.95, 0.98, 0.00):
        cand = int(raw) + c if c else round(raw)
        for k in (cand, cand - 1, cand + 1):
            if k > price and abs(k - raw) <= max(0.35, raw * 0.006): return round(k, 2)
    return round(raw, 2)

def _recent(iso, days=3):
    try: return (datetime.date.today() - datetime.date.fromisoformat(iso)).days <= days
    except Exception: return False

def deal_html(d):
    if d.get("live") and not _recent(d.get("added")):
        # prix vu il y a plus de 3 jours : on l'affiche avec sa date (transparence), sans la mention « plus bas » qui peut ne plus être vraie
        d = {**d, "flag": "", "vieux": True}
    pct = d.get("amzPct") or d.get("pct")
    if d.get("live") and pct:
        tag = f'<div class="tag">-{pct}%<small>{"le " + _jour(d.get("added")) if d.get("vieux") else "sur Amazon"}</small></div>'
    else:
        tag = f'<div class="tag" aria-hidden="true">{ICON.get(d["cat"],"⭐")}</div>'
    if not d.get("img") and d.get("asin") in PHOTOS_OK:  # photo vérifiée à l'oeil
        d = {**d, "img": f'/img/p/{d["asin"]}.jpg'}
    elif not d.get("img") and (VERIF.get(d.get("asin")) or {}).get("img_url"):  # photo du produit fournie par Keepa
        d = {**d, "img": VERIF[d["asin"]]["img_url"]}
    if d.get("img"):
        lbl = f'<b>-{pct}%</b>' if d.get("live") and pct else ""
        tag = f'<div class="pic"><img src="{e(d["img"])}" alt="" loading="lazy" width="84" height="84">{lbl}</div>'
    badges = []
    if d.get("live") and d.get("flag"): badges.append(d["flag"])
    if d.get("badge") == "gift": badges.append("Idée cadeau")
    if d.get("badge") == "local": badges.append("⚜️ Marque d'ici")
    if d.get("badge") == "canada": badges.append("🍁 Marque canadienne")
    b = f'<p class="badges">{"".join(f"<span>{e(x)}</span>" for x in badges)}</p>' if badges else ""
    why = f'<p class="why">{e(d["why"])}</p>' if d.get("why") else ""
    prix = ""
    if d.get("live") and pct and d.get("price"):
        avant = _money(d["was"]) if d.get("was") else "env. " + f'{round(d["price"] / (1 - pct / 100)):,} $'.replace(",", " ")
        prix = (f'<p class="px"><s>{avant}</s> <b>{_money(d["price"])}</b>'
                f'<span>-{pct} %</span><small>prix vérifié le {_jour(d.get("added"))}</small></p>')
    why = prix + why
    until = f' data-until="{d["until"]}"' if d.get("until") else ""
    if d.get("price"): until += f' data-price="{d["price"]}"'
    return (f'<li class="deal"{until}>{tag}<div>{b}<p class="brand">{e(d["brand"])}</p><h3>{e(d["name"])}</h3>{why}'
            f'<a class="go" href="{e(link(d))}" target="_blank" rel="sponsored nofollow noopener">{"Voir le deal 👉" if prix else "Voir le prix actuel 👉"}</a></div></li>')

IG = "https://www.instagram.com/rabaisflashqc/"
TT = "https://www.tiktok.com/@rabais.flash.qc"
SHOP = "https://www.amazon.ca/shop/coupdecoeurqc"
SPAM_NOTE = ('<p class="spamn"><b>📥 Important après ton inscription :</b> notre premier courriel arrive souvent dans tes <b>pourriels (spams)</b> ou dans l\'onglet Promotions. '
             'Va le chercher et clique <b>« Ce n\'est pas un spam »</b>. Sans ça, les courriels suivants risquent de ne jamais apparaître dans ta boîte de réception.</p>')
SPAM_STEPS = ('<div class="spams"><h2>Pour recevoir nos courriels, 3 étapes</h2><ol>'
              '<li><b>Inscris-toi</b> avec le bouton ci-dessus.</li>'
              '<li><b>Va voir dans tes pourriels (spams)</b>, et sur Gmail dans l\'onglet Promotions aussi. Notre premier courriel atterrit presque toujours là.</li>'
              '<li><b>Ouvre-le et clique « Ce n\'est pas un spam »</b> (ou glisse-le dans ta boîte principale), puis ajoute-nous à tes contacts. C\'est ce qui permet aux courriels suivants d\'arriver au bon endroit.</li>'
              '</ol></div>')

def inscr():
    """Encadré vendeur en haut de chaque page : inscription aux deals par courriel (formulaire Google d'Alex)."""
    return ('<section class="nl" aria-label="Reçois les deals par courriel"><p class="nlk">📬 GRATUIT · 1 à 2 courriels par jour</p>'
            '<p class="nlh">Les rabais qui valent le clic,<br>direct dans ta boîte courriel</p>'
            '<p class="nls">On fouille des milliers de rabais chaque jour. Toi, tu reçois juste ceux qui passent notre tri : <b>vrais prix, gros %, marques connues.</b></p>'
            '<ul><li>⚡ Les offres éclair <b>avant qu\'elles disparaissent</b></li><li>🎄 Les <b>rabais de Noël</b> en primeur</li><li>🎁 Des idées cadeaux pour toute la famille</li></ul>'
            f'<a class="nlb" href="{FORM}" target="_blank" rel="noopener">Je m\'inscris gratuitement 👉</a>' + SPAM_NOTE +
            '<p class="nlp">Ton courriel sert seulement à t\'envoyer nos aubaines. Zéro pourriel. Tu peux te désabonner en tout temps.</p></section>')

def clubbar():
    return ('<section class="follow" aria-label="Suis Rabais Flash QC"><p class="fh">🔥 Les offres éclair partent en quelques heures</p>'
            '<p class="fs">Abonne-toi et sois le premier averti. C\'est gratuit, et ça te fait économiser pour vrai.</p><div class="fbtn">'
            f'<a class="stk fb" href="{FB}" target="_blank" rel="noopener"><svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><path fill="#fff" d="M14 8h3V4h-3c-2.8 0-4.5 1.8-4.5 4.6V11H7v4h2.5v9h4v-9h3l.5-4h-3.5V9c0-.6.4-1 1-1z"/></svg><span><b>J\'aime la page</b><small>sur Facebook</small></span></a>'
            f'<a class="stk ig" href="{IG}" target="_blank" rel="noopener"><svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="#fff" stroke-width="2.2"/><circle cx="12" cy="12" r="4.2" fill="none" stroke="#fff" stroke-width="2.2"/><circle cx="17.4" cy="6.6" r="1.4" fill="#fff"/></svg><span><b>Suis-nous</b><small>@rabaisflashqc</small></span></a>'
            f'<a class="stk tt" href="{TT}" target="_blank" rel="noopener"><svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><path fill="#fff" d="M16.6 3c.4 2.2 1.8 3.7 4 3.9v3.2c-1.5.1-2.8-.4-4-1.2v6.3c0 3.2-2.4 5.8-5.6 5.8S5.4 18.4 5.4 15.2s2.6-5.8 5.8-5.8c.3 0 .6 0 .9.1v3.3a2.6 2.6 0 0 0-.9-.2 2.6 2.6 0 1 0 2.6 2.6V3h2.8z"/></svg><span><b>Suis-nous</b><small>sur TikTok</small></span></a>'
            f'</div>'
            f'<a class="fms" href="{MS}" target="_blank" rel="noopener">💬 ou reçois les alertes sur Messenger</a></section>')

def season_banner(t=None):
    t = t or datetime.date.today(); m, d = t.month, t.day
    if m in (10, 11):
        a = ("/idees-cadeaux/", "NOËL APPROCHE", "Nos guides cadeaux par personne et par budget", "🎁")
    elif m == 12 and d <= 23:
        a = ("/idees-cadeaux/", "CADEAUX DE DERNIÈRE MINUTE", "Vérifie la date de livraison sur Amazon", "🎁")
    else:
        return ""
    return f'<a class="seas" href="{a[0]}"><div><strong>{a[1]}</strong><span>{a[2]}</span></div><em aria-hidden="true">{a[3]}</em></a>'

def xmas_strip():
    """Rappel de livraison sans date limite fixe."""
    t = datetime.date.today()
    if not ((t.month == 11 and t.day >= 28) or (t.month == 12 and t.day <= 24)): return ""
    h = "🎄 CADEAUX DE NOËL"
    sub = "Vérifie la date de livraison à ton adresse sur Amazon avant de commander."
    art = ('<svg class="xs-art" viewBox="0 0 120 40" width="120" height="40" aria-hidden="true"><polygon points="14,6 4,24 24,24" fill="#1b7a3a"/><polygon points="14,14 2,34 26,34" fill="#15692f"/><rect x="12" y="34" width="4" height="5" fill="#6b3d1a"/><circle cx="14" cy="5" r="2.5" fill="#FFC300"/>'
           '<path d="M44 30h30c4 0 6-3 6-6" fill="none" stroke="#FFC300" stroke-width="3" stroke-linecap="round"/><rect x="50" y="18" width="20" height="10" rx="3" fill="#C1121F"/><path d="M44 36h40" stroke="#FFC300" stroke-width="2.5" stroke-linecap="round"/>'
           '<rect x="92" y="22" width="14" height="14" fill="#C1121F"/><rect x="98" y="22" width="2.5" height="14" fill="#FFC300"/><rect x="92" y="28" width="14" height="2.5" fill="#FFC300"/><rect x="104" y="12" width="12" height="12" fill="#1b7a3a"/><rect x="109" y="12" width="2.5" height="12" fill="#fff"/></svg>')
    return (f'<a class="xs" href="/idees-cadeaux/">{art}<div><strong>{h}</strong><span>{sub}</span></div><i>Voir les cadeaux →</i></a>'
            '<style>.xs{display:flex;align-items:center;gap:12px;padding:10px 14px;background:linear-gradient(90deg,#8f0f1c,#C1121F);color:#fff;text-decoration:none;border-bottom:3px solid #FFC300}.xs strong{display:block;font-size:15px;letter-spacing:.2px}.xs span{display:block;font-size:12.5px;opacity:.95;margin-top:2px}.xs i{margin-left:auto;font-style:normal;font-weight:700;color:#FFC300;white-space:nowrap}.xs-art{flex:none}@media (max-width:699px){.xs{flex-wrap:wrap}.xs i{margin-left:0}.xs-art{display:none}}</style>')

def vf_strip():
    """Bandeau Vendredi fou en haut de chaque page (demande d'Alex du 12 nov.) : vrai compte à rebours vers le 27 nov. 2026, lien vers /vendredi-fou/."""
    t = datetime.date.today()
    if not ((t.month == 11) or (t.month == 12 and t.day <= 2)): return ""
    n = len(prevf_list())
    sub = f"{n} deals à prix de Vendredi fou déjà là, triés pour toi" if n else "Les meilleurs rabais de l'année, triés pour toi"
    return ('<a class="vfs" href="/vendredi-fou/"><div><strong id="vfs">🔥 VENDREDI FOU : 27 NOVEMBRE</strong>'
            f'<span>{sub}</span></div><i>Voir les offres →</i></a>'
            '<script>(function(){var el=document.getElementById("vfs"),t=Date.parse("2026-11-27T05:00:00Z"),f=Date.parse("2026-12-01T05:00:00Z");var ms=t-Date.now();'
            'if(Date.now()>=f)return;if(ms<=0){el.textContent="🔥 C\'EST LE VENDREDI FOU!";return}var d=Math.ceil(ms/864e5);'
            'el.textContent=d>1?"🔥 VENDREDI FOU DANS "+d+" JOURS":"🔥 VENDREDI FOU : C\'EST DEMAIN!"})();</script>')

def gift_chips():
    lab = {"pour-elle": "👩 Elle", "pour-lui": "👨 Lui", "ado": "🎮 Ado", "enfants": "🧸 Enfants", "moins-de-25": "💵 Moins de 25 $", "moins-de-50": "💰 Moins de 50 $", "de-50-a-150": "🎁 50 à 150 $", "gros-cadeaux": "⭐ 150 $ et plus"}
    return '<p class="chiph">🎁 Je cherche un cadeau pour…</p><p class="more">' + "".join(f'<a href="/idees-cadeaux/{k}/">{v}</a>' for k, v in lab.items()) + '</p>'

# Barème officiel des Associés Amazon.ca (page « Calendrier des commissions standard », vérifié le 2026-10-12) :
# Luxe 10 %, animaux 9 %, bagages et bijoux 7 %, accueil / beauté / chaussures / vêtements / plein air 6 %,
# électroménagers / bébé / bureau 5 %, cuisine et articles ménagers / électronique / montres 4 %,
# jeux et jouets / santé et soins personnels 3 %, ordinateurs et consoles 1 %, autres 2 %.
RATES = {"animaux": 0.09, "beaute": 0.06, "femme": 0.06, "homme": 0.06, "maison": 0.05, "tech": 0.04,
         "jouets": 0.03, "gaming": 0.02, "enfants": 0.04, "plein-air": 0.06, "halloween": 0.04}

def rate(d):
    """Taux de commission Amazon.ca estimé selon la catégorie du site (maison = moyenne accueil 6 % et cuisine 4 %)."""
    if d["cat"] == "epicerie" or d.get("brand") in ("Yupik", "Coach"): return 0.0
    if d["cat"] == "beaute" and d.get("tier") == "luxe": return 0.10
    if d.get("rate") is not None: return d["rate"]
    return RATES.get(d["cat"], 0.02)

def gain(d):
    """Commission estimée par vente : prix x taux. Sert à départager, jamais à gonfler un rabais."""
    return (d.get("price") or 0) * rate(d)

def _regular(d):
    return (d.get("price") or 0) / (1 - d["pct"] / 100) if d.get("pct") and d["pct"] < 100 else 0

def savings(d):
    """Économie en dollars calculée à partir du prix affiché et du rabais affiché."""
    return round(_regular(d) - (d.get("price") or 0))

def _num(pat, t):
    m = re.search(pat, t or "")
    return int(re.sub(r"\D", "", m.group(1))) if m else 0

def _bought(x): return _num(r"[Pp]lus de ([\d\s ]+?)\s*achet", x.get("why"))
def _reviews(x): return _num(r"\(([\d\s ]+) avis\)", x.get("why"))

def top5():
    fp = fresh_strip(30)
    if fp:
        TOP_ASINS.clear(); TOP_ASINS.update(x["asin"] for x in fp)
        n = len(fp)
        cards = "".join(rfd_card(x, "🧸 Jouet à la mode" if x.get("_voie") == "j" else "💄 Beauté" if x.get("_voie") == "e" else "⭐ Gros rabais" if x.get("_voie") == "c" else ("🔥 Petit prix" if x["price"] <= 30 else "⭐ Grande marque")) for x in fp)
        dup = cards.replace('<li class="deal', '<li aria-hidden="true" class="deal').replace('<a ', '<a tabindex="-1" ')
        return [], (f'<section class="topbox" id="top5" aria-label="Les gros rabais du moment"><h2>🔥 Les gros rabais du moment</h2>'
                    f'<p class="topsub">{n} offres vérifiées aujourd\'hui, jouets à la mode, grandes marques à plus de 150 $ et petits prix. Ça défile tout seul, touche une carte pour l\'arrêter. Ça change souvent!</p>'
                    f'<div class="stripw"><ol class="top5 strip" id="strip" aria-label="Offres du moment">{cards}{dup}</ol></div>'
                    '<div class="share">📣 Partage les rabais : '
                    '<a href="https://www.facebook.com/sharer/sharer.php?u=https%3A%2F%2Frabaisflashqc.ca%2F" target="_blank" rel="noopener">Facebook</a>'
                    '<a href="https://wa.me/?text=Les%20meilleurs%20rabais%20du%20jour%20%F0%9F%91%89%20https%3A%2F%2Frabaisflashqc.ca%2F" target="_blank" rel="noopener">WhatsApp</a>'
                    '<button type="button" onclick="navigator.clipboard&&navigator.clipboard.writeText(\'https://rabaisflashqc.ca/\');this.textContent=\'Lien copié ✓\'">Copier le lien</button></div></section>')
    return _top5_catalogue()

def _top5_catalogue():
    """Top 5 stratégique, recalculé à chaque mise à jour :
    3 produits de VOLUME (petit prix, beaucoup d'acheteurs : faciles à vendre, déposent le cookie)
    + 2 produits à FORTE COMMISSION (commission estimée la plus élevée, rabais réel, bien notés).
    Une carte `top` posée à la main dans data.json garde la priorité."""
    live = [x for x in DEALS if x.get("live") and x.get("pct") and x.get("why") and x.get("price")
            and x["cat"] not in ("halloween", "epicerie") and x["pct"] >= 15 and x["price"] < 1500]
    def pick(pool, n, key, cats):
        out = []
        for x in sorted(pool, key=key):
            if x["cat"] in cats: continue
            out.append(x); cats.add(x["cat"])
            if len(out) == n: break
        return out
    # Rotation : à chaque mise à jour (matin, après-midi, soir), on change les vedettes pour l'effet de nouveauté.
    # Dans une même période, la sélection reste stable. Au changement de période, on écarte les vedettes précédentes.
    try: _tz = datetime.timezone(datetime.timedelta(hours=-(4 if 3 <= datetime.datetime.now(datetime.timezone.utc).month <= 10 else 5)))
    except Exception: _tz = datetime.timezone.utc
    _loc = datetime.datetime.now(_tz)
    slot = f"{_loc:%Y-%m-%d}-" + ("m" if _loc.hour < 11 else "a" if _loc.hour < 17 else "s")
    sf = ROOT / "top_state.json"
    try: st = json.loads(sf.read_text())
    except Exception: st = {}
    def build_picks(excl):
        cats = set()
        volume = pick([x for x in live if x["asin"] not in excl and x["price"] <= 80 and (_bought(x) >= 50 or _reviews(x) >= 500)], 3,
                      lambda x: (-_bought(x), -_reviews(x), -x["pct"]), cats)
        ids = {id(x) for x in volume}
        comm = pick([x for x in live if x["asin"] not in excl and id(x) not in ids and x["pct"] >= 20 and (_reviews(x) >= 50 or _bought(x) >= 25)], 2,
                    lambda x: -(x["price"] * rate(x)), cats)
        out = [volume[0]] if volume else []
        rv, rc = volume[1:], comm[:]
        while rv or rc:
            if rc: out.append(rc.pop(0))
            if rv: out.append(rv.pop(0))
        return out
    by = {x["asin"]: x for x in live}
    kept = [by[a] for a in st.get("asins", []) if a in by] if st.get("slot") == slot else []
    if kept and len(kept) < 5:  # verrou de période : un deal disparu ne fait pas tout recalculer, on remplace seulement le manquant
        have = {x["asin"] for x in kept}
        excl = set(st.get("prev", [])) | set(st.get("hist", [])[:10]) | have
        extra = [x for x in build_picks(excl) if x["asin"] not in have]
        if len(kept) + len(extra) < 5: extra += [x for x in build_picks(set(st.get("prev", [])) | have) if x["asin"] not in have and x not in extra]
        picks = (kept + extra)[:5]
        try: sf.write_text(json.dumps({"slot": slot, "asins": [x["asin"] for x in picks], "prev": st.get("prev", []), "hist": st.get("hist", [])}, ensure_ascii=False))
        except Exception: pass
    elif len(kept) >= 5:
        picks = kept[:5]
    else:
        prev = set(st.get("asins", [])) if st.get("slot") != slot else set(st.get("prev", []))
        # historique : on écarte aussi les vedettes des 2 à 3 dernières périodes pour varier (pas de ping-pong entre 2 séries)
        hist = list(st.get("hist", []))
        if st.get("slot") != slot: hist = [a for a in st.get("asins", []) if a not in hist] + hist
        hist = hist[:15]
        picks = build_picks(prev | set(hist))
        for _n in (10, 5, 0):  # pas assez de nouveautés : on réduit l'historique écarté, les plus anciennes reviennent d'abord
            if len(picks) >= 5: break
            picks = build_picks(prev | set(hist[:_n]))
        if len(picks) < 5:  # pas assez de nouveautés : on complète avec le classement normal
            have = {x["asin"] for x in picks}
            picks += [x for x in build_picks(set()) if x["asin"] not in have][:5 - len(picks)]
        try: sf.write_text(json.dumps({"slot": slot, "asins": [x["asin"] for x in picks[:5]], "prev": sorted(prev), "hist": hist}, ensure_ascii=False))
        except Exception: pass
    # sélection à la main : `top` = rang (1 à 5), valable jusqu'à `top_until` (UTC), peu importe le prix
    _now = datetime.datetime.now(datetime.timezone.utc)
    manual = sorted([x for x in live if isinstance(x.get("top"), int) and x.get("top_until")
                     and datetime.datetime.fromisoformat(x["top_until"].replace("Z", "+00:00")) > _now], key=lambda x: x["top"])[:5]
    if manual:
        mids = {id(x) for x in manual}
        picks = manual + [x for x in picks if id(x) not in mids]
        picks = picks[:5]
    if len(picks) < 5:  # secours : les plus gros rabais vérifiés
        have = {id(x) for x in picks}
        picks += sorted([x for x in live if id(x) not in have and rate(x) > 0], key=lambda x: (-x["pct"], -gain(x)))[:5 - len(picks)]
    def card(x, i):
        why = x.get("story") or x.get("why", "")
        if i >= 2 and savings(x) >= 5:
            why = f"{why} Tu économises environ {savings(x)} $."
        return deal_html({**x, "why": why})
    cards = "".join(card(x, i) for i, x in enumerate(picks))
    return picks, ('<section class="topbox" id="top5" aria-label="Le Top 5 du jour"><h2>⭐ Le Top 5 du jour</h2>'
                   '<p class="topsub">Nos coups de cœur du moment, choisis un par un. Les rabais peuvent changer à tout moment : clique vite!</p>'
                   f'<ol class="top5">{cards}</ol>'
                   '<div class="share">📣 Partage le Top 5 : '
                   '<a href="https://www.facebook.com/sharer/sharer.php?u=https%3A%2F%2Frabaisflashqc.ca%2F" target="_blank" rel="noopener">Facebook</a>'
                   '<a href="https://wa.me/?text=Les%20meilleurs%20rabais%20Amazon.ca%20du%20jour%20%F0%9F%91%89%20https%3A%2F%2Frabaisflashqc.ca%2F" target="_blank" rel="noopener">WhatsApp</a>'
                   '<button type="button" onclick="navigator.clipboard&&navigator.clipboard.writeText(\'https://rabaisflashqc.ca/\');this.textContent=\'Lien copié ✓\'">Copier le lien</button></div></section>')

LEA = ('<aside class="lea"><div class="ph"><img src="/lea.jpg" alt="Léa de Rabais Flash QC" width="132" height="132"></div>'
       '<div><p><b>Salut, moi c\'est Léa de Rabais Flash QC!</b>Chaque jour, on te montre les rabais Amazon.ca qui valent le coup, triés par thème.</p>'
       '<a href="/a-propos/#choix">Comment on choisit nos deals →</a></div></aside>')

def _attrait(d):
    """Score pour attirer le clic : gros rabais, offre éclair (urgence), volume d'acheteurs, avis, commission."""
    pct = d.get("amzPct") or d.get("pct") or 0
    score = pct if d.get("live") else 0
    score += 20 if d.get("until") else 0
    score += min(_bought(d) / 100, 30) + min(_reviews(d) / 2000, 15)
    score += min((d.get("price") or 0) * rate(d) * 1.5, 30)
    return score

def _vary(items):
    """Évite deux fois la même marque de suite (et trois fois la même catégorie) dans une même journée d'ajout."""
    out, pool = [], list(items)
    while pool:
        last = out[-1] if out else None
        prev2 = out[-2:] if len(out) >= 2 else []
        for i, d in enumerate(pool):
            if d.get("added") != pool[0].get("added"): i = 0; break
            if last and d["brand"] == last["brand"]: continue
            if len(prev2) == 2 and all(p["cat"] == d["cat"] for p in prev2): continue
            break
        else:
            i = 0
        out.append(pool.pop(i))
    return out

def order(items):
    """Les plus récents d'abord (dernières mises à jour), puis le plus attrayant en premier dans chaque journée.
    Les coups de cœur sans rabais vérifié passent après les deals avec rabais."""
    return _vary(sorted(items, key=lambda d: (0 if d.get("live") and (d.get("amzPct") or d.get("pct")) else 1,
                                        "".join(chr(255 - ord(c)) for c in d.get("added", "0000-00-00")),
                                        -_attrait(d), d["r"])))

def garmin_block(n=6):
    """Mise en avant Garmin sous le chercheur (demande d'Alex du 18 déc.). Seulement des offres Garmin vérifiées et affichables, aucune donnée inventée."""
    L = [x for x in DEALS if (x.get("brand") or "").lower() == "garmin" and x.get("live") and (x.get("amzPct") or x.get("pct")) and x.get("price")]
    seen, out = set(), []
    def _nom(x):
        p = [t.strip() for t in x["name"].split("|")[0].split(",")]
        return p[0] if len(p[0]) >= 30 or len(p) < 2 else p[0] + ", " + p[1]
    for x in sorted(L, key=lambda x: (-(x.get("amzPct") or x.get("pct") or 0), x["price"])):
        k = (x["price"], x.get("amzPct") or x.get("pct"))  # mêmes prix et rabais = variantes (couleurs, tailles) : une seule carte
        if k in seen: continue
        seen.add(k); out.append({**x, "name": _nom(x)})
    if len(out) < 2: return ""
    out = out[:n]
    more = f'<p class="more"><a href="{e(search("Garmin"))}" target="_blank" rel="sponsored nofollow noopener">Voir tous les Garmin sur Amazon.ca →</a></p>'
    return ('<section class="topbox" id="garmin" aria-label="Garmin en rabais"><h2>⌚ Garmin en rabais</h2>'
            '<p class="topsub">Montres de course, de plein air et caméra de bord : les offres Garmin du moment, avec le prix vérifié sur chaque carte.</p>'
            f'<ul class="deals">{"".join(deal_html(x) for x in out)}</ul>{more}</section>')

def hero_accueil():
    """Haut de l'accueil (demande d'Alex du 16 nov. : « ça vaut le clic », émotion, urgence, temps limité, économies, plaisir).
    Les chiffres sont réels, recalculés à chaque build à partir des deals vérifiés affichables. Aucune heure, aucun faux compte à rebours.
    Retourne (pastille au-dessus du H1, bloc sous le H1)."""
    now = datetime.datetime.now(datetime.timezone.utc); hors = HORS_SAISON(now)
    L = [x for x in load_scan() if rfd_ok(x, now, hors)]
    hot = [x for x in L if verdict(x)[1] == "v hot"]
    n = n_verifies()
    kick = ''  # allégé le 8 déc. : la pastille répétait le titre
    _m = ["🎄 Joyeux temps des Fêtes", "🎁 Sauve gros sur tes cadeaux de Noël", "🛡️ Rabais triés pour toi", "⚜️ Entreprise du Québec"]
    strip = ''  # allégé le 8 déc. : bande défilante retirée (petit texte, répétait le héros)
    cd = ('<div class="cdw" id="cdw" hidden><p class="cdl" id="cdl"></p><div class="cdg" id="cdg" aria-live="off">'
          '<div><b id="cd-d">0</b><span>jours</span></div><div><b id="cd-h">0</b><span>heures</span></div>'
          '<div><b id="cd-m">0</b><span>minutes</span></div><div><b id="cd-s">0</b><span>secondes</span></div></div>'
          '<p class="cdn">L\'événement se termine lundi à minuit. Certaines offres éclair partent avant.</p></div>'
          '<script>(function(){var w=document.getElementById("cdw");if(!w)return;var A=Date.parse("2026-11-27T05:00:00Z"),F=Date.parse("2026-12-01T05:00:00Z");'
          'var l=document.getElementById("cdl"),D=document.getElementById("cd-d"),H=document.getElementById("cd-h"),M=document.getElementById("cd-m"),S=document.getElementById("cd-s");'
          'function p(x){return x<10?"0"+x:""+x}function t(){var n=Date.now();if(n>=F){w.hidden=true;return false}var m=(n<A?A:F)-n;'
          'l.textContent=n<A?"Le Vendredi fou commence dans":(m<216e5?"Dernières heures du Cyber lundi":"Fin du Cyber lundi dans");'
          'D.textContent=Math.floor(m/864e5);H.textContent=p(Math.floor(m/36e5)%24);M.textContent=p(Math.floor(m/6e4)%60);S.textContent=p(Math.floor(m/1e3)%60);w.hidden=false;return true}'
          'if(t())setInterval(t,1000)})();</script>')
    bas = ('<p class="sig">On <b>repère, on vérifie le prix et on trie</b> les rabais d\'Amazon.ca pour le Québec. Tape ce que tu veux : on te montre ceux qui valent le clic.</p>'
           + cd + re.sub(r'<div class="rq-ch"><span>En un clic :</span>.*?</div>\n', '', RECHERCHE, count=1, flags=re.S).replace("RQV", NOW.strftime("%Y%m%d%H%M")).replace('<span id="rq-mk"></span>', '<span id="rq-mk"><button type="button" data-q="Apple">Apple</button><button type="button" data-q="Samsung">Samsung</button><button type="button" data-q="LEGO">LEGO</button><button type="button" data-q="Dyson">Dyson</button><button type="button" data-q="Ninja">Ninja</button><button type="button" data-q="Shark">Shark</button><button type="button" data-q="Adidas">Adidas</button><button type="button" data-q="Levi\'s">Levi\'s</button><button type="button" data-q="Columbia">Columbia</button><button type="button" data-q="Garmin">Garmin</button><button type="button" data-q="Keurig">Keurig</button><button type="button" data-q="Philips">Philips</button></span>') +
           garmin_block() +
           f'<div class="hst"><div><b>{format(n,",").replace(",","&nbsp;")}</b><span>deals vérifiés</span></div><div><b class="g">30 % et +</b><span>de rabais vérifié</span></div><div><b>{NOW.day} {MOIS[NOW.month-1]}</b><span>dernière mise à jour</span></div></div>'
)
    return kick, bas, strip

def _api_index(now, hors, vus):
    """9 déc. : deals dont le prix vient de l'API officielle Amazon (scan du jour, affichés 2 jours, accord d'Alex du 8 déc.).
    Ils sont déjà sur les pages de catégorie; on les ajoute au chercheur et au compte. Pas de prix d'avant inventé : was reste vide."""
    out = []
    for d in DEALS:
        if d.get("source") != "api" or not d.get("live") or not d.get("price") or not d.get("verifie"): continue
        if d["asin"] in vus or d["asin"] in RETIRES or not (15 <= (d.get("pct") or 0) <= 85): continue
        t = d.get("name") or d.get("title") or ""
        if not t or hors.search(t) or HORS_AUDIENCE.search(t): continue
        vus.add(d["asin"])
        out.append({"asin": d["asin"], "title": t, "cat": d.get("cat", ""), "price": d["price"], "was": None, "pct": d["pct"],
                    "seen": d["verifie"], "verifie": d["verifie"], "img_url": d.get("img") or "", "source": "api"})
    return out

def _index_tous(now, hors):
    L = [x for x in load_scan() if rfd_ok(x, now, hors) and (x.get("pct") or 0) >= 15]
    return L + _api_index(now, hors, {x["asin"] for x in L})

_NV = []
def n_verifies():
    """Nombre unique de deals vérifiés affichables : le même chiffre sur l'accueil, Offres du jour et le chercheur (demande d'Alex, 9 déc.)."""
    if not _NV:
        now = datetime.datetime.now(datetime.timezone.utc)
        _NV.append(len(_index_tous(now, HORS_SAISON(now))))
    return _NV[0]

def index_recherche():
    """Index de TOUS les deals vérifiés affichables, pour le chercheur de rabais intelligent (site_recherche.js -> /recherche.js)."""
    now = datetime.datetime.now(datetime.timezone.utc); hors = HORS_SAISON(now); out = []
    for x in _index_tous(now, hors):
        vt, vc = verdict(x)
        ph = next((st for st in (x["asin"], f'{x["asin"]}-2', f'{x["asin"]}-3') if st in PHOTOS_OK), None)
        s = datetime.datetime.fromisoformat(x.get("verifie") or x.get("posted") or x["seen"]).astimezone(ZoneInfo("America/Toronto"))
        out.append({"a": x["asin"], "t": x["title"], "c": x.get("cat", ""), "p": x["price"], "w": x.get("was"), "r": x.get("pct") or 0,
                    "v": vt, "h": 1 if "hot" in vc else 0, "i": f"/img/p/{ph}.jpg" if ph else (x.get("img_url") or ""),
                    "d": f'{"1er" if s.day == 1 else s.day} {_MOC[s.month-1]}', "e": int(_eco(x))})
    (OUT / "recherche.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    (OUT / "recherche.js").write_text((ROOT / "site_recherche.js").read_text())
    (OUT / "fouille.js").write_text((ROOT / "site_fouille.js").read_text())
    return len(out)

def page(slug, title, h1, intro, items, extra="", after="", brands=()):
    url = f"{DOMAIN}/{slug + '/' if slug else ''}"
    nav = "".join(f'<a href="/{s + "/" if s else ""}"{" class=\"vf\"" if s == "vendredi-fou" else ""}{" aria-current=\"page\"" if s == slug or (s == "rabais" and slug.startswith("rabais/")) else ""}>{"🔥 " if s == "vendredi-fou" else ""}{e(n)}</a>' for s, n in NAV)
    nlbox = inscr() + clubbar()
    banner = (xmas_strip() or vf_strip()) if slug not in ("vendredi-fou", "halloween", "courriel") else ""
    if "<!--NL-->" in extra: extra, nlbox = extra.replace("<!--NL-->", nlbox, 1), ""
    tabbar = ('<div class="tabbar" role="navigation" aria-label="Raccourcis"><a class="vf" href="/idees-cadeaux/"><b>🎁</b>Cadeaux</a><a href="/#top5"><b>⭐</b>Top 5</a><a href="/recherche/"><b>🔎</b>Chercher</a>'
              '<a href="/idees-cadeaux/"><b>🎁</b>Cadeaux</a><a href="/courriel/"><b>📬</b>Alertes</a></div>')
    ld = {"@context":"https://schema.org","@type":"WebPage","name":title,"url":url,"inLanguage":"fr-CA",
          "isPartOf":{"@type":"WebSite","name":"Rabais Flash QC","url":DOMAIN+"/"},
          "publisher":{"@type":"Organization","name":"Rabais Flash QC","url":DOMAIN+"/","sameAs":[FB,IG,TT]}}
    bud = BUDGET if sum(1 for d in items if d.get("price")) >= 4 else ""
    hero = hero_accueil() if slug == "" else ""
    lst = mix(items, [b for b in brands if b in STORES]) or '<li class="empty">On est en train de dénicher les prochains deals pour cette section. Reviens bientôt!</li>'
    return f"""<!doctype html>
<html lang="fr-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(intro[:155])}">
<link rel="canonical" href="{url}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(intro[:155])}">
<meta property="og:url" content="{url}"><meta property="og:type" content="website"><meta property="og:locale" content="fr_CA">
<meta property="og:image" content="{DOMAIN}/partage-noel.jpg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:site_name" content="Rabais Flash QC"><meta name="twitter:card" content="summary_large_image"><meta name="theme-color" content="#C1121F">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 160'%3E%3Cpath d='M62 0 L8 92 L44 92 L28 160 L94 58 L58 58 L78 0 Z' fill='%23C1121F'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Anton&family=Barlow+Semi+Condensed:wght@500;700&display=swap">
<style>{CSS}</style>
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script></head>
<body{" class=\"hw\"" if slug == "halloween" else ""}><header{" class=\"home\"" if slug == "" else ""}>{HWFLOAT if slug == "halloween" else ""}{hero[2] if hero else ""}<div class="wrap" style="position:relative"><a class="logo" href="/">{BOLT} RABAIS <b>FLASH</b> QC</a>
{hero[0] if hero else ""}<h1>{e(h1).replace("clic?", "<b class=\"hl\">clic?</b>", 1) if hero else e(h1)}</h1>{hero[1] if hero else '<p class="intro">' + e(intro) + "</p>"}<p class="upd">Mis à jour le {TODAY}</p>{HWCOUNT if slug == "halloween" else ""}</div></header>
<main class="wrap"><nav aria-label="Thèmes">{nav}</nav>
{banner}
{"" if slug in ("", "recherche") or "id=\"recherche\"" in extra else RECHERCHE.replace("RQV", NOW.strftime("%Y%m%d%H%M"))}
{extra}
{bud}
<p class="note">⚡ Y'a une raison si on s'appelle <b>Flash</b> : certains rabais durent très peu de temps. Amazon et les marques peuvent les modifier ou y mettre fin à tout moment, et on ne peut pas le garantir. Si le prix a bougé quand tu arrives, c'est que l'offre a changé. Clique vite quand un deal te tente!</p>
<ul class="deals">{lst}</ul>
{nlbox}
{msbtn(slug) if slug else ""}
{after}
{club()}
<footer><p>Les rabais sont fixés par Amazon et par les marques, qui peuvent les modifier ou y mettre fin à tout moment, sans préavis. Leur durée n'est jamais garantie. Vérifie toujours le prix actuel sur Amazon.ca avant d'acheter.</p>
<p>{DISCLOSURE}</p><p class="sigf">⚡ Rabais Flash QC · {SIGNATURE}</p><p><a href="/a-propos/">À propos</a><a href="/confidentialite/">Confidentialité</a><a href="{FB}" rel="noopener">Facebook</a><a href="{IG}" rel="noopener">Instagram</a><a href="{TT}" rel="noopener">TikTok</a></p></footer>
</main>{tabbar}<script>(function(){{function t(){{document.querySelectorAll('[data-until]').forEach(function(li){{var m=Date.parse(li.dataset.until)-Date.now();if(m<=0){{li.remove();return;}}var c=li.querySelector('.cd');if(!c){{c=document.createElement('p');c.className='cd';var h=li.querySelector('h3');h.parentNode.insertBefore(c,h);}}var hh=Math.floor(m/36e5),mm=Math.floor(m%36e5/6e4);c.textContent='⏳ Offre éclair : finit dans '+(hh?hh+' h ':'')+mm+' min';}});}}t();setInterval(t,30000);var a=location.hash.slice(1);if(/^[A-Z0-9]{{10}}$/.test(a)){{var d=document.querySelector('li[data-asin="'+a+'"]');if(d){{d.style.outline='3px solid #ffc629';d.style.outlineOffset='2px';setTimeout(function(){{d.scrollIntoView({{block:'center'}});}},150);}}}}}})();</script></body></html>"""

def simple(slug, title, h1, body):
    return page(slug, title, h1, "", [], extra=body).replace('<ul class="deals"><li class="empty">On est en train de dénicher les prochains deals pour cette section. Reviens bientôt!</li></ul>', "").replace('<p class="intro"></p>', "")

from articles import ARTICLES
_ALL = {x.get("asin"): x for x in data["deals"] if x.get("asin")}
_LIVE = {x.get("asin"): x for x in DEALS if x.get("asin")}

def article(a):
    cards, n = "", 0
    for h2, sub, picks in a["sections"]:
        cards += f'<h2>{e(h2)}</h2><p class="topsub">Idéal {e(sub)}.</p><ol class="art" start="{n+1}">'
        for asin, txt in picks:
            d = _ALL.get(asin)
            if not d: continue
            n += 1
            live = _LIVE.get(asin)
            pct = f'<span class="cd">-{live["pct"]} % au moment de notre vérification</span>' if live and live.get("live") and live.get("pct") else ""
            cards += (f'<li class="deal"><div><p class="brand">{e(d["brand"])}</p><h3>{e(d["name"])}</h3>{pct}<p>{e(txt)}</p>'
                      f'<a class="go" href="{e(link(d))}" target="_blank" rel="sponsored nofollow noopener">Voir le deal 👉</a></div></li>')
        cards += '</ol>'
    intro = "".join(f"<p>{e(x)}</p>" for x in a["intro"])
    tips = '<h2>Nos conseils avant de commander</h2><ul>' + "".join(f"<li>{e(t)}</li>" for t in a["tips"]) + '</ul>'
    faq = '<h2>Questions fréquentes</h2>' + "".join(f"<h3>{e(q)}</h3><p>{e(r)}</p>" for q, r in a["faq"])
    links = '<h2>À voir aussi</h2><p class="more">' + "".join(f'<a href="{u}">{e(t)}</a>' for u, t in a["links"]) + '</p>'
    ld = [{"@context":"https://schema.org","@type":"Article","headline":a["h1"],"description":a["desc"],"datePublished":a["date"],"dateModified":str(NOW.date()),
           "inLanguage":"fr-CA","mainEntityOfPage":f'{DOMAIN}/{a["slug"]}/',"author":{"@type":"Organization","name":"Rabais Flash QC","url":DOMAIN+"/"},
           "publisher":{"@type":"Organization","name":"Rabais Flash QC","url":DOMAIN+"/"},"image":DOMAIN+"/couverture.jpg"},
          {"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":r}} for q, r in a["faq"]]},
          {"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"Accueil","item":DOMAIN+"/"},{"@type":"ListItem","position":2,"name":"Idées cadeaux","item":DOMAIN+"/idees-cadeaux/"},{"@type":"ListItem","position":3,"name":a["h1"],"item":f'{DOMAIN}/{a["slug"]}/'}]}]
    body = (f'<p class="small"><a href="/">Accueil</a> › <a href="/idees-cadeaux/">Idées cadeaux</a> › Guide</p>'
            f'<p class="note">{e(DISCLOSURE)} Les rabais changent souvent : vérifie toujours le prix final sur Amazon.ca.</p>{intro}{cards}{tips}{faq}{links}')
    html = page(a["slug"], a["title"], a["h1"], a["desc"], [], extra=body)
    html = html.replace('<ul class="deals"><li class="empty">On est en train de dénicher les prochains deals pour cette section. Reviens bientôt!</li></ul>', "")
    html = html.replace('<meta property="og:type" content="website">', '<meta property="og:type" content="article">')
    return html.replace('</head>', "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in ld) + '</head>', 1)

# Marques chouchous : liens vers « Toutes les remises » d'Amazon.ca (mis à jour par Amazon en continu)
_T = "&tag=" + TAG
BRANDS = [
 ("💄","L'Oréal Paris","beaute","https://www.amazon.ca/-/fr/s?k=l%27or%C3%A9al&rh=p_n_deal_type%3A23565508011%2Cp_85%3A5690392011%2Cp_123%3A665212"+_T),
 ("💋","Maybelline","beaute","https://www.amazon.ca/s?k=Maybelline&rh=p_n_deal_type%3A23565508011"+_T),
 ("🌿","Garnier","beaute","https://www.amazon.ca/s?k=Garnier&rh=p_85%3A5690392011%2Cp_n_deal_type%3A23565508011"+_T),
 ("✨","e.l.f.","beaute",STORES.get("e.l.f.","https://www.amazon.ca/-/fr/s?k=elf&rh=p_85%3A5690392011%2Cp_n_deal_type%3A23565508011"+_T)),
 ("🌹","Lancôme","beaute",STORES["Lancôme"]),
 ("🤍","Clarins","beaute",STORES["Clarins"]),
 ("🧴","La Roche-Posay","beaute",STORES["La Roche-Posay"]),
 ("🌟","Laura Geller","beaute","https://www.amazon.ca/stores/page/027C192F-9D65-42BE-B3DB-16E3EB33EB17?tag="+TAG),
 ("💧","Neutrogena","beaute","https://www.amazon.ca/-/fr/s?k=Neutrogena&rh=p_n_deal_type%3A23565508011%2Cp_72%3A11192170011"+_T),
 ("🌸","Olay","beaute","https://www.amazon.ca/-/fr/s?k=Olay&rh=p_85%3A5690392011%2Cp_72%3A11192170011%2Cp_123%3A195696%2Cp_n_deal_type%3A23565508011"+_T),
 ("🍳","Ninja","maison","https://www.amazon.ca/-/fr/s?k=ninja&rh=p_n_deal_type%3A23565508011%2Cp_123%3A391646%2Cp_85%3A5690392011"+_T),
 ("🦈","Shark","maison",STORES.get("Shark","https://www.amazon.ca/-/fr/s?k=shark&rh=p_n_deal_type%3A23565508011%2Cp_85%3A5690392011"+_T)),
 ("🌀","Dyson","maison","https://www.amazon.ca/-/fr/s?k=Dyson&rh=p_n_deal_type%3A23565508011%2Cp_85%3A5690392011"+_T),
 ("☕","Nespresso","maison",STORES.get("Nespresso","https://www.amazon.ca/s?k=Nespresso&rh=p_n_deal_type%3A23565508011"+_T)),
 ("🧥","Columbia","mode","https://www.amazon.ca/s?k=Columbia&rh=p_n_deal_type%3A23565508011%2Cp_85%3A5690392011%2Cp_123%3A232621"+_T),
 ("🏔️","The North Face","mode","https://www.amazon.ca/s?k=The+North+Face&rh=p_85%3A5690392011%2Cp_n_deal_type%3A23565508011%2Cp_123%3A196635"+_T),
 ("👟","Skechers","mode","https://www.amazon.ca/-/fr/s?k=Skechers&rh=p_n_deal_type%3A23565508011"+_T),
]
def brand_block(only=None, title="💖 Les marques chouchous des Québécoises"):
    items = [b for b in BRANDS if only is None or b[2] in only]
    tiles = "".join(f'<a class="bt" href="{e(u)}" target="_blank" rel="sponsored nofollow noopener"><i>{ic}</i><b>{e(n)}</b><span>Voir les rabais →</span></a>' for ic, n, _, u in items)
    return (f'<section class="brands"><h2>{title}</h2><p class="topsub">Un clic et tu vois <b>toutes leurs offres du moment</b> sur Amazon.ca, mises à jour par Amazon en continu.</p>'
            f'<div class="btg">{tiles}</div></section>')

# Pages « Toutes les remises » d'Amazon.ca par rayon (Amazon les tient à jour, aucun scan)
_DF = "rh=p_n_deal_type%3A23565508011"
DEALCATS = [
 ("💄","Beauté","beaute","https://www.amazon.ca/-/fr/s?i=beauty&"+_DF+_T),
 ("🏠","Maison et cuisine","maison","https://www.amazon.ca/-/fr/s?i=kitchen&"+_DF+_T),
 ("🎮","Gaming : consoles et manettes","gaming","https://www.amazon.ca/-/fr/s?i=videogames&"+_DF+_T),
 ("🎧","Tech et audio","tech","https://www.amazon.ca/-/fr/s?i=electronics&"+_DF+_T),
 ("👗","Mode","mode","https://www.amazon.ca/-/fr/s?i=fashion&"+_DF+_T),
 ("🧸","Jouets","enfants","https://www.amazon.ca/-/fr/s?i=toys&"+_DF+_T),
 ("👶","Bébé","enfants","https://www.amazon.ca/-/fr/s?i=baby&"+_DF+_T),
 ("🏕️","Sports et plein air","plein-air","https://www.amazon.ca/-/fr/s?i=sporting&"+_DF+_T),
 ("🛠️","Outils","plein-air","https://www.amazon.ca/-/fr/s?i=tools&"+_DF+_T),
 ("🐶","Animaux","animaux","https://www.amazon.ca/-/fr/s?i=pets&"+_DF+_T),
 ("🛒","Épicerie","epicerie","https://www.amazon.ca/-/fr/s?i=grocery&"+_DF+_T),
 ("⚡","Offres éclair du jour","","https://www.amazon.ca/-/fr/deals?tag="+TAG),
]
def dealcat_block(only=None):
    items = [x for x in DEALCATS if only is None or x[2] in only]
    if not items: return ""
    tiles = "".join(f'<a class="bt" href="{e(u)}" target="_blank" rel="sponsored nofollow noopener"><i>{ic}</i><b>{e(n)}</b><span>Voir les offres →</span></a>' for ic, n, _, u in items)
    t = "🔥 Toutes les offres Amazon par rayon" if only is None else "🔥 Toutes les offres du rayon sur Amazon.ca"
    return (f'<section class="brands"><h2>{t}</h2><p class="topsub">Les rabais officiels d\'Amazon.ca, <b>mis à jour en continu</b>. Un clic et tu vois tout ce qui est en solde.</p>'
            f'<div class="btg">{tiles}</div></section>')

HORS_SAISON = lambda now: re.compile(r"paddle ?board|stand up paddle|kayak|pool|piscine|weed burner|weed torch|lawn mower|sunscreen" + (r"|hallowe" if now.month >= 11 else ""), re.I)
TOP_ASINS = set()
try: PHOTOS_OK = set(json.loads((ROOT / "suivi" / "photos.json").read_text())["ok"])  # photos vérifiées à l'oeil (pas de captures d'écran ni de mèmes)
except Exception: PHOTOS_OK = set()
_MOC = ["janv.","févr.","mars","avr.","mai","juin","juil.","août","sept.","oct.","nov.","déc."]

VB = '<p style="margin:0 0 4px;font-size:.72rem;font-weight:800;color:#7a0c18;background:#ffe9a8;display:inline-block;padding:2px 7px;border-radius:6px;align-self:flex-start">{}</p>'
REC_BADGE = '<p style="margin:0 0 4px;font-size:.72rem;font-weight:800;color:#fff;background:#d6001c;display:inline-block;padding:2px 7px;border-radius:6px">📉 Plus bas prix jamais vu</p>'

from verdict import SIGNATURE, verdict, eco as _eco, eco_txt as _eco_txt  # règle unique, partagée avec les posts et l'infolettre


# --- Tuiles cadeaux : vrais produits Amazon avec lien affilié direct (dp/ASIN?tag=) ---
TILEP = {}
try:
    for _l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "suivi", "tuiles-cadeaux.tsv"), encoding="utf-8"):
        _p = _l.rstrip("\n").split("\t")
        if len(_p) == 5: TILEP.setdefault(_p[0], []).append(_p[1:])
except OSError:
    pass

def tile_block(key, emoji, title, why, more_url):
    if key.startswith("budget|"):
        # Les tranches sont inclusives en bas et exclusives en haut.
        ps = []
        for group, products in TILEP.items():
            if not group.startswith("budget|"):
                continue
            for product in products:
                amount = "".join(product[1].split()).removesuffix("$").replace(",", ".")
                try:
                    price = float(amount)
                except ValueError:
                    continue
                if not 0 < price < float("inf"):
                    continue
                tier = sum(price >= limit for limit in (25, 50, 100))
                if key == f"budget|{tier}":
                    ps.append(product)
    else:
        ps = TILEP.get(key, [])[:3]
    if not ps or (len(ps) < 2 and not key.startswith("budget|")):
        return ""
    cards = "".join(
        f'<a class="tp" href="https://www.amazon.ca/dp/{a}?tag={TAG}" target="_blank" rel="sponsored nofollow noopener">'
        f'<img src="https://m.media-amazon.com/images/I/{im}._AC_SL300_.jpg" alt="{e(t)}" loading="lazy" width="120" height="120">'
        f'<span>{e(t)}</span><b>{e(pr)}</b></a>' for a, pr, im, t in ps)
    return (f'<section class="tg"><h3>{emoji} {e(title)}</h3><p class="why">{e(why)}</p><div class="tps">{cards}</div>'
            f'<a class="tmore" href="{e(more_url)}" target="_blank" rel="sponsored nofollow noopener">Voir plus d\'options sur Amazon.ca →</a></section>')

def rfd_card(x, stats='🔥 Deal du moment'):
    """Carte d'un deal scanné : prix, ancien prix, % et heure du dernier scan (heure du Québec)."""
    vt, vc = verdict(x)
    badge = f'<span class="{vc}">{vt}</span>' if vt else f'<span>{stats}</span>'
    tag = f'<div class="tag">-{x["pct"]}%<small>rabais</small></div>' if x.get("pct") else '<div class="tag" aria-hidden="true">🔥</div>'
    ph = next((st for st in (x.get("asin", ""), f'{x.get("asin")}-2', f'{x.get("asin")}-3') if st in PHOTOS_OK), None)
    src = f"/img/p/{ph}.jpg" if ph else (x.get("img_url") or (VERIF.get(x.get("asin")) or {}).get("img_url"))
    if src:
        tag = (f'<div class="pic"><img src="{e(src)}" alt="{e(x["title"][:80])}" loading="lazy" width="84" height="84">'
               f'{"<b>-" + str(x["pct"]) + "%</b>" if x.get("pct") else ""}</div>')
    s = datetime.datetime.fromisoformat(x.get("verifie") or x.get("posted") or x["seen"]).astimezone(ZoneInfo("America/Toronto"))  # prix vérifié, sinon moment où il a été repéré
    when = f'{"1er" if s.day == 1 else s.day} {_MOC[s.month-1]}'  # le jour suffit (demande d'Alex du 7 nov.)
    px = ""
    if x.get("price"):
        px = (f'<p class="px">{"<s>" + _money(x["was"]) + "</s> " if x.get("was") else ""}<b>{_money(x["price"])}</b>'
              f'{"<span>-" + str(x["pct"]) + " %</span>" if x.get("pct") else ""}'
              f'{"<em>Tu économises " + _eco_txt(_eco(x)) + "</em>" if _eco(x) >= 1 else ""}<small>prix vérifié le {when}</small></p>')
    return (f'<li class="deal" data-asin="{e(x["asin"])}"{(" data-price=" + chr(34) + str(x["price"]) + chr(34)) if x.get("price") else ""}>{tag}<div><p class="badges">{badge}</p>'
            f'<h3>{e(x["title"])}</h3>{px}'
            f'<a class="go" href="https://www.amazon.ca/dp/{e(x["asin"])}?tag={TAG}" target="_blank" rel="sponsored nofollow noopener">Voir le deal 👉</a></div></li>')

HORS_AUDIENCE = re.compile(r"gpu|graphics card|ssd|nvme|motherboard|mouse pad|dry erase|server|nas\b|raspberry|soldering|oscilloscope", re.I)

def rfd_ok(x, now, hors):
    """Deal repéré affichable : repéré il y a 7 jours max (les fils morts sont écartés), scanné il y a 72 h max, prix connu, rabais réaliste (85 % max),
    pas mal voté, pas de signe de deal mort, en saison et pour notre audience (Québécois 25-55 ans, maison, famille, cadeaux)."""
    try:
        # deals Chrome (Keepa) : pas de « posted », on prend l'heure de lecture
        posted = datetime.datetime.fromisoformat(x.get("posted") or x["seen"]); seen = datetime.datetime.fromisoformat(x["seen"])
        if (now - posted).total_seconds() > 7 * 86400 or (now - seen).total_seconds() > 72 * 3600: return False
        if datetime.datetime.fromisoformat(x["until"]) <= now: return False
    except Exception: return False
    if not (x.get("asin") and x.get("title") and x.get("price")): return False
    if (x.get("pct") or 0) > 85 or x.get("doute") or (x.get("votes") is not None and x["votes"] < 2): return False
    return not hors.search(x["title"]) and not HORS_AUDIENCE.search(x["title"])

def _score(x, now):
    """Meilleur deal et plus récent : % de rabais, petit bonus de votes, moins 1 point par heure depuis la lecture du prix."""
    try: h = (now - datetime.datetime.fromisoformat(x.get("verifie") or x["seen"])).total_seconds() / 3600
    except Exception: h = 12
    return (x.get("pct") or 0) + min(x.get("votes") or 0, 10) - h + 1.5 * _comm(x) + (x.get("aud") or 0) + (10 if x.get("record") else 0)  # record : plus bas prix jamais vu (+10). aud : affinité avec l'audience (mamans du Québec, cadeaux des Fêtes)

# Taux de commission Amazon.ca Associés (tableau officiel, vérifié le 6 nov. 2026) : un deal à forte commission monte un peu.
COMM_CAT = {"animaux": 9, "beaute": 6, "femme": 6, "homme": 6, "maison": 6, "plein-air": 6, "enfants": 5, "tech": 4, "jouets": 3, "gaming": 2}
def _comm(x):
    try: return float(x["comm"]) if x.get("comm") is not None else COMM_CAT.get(x.get("cat"), 2)
    except Exception: return 2

_TOP_MARQUES = re.compile(r"\b(amazon|echo|kindle|fire tv|blink|lego|jbl|stanley|owala|dyson|ninja|philips|sonicare|oral-b|cerave|levi'?s|crocs|kamik|carhartt|saxx|samsung|sony|bose|garmin|apple|hot wheels|barbie|vtech|melissa & doug|nespresso|de'?longhi|breville|govee|kasa|tapo|greenies|purina|hill'?s|samsonite|adidas|nike|under armour|clinique|l'or[ée]al|covergirl|dreame|shark|bissell|graco|maxi-cosi|fisher-price|playmobil)\b", re.I)
def _marque_top(x):
    """Marque d'un deal (pour varier le Top 5). Les appareils Amazon (Echo, Fire TV, Kindle, Blink) comptent comme une seule marque."""
    m = _TOP_MARQUES.search(x.get("title") or "")
    if not m: return (x.get("title") or "").split(" ")[0].lower()
    b = m.group(1).lower()
    return "amazon" if b in ("echo", "kindle", "fire tv", "blink") else b.replace("sonicare", "philips")

_GRANDES = re.compile(_TOP_MARQUES.pattern[:-3] + r"|roborock|eufy|anker|soundcore|lg|tcl|hisense|kitchenaid|cuisinart|keurig|instant pot|fitbit|google|ring|arlo|bosch|dewalt|milwaukee|makita|weber|traeger|yeti|coleman|columbia|michael kors|lenovo|hp|asus|acer|canon|nikon|gopro|dji|insta360|bissell|hoover|irobot|roomba|ecovacs|narwal|braun|panasonic|logitech|sonos|marshall|beats|skullcandy|oneplus|motorola|xiaomi|ugreen|baseus|tefal|zwilling|le creuset|lodge|vitamix|blendtec|oster|hamilton beach|black\\+decker|ryobi|craftsman|stanley black|fender|yamaha|casio|seiko|fossil|timex|citizen|ray-?ban|oakley|new balance|asics|puma|reebok|skechers|ugg|the north face|patagonia|arc'teryx|osprey|samsonite|tumi|delsey)\b", re.I)

_JUNK = re.compile(r"skin|sticker|decal|vinyl|étui|etui|\bcase\b|coque|protector|screen guard|cover for|housse pour|câble|cable|adapter|adaptateur|dock for|mount|support pour|oil filter|filtre|wall panel|socket|wrench|impact|spark|brake|gasket|bolt|hose|fitting|valve|bearing|piston|lug nut|replacement|compatible", re.I)

_JOUETS = re.compile(r"LEGO|Hot Wheels|Barbie|Pok[ée]mon|Pat.?Patrouille|PAW Patrol|Playmobil|Nerf|Squishmallow|Fisher.?Price|VTech|Melissa ?& ?Doug|Magna.?Tiles|Funko|Bitzee|HEX ?Bots|Jouet|\bToys?\b|Monopoly|Jeu de soci|Board Game|Puzzle|Poupée|Peluche|Minecraft|Super Mario|Crayola|Play-?Doh|L\.O\.L|Gabby|Bluey|Spidey|Transformers|Tonka|Little Tikes|Step2|Radio Flyer|Bruder|Schleich|Ravensburger|3Doodler|Monster High|Thomas & Friends|Kpop Demon", re.I)
_PAS_JOUET = re.compile(r"Dress|Costume|Boots|Sandals|Pyjama|Pajama|T-?Shirt|Sweat|Hoodie|Socks|Bas |Robe|pour homme|pour femme|Dog Toy|pour chien|Essentials Disney|Storage|Rug|Tapis|Curtain|Rideau", re.I)

def _noel_strip(picks, pool, toys, now, n):
    """Essai de sept jours, à chaque régénération du site (heure du Québec)."""
    start = datetime.datetime(2026, 12, 16, 14, 20, tzinfo=ZoneInfo("America/Toronto"))
    if not start <= now < start + datetime.timedelta(days=7) or n < 10:
        return picks

    def eligible(x):
        if not x.get("asin") or x["asin"] in inactive:
            return False
        try:
            return not x.get("until") or datetime.datetime.fromisoformat(
                x["until"].replace("Z", "+00:00")) > now
        except (ValueError, TypeError, AttributeError):
            return False

    inactive = {d.get("asin") for d in data["deals"] if d.get("live") is False}
    ranked = sorted((x for x in pool if eligible(x) and x["price"] <= 800),
                    key=lambda x: (x["pct"], gain(x)), reverse=True)
    child = [x for x in ranked if x["cat"] == "enfants" and x["price"] < 50 and _JOUETS.search(x["title"])]
    slots = [
        [x for x in ranked if x["price"] < 25],
        [x for x in ranked if _GRANDES.search(x["title"])],
        child or [x for x in toys if x["price"] < 50],
        [x for x in ranked if x["cat"] == "beaute" and re.search(r"perfume|parfum|cream|crème|butter|makeup|lip|mascara|shampoo|hair|beauty", x["title"], re.I)],
        sorted(ranked, key=gain, reverse=True),
        [x for x in ranked if x["cat"] == "tech" and re.search(
            r"cable|charger|chargeur|adapter|adaptateur|earbuds|headphones|mouse|keyboard|hub\b|power bank",
            x["title"], re.I)],
        [x for x in ranked if x["price"] < 50 and x["cat"] in ("jouets", "beaute", "tech", "gaming")],
        [x for x in ranked if x["cat"] == "maison" and re.search(r"coffee|caf[eé]|cooker|fryer|blender|cookware|kettle|mixeur|toaster", x["title"], re.I)],
        toys,
        [x for x in ranked if x["price"] >= 150 and _GRANDES.search(x["title"])],
    ]
    result, seen, brands = [], set(), set()
    for i, candidates in enumerate(slots + [list(picks) + ranked]):
        for x in candidates:
            brand = _marque_top(x)
            if not eligible(x) or x["asin"] in seen or brand in brands:
                continue
            seen.add(x["asin"])
            brands.add(brand)
            voie = {"jouets": "j", "beaute": "e"}.get(x["cat"], "c")
            result.append({**x, "_voie": voie})
            if len(result) == n:
                return result
            if i < len(slots):
                break
    return result

def fresh_strip(n=30):
    """Bannière de l'accueil (demande d'Alex, 8 déc.) : d'abord les produits à forte commission des deals API du jour, puis beauté, puis jouets.
    Une marque par carte. Si l'API n'a rien de frais, on retombe sur l'ancienne bannière (Keepa)."""
    now = datetime.datetime.now(datetime.timezone.utc); hors = HORS_SAISON(now)
    L = []
    for d in data["deals"]:
        t = d.get("name") or ""
        if (d.get("source") != "api" or not d.get("price") or not d.get("img") or d.get("asin") in RETIRES or _age(d) > 1
                or not (25 <= (d.get("pct") or 0) <= 65) or d["cat"] in ("epicerie", "halloween", "animaux") or d["price"] < 12
                or _JUNK.search(t) or len(t) < 18 or hors.search(t)): continue
        L.append({**d, "title": t, "img_url": d["img"], "live": True, "amzPct": d["pct"], "was": d.get("was") or round(d["price"] / (1 - d["pct"] / 100), 2), "seen": d["added"] + "T06:30:00-05:00"})
    jouet = lambda x: bool(_JOUETS.search(x["title"])) and not _PAS_JOUET.search(x["title"]) and x["price"] <= 300
    com = sorted([x for x in L if x["cat"] not in ("beaute", "jouets") and 25 <= x["price"] <= 800], key=lambda x: -(gain(x) + x["pct"] / 10))
    bea = sorted([x for x in L if x["cat"] == "beaute"], key=lambda x: -(gain(x) + x["pct"] / 10))
    jou = sorted([x for x in L if x["cat"] == "jouets" and jouet(x)], key=lambda x: -(x["pct"] + min(x["price"], 150) / 5))
    if len(com) < 6 or len(bea) < 3 or len(jou) < 3: return fresh_strip_old(n)
    picks, brands = [], set()
    for lot, q, voie in ((com, round(n * .4), "c"), (bea, round(n * .3), "e"), (jou, n - round(n * .4) - round(n * .3), "j")):
        k = 0
        for x in lot:
            b = _marque_top(x)
            if k >= q: break
            if b in brands: continue
            brands.add(b); x["_voie"] = voie; picks.append(x); k += 1
    return _noel_strip(picks, L, jou, now, n)

def fresh_strip_old(n=30):
    """Bande défilante de l'accueil. Demande d'Alex (29 nov.) : petits prix et grandes marques à plus de 150 $.
    Demande d'Alex (6 déc.) : plus de JOUETS à la mode pour attirer le clic des parents, et plus de produits à forte valeur.
    Trois voies en alternance : grande marque > 150 $, jouet à la mode, petit prix de marque. Une marque par carte."""
    L = load_scan()
    now = datetime.datetime.now(datetime.timezone.utc)
    hors = HORS_SAISON(now)
    pool = [x for x in L if rfd_ok(x, now, hors) and (x.get("pct") or 0) >= 20 and (x.get("votes") is None or x["votes"] >= 5)
            and (x.get("price") or 0) > 0 and (x.get("img_url") or x.get("img") or x.get("asin") in PHOTOS_OK)]
    _recent = [x for x in pool if (now - datetime.datetime.fromisoformat(x["seen"]).astimezone(datetime.timezone.utc)).total_seconds() < 30 * 3600]
    if len(_recent) >= 40: pool = _recent  # bannière : prix lus dans les dernières 30 h seulement
    propre = lambda x: "…" not in (x.get("title") or "") and not _JUNK.search(x.get("title") or "") and len(x.get("title") or "") >= 18
    lisible = lambda x: not _JUNK.search(x.get("title") or "") and len((x.get("title") or "").replace("…", "").strip()) >= 12
    jouet = lambda x: bool(_JOUETS.search(x.get("title") or "")) and not _PAS_JOUET.search(x.get("title") or "")
    # jouets : les rabais d'au moins 20 % sur 72 h (pas seulement 30 h), parce qu'ils sont rares dans les scans
    pool_j = [x for x in L if rfd_ok(x, now, hors) and (x.get("pct") or 0) >= 20 and (x.get("price") or 0) >= 12
              and (x.get("img_url") or x.get("img") or x.get("asin") in PHOTOS_OK)]
    toys = sorted([x for x in pool_j if jouet(x) and lisible(x) and x["price"] <= 300 and x["pct"] <= 70],
                  key=lambda x: (-(x["pct"] + min(x["price"], 150) / 5)))
    small = sorted([x for x in pool if 10 <= x["price"] <= 30 and 30 <= x["pct"] <= 65 and propre(x) and _GRANDES.search(x.get("title") or "") and not jouet(x)
                    and not re.search(r"Milwaukee Leather", x.get("title") or "", re.I)],
                   key=lambda x: -(x["pct"] + 3 * _comm(x)))
    # forte valeur : prix de plus de 100 $, sur les deals des 72 dernières heures (ils sont rares dans un seul scan)
    big = sorted([x for x in pool_j if x["price"] > 100 and 25 <= x["pct"] <= 65 and lisible(x) and _GRANDES.search(x.get("title") or "")
                  and not jouet(x) and not re.search(r"Milwaukee Leather", x.get("title") or "", re.I)],
                 key=lambda x: (-gain(x), -x["pct"]))
    if len(small) + len(big) + len(toys) < 6: return []
    picks, brands, cats = [], set(), {}
    def add(x, ccap):
        b, c = _marque_top(x), x["cat"]
        if x in picks or b in brands or cats.get(c, 0) >= ccap: return False
        picks.append(x); brands.add(b); cats[c] = cats.get(c, 0) + 1; return True
    quota = {"b": round(n * .4), "j": round(n * .35), "s": n - round(n * .4) - round(n * .35)}
    its = {"b": iter(big), "j": iter(toys), "s": iter(small)}
    cnt = {"b": 0, "j": 0, "s": 0}
    while len(picks) < n:
        got = False
        for key in ("b", "j", "s"):  # alterne : grande marque, jouet, petit prix
            if cnt[key] >= quota[key]: continue
            for x in its[key]:
                if add(x, 99 if key == "j" else (4 if key == "s" else 5)):
                    x["_voie"] = key; cnt[key] += 1; got = True; break
        if not got: break
    return picks

def fresh_top5():
    """Top 5 bâti à partir des deals frais (moins de 72 h : éclaireur et Keepa dans Chrome), recalculé à chaque build.
    Pas de verrou : dès qu'un meilleur deal plus récent arrive, il entre dans le Top 5.
    Un seul deal par catégorie d'abord pour varier."""
    L = load_scan()
    now = datetime.datetime.now(datetime.timezone.utc)
    hors = HORS_SAISON(now)
    pool = [x for x in L if rfd_ok(x, now, hors) and 20 <= (x.get("pct") or 0) and (x.get("votes") is None or x["votes"] >= 5)]
    pool.sort(key=lambda x: (
        -datetime.datetime.fromisoformat(x.get("verifie") or x["seen"]).astimezone(ZoneInfo("America/Toronto")).date().toordinal(),
        -(_score(x, now) + (8 if (x.get("img_url") or x.get("img")) else 0))
    ))  # Les vérifications du jour d'abord, puis le score et la photo.
    if len(pool) < 3: return []
    picks, cats = sorted([x for x in pool if isinstance(x.get("top"), int)], key=lambda x: x["top"])[:5], set()  # choix à la main (champ top = rang)
    cats = {x["cat"] for x in picks}
    # Variété (demande d'Alex du 19 nov.) : 1 par catégorie, 1 par marque (un seul appareil Amazon), au plus 2 gros prix (150 $ et plus)
    # et au moins un petit prix (moins de 30 $) dans le Top 5.
    brands = {_marque_top(x) for x in picks}
    def ok(x, strict=True):
        if x in picks or _marque_top(x) in brands: return False
        if strict and x["cat"] in cats: return False
        if (x.get("price") or 0) >= 150 and sum((y.get("price") or 0) >= 150 for y in picks) >= 2: return False
        if len(picks) == 4 and not any((y.get("price") or 0) < 30 for y in picks) and (x.get("price") or 0) >= 30: return False
        return True
    for strict in (True, False):
        for x in pool:
            if len(picks) >= 5: break
            if ok(x, strict): picks.append(x); cats.add(x["cat"]); brands.add(_marque_top(x))
    for x in pool:
        if len(picks) >= 5: break
        if x not in picks: picks.append(x)
    try: (ROOT / "top_state.json").write_text(json.dumps({"src": "scan", "asins": [x["asin"] for x in picks], "maj": now.isoformat(timespec="minutes")}, ensure_ascii=False))
    except Exception: pass
    return picks

def index_recherche_n():
    now = datetime.datetime.now(datetime.timezone.utc); hors = HORS_SAISON(now)
    return _index_tous(now, hors)

def rfd_block(cats=None):
    L = load_scan()
    if cats: L = sorted([x for x in L if x.get("cat") in cats], key=lambda x: -_score(x, datetime.datetime.now(datetime.timezone.utc)))
    else:  # accueil : meilleurs deals et plus récents (même classement que le Top 5), 2 max par catégorie pour varier
        n, keep = {}, []
        _now = datetime.datetime.now(datetime.timezone.utc)
        for x in sorted(L, key=lambda x: -_score(x, _now)):
            if n.get(x.get("cat"), 0) < 60: keep.append(x); n[x.get("cat")] = n.get(x.get("cat"), 0) + 1
        L = keep
    now = datetime.datetime.now(datetime.timezone.utc)
    L = [x for x in L if rfd_ok(x, now, HORS_SAISON(now))]
    # saison passée (automne-hiver au Québec) : pas de planche à pagaie, piscine ou brûleur à mauvaises herbes
    hors = HORS_SAISON(now)
    L = [x for x in L if not hors.search(x["title"])]
    if not L: return ""
    if not cats:  # accueil : pas de doublon avec le Top 5, « un cadeau pour chaque membre » ni « Prix de Vendredi fou, déjà là » (22 nov. : la page se répétait vers le bas)
        _pv = {x["asin"] for x in _pv_home()}
        vus_t, L2 = set(), []
        for x in L:
            k = (x.get("title") or "").lower()[:40]
            if x.get("asin") in TOP_ASINS or x.get("asin") in FAM_ASINS or x.get("asin") in _pv or k in vus_t: continue
            vus_t.add(k); L2.append(x)
        L = _varier(L2)  # une marque et une catégorie à la fois, pas 60 vêtements de suite
    if not L: return ""
    card = rfd_card
    li = "".join(card(x) for x in (L[:80] if cats else L[:96]))  # accueil : 96 cartes (24 rangées), le reste est sur /recherche/ et /vendredi-fou/ (page d'accueil de 41 000 px le 22 nov. = trop longue)
    more = "" if cats else (f'<p class="more"><a href="/recherche/">🔎 Fouiller les {len(index_recherche_n())} rabais (filtres et tri) →</a></p>')
    return ('<section class="topbox" aria-label="Deals du moment"><h2>⚡ Les deals à saisir maintenant</h2>'
            '<p class="topsub">Les aubaines Amazon qui ont passé notre tri aujourd\'hui, avec notre verdict sur chaque carte. Elles partent vite!</p>'
            f'<ul class="deals">{li}</ul>{more}</section>')

GUIDE_PRIX = {"moins-de-25": (8, 25), "moins-de-50": (25, 50), "de-50-a-150": (50, 150), "gros-cadeaux": (150, 800)}
def rfd_prix_block(lo, hi, n=60):
    """Guides par budget : les deals du scan dans la fourchette, les plus payants et récents d'abord (28 nov. : plan 500 $/mois, valeur par clic)."""
    now = datetime.datetime.now(datetime.timezone.utc)
    hors = HORS_SAISON(now)
    L = [x for x in load_scan() if x.get("price") and lo < x["price"] <= hi and rfd_ok(x, now, hors) and not hors.search(x["title"])]
    if not L: return ""
    L = sorted(L, key=lambda x: -(_score(x, now) * (1 + _comm(x))))
    L = _varier(L)[:n]
    return ('<section class="topbox" aria-label="Deals du moment"><h2>⚡ Les rabais du moment dans ce budget</h2>'
            '<p class="topsub">Les aubaines qui ont passé notre tri, dans ta fourchette de prix. Elles partent vite!</p>'
            f'<ul class="deals">{"".join(rfd_card(x) for x in L)}</ul></section>')

def tri_block():
    """Accueil (16 nov. 2026) : pourquoi passer par ici avant d'acheter. Court, après les premiers deals."""
    return ('<section class="tri" aria-label="Comment on trie"><h2>Pas besoin de fouiller Amazon pendant des heures.</h2>'
            '<p class="trs">Un gros pourcentage ne veut pas toujours dire une bonne affaire. On fait le tri pour que tu repères vite ce qui vaut le clic.</p>'
            '<ul><li><b>🔎 On repère</b><span>Les baisses de prix qui ressortent, chaque jour.</span></li>'
            '<li><b>⚡ On trie</b><span>Chaque deal reçoit un verdict. Ce qui ne passe pas ne se rend pas ici.</span></li>'
            '<li><b>💰 Tu économises</b><span>Tu trouves ton deal et tu finalises ton achat sur Amazon.</span></li></ul>'
            '<p class="trl"><a href="/a-propos/#choix">Comment on rend nos verdicts →</a></p></section>')

FAM_ASINS = set()
FAMILLE = [("maman", "👩 Pour maman", {"beaute", "femme"}), ("papa", "👨 Pour papa", {"homme"}), ("enfants", "🧸 Pour les enfants", {"enfants", "jouets"}),
           ("ado", "🎧 Pour l'ado", {"tech"}), ("maison", "🏠 Pour la maison", {"maison"}), ("pitou", "🐾 Pour le pitou et le minou", {"animaux"})]

def famille_block():
    """Accueil (demande d'Alex du 9 nov. : viser l'audience, maximum de clics) : un cadeau pour chaque membre de la famille,
    4 deals frais par personne (photo d'abord), plus une rangée « bas de Noël » à moins de 25 $. Pas de doublon avec le Top 5."""
    now = datetime.datetime.now(datetime.timezone.utc); hors = HORS_SAISON(now)
    _pvh = {x["asin"] for x in _pv_home()}
    L = [x for x in load_scan() if rfd_ok(x, now, hors) and x.get("asin") not in TOP_ASINS and x.get("asin") not in _pvh]
    L.sort(key=lambda x: -(_score(x, now) + (30 if (x.get("img_url") or x.get("img")) else 0)))  # photo d'abord, nettement (plus vendeur)
    FAM_ASINS.clear(); rows = []; chips = []
    def take(f, n=4):
        out = []
        for x in L:
            if len(out) >= n: break
            if x["asin"] not in FAM_ASINS and f(x): out.append(x); FAM_ASINS.add(x["asin"])
        return out
    bas = take(lambda x: float(x["price"]) < 25)
    for key, lab, cats in FAMILLE:
        xs = take(lambda x, c=cats: x.get("cat") in c)
        if xs:
            chips.append(f'<a href="#{key}">{lab}</a>')
            rows.append(f'<h3 class="famh" id="{key}">{lab}</h3><ul class="deals">' + "".join(rfd_card(x, lab) for x in xs) + '</ul>')
    if bas:
        chips.append('<a href="#bas-de-noel">🎄 Bas de Noël, moins de 25 $</a>')
        rows.append('<h3 class="famh" id="bas-de-noel">🎄 Pour le bas de Noël, moins de 25 $</h3><ul class="deals">' + "".join(rfd_card(x, "🎄 Moins de 25 $") for x in bas) + '</ul>')
    if not rows: return ""
    return ('<section class="topbox" aria-label="Un cadeau pour chaque membre de la famille"><h2>🎁 Un cadeau pour chaque membre de la famille</h2>'
            '<p class="topsub">Des marques connues à gros rabais, choisies pour les familles du Québec. Touche une personne pour sauter à ses idées :</p>'
            '<p class="famc">' + "".join(chips) + '</p>' + "".join(rows) + '</section>')

def prevf_list():
    """Offres pré-Vendredi fou lues dans les dernières 72 h; variété par catégorie, puis image et rabais."""
    now = datetime.datetime.now(datetime.timezone.utc); hors = HORS_SAISON(now)
    L = [x for x in KEEPA_FRAIS.values() if x.get("vf") and x["asin"] not in RETIRES and x.get("price") and 15 <= (x.get("pct") or 0) <= 85
         and not hors.search(x["title"]) and not HORS_AUDIENCE.search(x["title"])]
    return [{**x, "verifie": x["seen"]} for x in _varier_par_jour(L)]

_MARQUES = re.compile(r"\b(Blink|Ring|eufy|Tapo|Arlo|Google|JBL|Bose|Sony|Anker|Soundcore|Samsung|Fujifilm|Canon|Nothing|Oral-B|Philips|Sonicare|Crest|Aquasonic|AquaSonic|BaBylissPRO|Conair|InfinitiPRO|Remington|grace & stella|NIVEA|NEOSTRATA|ATTITUDE|Hempz|Ninja|Shark|BISSELL|Hoover|Cuisinart|Nespresso|De'Longhi|Braun|Cosori|Chefman|FoodSaver|HexClad|HENCKELS|Lagostina|Rubbermaid|Thermos|Stanley|Levi|Signature by Levi|Carhartt|SAXX|Nautica|Amazon Essentials|Amazon Basics|Shapermint|Karl Lagerfeld|DKNY|Dockers|Aeropostale|PUMA|LEGO|Magna-Tiles|Melissa & Doug|Our Generation|B\\. toys|Crayola|Hot Wheels|National Geographic|Laura Ashley|Eddie Bauer|The North Face|Under Armour|Hanes|Crocs|DEWALT|SINGER|Roborock|Yankee Candle|Litter Genie)\b", re.I)
_ORDRE_CATS = ["beaute", "femme", "jouets", "maison", "homme", "enfants", "animaux", "tech", "gaming", "plein-air"]

def _marque(t):
    m = _MARQUES.search(t or "")
    return (m.group(1).lower().replace("signature by levi", "levi") if m else (t or "").split(" ")[-1].lower())

def _varier(L):
    """Variété (demande d'Alex du 18 nov.) : une carte par marque d'abord, catégories en alternance (beauté, femme, jouets, maison, homme...),
    puis le reste dans l'ordre d'origine. L doit déjà être trié (photo d'abord, plus gros rabais)."""
    par_cat = {}
    vus, reste = set(), []
    for x in L:
        b = _marque(x["title"])
        if b in vus: reste.append(x); continue
        vus.add(b); par_cat.setdefault(x.get("cat", ""), []).append(x)
    cats = [c for c in _ORDRE_CATS if c in par_cat] + [c for c in par_cat if c not in _ORDRE_CATS]
    out = []
    while any(par_cat.get(c) for c in cats):
        for c in cats:
            if par_cat.get(c): out.append(par_cat[c].pop(0))
    return out + reste

def _varier_par_jour(L):
    """Garde la variété par catégorie et place les offres du jour avant celles des jours précédents."""
    jours = {}
    for x in L:
        jour = datetime.datetime.fromisoformat(x["seen"]).astimezone(ZoneInfo("America/Toronto")).date()
        jours.setdefault(jour, []).append(x)
    return [x for jour in sorted(jours, reverse=True)
            for x in _varier(sorted(jours[jour], key=lambda x: (0 if x.get("img_url") else 1, -(x.get("pct") or 0))))]

def _pv_home(n=12):
    """Cartes de « Prix de Vendredi fou, déjà là » sur l'accueil : jamais celles du Top 5 (elles se répétaient juste en dessous, 22 nov.)."""
    return [x for x in prevf_list() if x["asin"] not in TOP_ASINS][:n]

def prevf_block(n=None):
    """Section mise en avant (demande d'Alex du 10 nov.) : les offres pré-Vendredi fou d'Amazon. n = nombre de cartes (accueil), None = toutes."""
    L = prevf_list()
    if n: L = [x for x in L if x["asin"] not in TOP_ASINS]
    if not L: return ""
    more = f'<p class="more"><a href="/recherche/">Voir les {len(L)} plus gros rabais →</a></p>' if n and len(L) > n else ""
    return ('<section class="topbox" id="pre-vendredi-fou" aria-label="Offres pré-Vendredi fou"><h2>🔥 Les plus gros rabais du moment</h2>'
            '<p class="topsub">Des rabais de 30 % et plus sur des marques connues, en vigueur maintenant. Prix vérifiés, datés sur chaque carte.</p>'
            f'<ul class="deals">{"".join(rfd_card(x, "🔥 Gros rabais") for x in (L[:n] if n else L))}</ul>{more}</section>')

OJ_THEMES = [("pre-vendredi-fou", "🔥 Les plus gros rabais du moment", lambda x: x.get("vf") and "Noël" not in x["title"]),
             ("tech", "🎧 Tech et son", lambda x: x["cat"] == "tech"),
             ("maison", "🏠 Maison et cuisine", lambda x: x["cat"] == "maison" and "Noël" not in x["title"]),
             ("noel", "🎄 Sapins et décos de Noël", lambda x: "Noël" in x["title"]),
             ("beaute", "💄 Beauté et coiffure", lambda x: x["cat"] == "beaute"),
             ("enfants", "🧸 Enfants et jouets", lambda x: x["cat"] in ("jouets", "enfants")),
             ("mode", "👕 Mode pour elle et lui", lambda x: x["cat"] in ("homme", "femme")),
             ("animaux", "🐾 Animaux et plein air", lambda x: x["cat"] in ("animaux", "plein-air"))]

def offres_du_jour_page():
    """Page /offres-du-jour/ (10 nov., demande d'Alex : « plus wow que le site ») : page d'arrivée de l'infolettre, mise en page à part.
    Tous les deals lus il y a moins de 72 h, par thème, grandes photos, filtres de prix, compte à rebours réel vers le 27 nov."""
    now = datetime.datetime.now(datetime.timezone.utc); hors = HORS_SAISON(now)
    L = [x for x in KEEPA_FRAIS.values() if x["asin"] not in RETIRES and x.get("price") and 15 <= (x.get("pct") or 0) <= 85
         and not hors.search(x["title"]) and not HORS_AUDIENCE.search(x["title"])]
    L.sort(key=lambda x: (-datetime.datetime.fromisoformat(x["seen"]).timestamp(), 0 if x.get("img_url") else 1, -(x.get("pct") or 0)))
    EMO = {"tech": "🎧", "maison": "🏠", "beaute": "💄", "jouets": "🧸", "enfants": "🧸", "homme": "👕", "femme": "👗", "animaux": "🐾", "plein-air": "🏃"}
    def when(x):
        d = datetime.datetime.fromisoformat(x["seen"]).astimezone(ZoneInfo("America/Toronto"))
        return f'{"1er" if d.day == 1 else d.day} {_MOC[d.month-1]}'
    def card(x, big=False):
        u = f'https://www.amazon.ca/dp/{e(x["asin"])}?tag={TAG}'
        pic = (f'<img src="{e(x["img_url"])}" alt="{e(x["title"][:80])}" loading="lazy" width="300" height="300" onerror="this.outerHTML=\'<span class=emo>🔥</span>\'">' if x.get("img_url")
               else f'<span class="emo" aria-hidden="true">{EMO.get(x["cat"], "🔥")}</span>')
        eco = float(x["was"]) - float(x["price"])
        return (f'<li class="c{" big" if big else ""}" data-asin="{e(x["asin"])}" data-price="{x["price"]}" data-pct="{x["pct"]}"><a href="{u}" target="_blank" rel="sponsored nofollow noopener">'
                f'<div class="ph">{pic}<b class="pc">-{x["pct"]}&nbsp;%</b></div><div class="tx">{REC_BADGE if x.get("record") else (VB.format(verdict(x)[0]) if verdict(x)[0] else "")}<h3>{e(x["title"])}</h3>'
                f'<p class="px"><s>{_money(float(x["was"]))}</s><strong>{_money(float(x["price"]))}</strong></p>'
                f'<p class="eco">Tu économises {_money(eco)}</p><span class="go">Voir le deal 👉</span>'
                f'<small>prix vérifié le {when(x)}</small></div></a></li>')
    if not L:
        return page("offres-du-jour", "Les offres du jour | Rabais Flash QC", "Les offres du jour", "Les deals du jour arrivent bientôt. Reviens dans quelques heures!", [], "")
    pris, chips, rows = set(), [], []
    vedette = next((x for x in L if x.get("img_url")), L[0]); pris.add(vedette["asin"])
    for key, lab, f in OJ_THEMES:
        xs = [x for x in L if x["asin"] not in pris and f(x)]
        if not xs: continue
        pris.update(x["asin"] for x in xs)
        chips.append(f'<a href="#{key}">{lab}</a>')
        rows.append(f'<section id="{key}"><h2>{lab} <em>{len(xs)}</em></h2><ul class="g">' + "".join(card(x) for x in xs) + '</ul></section>')
    n = len(pris); mx = max(x["pct"] for x in L); title = "Les offres du jour sur Amazon.ca, triées par thème | Rabais Flash QC"
    desc = f"{n_verifies()} deals vérifiés, jusqu'à -{mx} % : marques connues, vrais rabais, photos et prix datés, classés par thème."
    css = """*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif;background:#12060a;color:#1d1d1f}
a{color:inherit}.hero{position:relative;overflow:hidden;background:radial-gradient(120% 90% at 50% 0,#e01e2f 0,#a50d1c 45%,#4a0610 100%);color:#fff;text-align:center;padding:26px 16px 30px}
.hero:before,.hero:after{content:"";position:absolute;inset:-50%;background-image:radial-gradient(#ffd45a 1.2px,transparent 1.6px),radial-gradient(#fff 1px,transparent 1.4px);background-size:90px 90px,140px 140px;background-position:0 0,40px 60px;opacity:.35;animation:nei 26s linear infinite}
.hero:after{animation-duration:40s;opacity:.2;background-size:170px 170px,110px 110px}@keyframes nei{to{transform:translateY(140px)}}
.hero>*{position:relative;z-index:1}.logo{display:inline-block;letter-spacing:.18em;font-size:.82rem;text-decoration:none;color:#fff;opacity:.95}.logo b{color:#ffc629}
.hero h1{margin:.5rem auto .3rem;font-size:clamp(2rem,7vw,3.4rem);line-height:1.05;font-weight:900;max-width:14ch;text-wrap:balance}
.hero h1 span{color:#ffc629;display:block}.hero p{margin:.4rem auto 0;max-width:34rem;font-size:1.02rem;line-height:1.45}
.cd{display:inline-flex;gap:8px;margin-top:16px;align-items:center;flex-wrap:wrap;justify-content:center}.cd i{font-style:normal;font-size:.85rem;opacity:.9;width:100%}
.cd b{background:#12060a;color:#ffc629;border-radius:10px;padding:8px 10px;min-width:58px;font-size:1.5rem;font-variant-numeric:tabular-nums;line-height:1;box-shadow:0 4px 14px rgba(0,0,0,.35)}
.cd b small{display:block;font-size:.6rem;color:#fff;font-weight:600;letter-spacing:.08em;margin-top:4px}
.bar{position:sticky;top:0;z-index:5;background:#12060a;padding:10px 12px;display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;box-shadow:0 6px 16px rgba(0,0,0,.4)}
.bar::-webkit-scrollbar{display:none}.bar a,.fl button{flex:none;white-space:nowrap;text-decoration:none;font:600 .88rem system-ui,sans-serif;padding:8px 13px;border-radius:99px;background:#2a1217;color:#fff;border:1px solid #4d2029;cursor:pointer}
.bar a:hover{background:#c1121f}main{background:#fff7ec;padding:16px 12px 30px}.w{max-width:1120px;margin:0 auto}
.fl{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:4px 0 6px}.fl span{font-size:.88rem;font-weight:700;color:#5b3a3f}
.fl button{background:#fff;color:#7a1220;border-color:#e3c9b6}.fl button[aria-pressed=true]{background:#c1121f;color:#fff;border-color:#c1121f}
section{scroll-margin-top:64px}h2{font-size:1.45rem;margin:26px 2px 12px;color:#7a0c18}h2 em{font-style:normal;font-size:.8rem;background:#ffc629;color:#3a2a00;border-radius:99px;padding:2px 9px;vertical-align:middle}
.g{list-style:none;margin:0;padding:0;display:grid;gap:12px;grid-template-columns:repeat(2,minmax(0,1fr))}@media(min-width:700px){.g{grid-template-columns:repeat(3,minmax(0,1fr))}}@media(min-width:980px){.g{grid-template-columns:repeat(4,minmax(0,1fr))}}
.c{background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 2px 10px rgba(90,20,30,.1);transition:transform .18s,box-shadow .18s}.c:hover{transform:translateY(-4px);box-shadow:0 12px 26px rgba(90,20,30,.22)}
.c a{display:flex;flex-direction:column;height:100%;text-decoration:none}.ph{position:relative;aspect-ratio:1;background:#fff;display:flex;align-items:center;justify-content:center;padding:12px}
.ph img{max-width:100%;max-height:100%;width:auto;height:auto;object-fit:contain}.emo{font-size:4.2rem}
.pc{position:absolute;top:10px;left:10px;background:#c1121f;color:#fff;font-size:1.02rem;font-weight:900;padding:5px 10px;border-radius:99px;box-shadow:0 3px 8px rgba(193,18,31,.4)}
.tx{padding:4px 12px 12px;display:flex;flex-direction:column;flex:1}.c h3{font-size:.92rem;line-height:1.3;margin:0 0 6px;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.px{margin:auto 0 0;display:flex;flex-wrap:wrap;align-items:baseline;gap:6px}.px s{color:#8a7b74;font-size:.85rem}.px strong{color:#c1121f;font-size:1.35rem;font-weight:900}
.eco{margin:2px 0 8px;font-size:.78rem;font-weight:700;color:#0f7a3d}.go{display:block;text-align:center;background:#ffc629;color:#2b2000;font-weight:800;border-radius:99px;padding:10px 8px;font-size:.92rem}
.c:hover .go{background:#c1121f;color:#fff}.c small{display:block;text-align:center;color:#8a7b74;font-size:.7rem;margin-top:6px}
.big{max-width:760px;margin:4px auto 0;list-style:none;border:3px solid #ffc629}.big a{flex-direction:row;align-items:center}.big .ph{flex:0 0 42%}.big h3{font-size:1.15rem;-webkit-line-clamp:4}.big .px strong{font-size:2rem}
.kick{display:block;text-align:center;font-weight:900;letter-spacing:.1em;font-size:.8rem;color:#c1121f;margin:8px 0}
.c.hi{outline:4px solid #ffc629;outline-offset:2px}.none{display:none;text-align:center;color:#5b3a3f;padding:8px}
.cta{background:#12060a;color:#fff;text-align:center;padding:28px 16px}.cta h2{color:#ffc629;margin:0 0 8px}.cta p{margin:0 auto 14px;max-width:32rem}
.cta a.b{display:inline-block;margin:4px;background:#ffc629;color:#2b2000;font-weight:800;text-decoration:none;border-radius:99px;padding:12px 20px}.cta a.b.r{background:#c1121f;color:#fff}
footer{background:#12060a;color:#c9b6b9;font-size:.78rem;line-height:1.5;text-align:center;padding:6px 16px 30px}footer a{color:#fff}
@media(prefers-reduced-motion:reduce){.hero:before,.hero:after{animation:none}.c{transition:none}html{scroll-behavior:auto}}"""
    js = """(function(){var t=Date.parse("2026-11-27T05:00:00Z"),el=document.getElementById("cd");function f(){var ms=t-Date.now();if(ms<=0){el.innerHTML="<i>C'est le Vendredi fou! 🔥</i>";return}
var d=Math.floor(ms/864e5),h=Math.floor(ms%864e5/36e5),m=Math.floor(ms%36e5/6e4),s=Math.floor(ms%6e4/1e3);
el.innerHTML="<i>Le Vendredi fou commence dans</i><b>"+d+"<small>JOURS</small></b><b>"+h+"<small>HEURES</small></b><b>"+m+"<small>MIN</small></b><b>"+s+"<small>SEC</small></b>"}f();setInterval(f,1000);
var bs=document.querySelectorAll(".fl button");bs.forEach(function(b){b.addEventListener("click",function(){bs.forEach(function(x){x.setAttribute("aria-pressed",x===b)});var mx=+b.dataset.max||1e9,mp=+b.dataset.pct||0;
document.querySelectorAll("section").forEach(function(sec){var n=0;sec.querySelectorAll(".c").forEach(function(c){var ok=+c.dataset.price<=mx&&+c.dataset.pct>=mp;c.style.display=ok?"":"none";if(ok)n++});sec.style.display=n?"":"none"})})});
var a=location.hash.slice(1);if(/^[A-Z0-9]{10}$/.test(a)){var d=document.querySelector('[data-asin="'+a+'"]');if(d){d.classList.add("hi");setTimeout(function(){d.scrollIntoView({block:"center"})},200)}}})();"""
    return (f'<!doctype html><html lang="fr-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title>'
            f'<meta name="description" content="{e(desc)}"><link rel="canonical" href="{DOMAIN}/offres-du-jour/"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">'
            f'<meta property="og:image" content="{DOMAIN}/partage-noel.jpg"><meta name="theme-color" content="#a50d1c"><style>{css}</style></head><body>'
            f'<header class="hero"><a class="logo" href="/">⚡ RABAIS <b>FLASH</b> QC</a><h1>Les offres du jour<span>jusqu\'à -{mx}&nbsp;%</span></h1>'
            f'<p><b>Les rabais qui valent vraiment le clic.</b> {n_verifies()} deals vérifiés, triés pour les familles du Québec, avec notre verdict sur chaque carte. Voici les {n} offres du jour par thème.</p><div class="cd" id="cd" aria-live="off"></div></header>'
            f'<nav class="bar" aria-label="Thèmes">{"".join(chips)}</nav><main><div class="w">'
            f'<span class="kick">⭐ LE COUP DE CŒUR DU JOUR</span><ul style="margin:0;padding:0">{card(vedette, True)}</ul>'
            '<div class="fl" style="margin-top:20px"><span>Mon budget :</span><button aria-pressed="true">Tout voir</button><button aria-pressed="false" data-max="25">Moins de 25 $</button>'
            '<button aria-pressed="false" data-max="50">Moins de 50 $</button><button aria-pressed="false" data-max="100">Moins de 100 $</button><button aria-pressed="false" data-pct="40">-40 % et plus</button></div>'
            + "".join(rows) + '</div></main>'
            f'<div class="cta"><h2>Ne manque pas le prochain deal</h2><p>Les meilleures offres partent en quelques heures. Suis-nous pour être averti en premier, c\'est gratuit.</p>'
            f'<a class="b" href="/courriel/">📬 Les deals par courriel</a><a class="b r" href="{FB}" target="_blank" rel="noopener">Suivre sur Facebook</a><a class="b r" href="/">Voir tout le site</a></div>'
            '<footer><p>Les prix et la disponibilité changent vite : vérifie le prix final sur Amazon avant d\'acheter.<br>En tant que Partenaire Amazon, je réalise un bénéfice sur les achats remplissant les conditions requises.</p>'
            '<p><a href="/a-propos/">À propos</a> · <a href="/confidentialite/">Confidentialité</a></p></footer>'
            f'<script>{js}</script></body></html>')

def vf_block():
    """Page Vendredi fou : meilleurs deals Keepa vérifiés dans les dernières 72 h + compte à rebours vers le 27 nov. 2026."""
    now = datetime.datetime.now(datetime.timezone.utc)
    hors = HORS_SAISON(now)
    L = [x for x in KEEPA_FRAIS.values() if x["asin"] not in RETIRES and x.get("price") and (x.get("pct") or 0) >= 15 and not hors.search(x["title"]) and not HORS_AUDIENCE.search(x["title"])]
    L = [{**x, "verifie": x["seen"]} for x in sorted(L, key=lambda x: (-datetime.datetime.fromisoformat(x["seen"]).timestamp(), -(x.get("pct") or 0)))[:40]]
    cd = ('<div class="seas" style="display:block;text-align:center"><strong id="vfc">Vendredi fou : 27 novembre 2026</strong></div>'
          '<script>(function(){var el=document.getElementById("vfc"),t=Date.parse("2026-11-27T05:00:00Z");function f(){var ms=t-Date.now();if(ms<=0){el.textContent="C\'est le Vendredi fou! 🔥";return}var d=Math.floor(ms/864e5),h=Math.floor(ms%864e5/36e5),m=Math.floor(ms%36e5/6e4);el.innerHTML="Vendredi fou dans <b>"+d+" j "+h+" h "+m+" min</b>"}f();setInterval(f,60000)})();</script>')
    cd += prevf_block()
    _pv = {x["asin"] for x in prevf_list()}; L = [x for x in L if x["asin"] not in _pv]
    if not L: return cd
    return (cd + '<section class="topbox" aria-label="Meilleurs deals vérifiés"><h2>🔥 Les meilleurs deals vérifiés aujourd\'hui</h2>'
            '<p class="topsub">Prix vérifiés sur Keepa, avec la date de lecture. Ils bougent vite : vérifie le prix final avant d\'acheter.</p>'
            f'<ul class="deals">{"".join(rfd_card(x) for x in L)}</ul></section>')

PIXEL_ID = "1174148235151816"
PIXEL_HEAD = ("<script>!function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?n.callMethod.apply(n,arguments):n.queue.push(arguments)};"
    "if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}"
    "(window,document,'script','https://connect.facebook.net/en_US/fbevents.js');"
    "var rc=null;try{rc=localStorage.getItem('rf_c')}catch(x){}"
    "fbq('consent',rc==='1'?'grant':'revoke');"
    f"fbq('init','{PIXEL_ID}');fbq('track','PageView');</script>")
PIXEL_BODY = ("<div id=\"rfc\" style=\"display:none;position:fixed;left:8px;right:8px;bottom:8px;z-index:99999;background:#fff;color:#222;border:1px solid #ddd;border-radius:12px;padding:12px 14px;box-shadow:0 4px 18px rgba(0,0,0,.25);font:14px/1.35 system-ui,sans-serif;max-width:560px;margin:0 auto\">"
    "On mesure les visites avec Meta pour améliorer nos pubs. Aucune info personnelle n'est demandée. Tu acceptes?"
    "<div style=\"margin-top:8px;display:flex;gap:8px\"><button id=\"rfy\" style=\"flex:1;padding:9px;border:0;border-radius:8px;background:#a50d1c;color:#fff;font-weight:700\">Oui</button>"
    "<button id=\"rfn\" style=\"flex:1;padding:9px;border:1px solid #bbb;border-radius:8px;background:#fff;color:#222\">Non merci</button></div></div>"
    "<script>(function(){var b=document.getElementById('rfc'),c=null;try{c=localStorage.getItem('rf_c')}catch(x){}"
    "if(c===null&&b)b.style.display='block';"
    "function s(v){try{localStorage.setItem('rf_c',v)}catch(x){}if(b)b.style.display='none';if(window.fbq)fbq('consent',v==='1'?'grant':'revoke');}"
    "var y=document.getElementById('rfy'),n=document.getElementById('rfn');if(y)y.onclick=function(){s('1')};if(n)n.onclick=function(){s('0')};"
    "document.addEventListener('click',function(ev){var a=ev.target.closest&&ev.target.closest('a[href*=\"amazon.ca\"]');if(a&&window.fbq)fbq('trackCustom','ClicOffre',{page:location.pathname});},true);})();</script>")

def write(slug, content):
    p = OUT / slug / "index.html" if slug else OUT / "index.html"
    if "</head>" in content and "fbevents.js" not in content:
        content = content.replace("</head>", PIXEL_HEAD + "</head>", 1)
        content = content.replace("</body>", PIXEL_BODY + "</body>", 1)
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content)

def a_verifier():
    """suivi/a_verifier.json : tous les produits avec prix présents sur le site, pour la vérification dans Chrome."""
    L = [{"asin": d["asin"], "titre": f'{d.get("brand", "")} {d.get("name", "")}'.strip(), "prix_affiche": d.get("price")} for d in DEALS if d.get("asin") and d.get("price")]
    now = datetime.datetime.now(datetime.timezone.utc)
    L += [{"asin": x["asin"], "titre": x["title"], "prix_affiche": x.get("price")} for x in load_scan() if rfd_ok(x, now, HORS_SAISON(now))]
    try: (ROOT / "suivi" / "a_verifier.json").write_text(json.dumps({"genere": now.isoformat(timespec="minutes"), "produits": L}, ensure_ascii=False, indent=1))
    except Exception: pass

# --- Page /jouets/ : tous les âges, boutons d'âge et de thèmes (demande d'Alex, 7 déc. : lien sponsorisé de 7 jours) ---
_AGES = [("bebe","👶 0-2 ans"),("3-5","🧸 3-5 ans"),("6-9","🚀 6-9 ans"),("10+","🎮 10 ans et ados"),("adulte","🧩 Adultes et famille")]
_THEMES_JOUETS = [("idees-cadeaux","🎁 Idées cadeaux"),("maison","🏠 Maison"),("beaute","💄 Beauté"),("tech","🎧 Tech"),("gaming","🎮 Gaming"),("mode","👗 Mode"),
                  ("plein-air","🏕️ Plein air"),("animaux","🐾 Animaux"),("epicerie","🛒 Épicerie"),("recherche","🔎 Tout chercher")]
def _age_jouet(t):
    s = t.lower()
    if re.search(r"b[ée]b[ée]|baby|infant|toddler|tout-petits?|montessori|nourrisson|\\b1 [àa] [23]\\b|\b\d+\s*(?:-\s*\d+\s*)?mois|months?", s): return "bebe"
    if re.search(r"adult|adulte|jigsaw|casse-t[êe]te|puzzle|botanicals|icons|architecture|board game|jeu de soci|monopoly|ravensburger|\b1[8-9]\+|\b[2-9]\d\s*ans", s): return "adulte"
    m = re.search(r"(?:ages?|[àa] partir de|\bde)\s*(\d{1,2})|(\d{1,2})\s*(?:\+|ans|years?|yrs?)", s)
    a = int(next(g for g in m.groups() if g)) if m else None
    if a is None:
        if re.search(r"fisher.?price|vtech|little people|tiny love", s): return "bebe"
        if re.search(r"technic|speed champions|ninjago|creator|star wars|marvel|harry potter|minecraft|pokémon|pokemon|playstation|nintendo", s): return "10+"
        if re.search(r"hot wheels|playmobil|barbie|paw patrol|pat.?patrouille|bluey|play-?doh|duplo|peppa|cocomelon|gabby|squishmallow|melissa", s): return "3-5"
        return "6-9"
    if a <= 2: return "bebe"
    if a <= 5: return "3-5"
    if a <= 9: return "6-9"
    return "10+"

_TYPES = [("jv","🎮 Jeux vidéo"),("lego","🧱 LEGO"),("puzzle","🧩 Puzzles"),("art","🎨 Coloriage et bricolage"),("societe","🎲 Jeux de société"),
          ("autos","🏎️ Autos et figurines"),("educ","🔬 Éducatif et sciences"),("poupee","🧸 Poupées et peluches"),("autre","✨ Autres jouets")]
_ART = re.compile(r"artisanat|loisirs cr[ée]atifs|arts? et m[ée]tiers|argile|kit de (?:fabrication|peinture|collage|broderie)|colou?ring|coloriage|crayon|crayola|markers?|feutres?|paint(?:ing)? (?:set|kit|by)|peinture|craft kit|bricolage|play-?doh|pâte [àa] modeler|sticker book|autocollants|aquarelle|watercolor|sketch|dessin|drawing|slime|perles|beads", re.I)
_JV = re.compile(r"nintendo|playstation|\bps[45]\b|xbox|switch|manette|controller|gamepad|console|casque (?:de )?jeu|gaming|jeu vid|video game|steam deck|razer|hyperx|turtle beach|logitech g", re.I)
def _type_jouet(x):
    t = x["title"]
    if x.get("cat") == "gaming" or _JV.search(t): return "jv"
    if re.search(r"\blego\b|duplo|magna.?tiles|building (?:set|blocks)|briques|blocs? de construction", t, re.I): return "lego"
    if re.search(r"puzzle|jigsaw|casse-t[êe]te|ravensburger", t, re.I): return "puzzle"
    if _ART.search(t): return "art"
    if re.search(r"montessori|stem|sciences?|scientifique|microscope|t[ée]lescope|exp[ée]riences|national geographic|robot|codage|magn[ée]tiques?|carreaux|apprentissage|[ée]ducatif", t, re.I): return "educ"
    if re.search(r"board game|jeu de soci|monopoly|card game|jeu de cartes|\buno\b|party game|trivia", t, re.I): return "societe"
    if re.search(r"hot wheels|monster truck|tonka|figurine|figure|schleich|transformers|playmobil|funko|hex ?bots|nerf|bruder|car\b|voiture|truck", t, re.I): return "autos"
    if re.search(r"barbie|poup[ée]e|doll|squishmallow|peluche|plush|stuffed|bluey|l\.o\.l|monster high|kpop|gabby", t, re.I): return "poupee"
    return "autre"
# Tuiles « encore plus de choix » : pages de rabais Amazon.ca filtrées par thème (Amazon les met à jour en continu, aucun scan requis)
def _az(q, i=""):
    return "https://www.amazon.ca/-/fr/s?k=" + urllib.parse.quote_plus(q) + (f"&i={i}" if i else "") + "&" + _DF + _T
_MORE_JOUETS = [("🎮","Consoles et manettes",_az("manette console","videogames")),("🕹️","Jeux vidéo",_az("jeu vidéo","videogames")),("🧱","LEGO",_az("LEGO","toys")),
    ("🧩","Puzzles et casse-têtes",_az("puzzle casse-tête","toys")),("🎨","Coloriage et bricolage",_az("coloriage bricolage crayons","toys")),("🎲","Jeux de société",_az("jeu de société","toys")),
    ("🏎️","Hot Wheels et autos",_az("Hot Wheels autos","toys")),("🪆","Poupées et Barbie",_az("poupée Barbie","toys")),("🧸","Peluches",_az("peluche","toys")),
    ("👶","Jouets bébé",_az("jouets bébé","baby")),("🔬","Sciences et construction",_az("jouet sciences STEM construction","toys")),("🚲","Plein air enfants",_az("jouets extérieur enfants","toys")),
    ("🎭","Déguisements",_az("déguisement enfant","toys")),("🎧","Casques et écouteurs ados",_az("casque ados gaming","electronics")),("⚡","Offres éclair du jour","https://www.amazon.ca/-/fr/deals?tag="+TAG)]

def jouets_extra():
    now = datetime.datetime.now(datetime.timezone.utc); hors = HORS_SAISON(now)
    def bon(x):
        t = x["title"]
        if not rfd_ok(x, now, hors) or hors.search(t) or x.get("cat") == "animaux": return False
        if re.search(r"elegoo|averino|towe|serviette|beach|router|trim|sink|drill|wrench|suit|mirror", t, re.I): return False
        if x.get("cat") in ("gaming", "jouets"): return not _PAS_JOUET.search(t)
        if _PAS_JOUET.search(t): return False
        return bool(_JOUETS.search(t)) or (bool(_ART.search(t)) and x.get("cat") in ("jouets", "enfants")) or (bool(_JV.search(t)) and x.get("cat") in ("jouets", "enfants", "tech")) or bool(re.search(r"nintendo|playstation|xbox|manette|controller|steam deck|turtle beach", t, re.I))
    L = [x for x in load_scan() if bon(x)]
    seen, U = set(), []
    for x in sorted(L, key=lambda x: (0 if x.get("img_url") else 1, -(x.get("pct") or 0))):
        k = x["title"].lower()[:40]
        if k in seen: continue
        seen.add(k); U.append(x)
    U = U[:400]
    # deals jouets de l'API Amazon (demande d'Alex, 8 déc.) : cartes standard du site, mêmes filtres d'âge et de genre
    _api, _vus = [], {x["title"].lower()[:40] for x in U}
    for d in sorted([d for d in data["deals"] if d.get("cat") == "jouets" and d.get("source") == "api" and d.get("price") and (d.get("pct") or 0) >= 20 and _age(d) <= 2 and d.get("asin") not in RETIRES], key=lambda d: -_attrait({**d, "live": True})):
        t = d.get("name") or ""; k = t.lower()[:40]
        if not t or k in _vus or hors.search(t) or _PAS_JOUET.search(t) or re.search(r"elegoo|averino|towe|serviette|beach|router|trim|sink|drill|wrench|suit|mirror", t, re.I): continue
        _vus.add(k); _api.append({**d, "title": t, "live": True, "amzPct": d.get("amzPct") or d["pct"]})
    _api = _api[:500]
    ca = {g: 0 for g, _ in _AGES}; ct = {g: 0 for g, _ in _TYPES}; cards = []
    for x in U:
        g = "10+" if x.get("cat") == "gaming" or _type_jouet(x) == "jv" else _age_jouet(x["title"]); ty = _type_jouet(x)
        ca[g] += 1; ct[ty] += 1
        cards.append(rfd_card(x).replace('<li class="deal"', f'<li class="deal" data-age="{g}" data-type="{ty}"', 1))
    for x in _api:
        ty = _type_jouet(x); g = "10+" if ty == "jv" else _age_jouet(x["title"])
        ca[g] += 1; ct[ty] += 1
        cards.append(deal_html(x).replace('<li class="deal"', f'<li class="deal" data-age="{g}" data-type="{ty}"', 1))
    U = U + _api
    ag = '<button type="button" class="on" data-v="">Tous les âges (' + str(len(U)) + ')</button>' + "".join(f'<button type="button" data-v="{g}">{n} ({ca[g]})</button>' for g, n in _AGES if ca[g])
    tp = '<button type="button" class="on" data-v="">Tout</button>' + "".join(f'<button type="button" data-v="{g}">{n} ({ct[g]})</button>' for g, n in _TYPES if ct[g])
    themes = "".join(f'<a href="/{s}/">{n}</a>' for s, n in _THEMES_JOUETS)
    more = "".join(f'<a class="bt" href="{e(u)}" target="_blank" rel="sponsored nofollow noopener"><i>{ic}</i><b>{e(n)}</b><span>Voir les rabais →</span></a>' for ic, n, u in _MORE_JOUETS)
    css = ('<style>.jch{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}.jch button{font:inherit;font-size:16px;font-weight:700;padding:8px 13px;border-radius:999px;border:2px solid #C1121F;background:#fff;color:#8E0B16;cursor:pointer}'
           '.jch button.on{background:#C1121F;color:#fff}.jth{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 22px}.jth a{text-decoration:none;font-weight:700;font-size:16px;padding:9px 14px;border-radius:999px;background:#FFF3CF;border:2px solid #FFC72C;color:#5A0A10}.jvide{display:none;margin:14px 0;font-weight:700}</style>')
    js = ('<script>(function(){var A="",T="",l=document.querySelectorAll("#jl li"),v=document.getElementById("jvide");function f(){var n=0;l.forEach(function(li){var ok=(!A||li.dataset.age===A)&&(!T||li.dataset.type===T);li.style.display=ok?"":"none";if(ok)n++});v.style.display=n?"none":"block"}'
          'function bind(id,set){var b=document.querySelectorAll("#"+id+" button");b.forEach(function(x){x.addEventListener("click",function(){b.forEach(function(y){y.classList.remove("on")});x.classList.add("on");set(x.dataset.v);f()})})}'
          'bind("jch",function(x){A=x});bind("jtp",function(x){T=x})})();</script>')
    return (css + '<h2>🎯 Choisis l\'âge</h2><div class="jch" id="jch">' + ag + '</div>'
            '<h2>🎲 Choisis le genre</h2><div class="jch" id="jtp">' + tp + '</div>'
            '<p class="jvide" id="jvide">Rien dans ce mélange pour l\'instant. Essaie un autre âge, ou regarde les tuiles « Encore plus de choix » plus bas 👇</p>'
            '<ul class="deals" id="jl">' + "".join(cards) + '</ul>' + js
            + '<section class="brands"><h2>🔥 Encore plus de choix sur Amazon.ca</h2><p class="topsub">Consoles, manettes, LEGO, puzzles, coloriage et plus encore. Un clic et tu vois <b>tout ce qui est en rabais</b>, mis à jour par Amazon en continu.</p><div class="btg">' + more + '</div></section>'
            + '<h2>🛍️ Pas juste des jouets? Magasine par thème</h2><div class="jth">' + themes + '</div>')

def main():
    OUT.mkdir(exist_ok=True)
    a_verifier()
    urls = []
    for slug, title, h1, intro, f, more in PAGES:
        if slug == "vendredi-fou":
            (OUT / slug).mkdir(exist_ok=True)
            (OUT / slug / "index.html").write_text('<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Rabais Flash QC</title><meta name="robots" content="noindex"><link rel="canonical" href="' + DOMAIN + '/"><meta http-equiv="refresh" content="0;url=/"></head><body><a href="/">Rabais Flash QC</a></body></html>')
            continue
        items = order([d for d in DEALS if f(d)])
        extra = after = ""
        topblock = ""
        if slug == "":
            tpicks, topblock = top5()
            tids = {id(x) for x in tpicks}
            items = [x for x in items if id(x) not in tids]
        if more:
            after = '<h2>Plus de choix sur Amazon.ca</h2><p class="more">' + "".join(f'<a href="{e(search(q))}" target="_blank" rel="sponsored nofollow noopener">{e(n)}</a>' for n, q in more) + "</p>"
        brands = [b for b in STORE_CAT.get(slug, []) if b in STORES]
        if brands:
            extra = '<h2>Les boutiques de tes marques préférées</h2><p class="more">' + "".join(f'<a href="{e(STORES[b])}" target="_blank" rel="sponsored nofollow noopener">{e(b)}</a>' for b in brands) + "</p><h2>Les deals du moment</h2>"
        if slug in ("beaute", "maison", "mode"):
            extra = brand_block({slug}, "💖 Les rabais de tes marques préférées") + extra
        _rc = {"enfants": {"enfants", "jouets"}, "plein-air": {"plein-air"}, "tech": {"tech"}, "gaming": {"gaming"}, "animaux": {"animaux"}, "epicerie": {"epicerie"},
               "beaute": {"beaute"}, "maison": {"maison"}, "mode": {"mode", "homme", "femme"}}.get(slug)
        if _rc: extra = rfd_block(_rc) + "<!--NL-->" + dealcat_block(_rc) + extra
        if slug == "vendredi-fou": extra = vf_block() + extra
        if slug == "epicerie":
            _u = "https://www.amazon.ca/-/fr/deals?discounts-widget=%2522%257B%255C%2522state%255C%2522%253A%257B%255C%2522refinementFilters%255C%2522%253A%257B%255C%2522departments%255C%2522%253A%255B%255C%25226967216011%255C%2522%255D%257D%252C%255C%2522rangeRefinementFilters%255C%2522%253A%257B%255C%2522percentOff%255C%2522%253A%257B%255C%2522min%255C%2522%253A20%252C%255C%2522max%255C%2522%253A40%257D%257D%257D%252C%255C%2522version%255C%2522%253A1%257D%2522&tag=" + TAG
            extra = '<h2>🛒 Les rabais épicerie du moment</h2><p class="more"><a href="' + e(_u) + '" target="_blank" rel="sponsored nofollow noopener">Voir tous les deals épicerie de 20 % à 40 %</a></p>' + extra
        if slug == "idees-cadeaux":
            extra = ('<h2>🎁 Trouve le cadeau parfait</h2><div class="idg">' + "".join(f'<a href="/idees-cadeaux/{x[0]}/"><b>{x[4][0][0]}</b><span>{e(x[2])}</span><small>{len(x[4])} idées + les rabais du moment</small></a>' for x in GUIDES)
                     + '</div><h2>📖 Nos guides d\'achat</h2><p class="more">' + "".join(f'<a href="/{a["slug"]}/">{e(a["h1"])}</a>' for a in ARTICLES) + '</p><h2>Par budget, directement sur Amazon.ca</h2><div class="tgs">'
                     + "".join(tile_block(f"budget|{k}", i, t, "Des idées vues sur Amazon.ca, livraison Prime.", sp("cadeau", hi, lo)) for k,(i,t,lo,hi) in enumerate([("💵","Moins de 25 $",None,25),("💰","25 $ à 50 $",25,50),("💎","50 $ à 100 $",50,100),("👑","100 $ et plus",100,None)]))
                     + '</div>' + extra)
        if slug == "halloween":
            extra = '<h2>🎃 Choisis ton univers</h2><div class="hwgrid">' + "".join(f'<a href="{e(u)}" target="_blank" rel="sponsored nofollow noopener"><b>{i}</b><span>{e(t)}</span><small>{e(sub)}</small></a>' for i,t,sub,u in HWTILES) + '</div><p>⏰ Conseil : commande tôt, les tailles populaires partent vite!</p><h2>👻 Nos trouvailles épeurantes</h2>'
            after = ""
        if slug == "":
            pills = "".join(f'<a href="{e(STORES[b])}" target="_blank" rel="sponsored nofollow noopener">{e(b)}</a>' for b in HOME_STORES if b in STORES)
            hw = sorted([x for x in DEALS if x["cat"] == "halloween" and id(x) not in tids and x.get("live") and x.get("pct") and x.get("why")], key=lambda x: -x["pct"])[:4]
            hwblock = ""
            if False:
                hwblock = ('<h2>🎃 Halloween : les meilleurs rabais du moment</h2><ul class="deals">' + "".join(deal_html(x) for x in hw) + '</ul>'
                           '<p class="more"><a href="/halloween/">Voir tous les rabais Halloween →</a></p>')
            extra = (("" if (vf_strip() or xmas_strip()) else season_banner()) + topblock + prevf_block(12) + tri_block() + "<!--NL-->" + famille_block() + gift_chips() + rfd_block() + brand_block() + dealcat_block() + hwblock + '<h2>Plus de deals</h2>')
            items = [x for x in items if x["cat"] != "halloween"][:12]
            after = ('<h2>Les offres de tes marques préférées</h2><p class="more">' + pills + '</p>'
                     '<h2>📖 Nos guides d\'achat</h2><p class="more">' + "".join(f'<a href="/{a["slug"]}/">{e(a["h1"])}</a>' for a in ARTICLES) + '</p>'
                     + seo_pages.liens_accueil(sys.modules[__name__]) +
                     '<h2>Voir tous les deals par thème</h2><p class="more">' + "".join(f'<a href="/{sl}/">{e(n)}</a>' for sl, n in NAV if sl and sl not in ("vendredi-fou",)) + '</p>')
        write(slug, page(slug, title, h1, intro, items, extra, after, [] if slug == "" else STORE_CAT.get(slug, []))); urls.append(slug)
    for g, title, h1, intro, tiles, f, brands in GUIDES:
        slug = f"idees-cadeaux/{g}"
        _arts = [a for a in ARTICLES if any(u == f"/idees-cadeaux/{g}/" for u, _ in a["links"])]
        extra = ("".join(f'<p class="seas" style="display:block"><a href="/{a["slug"]}/" style="color:#fff;font-weight:700">📖 Notre guide : {e(a["h1"])} →</a></p>' for a in _arts) + '<h2>Nos idées</h2><div class="tgs">' + "".join(tile_block(f"{g}|{k}", i, t, w, sp(q, hi)) or f'<a class="tmore" href="{e(sp(q, hi))}" target="_blank" rel="sponsored nofollow noopener">{i} {e(t)} : voir sur Amazon.ca →</a>' for k,(i,t,w,q,hi) in enumerate(tiles))
                 + '</div><p class="small">Tous les liens ouvrent Amazon.ca. Prix vus sur Amazon.ca, ils peuvent changer.</p>'
                 + '<h2>Les autres guides</h2><p class="more">' + "".join(f'<a href="/idees-cadeaux/{x[0]}/">{e(x[2])}</a>' for x in GUIDES if x[0] != g) + '</p><h2>Les rabais du moment pour ce guide</h2>')
        items = order([d for d in DEALS if f(d)])
        if g in GUIDE_PRIX: extra = rfd_prix_block(*GUIDE_PRIX[g]) + extra
        write(slug, page(slug, title, h1, intro, items, extra, "", brands)); urls.append(slug)
    _je = jouets_extra()
    _pj = page("jouets", "Rabais jouets pour tous les âges sur Amazon.ca | Rabais Flash QC", "Jouets en rabais, pour tous les âges",
               "LEGO, Hot Wheels, Playmobil, casse-tête, jeux de société : les vrais rabais jouets d'Amazon.ca, du bébé à l'ado. Choisis l'âge et fonce. Tu veux autre chose? Les thèmes sont juste en dessous.", [], _je, "", [])
    _pj = re.sub(r'<ul class="deals"><li class="empty">.*?</li></ul>', "", _pj, count=1, flags=re.S)
    write("jouets", _pj); urls.append("jouets")
    write("offres-du-jour", offres_du_jour_page()); urls.append("offres-du-jour")
    n_rq = index_recherche()
    write("recherche", simple("recherche", f"Chercher parmi {n_rq} rabais Amazon vérifiés | Rabais Flash QC", f"🔎 Fouille les {n_rq} rabais du moment",
          FOUILLE.replace("FQV", NOW.strftime("%Y%m%d%H%M")))); urls.append("recherche")
    write("courriel", simple("courriel", "Les deals du jour par courriel, gratuit | Rabais Flash QC", "📬 Les deals du jour par courriel",
          '<p>Chaque jour, on trie des milliers de rabais pour toi et on t\'envoie seulement les meilleurs : vrais prix, gros %, marques connues. '
          'C\'est <b>gratuit</b>, 1 à 2 courriels par jour, et tu peux te désabonner en tout temps.</p>'
          f'<p style="text-align:center;margin:18px 0"><a class="nlb" href="{FORM}" target="_blank" rel="noopener">Je m\'inscris gratuitement 👉</a></p>' + SPAM_STEPS))
    write("a-propos", simple("a-propos", "À propos de Rabais Flash QC", "À propos",
        "<h2>Qui on est</h2><p>Rabais Flash QC, c'est un entrepreneur du Québec, pour le Québec. Tout coûte plus cher, alors on fait le tri des aubaines d'Amazon.ca pour te faire gagner du temps et de l'argent.</p>"
        "<h2>Pourquoi « Flash »?</h2><p>Parce que les meilleurs rabais ne durent pas. Certains disparaissent en quelques heures, et Amazon ou la marque peut changer le prix ou arrêter l'offre à tout moment, sans nous prévenir. On ne peut donc pas garantir qu'un rabais sera encore là quand tu cliques. C'est pour ça qu'on met le site à jour plusieurs fois par jour, et qu'on te conseille de ne pas trop attendre.</p>"
        "<h2 id=\"choix\">Comment on choisit</h2><p>Amazon fixe le prix. Nous, on te dit s'il mérite ton attention. On garde surtout des rabais sur des marques connues, on classe tout par thème et on retire les offres expirées.</p>"
        "<p>Chaque deal avec un prix vérifié reçoit un verdict, toujours selon la même règle :</p>"
        "<ul><li><b>🔥 Ça vaut le clic</b> : 40 % de rabais et plus, et au moins 20 $ de moins que le prix d'avant. Aussi : une offre à durée limitée (minuterie d'Amazon) à 30 % et plus, et au moins 15 $ de moins, parce qu'elle est à saisir avant la fin. C'est notre verdict le plus fort, on le donne à peu de deals.</li>"
        "<li><b>👍 Bon rabais</b> : 20 % de rabais et plus. Intéressant si le produit était déjà sur ta liste.</li>"
        "<li><b>📉 Plus bas prix jamais vu</b> : le prix le plus bas de l'historique qu'on consulte pour ce produit.</li></ul>"
        "<p>Le verdict parle du prix, pas du produit : on ne teste pas les articles. Les prix changent souvent, alors vérifie toujours le prix final sur Amazon avant d'acheter.</p>"
        f"<h2>Transparence</h2><p>{DISCLOSURE} Ça ne change rien au prix que tu paies.</p>"
        f'<h2>Nous joindre</h2><p>Écris-nous sur <a href="{MS}">Messenger</a> ou sur notre <a href="{FB}">page Facebook</a>.</p>')); urls.append("a-propos")
    write("confidentialite", simple("confidentialite", "Politique de confidentialité | Rabais Flash QC", "Politique de confidentialité",
        "<p>Ce site ne te demande aucune information personnelle pour consulter les deals. Si tu acceptes la bannière de consentement, le pixel Meta mesure les visites et les clics sur les offres pour améliorer nos publicités sur Facebook et Instagram. Si tu refuses, rien n'est envoyé à Meta. Ton choix est gardé dans ton navigateur.</p>"
        "<p>Quand tu cliques sur un lien vers Amazon.ca, Amazon peut utiliser des témoins pour attribuer l'achat, selon sa propre politique de confidentialité.</p>"
        "<p>Si tu t'inscris à notre infolettre, ton adresse courriel sert seulement à t'envoyer nos aubaines. Tu peux te désabonner en tout temps avec le lien présent dans chaque courriel. Pour toute question sur tes renseignements personnels, écris-nous sur Messenger.</p>"
        f"<p>Dernière mise à jour : {TODAY}.</p>")); urls.append("confidentialite")
    for a in ARTICLES:
        write(a["slug"], article(a)); urls.append(a["slug"])
    urls += seo_pages.generer(sys.modules[__name__])  # pages SEO /rabais/... (8 déc. 2026)
    index_recherche()
    (OUT / "CNAME").write_text("rabaisflashqc.ca\n")
    # Google Search Console (14 déc. 2026)
    GSC='<meta name="google-site-verification" content="Zr9a0JlGeJHjL7RyW-iRbA0cXL2i96ycVZ6awRhuvtU" />'
    _ix=(OUT / "index.html").read_text()
    if "google-site-verification" not in _ix: (OUT / "index.html").write_text(_ix.replace("<head>","<head>"+GSC,1))
    (OUT / "googlec3d90deb8e6accdd.html").write_text("google-site-verification: googlec3d90deb8e6accdd.html")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {DOMAIN}/sitemap.xml\n")
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
        "".join(f"<url><loc>{DOMAIN}/{u + '/' if u else ''}</loc><lastmod>{NOW.date()}</lastmod></url>" for u in urls) + "</urlset>\n")
    print("pages:", len(urls))

if __name__ == "__main__":
    main()
