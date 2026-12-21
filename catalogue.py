"""Règles communes à l'import Amazon et à la génération du site."""
import re
from urllib.parse import unquote

def acceptable(d):
    if d.get("asin") == "5604547301":
        return False
    if any("01RmK+J4pJL" in unquote(str(d.get(k) or "")) for k in ("img", "img_url")):
        return False
    if d.get("source") == "api":
        name = (d.get("name") or d.get("title") or "").strip()
        if not name or name.isdecimal() or not (d.get("img") or d.get("img_url")):
            return False
    return True

def isbn10(code):
    return bool(re.fullmatch(r"[0-9]{9}[0-9X]", code)) and sum(
        (10-i)*(10 if ch == "X" else int(ch)) for i,ch in enumerate(code)) % 11 == 0

def category(d):
    c = d.get("cat", "")
    a = d.get("asin") or ""
    t = (d.get("name") or d.get("title") or "").casefold().replace("’", "'")
    # Certains coffrets de jeux éducatifs comportent aussi un ISBN.
    if isbn10(a) and not re.search(r"memory match game|^lego®? (gravity drop|gear bots)", t):
        return "livres"
    if re.search(r"\b(paperback|alphabet book|a novel|the novel omnibus|the holistic guide to wellness)\b", t):
        return "livres"
    if a in {"B0GRCCPGD1", "B002OFWG7E"} or re.search(r"\(vinyl\)|original soundtrack|\bblu-ray\b|bd/dvd combo", t):
        return "medias"
    if c in {"animaux","jouets","epicerie","plein-air"} and re.search(r"\b(xbox series|playstation [45]|nintendo switch)\b", t):
        return "gaming"
    if c == "animaux":
        if t.startswith(("blink outdoor", "ring indoor")): return "maison"
        if t.startswith("simply protein"): return "epicerie"
        if re.search(r"\b(toothpaste|adult nasal mist|callus remover)\b", t): return "beaute"
        if "winter snow boots" in t and "men's" in t: return "homme"
    if c == "epicerie":
        if t.startswith(("finish line grunge", "bondhus ", "nu finish ")): return "plein-air"
        if t.startswith(("b5 lined journal", "duracell", "energizer", "jet dry", "cascades ", "finish ", "tide ", "lysol ", "febreze ", "bounty ")): return "maison"
        if t.startswith("nature's bounty"): return "beaute"
    if c in {"homme","femme"}:
        if t.startswith("dr. scholl") and re.search("wart remover|skin tag|foot renewal", t): return "beaute"
        men = bool(re.search(r"\bmen'?s?\b", t))
        women = bool(re.search(r"\bwomen'?s?\b", t))
        if men != women and "unisex" not in t:
            return "homme" if men else "femme"
    if c == "maison" and t.startswith(("dyson airwrap","dyson supersonic")): return "beaute"
    return c

def classify(d):
    if not acceptable(d):
        return None
    cat = category(d)
    if cat != d.get("cat"):
        d = {**d, "cat": cat}
        if cat in {"livres","medias"}:
            d.update(tier="volume",badge="")
    return d
