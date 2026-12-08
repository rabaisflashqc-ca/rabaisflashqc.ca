#!/usr/bin/env python3
"""Réel TECH du 7 déc., SANS SON, 9:16, ~44 s (demande d'Alex : réel long, l'adresse du site affichée plusieurs secondes pour qu'on la mémorise).
Adresse en haut de chaque écran + écran « Note bien l'adresse » au début (4 s) + rappel au milieu (2,5 s) + écran final de 8 s.
8 deals tech de suivi/deals_chrome.json (prix lus par l'API Amazon, date du champ seen). Photos : officielles de marque seulement
(docs/img/p/marque-ASIN.jpg), sinon émoji. Jamais de photo Amazon dans un réel.
Usage : python3 reel-07dec-tech-long.py  ->  docs/pack-du-jour/reel-07dec-tech-long.mp4"""
import json, pathlib, tempfile, subprocess, html as H, datetime as dt
from playwright.sync_api import sync_playwright
from verdict import verdict, eco, eco_txt, SIGNATURE
ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "docs" / "pack-du-jour"; OUT.mkdir(parents=True, exist_ok=True)
e = H.escape
deals = {d["asin"]: d for d in json.load(open(ROOT / "suivi/deals_chrome.json"))}
N = len(json.load(open(ROOT / "docs/recherche.json"))); NTXT = f"{N:,}".replace(",", " ")
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
money = lambda p: (f"{p:,.2f}".replace(",", " ").replace(".", ",") if p % 1 else f"{p:,.0f}".replace(",", " ")) + " $"
jour = lambda s: (lambda d: f"{d.day} {MOIS[d.month-1]}")(dt.datetime.fromisoformat(s))

# (asin, émoji si pas de photo officielle, marque, titre court)
DEALS = [("B0CTB8GKM2", None, "JBL", "Tune 770NC, casque sans fil anti-bruit"),
         ("B0F7Z43QKK", "📺", "Amazon", "Fire TV Stick 4K Plus"),
         ("B0CWVX1GNX", None, "Sony", "ULT WEAR, casque anti-bruit"),
         ("B0D4Z9C562", "🎧", "Bose", "QuietComfort, casque anti-bruit"),
         ("B0BQPNMXQV", None, "JBL", "Vibe Beam, écouteurs sans fil"),
         ("B0CDC6LH5W", "⌚", "Garmin", "Venu 3, montre intelligente GPS"),
         ("B0BJQ7F16T", "🔋", "UGREEN", "Batterie externe 145 W pour portable"),
         ("B09Y8TLP25", "📷", "Tapo", "C210, caméra intérieure 2K")]
for a, em, *_ in DEALS:
    assert a in deals and deals[a]["cat"] == "tech", a
    if em is None: assert (ROOT / f"docs/img/p/marque-{a}.jpg").exists(), a
