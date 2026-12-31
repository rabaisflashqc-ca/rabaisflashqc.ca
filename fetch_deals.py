#!/usr/bin/env python3
"""Va chercher les deals sur l'API Creators d'Amazon et les ajoute à data.json.

Lit les identifiants dans les variables d'environnement AMZ_CLIENT_ID et
AMZ_CLIENT_SECRET (Secrets GitHub). Ne touche pas aux deals ajoutés à la main :
seuls les deals marqués "source": "api" sont remplacés à chaque passage.
"""
from catalogue import classify
from sport import queries as sport_queries
import json, os, sys, time, datetime, pathlib, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).parent
TAG = "coupdecoeurqc-20"
MARKET = "www.amazon.ca"
TOKEN_URL = "https://api.amazon.com/auth/o2/token"
API = "https://creatorsapi.amazon/catalog/v1"
MIN_SAVING = 15      # seuil commun aux scans rapides et complets (%)
PER_SEARCH = 10      # produits par recherche
MAX_TOTAL = 6000    # plafond de deals automatiques sur le site
QUOTA = {"luxe": 2500, "volume": 3500}   # équilibre : grosses commissions + gros volume

# STRATÉGIE
# luxe   : forte commission (beauté de luxe, mode, bijoux, montres, bagages) et panier élevé.
#          Le luxe est rarement soldé à 40 %, donc seuil plus bas (15 %).
# volume : petits prix, achat impulsif, forte conversion. Seuil plus haut (25 %+)
#          pour que le rabais saute aux yeux.
# Format : (niveau, catégorie du site, mots-clés, rabais minimum, badge)
BASE = [
    # JOUETS · pour la page /jouets/ (volume, rabais visible)
    ("volume", "jouets", "LEGO", 15, ""), ("volume", "jouets", "Playmobil", 15, ""),
    ("volume", "jouets", "Hot Wheels", 15, ""), ("volume", "jouets", "Barbie", 15, ""),
    ("volume", "jouets", "Fisher-Price bébé", 15, ""), ("volume", "jouets", "casse-tête Ravensburger", 15, ""),
    ("volume", "jouets", "jeu de société famille", 15, ""), ("volume", "jouets", "Nerf", 15, ""),
    ("volume", "jouets", "Melissa & Doug", 15, ""), ("volume", "jouets", "Crayola", 15, ""),
    ("volume", "gaming", "manette PS5 Xbox", 15, ""), ("volume", "gaming", "jeux vidéo Nintendo Switch", 15, ""),
    # LUXE · beauté (la catégorie la plus payante)
    ("luxe", "beaute", "Clarins", 15, ""), ("luxe", "beaute", "Lancôme", 15, ""),
    ("luxe", "beaute", "Kiehl's", 15, ""), ("luxe", "beaute", "Clinique", 15, ""),
    ("luxe", "beaute", "Estée Lauder", 15, ""), ("luxe", "beaute", "Kérastase", 15, ""),
    ("luxe", "beaute", "Elemis", 15, ""), ("luxe", "beaute", "Laneige", 15, ""),
    ("luxe", "beaute", "Shiseido", 15, ""), ("luxe", "beaute", "parfum femme", 20, ""),
    ("luxe", "beaute", "parfum homme", 20, ""), ("luxe", "beaute", "T3 fer à friser", 15, ""),
    # LUXE · mode, montres, bijoux, bagages (commission élevée, gros panier)
    ("luxe", "femme", "Michael Kors sac", 20, ""), ("luxe", "femme", "Coach sac à main", 20, ""),
    ("luxe", "femme", "Kate Spade", 20, ""), ("luxe", "femme", "UGG femme", 20, ""),
    ("luxe", "femme", "Sorel bottes femme", 20, "canada"), ("luxe", "femme", "bijoux argent sterling femme", 25, ""),
    ("luxe", "homme", "montre Fossil homme", 20, ""), ("luxe", "homme", "Tommy Hilfiger homme", 25, ""),
    ("luxe", "homme", "Columbia manteau homme", 25, ""), ("luxe", "maison", "Samsonite valise", 20, ""),
    ("luxe", "maison", "Dyson", 15, ""), ("luxe", "maison", "Le Creuset", 15, ""),
    # VOLUME · beauté pharmacie (achat récurrent, prix bas)
    ("volume", "beaute", "CeraVe", 20, ""), ("volume", "beaute", "La Roche-Posay", 20, ""),
    ("volume", "beaute", "L'Oréal Paris", 25, ""), ("volume", "beaute", "Maybelline", 25, ""),
    ("volume", "beaute", "Oral-B iO", 25, ""),
    # VOLUME · maison et cuisine (best-sellers)
    ("volume", "maison", "Ninja", 25, ""), ("volume", "maison", "Nespresso", 25, ""),
    ("volume", "maison", "Keurig", 25, ""), ("volume", "maison", "Shark aspirateur", 25, ""),
    ("volume", "maison", "Stanley gobelet", 20, ""), ("volume", "maison", "Yankee Candle", 25, ""),
    # VOLUME · tech populaire (commission plus basse, mais ça vend)
    # Priorité à Apple dans les deux scans, dédupliqué par searches().
    ("volume", "tech", "Apple", MIN_SAVING, "", "brand", ""),
    ("volume", "tech", "Fire TV Stick", 25, ""), ("volume", "tech", "Echo Dot", 25, ""),
    ("volume", "tech", "JBL", 30, ""), ("volume", "tech", "Anker chargeur", 30, ""),
    # VOLUME · enfants, épicerie, animaux
    ("volume", "jouets", "LEGO", 20, ""), ("volume", "jouets", "Hot Wheels", 30, ""),
    ("volume", "jouets", "Squishmallows", 25, ""), ("volume", "jouets", "Melissa & Doug", 30, ""),
    ("volume", "epicerie", "Yupik", 20, "local"), ("volume", "epicerie", "café en grains", 25, ""),
    ("volume", "animaux", "jouet chien", 30, ""), ("volume", "animaux", "litière chat", 25, ""),
]

