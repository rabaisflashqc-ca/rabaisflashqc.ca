"""Recherches Amazon et classement des offres sport de Rabais Flash QC."""
import re
from datetime import date

# Les recherches non tarifées restent distinctes de la sélection de rabais.
GROUPS = [
 ("musculation","Musculation",r"halt[eè]re|dumbbell|kettlebell|weight bench|banc de musculation|power rack|home gym|station de musculation|pull.up bar|barre de traction|barbell|appareil[s]? de musculation|machine de musculation|station multifonction|cage (?:de|à) squat|squat rack|power cage|functional trainer|cable machine|machine à poulies|adjustable weights|weight plates",
 "Haltères ajustables|appareil de musculation multifonction|banc de musculation|station de musculation|adjustable dumbbells|kettlebell|home gym machine|barre de traction|power rack|weight plates"),
 ("cardio","Cardio à la maison",r"treadmill|walking pad|tapis (?:de (?:course|marche)|roulant)|exercise bike|stationary bike|v[eé]lo (?:stationnaire|d.appartement)|elliptical|elliptique|rowing machine|rameur|\bstepper\b|v[eé]lo à dossier|recumbent bike",
 "Tapis roulant|tapis de marche|vélo stationnaire|rameur pliable|walking pad|folding treadmill|exercise bike|mini stepper|elliptique|rowing machine"),
 ("course","Course à pied et marche",r"running shoes?|walking shoes?|trail running|chaussures? de (?:course|marche)|running belt|running vest|running jacket|veste de course|ceinture de course|bâtons de marche|walking poles|running socks|running tights|running shorts",
 "Chaussures de course femme|chaussures de course homme|running shoes wide|course à pied hiver|trail running shoes|ceinture de course|veste de course réfléchissante|bâtons de marche|walking shoes|running socks"),
 ("fitness","Fitness, yoga et Pilates",r"yoga|pilates|resistance bands?|bandes? (?:de r[eé]sistance|[eé]lastiques?)|exercise mat|gym mat|exercise ball|jump rope|corde à sauter|ab roller|fitness equipment|gym floor mat|weight storage|dumbbell rack|ballon d.exercice",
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
    keyset = {k.lower() for group in keys for k in group}
    extra = [q for _,_,group in EQUIPMENT for _,q in group if q.lower() not in keyset]
    if full:
        return [k for group in keys for k in group] + extra
    # Deux recherches par thème, rotation quotidienne pendant la saison.
    day = date.today().toordinal()
    return [group[(2*day+i)%len(group)] for group in keys for i in range(2)] + [extra[(4*day+i)%len(extra)] for i in range(4)]

def selection(pool):
    items = {g[0]:[] for g in GROUPS}
    for x in pool:
        title = x["title"]
        if x.get("cat") in ("animaux","livres","medias","epicerie") or re.search(r"\b(?:replacement|supplement|powder|compatible with|screen protector|phone case|watch band|charger for|doll|lego|treadmill lubricant|treadmill belt|treadmill cover|cover for|for garmin|for fitbit)\b",title,re.I):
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
    equipment_link = '<a class="equiplink" href="/sport/musculation-fitness/">Appareils de musculation et fitness <span>→</span></a>'
    promo += equipment_link
    links = ''.join(f'<a href="#{key}">{label} ({len(items)})</a>' for key,label,items in available)
    body = equipment_link + ('<p class="more">'+links+'</p>' if links else '<p>Aucune offre sport vérifiée pour le moment.</p>')
    for key,label,items in available:
        body += f'<section class="topbox" id="{key}"><h2>{label}</h2><ul class="deals">' + ''.join(b.rfd_card(x) for x in items) + '</ul></section>'
    body += '<h2>Plus de choix sur Amazon.ca</h2><p>Ces recherches incluent aussi des articles au prix courant. Vérifie le prix selon la taille, la couleur ou le modèle choisi.</p>'
    for _,label,_,keys in GROUPS:
        body += f'<h3>{label}</h3><p class="more">' + ''.join(f'<a href="{b.e(b.search(q))}" target="_blank" rel="sponsored nofollow noopener">{b.e(q)} ↗</a>' for q in keys.split('|')[:4])+'</p>'
    return promo,body

EQUIPMENT = [
 ("Appareils de musculation", "Compare la hauteur, les charges incluses et l’espace nécessaire autour du banc.", [
 ("Stations multifonctions","home gym station multi function"),("Machines à poulies","functional trainer cable machine"),("Cages et supports à squat","squat rack power cage"),("Bancs ajustables","adjustable weight bench"),("Barres de traction","pull up bar")]),
 ("Haltères et poids libres","Regarde si le prix correspond à une paire ou à un seul poids.", [
 ("Haltères ajustables","adjustable dumbbells pair"),("Ensembles de poids","dumbbells set"),("Kettlebells","kettlebell"),("Barres et disques","barbell weight plates set")]),
 ("Cardio et course à pied","Pour un tapis pliable, compare la surface de course et les dimensions une fois rangé.", [
 ("Tapis roulants","folding running treadmill"),("Tapis de marche","walking pad"),("Vélos stationnaires","stationary exercise bike"),("Rameurs","rowing machine"),("Elliptiques","elliptical exercise machine")]),
 ("Fitness, yoga et Pilates","Pour les petits espaces, commence par des accessoires faciles à ranger.", [
 ("Bandes de résistance","resistance bands exercise"),("Tapis d’exercice","exercise mat"),("Appareils de Pilates","pilates reformer machine"),("Steppers","mini stepper"),("Cordes à sauter","jump rope fitness")]),
 ("Exercice en position assise","Compare la hauteur des pédales et la place sous ton bureau.",[
 ("Pédaliers compacts","pedal exerciser"),("Elliptiques sous le bureau","under desk elliptical"),("Vélos à dossier","recumbent exercise bike")]),
 ("Accessoires et rangement","Mesure ton espace et vérifie la surface couverte par chaque ensemble de dalles.",[
 ("Dalles de protection","home gym floor mats"),("Supports pour haltères","dumbbell rack"),("Rouleaux de massage","foam roller"),("Ballons d’exercice","exercise ball")])
]
def equipment_page(b):
    groups = selection(b.catalogue_public())
    items = groups['musculation'] + groups['cardio'] + [x for x in groups['fitness']+groups['douce'] if re.search(r'mat\b|band\b|bands\b|reformer|exercise ball|pedal|stepper|roller|pilates machine|jump rope|tapis|pédalier',x['title'],re.I)]
    items = sorted(items,key=lambda x:x['pct'],reverse=True)[:36]
    body = '<p class="more"><a href="/sport/">Tous les rabais sport</a>' + ('<a href="/sport/#course">Course à pied</a>' if groups['course'] else '') + '</p>' 
    if items:
        body += '<h2>Appareils et accessoires en rabais</h2><ul class="deals">'+''.join(b.rfd_card(x) for x in items)+'</ul>'
    else:
        body += '<p class="note">Aucun prix réduit vérifié sur ces appareils pour le moment. Voici où chercher sur Amazon.ca.</p>'
    body += '<h2>Comparer les appareils sur Amazon.ca</h2><p>Les liens affiliés ci-dessous ouvrent des recherches filtrées à partir de 15 % de rabais. Vérifie la réduction et les frais de livraison sur la fiche du modèle choisi.</p><div class="equipment">'
    for label,tip,queries in EQUIPMENT:
        body += f'<section><h2>{label}</h2><p>{tip}</p>'
        for name,q in queries:
            url = b.search(q) + "&pct-off=15-"
            body += f'<a href="{b.e(url)}" target="_blank" rel="sponsored nofollow noopener">{name}<span aria-hidden="true">↗</span></a>'
        body += '</section>'
    return body + """</div><section class="gymguide">
<h2>Comment choisir tes appareils de musculation à la maison?</h2>
<h3>Tu manques de place?</h3>
<p>Trace au sol les dimensions du banc déplié et garde assez de place pour le mouvement des bras. Si tu dois libérer la pièce après chaque séance, compare une paire d’haltères ajustables et un banc pliable avec une station permanente.</p>
<h3>Quel ensemble de poids revient le moins cher?</h3>
<p>Ramène chaque offre à la même quantité. Par exemple, un haltère à 45 $ revient à 90 $ la paire. Un ensemble de deux à 80 $ coûte donc 10 $ de moins, à poids et frais de livraison égaux. Vérifie aussi si les disques et les attaches sont inclus.</p>
<h3>Tapis de marche ou tapis roulant pour courir?</h3>
<p>Pour marcher sous un bureau, compare la hauteur du tapis et son encombrement une fois rangé. Pour courir, vérifie que le fabricant prévoit cet usage et compare la longueur de la bande, la vitesse maximale et la garantie du moteur.</p>
<p class="more"><a href="/sport/">Retour aux rabais sport</a><a href="/rabais/montres-intelligentes/">Montres intelligentes</a><a href="/offres-du-jour/">Offres du jour</a></p></section>"""