MAXPCT = max(deals[a]["pct"] for a, *_ in DEALS)

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1920px;overflow:hidden;font-family:'Liberation Sans Narrow','Arial Narrow',Arial,sans-serif;font-weight:700;color:#1A1A1A;position:relative}
.url{position:absolute;top:0;left:0;right:0;height:300px;background:#C1121F;text-align:center;padding-top:92px;border-bottom:10px solid #FFC21A}
.url b{display:block;font-family:Anton,Impact,sans-serif;font-weight:400;font-size:118px;color:#FFC21A;letter-spacing:2px;line-height:1}
.body{position:absolute;top:310px;left:0;right:0;bottom:150px;padding:30px 56px;display:flex;flex-direction:column;justify-content:center}
.foot{position:absolute;left:0;right:0;bottom:0;height:150px;background:#3D0A10;color:#fff;text-align:center;padding-top:40px;font-size:40px}
.foot b{color:#FFC21A}
.big{font-family:Anton,Impact,sans-serif;font-weight:400;line-height:1}
.y{color:#FFC21A}.r{color:#C1121F}
"""
def doc(inner, bg="#FFF7E8", foot="Écris <b>rabaisflashqc.ca</b> dans ton navigateur", top=True):
    head = '<div class="url"><b>RABAISFLASHQC.CA</b></div>' if top else ""
    style = "" if top else ".body{top:0}"
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}{style}body{{background:{bg}}}</style></head><body>'
            f'{head}<div class="body">{inner}</div><div class="foot">{foot}</div></body></html>')

hook = doc(f'<div style="text-align:center"><div class="big" style="font-size:120px;color:#FFE4B0">CADEAUX TECH</div>'
           f'<div class="big y" style="font-size:330px;text-shadow:6px 6px 0 #8E0B16;line-height:.95">8 DEALS</div>'
           f'<div class="big" style="font-size:150px;color:#fff;line-height:1.02">JUSQU’À<br>-{MAXPCT} %</div>'
           f'<div style="font-size:60px;color:#fff;margin-top:36px">JBL · Sony · Bose · Garmin…</div></div>', bg="#C1121F")

def url_screen(titre, sous, secs_txt=""):
    return doc(f'<div style="text-align:center"><div class="big" style="font-size:96px;color:#fff;line-height:1.05">{titre}</div>'
               f'<div style="background:#FFC21A;border-radius:44px;padding:40px 0;margin:46px -20px;box-shadow:0 12px 0 #8E0B16">'
               f'<div class="big" style="font-size:136px;color:#3D0A10">rabaisflashqc.ca</div></div>'
               f'<div style="display:flex;justify-content:center;gap:18px;font-size:58px">'
               + "".join(f'<span style="background:#fff;color:#C1121F;border-radius:24px;padding:14px 26px">{w}</span>' for w in ["RABAIS", "FLASH", "QC", ".CA"])
               + f'</div><div style="font-size:60px;color:#FFE4B0;margin-top:50px;line-height:1.15">{sous}</div>{secs_txt}</div>',
               bg="#C1121F", foot="Les rabais qui valent vraiment le <b>clic</b>", top=False)

s_url1 = url_screen("NOTE BIEN<br>L’ADRESSE 👇", "Tous ces deals t’attendent là,<br>avec le lien direct.")
s_url_mid = url_screen("PAS LE TEMPS<br>DE TOUT NOTER?", "Tout est sur le site,<br>trié par catégorie 👉 Tech")

def card(a, em, brand, titre):
    d = deals[a]; v, _ = verdict(d)
    if em is None:
        pic = f'<img src="{(ROOT / f"docs/img/p/marque-{a}.jpg").resolve().as_uri()}" style="max-width:640px;max-height:460px;object-fit:contain">'
    else:
        pic = f'<div style="font-size:290px;line-height:1">{em}</div>'
    avant = f'prix conseillé : <s>{money(d["was"])}</s>' if d.get("ref") == "conseille" else f'avant : <s>{money(d["was"])}</s>'
    return doc(f'<div style="text-align:center"><div style="margin:0 auto;width:740px;height:520px;background:#fff;border-radius:44px;display:flex;align-items:center;justify-content:center;position:relative;box-shadow:0 8px 0 #E8D9BC">'
               f'{pic}<div class="big" style="position:absolute;top:-34px;right:-24px;background:#FFC21A;color:#8E0B16;border-radius:30px;padding:10px 30px;font-size:110px;transform:rotate(4deg)">-{d["pct"]} %</div></div>'
               f'<div style="font-size:40px;color:#C1121F;text-transform:uppercase;margin-top:34px">{e(brand)}</div>'
               f'<div style="font-size:56px;margin:4px 0 6px">{e(titre)}</div>'
               f'<div class="big r" style="font-size:180px">{money(d["price"])}</div>'
               f'<div style="font-size:48px;margin-top:2px">{avant}</div>'
               f'<div style="display:inline-block;background:#1B7F3B;color:#fff;border-radius:22px;padding:8px 28px;font-size:48px;margin-top:16px">Tu économises {eco_txt(eco(d))}</div>'
               + (f'<div style="font-size:46px;margin-top:16px;color:#3D0A10">Verdict : {e(v)}</div>' if v else "")
               + f'<div style="font-size:32px;color:#6b5a4a;margin-top:12px">Prix observé le {jour(d["seen"])} · peut changer</div></div>')
cards = [card(*x) for x in DEALS]

s_search = doc(f'<div style="text-align:center"><div class="big" style="font-size:120px;line-height:1.04">TU CHERCHES<br><span class="r">AUTRE CHOSE?</span></div>'
               f'<div style="background:#fff;border:6px solid #FFC21A;border-radius:30px;padding:30px;font-size:66px;margin-top:40px;text-align:left;box-shadow:0 8px 0 #E8D9BC">🔎 casque sous 100 $<span class="r">|</span></div>'
               f'<div style="font-size:60px;margin-top:40px;color:#3D0A10">{NTXT} rabais à fouiller<br>sur le site, en 1 seconde.</div></div>')

s_fin = url_screen("TOUS LES DEALS<br>SONT ICI 👇", "Fais une capture d’écran 📸<br>ou écris-le tout de suite.",
                   '<div style="font-size:30px;color:#fff;opacity:.85;margin-top:44px;padding:0 30px;line-height:1.15">'
                   'En tant que Partenaire Amazon, je réalise un bénéfice sur les achats remplissant les conditions requises. Les prix peuvent changer.</div>')

slides = ([(hook, 3.0), (s_url1, 4.0)] + [(c, 2.8) for c in cards[:4]] + [(s_url_mid, 2.5)]
          + [(c, 2.8) for c in cards[4:]] + [(s_search, 3.0), (s_fin, 8.0)])
tmp = pathlib.Path(tempfile.mkdtemp()); fr = []
with sync_playwright() as pw:
    br = pw.chromium.launch()
    for i, (h, _) in enumerate(slides):
        p = tmp / f"s{i}.html"; p.write_text(h)
        pg = br.new_page(viewport={"width": 1080, "height": 1920}); pg.goto(p.as_uri()); pg.wait_for_timeout(400)
        png = tmp / f"s{i:02d}.png"; pg.screenshot(path=str(png)); pg.close(); fr.append(png)
    br.close()
inp, flt = [], []
for i, (p, (_, dur)) in enumerate(zip(fr, slides)):
    inp += ["-loop", "1", "-t", f"{dur}", "-i", str(p)]; flt.append(f"[{i}:v]scale=1080:1920,setsar=1,fps=30[v{i}]")
tot = sum(d for _, d in slides)
flt.append("".join(f"[v{i}]" for i in range(len(fr))) + f"concat=n={len(fr)}:v=1:a=0,format=yuv420p[o]")
out = OUT / "reel-07dec-tech-long.mp4"
subprocess.run(["ffmpeg", "-y", *inp, "-filter_complex", ";".join(flt), "-map", "[o]", "-t", f"{tot}", "-an", "-r", "30", "-preset", "veryfast",
                "-c:v", "libx264", "-movflags", "+faststart", str(out)], check=True, capture_output=True)
print(out, round(tot, 1), "s |", tmp)