# Saisons : ajoutées automatiquement selon le mois
SEASON = {
    10: [("volume", "halloween", "costume halloween enfant", 25, ""), ("volume", "halloween", "décoration halloween", 30, ""),
         ("luxe", "beaute", "coffret cadeau beauté", 20, "gift"), ("luxe", "homme", "coffret cadeau homme", 20, "gift")],
    11: [("luxe", "beaute", "coffret cadeau beauté", 20, "gift"), ("luxe", "beaute", "calendrier de l'Avent beauté", 15, "gift"),
         ("luxe", "homme", "coffret cadeau homme", 20, "gift"), ("volume", "jouets", "calendrier de l'Avent LEGO", 15, "gift"),
         ("volume", "maison", "cadeau Noël femme", 30, "gift")],
    12: [("volume", "maison", "bas de Noël idées", 30, "gift"), ("luxe", "beaute", "coffret cadeau beauté", 20, "gift"),
         ("luxe", "homme", "coffret cadeau homme", 20, "gift"), ("volume", "jouets", "jeu de société famille", 25, "gift")],
    1: [("luxe", "femme", "manteau hiver femme", 30, ""), ("volume", "maison", "rangement organisation", 30, ""),
        ("volume", "maison", "équipement entraînement maison", 30, "")],
    2: [("luxe", "beaute", "coffret parfum femme", 20, "gift"), ("luxe", "femme", "bijoux femme Saint-Valentin", 25, "gift")],
}


def _extra():
    f = ROOT / "mots_cles_api.json"
    try:
        out = []
        for e in json.loads(f.read_text()):
            t, c, k, m = e[:4]
            mode = e[4] if len(e) > 4 else "kw"
            idx = e[5] if len(e) > 5 else ""
            out.append((t, c, k, m, "", mode, idx))
        return out
    except Exception:
        return []


def searches(month):
    vus, out = set(), []
    complet = os.environ.get("AMZ_COMPLET") == "1"
    sports = [("volume", "plein-air", k, 20, "") for k in sport_queries(complet)] if complet or month in (12, 1, 2) else []
    seasonal = [] if month == 12 and datetime.date.today().day > 25 else SEASON.get(month, [])
    for s in BASE + seasonal + sports + (_extra() if complet else []):
        cle = (s[2].lower(), s[5] if len(s) > 5 else "kw", s[6] if len(s) > 6 else "")
        if cle not in vus:
            vus.add(cle)
            # Le seuil commun remplace les anciens seuils individuels du catalogue.
            out.append((*s[:3], MIN_SAVING, *s[4:]))
    return out


