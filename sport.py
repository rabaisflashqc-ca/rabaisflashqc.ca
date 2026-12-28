"""Recherches Amazon et classement des offres sport de Rabais Flash QC."""
import re
from datetime import date

# Les recherches non tarifées restent distinctes de la sélection de rabais.
GROUPS = [
 ("musculation","Musculation",r"halt[eè]re|dumbbell|kettlebell|weight bench|banc de musculation|power rack|home gym|station de musculation|pull.up bar|barre de traction|barbell|machine de musculation|adjustable weights|weight plates",
 "Haltères ajustables|appareil de musculation multifonction|banc de musculation|station de musculation|adjustable dumbbells|kettlebell|home gym machine|barre de traction|power rack|weight plates"),
 ("cardio","Cardio à la maison",r"treadmill|walking pad|tapis (?:de (?:course|marche)|roulant)|exercise bike|stationary bike|v[eé]lo (?:stationnaire|d.appartement)|elliptical|elliptique|rowing machine|rameur|mini stepper|stair stepper",
 "Tapis roulant|tapis de marche|vélo stationnaire|rameur pliable|walking pad|folding treadmill|exercise bike|mini stepper|elliptique|rowing machine"),
 ("course","Course à pied et marche",r"running shoes?|walking shoes?|trail running|chaussures? de (?:course|marche)|running belt|running vest|running jacket|veste de course|ceinture de course|bâtons de marche|walking poles|running socks|running tights|running shorts",
 "Chaussures de course femme|chaussures de course homme|running shoes wide|course à pied hiver|trail running shoes|ceinture de course|veste de course réfléchissante|bâtons de marche|walking shoes|running socks"),
 ("fitness","Fitness, yoga et Pilates",r"yoga|pilates|resistance bands?|bandes? (?:de r[eé]sistance|[eé]lastiques?)|exercise mat|gym mat|exercise ball|jump rope|corde à sauter|ab roller|fitness equipment|ballon d.exercice",
 "Tapis de yoga|bandes de résistance|fitness equipment|Pilates reformer|exercise mat|resistance bands|ballon d’exercice|corde à sauter|yoga blocks|ab roller"),
 ("montres","Montres et suivi sportif",r"fitness tracker|fitness watch|running watch|smartwatch|montre (?:de sport|gps|de course)|fitbit|garmin (?:forerunner|instinct|f[eē]nix|v[ií]voactive)|activity tracker|heart rate monitor",
 "Montre GPS course à pied|fitness tracker|Garmin Forerunner|Fitbit|cardiofréquencemètre|running watch"),
 ("douce","Exercice doux et récupération",r"pedal exerciser|under desk bike|chair exercise|pédalier d.exercice|balance pad|massage gun|foam roller|rouleau de massage|pistolet de massage|hand exerciser",
 "Pédalier d’exercice assis|pedal exerciser seniors|chair exercise equipment|balance pad|hand exerciser|foam roller|pistolet de massage|under desk bike"),
 ("famille","Bouger en famille",r"kids.? (?:bike|scooter|soccer|basketball|yoga)|mini basketball hoop|soccer goal|ballon de soccer|vélo enfant|raquettes à neige|snowshoes|pickleball",
 "Ballon de soccer enfant|kids basketball hoop|raquettes à neige enfant|soccer goal kids|pickleball set|vélo enfant"),
 ("tenues","Vêtements et sacs de sport",r"sports bra|gym bag|training shorts|training socks|soutien.gorge de sport|gym shorts|athletic shorts|workout (?:leggings|pants|tops?|shorts)|training (?:tee|shirt)|sports duffel|legging de sport",
 "Soutien-gorge de sport|training shorts men|vêtements sport grande taille|plus size workout leggings|sac de sport|sports bra high impact")
]
def queries(full):
    keys = [row[3].split('|') for row in GROUPS]
    if full:
        return [k for group in keys for k in group]
    # Deux recherches par thème, rotation quotidienne pendant la saison.
    day = date.today().toordinal()
    return [group[(2*day+i)%len(group)] for group in keys for i in range(2)]

def selection(pool):
    items = {g[0]:[] for g in GROUPS}
    for x in pool:
        title = x["title"]
        if x.get("cat") in ("animaux","livres","medias","epicerie") or re.search(r"\b(?:replacement|supplement|powder|compatible with|screen protector|phone case|watch band|charger for|doll|lego|treadmill lubricant|cover for|storage rack|for garmin|for fitbit)\b",title,re.I):
            continue
        for key,_,rx,_ in GROUPS:
            if re.search(rx,title,re.I):
                items[key].append(x)
                break
    return items

def sections(b):
    groups = selection(b.catalogue_public())
    available = [(key,label,b._varier(sorted(groups[key],key=lambda x:(x['pct'],b._eco(x)),reverse=True))[:24]) for key,label,_,_ in GROUPS if groups[key]]
    count = sum(len(items) for _,_,items in available)
    lead = ("Bouge à ton rythme" if b.NOW.month != 1 else "En janvier, bouge à ton rythme")
    promo = (f'<a class="sportlead" href="/sport/"><span><small>{lead}</small>Sport et remise en forme</span><strong>{count} rabais →</strong></a>' if count else '')
    links = ''.join(f'<a href="#{key}">{label} ({len(items)})</a>' for key,label,items in available)
    body = ('<p class="more">'+links+'</p>' if links else '<p>Aucune offre sport vérifiée pour le moment.</p>')
    for key,label,items in available:
        body += f'<section class="topbox" id="{key}"><h2>{label}</h2><ul class="deals">' + ''.join(b.rfd_card(x) for x in items) + '</ul></section>'
    body += '<h2>Plus de choix sur Amazon.ca</h2><p>Ces recherches incluent aussi des articles au prix courant. Vérifie le prix selon la taille, la couleur ou le modèle choisi.</p>'
    for _,label,_,keys in GROUPS:
        body += f'<h3>{label}</h3><p class="more">' + ''.join(f'<a href="{b.e(b.search(q))}" target="_blank" rel="sponsored nofollow noopener">{b.e(q)} ↗</a>' for q in keys.split('|')[:4])+'</p>'
    return promo,body
