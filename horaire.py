#!/usr/bin/env python3
"""Décide si la mise à jour doit rouler maintenant (heure du Québec, été comme hiver).

GitHub ne connaît que l'heure UTC. Chaque heure du Québec est donc programmée deux fois
(heure d'été et heure normale) et ce script garde seulement la bonne.
"""
import datetime, os, sys
from zoneinfo import ZoneInfo

# Heure de mise à jour : 30 min avant chaque publication Facebook
SCAN_COMPLET = "03:00"                               # scan API complet (environ 1 h 30), prêt bien avant 6 h 30
# Rattrapage : si le scan complet n'a pas roulé (GitHub saute parfois un déclencheur), il part
# à la première occasion entre 3 h et 7 h, une seule fois par jour (voir scan_complet.txt).
RATTRAPAGE = ("03:00", "07:00")
# Mises à jour rapides : aux 2 heures de 6 h 30 à 22 h 30, plus les heures des posts
TOUS_LES_JOURS = ["06:30", "08:30", "10:30", "11:30", "12:30", "14:30", "16:30", "18:30", "19:30", "20:30", "22:30"]
FIN_DE_SEMAINE = ["08:30"]                           # post 9 h samedi et dimanche
EVENEMENTS = ["09:30", "15:30", "21:30"]             # semaine du Vendredi fou et Boxing Day
PERIODES = [((11, 20), (12, 2)), ((12, 24), (12, 28))]
FENETRE = 40  # minutes de retard tolérées (GitHub démarre parfois en retard)
AVANCE = 20   # minutes d'avance tolérées (déclencheurs à :17 et :47, loin des heures de pointe de GitHub)

def passage_recent():
    """Vrai si data.json a été publié il y a moins de 45 min (évite deux passes pour la même heure)."""
    import subprocess, time
    try:
        t = int(subprocess.run(["git", "log", "-1", "--format=%ct", "--", "data.json"], capture_output=True, text=True).stdout.strip() or 0)
    except Exception: return False
    return time.time() - t < 45 * 60

def prevues(now):
    h = list(TOUS_LES_JOURS)
    if now.weekday() >= 5: h += FIN_DE_SEMAINE
    if any((a <= (now.month, now.day) <= b) for a, b in PERIODES): h += EVENEMENTS
    return h

def tranche(h):
    """matin avant 11 h, midi avant 17 h, sinon soir."""
    return "matin" if h < 11 else "midi" if h < 17 else "soir"

def main():
    now = datetime.datetime.now(ZoneInfo("America/Toronto"))
    out = os.environ.get("GITHUB_OUTPUT", os.devnull)
    open(out, "a").write(f"slot={tranche(now.hour)}\n")
    if os.environ.get("GITHUB_EVENT_NAME") != "schedule":
        print("Lancement manuel : on roule.")
        open(out, "a").write("go=1\n" + ("complet=1\n" if os.environ.get("COMPLET") == "true" else "complet=0\n")); return 0
    fait = os.path.exists("scan_complet.txt") and open("scan_complet.txt").read().strip() == now.strftime("%Y-%m-%d")
    a, b = RATTRAPAGE
    if not fait and a <= now.strftime("%H:%M") < b:
        print(f"Scan complet du matin (il est {now:%H:%M} au Québec).")
        open(out, "a").write("go=1\ncomplet=1\n"); return 0
    for hm in prevues(now):
        t = now.replace(hour=int(hm[:2]), minute=int(hm[3:]), second=0, microsecond=0)
        if -AVANCE <= (now - t).total_seconds() / 60 <= FENETRE and not passage_recent():
            print(f"Mise à jour de {hm} (il est {now:%H:%M} au Québec).")
            open(out, "a").write("go=1\ncomplet=0\n"); return 0
    print(f"Il est {now:%H:%M} au Québec : pas une heure prévue, on saute.")
    open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a").write("go=0\n"); return 0

if __name__ == "__main__":
    sys.exit(main())