RESOURCES = ["itemInfo.title", "itemInfo.byLineInfo", "images.primary.large", "offersV2.listings.price",
             "offersV2.listings.dealDetails", "offersV2.listings.availability", "offersV2.listings.isBuyBoxWinner"]


PAGES = 3            # pages par recherche, passages rapides (10 produits chacune)
PAGES_COMPLET = 10   # pages par recherche, scan complet du matin (maximum Amazon)
MIN_UTILES = 3       # on passe à la page suivante seulement si celle-ci avait au moins 3 rabais
MAX_REQ = 6000       # garde-fou : quota Amazon de 8640 requêtes par jour (on garde de la marge)
PAUSE = 1.1          # secondes entre deux recherches (limite Amazon : environ 1 requête/seconde)


def post(url, body, headers):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def post_retry(url, body, headers, essais=4):
    """Comme post(), mais attend et recommence quand Amazon répond 429 (trop de requêtes)."""
    for n in range(essais):
        try:
            return post(url, body, headers)
        except urllib.error.HTTPError as e:
            if e.code != 429 or n == essais - 1:
                raise
            try:
                attente = float(e.headers.get("Retry-After") or 0)
            except ValueError:
                attente = 0
            time.sleep(max(attente, 3 * (2 ** n)))


def token():
    r = post(TOKEN_URL, {"grant_type": "client_credentials", "client_id": os.environ["AMZ_CLIENT_ID"],
                         "client_secret": os.environ["AMZ_CLIENT_SECRET"], "scope": "creatorsapi::default"}, {})
    return r["access_token"]


def dig(o, *path):
    for p in path:
        if isinstance(o, list):
            o = o[0] if o else None
        if not isinstance(o, dict):
            return None
        o = o.get(p)
    return o


def reference_price(listing, price, pct):
    """Use monetary values from this offer only. A rounded percentage is insufficient."""
    from decimal import Decimal, InvalidOperation
    info = listing.get("price") or {}
    if not isinstance(info, dict) or not price or price <= 0:
        return None
    def money(field):
        obj = dig(info, field, "money") or {}
        if not isinstance(obj, dict) or obj.get("currency", "CAD") != "CAD":
            return None
        try:
            amount = Decimal(str(obj.get("amount")))
            if amount.is_finite() and amount > 0 and amount == amount.quantize(Decimal("0.01")):
                return amount
        except (InvalidOperation, ValueError):
            pass
        return None
    if dig(info, "money", "currency") not in (None, "CAD"):
        return None
    current = Decimal(str(price))
    basis = money("savingBasis")
    saved = money("savings")
    if basis is None and saved is not None:
        basis = current + saved
    if basis is None or basis <= current:
        return None
    if saved is not None and abs(basis-current-saved) > Decimal("0.01"):
        return None
    if abs(100*(basis-current)/basis-pct) >= 1:
        return None
    return float(basis)


def to_deal(item, cat, today, tier="volume", minpct=MIN_SAVING, badge=""):
    listing = dig(item, "offersV2", "listings")
    listing = listing[0] if isinstance(listing, list) and listing else (listing or {})
    pct = dig(listing, "price", "savings", "percentage") or dig(listing, "price", "savingBasis", "percentage")
    try:
        pct = int(round(float(pct)))
    except (TypeError, ValueError):
        return None
    if pct < minpct:
        return None
    title = dig(item, "itemInfo", "title", "displayValue")
    if not title or not item.get("asin"):
        return None
    brand = dig(item, "itemInfo", "byLineInfo", "brand", "displayValue") or ""
    flag = dig(listing, "dealDetails", "badge") or "Rabais affiché sur Amazon"
    price = dig(listing, "price", "money", "amount") or dig(listing, "price", "amount")
    try: price = round(float(price), 2)
    except (TypeError, ValueError): price = None
    was = reference_price(listing, price, pct)
    return classify({"r": 0.5, "cat": cat, "asin": item["asin"], "pct": pct, "amzPct": pct, "flag": flag,
            "brand": brand, "name": title[:110], "why": "", "badge": badge, "tier": tier,
            "img": dig(item, "images", "primary", "large", "url") or "",
            "live": True, "added": today, "source": "api", **({"price": price} if price else {}),
            **({"was": was} if was else {})})


