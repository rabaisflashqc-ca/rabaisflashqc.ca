import json, os, time, urllib.request, urllib.error
def post(url, body, h):
    r = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json", **h})
    return json.loads(urllib.request.urlopen(r, timeout=30).read())
t = post("https://api.amazon.com/auth/o2/token", {"grant_type":"client_credentials","client_id":os.environ["AMZ_CLIENT_ID"],"client_secret":os.environ["AMZ_CLIENT_SECRET"],"scope":"creatorsapi::default"}, {})["access_token"]
H={"Authorization":"Bearer "+t,"x-marketplace":"www.amazon.ca"}
R=["itemInfo.title","offersV2.listings.price"]
def pct(i):
    try:
        l=i["offersV2"]["listings"][0]["price"]
        return int(round(float((l.get("savings") or {}).get("percentage") or 0)))
    except Exception: return 0
TESTS=[("kw LEGO",{"keywords":"LEGO"}),("brand LEGO",{"brand":"LEGO"}),
 ("Toys jouet",{"keywords":"jouet","searchIndex":"ToysAndGames"}),
 ("Beauty soin",{"keywords":"soin","searchIndex":"Beauty"}),
 ("Home cuisine",{"keywords":"cuisine","searchIndex":"HomeAndKitchen"}),
 ("Electronics",{"keywords":"sans fil","searchIndex":"Electronics"}),
 ("Pet chien",{"keywords":"chien","searchIndex":"PetSupplies"}),
 ("Fashion femme",{"keywords":"femme","searchIndex":"Fashion"}),
 ("Apparel femme",{"keywords":"femme","searchIndex":"Apparel"})]
for name,q in TESTS:
    tot=ok=pages=0; err=""
    for p in range(1,11):
        b={"partnerTag":"coupdecoeurqc-20","marketplace":"www.amazon.ca","itemCount":10,"itemPage":p,"minSavingPercent":20,"resources":R,**q}
        try: r=post("https://creatorsapi.amazon/catalog/v1/searchItems",b,H)
        except urllib.error.HTTPError as e:
            err=f"{e.code} {e.read()[:120]}"; break
        it=(r.get("searchResult") or {}).get("items") or []
        pages+=1; tot+=len(it); ok+=sum(1 for i in it if pct(i)>=20)
        time.sleep(1.1)
        if len(it)<10: break
    print(f"RES {name}: pages={pages} items={tot} rabais>=20%={ok} {err}")