def main():
    if not os.environ.get("AMZ_CLIENT_ID") or not os.environ.get("AMZ_CLIENT_SECRET"):
        print("Identifiants Amazon absents : aucune recherche automatique.")
        return
    try:
        bearer = token()
    except urllib.error.HTTPError as e:
        print("Échec de l'authentification Amazon :", e.code, e.read()[:300]); return
    headers = {"Authorization": f"Bearer {bearer}", "x-marketplace": MARKET}
    today = datetime.date.today().isoformat()
    found, seen, ok, lim = [], set(), 0, 0
    complet = os.environ.get("AMZ_COMPLET") == "1"
    nb_req = 0
    for s in searches(datetime.date.today().month):
        tier, cat, kw, minpct, badge = s[:5]
        mode = s[5] if len(s) > 5 else "kw"
        idx = s[6] if len(s) > 6 else ""
        stop = False
        for page in range(1, (PAGES_COMPLET if complet else PAGES) + 1):
            if nb_req >= MAX_REQ:
                print(f"Plafond de {MAX_REQ} requêtes atteint (quota Amazon) : arrêt."); stop = True; break
            body = {"partnerTag": TAG, "marketplace": MARKET, "itemCount": PER_SEARCH,
                    "itemPage": page, "minSavingPercent": minpct, "resources": RESOURCES}
            body["brand" if mode == "brand" else "keywords"] = kw
            if idx:
                body["searchIndex"] = idx
            nb_req += 1
            try:
                res = post_retry(f"{API}/searchItems", body, headers)
            except urllib.error.HTTPError as e:
                msg = e.read()[:300]
                if b"AssociateNotEligible" in msg:
                    print("Compte pas encore admissible a l'API. Deals du site inchanges.")
                    print("Reponse Amazon :", msg.decode("utf-8", "replace")[:250])
                    return
                print(f"[{kw}] p{page} erreur {e.code} :", msg)
                if e.code == 429:
                    lim += 1
                    if lim >= 5:
                        print("Trop de refus 429 de suite : arrêt de ce passage.")
                        stop = True
                time.sleep(PAUSE); break
            except Exception as e:
                print(f"[{kw}] p{page} erreur :", e); time.sleep(PAUSE); break
            ok += 1; lim = 0
            items = dig(res, "searchResult", "items")
            items = items if isinstance(items, list) else ([] if not items else [items])
            utiles = 0
            for it in items:
                d = to_deal(it, cat, today, tier, minpct, badge)
                if d:
                    utiles += 1
                    if d["asin"] not in seen:
                        seen.add(d["asin"]); found.append(d)
            time.sleep(PAUSE)
            # page suivante seulement si celle-ci rapportait encore des rabais
            if len(items) < PER_SEARCH or utiles < MIN_UTILES:
                break
        if stop:
            break
    if ok == 0:
        print("Aucune recherche n'a fonctionne : deals du site inchanges.")
        return
    # Chaque niveau garde ses meilleurs rabais, avec un maximum de 600 par catégorie pour garder le site varié
    keep = []
    for tier, n in QUOTA.items():
        per_cat = {}
        for d in sorted((d for d in found if d["tier"] == tier), key=lambda d: -d["pct"]):
            if per_cat.get(d["cat"], 0) < 600 and len([k for k in keep if k["tier"] == tier]) < n:
                per_cat[d["cat"]] = per_cat.get(d["cat"], 0) + 1; keep.append(d)
    found = keep[:MAX_TOTAL]
    data = json.loads((ROOT / "data.json").read_text())
    anciens = [d for d in data["deals"] if d.get("source") == "api"]
    if os.environ.get("AMZ_COMPLET") != "1":
        # Passage rapide : on garde les deals API des 2 derniers jours qui n'ont pas été revus
        limite = (datetime.date.today() - datetime.timedelta(days=2)).isoformat()
        vus = {d["asin"] for d in found}
        found += [d for d in anciens if d["asin"] not in vus and (d.get("added") or "") >= limite]
    found = [x for d in found if (x := classify(d))]
    manual = [d for d in data["deals"] if d.get("source") != "api"]
    manual_asins = {d.get("asin") for d in manual}
    data["deals"] = manual + [d for d in found if d["asin"] not in manual_asins]
    (ROOT / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    print(f"{len(found)} deals automatiques trouvés ({nb_req} requêtes).")


if __name__ == "__main__":
    sys.exit(main())
