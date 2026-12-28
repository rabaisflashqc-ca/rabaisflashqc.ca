"""Pages SEO de rabaisflashqc.ca (8 déc. 2026, demande d'Alex : « fais le SEO »).

Pages d'atterrissage /rabais/<sujet>/ par marque, par produit et par saison, plus le carrefour /rabais/.
Chaque page = vrai contenu : texte d'intro propre au sujet, deals avec prix vérifié (Keepa, 72 h max, mêmes règles que le reste du site),
autres produits du sujet sans prix (« Voir le prix actuel »), liens de recherche Amazon.ca tagués, conseils, FAQ avec de vrais chiffres,
données structurées (CollectionPage, ItemList, FAQPage, BreadcrumbList) et maillage interne.
Une page avec moins de 4 produits reste en ligne (pas de 404) mais en noindex et hors du sitemap, pour ne pas montrer de pages minces à Google.
Appelé par build.py : seo_pages.generer(build_module) retourne la liste des slugs à mettre dans le sitemap.
"""
import re, json, datetime
from zoneinfo import ZoneInfo

# (slug, nom affiché, regex, recherche Amazon, intro propre au sujet, conseil propre au sujet)
MARQUES = [
    ("lego", "LEGO", r"\blego\b", "LEGO", "Les ensembles LEGO font partie des cadeaux les plus demandés au Québec, des petits Duplo aux gros Technic et Star Wars. Le prix d'un même ensemble peut beaucoup bouger d'une semaine à l'autre sur Amazon.ca.", "Compare le nombre de pièces et l'âge conseillé sur la boîte : un ensemble moins cher peut être beaucoup plus petit."),
    ("levis", "Levi's", r"\blevi'?s\b", "Levi's", "Jeans 501, 511 et 505, vestes en denim, chandails : Levi's est souvent en rabais sur Amazon.ca, surtout dans les tailles moins courantes.", "Les coupes Levi's varient beaucoup : vérifie le tableau des tailles de la coupe exacte (501, 511, 514…) avant de commander."),
    ("columbia", "Columbia", r"\bcolumbia\b", "Columbia", "Manteaux, vestes polaires, bottes d'hiver : Columbia habille bien des familles québécoises pour l'hiver, et ses vêtements chauds passent souvent en rabais sur Amazon.ca.", "Regarde la mention Omni-Heat ou la température de confort pour les manteaux et les bottes : c'est ce qui compte en janvier."),
    ("adidas", "adidas", r"\badidas\b", "adidas", "Espadrilles, coton ouaté, pantalons d'entraînement : adidas a souvent de bons rabais sur Amazon.ca, pour homme, femme et enfants.", "Le rabais change souvent selon la couleur et la taille : choisis ta taille d'abord, puis vérifie le prix affiché."),
    ("under-armour", "Under Armour", r"under armour", "Under Armour", "Vêtements de sport et couches de base Under Armour : utiles pour le hockey, la course ou le ski, et régulièrement en rabais sur Amazon.ca.", "La gamme ColdGear est faite pour le froid; HeatGear est plutôt pour l'été."),
    ("tommy-hilfiger", "Tommy Hilfiger", r"tommy hilfiger", "Tommy Hilfiger", "Polos, chandails, vestes et sous-vêtements Tommy Hilfiger : une marque classique qui fait un beau cadeau, souvent à bon prix sur Amazon.ca.", "Vérifie que le vendeur est Amazon ou la marque si tu veux être certain de l'authenticité."),
    ("calvin-klein", "Calvin Klein", r"calvin klein", "Calvin Klein", "Sous-vêtements, pyjamas, vestes et sacs Calvin Klein : des valeurs sûres pour un cadeau, souvent offertes en multipaquets à prix réduit.", "Les multipaquets reviennent souvent moins cher à l'unité : compare le prix par morceau."),
    ("skechers", "Skechers", r"\bskechers\b", "Skechers", "Espadrilles confortables, bottes et pantoufles Skechers : une marque très populaire auprès des familles, avec des rabais fréquents sur Amazon.ca.", "Les modèles Memory Foam et Slip-ins sont les plus demandés : ce sont souvent eux qui ont les meilleurs rabais."),
    ("new-balance", "New Balance", r"new balance", "New Balance", "Espadrilles de course et de marche New Balance, pour homme, femme et enfants, régulièrement en rabais sur Amazon.ca.", "New Balance offre plusieurs largeurs (D, 2E, 4E) : pratique si tu as le pied large."),
    ("carhartt", "Carhartt", r"\bcarhartt\b", "Carhartt", "Tuques, cotons ouatés, vestes de travail et salopettes Carhartt : solides, chauds et très populaires au Québec, souvent en rabais sur Amazon.ca.", "Carhartt taille souvent grand : plusieurs acheteurs prennent une taille de moins."),
    ("ugg", "UGG", r"\bugg\b", "UGG", "Bottes, pantoufles et sandales UGG : un cadeau qui fait plaisir, et dont le prix baisse parfois beaucoup sur Amazon.ca.", "Achète de préférence quand le vendeur est Amazon ou UGG, pour éviter les imitations."),
    ("philips", "Philips", r"\bphilips\b", "Philips", "Rasoirs, tondeuses, brosses à dents Sonicare, friteuses à air et ampoules Hue : Philips a des rabais sur Amazon.ca toute l'année.", "Pour les brosses Sonicare et les rasoirs, regarde aussi le prix des têtes de remplacement."),
    ("garmin", "Garmin", r"\bgarmin\b", "Garmin", "Montres GPS, montres intelligentes et accessoires Garmin pour la course, le vélo et le plein air, souvent en rabais sur Amazon.ca.", "Compare l'autonomie de la pile et la présence du GPS intégré, ce sont les deux grosses différences entre les modèles."),
    ("jbl", "JBL", r"\bjbl\b", "JBL", "Haut-parleurs Bluetooth, écouteurs et barres de son JBL : un cadeau tech populaire qui tombe souvent en rabais sur Amazon.ca.", "Pour un haut-parleur qui va dehors, vérifie la cote d'étanchéité (IP67 = résiste à l'eau et à la poussière)."),
    ("bose", "Bose", r"\bbose\b", "Bose", "Casques à réduction de bruit, écouteurs et haut-parleurs Bose : des produits chers qui valent la peine d'être achetés en rabais sur Amazon.ca.", "Sur un produit Bose, quelques pourcents de rabais représentent souvent plusieurs dizaines de dollars."),
    ("sony", "Sony", r"\bsony\b", "Sony", "Casques WH-1000XM, écouteurs, téléviseurs et accessoires PlayStation : les produits Sony ont souvent des baisses de prix sur Amazon.ca.", "Le nom du modèle (ex. : XM4 ou XM5) change tout : vérifie-le avant de comparer les prix."),
    ("samsung", "Samsung", r"\bsamsung\b", "Samsung", "Téléviseurs, tablettes, montres Galaxy, cartes mémoire et SSD Samsung : on suit leurs rabais sur Amazon.ca.", "Pour un téléviseur, vérifie l'année du modèle : un modèle de l'an passé en rabais est souvent une très bonne affaire."),
    ("ninja", "Ninja", r"\bninja\b", "Ninja", "Friteuses à air, mélangeurs, machines à café et grils Ninja : des électros de cuisine très populaires, souvent en rabais sur Amazon.ca.", "Regarde la capacité (en litres ou en pintes) : une friteuse trop petite pour la famille finit au fond de l'armoire."),
    ("shark", "Shark", r"\bshark\b", "Shark", "Aspirateurs balais, robots aspirateurs et sèche-cheveux Shark : des rabais intéressants passent souvent sur Amazon.ca.", "Pour un aspirateur robot, vérifie s'il inclut la base de vidage automatique : ça change le prix et la vie."),
    ("keurig", "Keurig", r"\bkeurig\b", "Keurig", "Machines à café Keurig et capsules K-Cup : on suit les baisses de prix sur Amazon.ca pour ton café du matin.", "Compte aussi le prix des capsules : c'est là que la vraie dépense se fait sur un an."),
    ("nespresso", "Nespresso", r"\bnespresso\b", "Nespresso", "Machines Vertuo et Original, mousseurs à lait Aeroccino : les machines Nespresso font un super cadeau, encore mieux en rabais sur Amazon.ca.", "Vertuo et Original n'utilisent pas les mêmes capsules : choisis selon le café que tu bois."),
    ("playmobil", "Playmobil", r"\bplaymobil\b", "Playmobil", "Ensembles Playmobil pour les 4 à 10 ans : des jouets durables qui passent souvent en rabais sur Amazon.ca.", "Vérifie l'âge conseillé : certains ensembles ont de très petites pièces."),
    ("hot-wheels", "Hot Wheels", r"hot wheels", "Hot Wheels", "Pistes, garages et paquets de petites autos Hot Wheels : des cadeaux qui font toujours plaisir aux enfants, souvent en rabais sur Amazon.ca.", "Les gros ensembles de pistes sont souvent les plus réduits en pourcentage."),
    ("barbie", "Barbie", r"\bbarbie\b", "Barbie", "Poupées, maisons de rêve, véhicules et accessoires Barbie : on suit les rabais sur Amazon.ca pour les grands classiques comme pour les nouveautés.", "La maison de rêve Barbie change de prix souvent : c'est un des gros rabais à surveiller."),
    ("melissa-doug", "Melissa & Doug", r"melissa ?& ?doug", "Melissa & Doug", "Jouets en bois, casse-têtes et jeux d'imitation Melissa & Doug pour les tout-petits, régulièrement en rabais sur Amazon.ca.", "Ces jouets sont pensés par tranche d'âge : la boîte indique clairement pour quel âge ils sont faits."),
    ("anker", "Anker et Soundcore", r"\banker\b|soundcore", "Anker", "Chargeurs, batteries portatives, câbles et écouteurs Soundcore d'Anker : des accessoires tech pratiques, souvent en rabais sur Amazon.ca.", "Pour une batterie portative, la capacité en mAh et la puissance de charge (en W) sont les deux chiffres à comparer."),
    ("amazon-echo-kindle", "Echo, Kindle et Fire TV", r"\becho\b|kindle|fire tv|\bblink\b", "Echo Kindle Fire TV", "Haut-parleurs Echo, liseuses Kindle, clés Fire TV et caméras Blink : les appareils d'Amazon ont souvent leurs plus bas prix pendant les grandes périodes de soldes.", "Les appareils Amazon changent de génération souvent : vérifie l'année du modèle."),
    ("dyson", "Dyson", r"\bdyson\b", "Dyson", "Aspirateurs, sèche-cheveux et purificateurs Dyson : quand ils sont en rabais sur Amazon.ca, l'économie se compte souvent en centaines de dollars.", "Vérifie que le vendeur est Amazon ou Dyson pour avoir la garantie complète."),
    ("crocs", "Crocs", r"\bcrocs\b", "Crocs", "Sabots classiques, versions doublées pour l'hiver et Crocs pour enfants : souvent en rabais sur Amazon.ca.", "Les Crocs doublées (Lined) sont celles qu'on porte comme pantoufles l'hiver."),
    ("oral-b", "Oral-B", r"oral-?b", "Oral-B", "Brosses à dents électriques et têtes de rechange Oral-B : un achat utile pour toute la famille, souvent en rabais sur Amazon.ca.", "Les têtes de rechange coûtent cher à la longue : un ensemble qui en inclut plusieurs vaut souvent plus que son rabais."),
    ("loreal", "L'Oréal", r"l'or[ée]al", "L'Oréal", "Soins de la peau, maquillage et soins capillaires L'Oréal Paris : des produits de tous les jours, souvent en rabais sur Amazon.ca.", "Les formats doubles ou les ensembles reviennent souvent moins cher au millilitre."),
]

PRODUITS = [
    ("ecouteurs-casques", "écouteurs et casques d'écoute", r"écouteurs|ecouteurs|earbuds|headphones|casque d'écoute|casque sans fil|over-ear|in-ear", "écouteurs sans fil", "Écouteurs sans fil, casques à réduction de bruit, écouteurs de sport : c'est un des cadeaux tech les plus achetés au Québec, et les prix changent souvent sur Amazon.ca.", "La réduction de bruit active (ANC) vaut le coût pour l'autobus, le métro et l'avion."),
    ("aspirateurs", "aspirateurs", r"aspirateur|vacuum", "aspirateur", "Aspirateurs balais sans fil, robots aspirateurs, aspirateurs à main pour l'auto : on trie les rabais d'Amazon.ca pour que tu paies moins cher ton prochain ménage.", "Pour un aspirateur sans fil, compare l'autonomie réelle et le prix d'une pile de remplacement."),
    ("friteuses-a-air", "friteuses à air", r"friteuse|air fryer", "friteuse à air", "La friteuse à air reste l'électro de cuisine le plus populaire au Québec. Ninja, Philips, Cosori, Instant : on suit leurs rabais sur Amazon.ca.", "Pour une famille de 4, vise environ 5,5 litres (6 pintes) ou plus, ou un modèle à deux paniers."),
    ("machines-a-cafe", "machines à café", r"cafeti|coffee maker|espresso|machine à café|keurig|nespresso", "machine à café", "Machines espresso, Keurig, Nespresso, cafetières filtre et mousseurs à lait : les rabais du moment sur Amazon.ca pour ton café du matin.", "Pense au coût du café ou des capsules sur un an, pas juste au prix de la machine."),
    ("montres-intelligentes", "montres intelligentes", r"smartwatch|montre intelligente|fitness tracker|\bwatch\b|garmin|fitbit", "montre intelligente", "Montres intelligentes, montres GPS et bracelets d'activité Garmin, Samsung, Fitbit et autres : les rabais d'Amazon.ca triés pour toi.", "Vérifie la compatibilité avec ton cellulaire (iPhone ou Android) avant d'acheter."),
    ("bottes", "bottes", r"\bbottes?\b|\bboots?\b", "bottes d'hiver", "Bottes d'hiver, bottes de pluie, bottes de travail : les bottes en rabais sur Amazon.ca pour homme, femme et enfants.", "Pour l'hiver québécois, cherche une température de confort et une semelle antidérapante."),
    ("manteaux-vestes", "manteaux et vestes", r"manteau|parka|jacket|veste|\bcoat\b|doudoune", "manteau d'hiver", "Manteaux d'hiver, parkas, vestes polaires et coquilles : les rabais d'Amazon.ca sur les vêtements chauds pour toute la famille.", "Regarde le tableau des tailles de la marque, elles varient beaucoup d'une marque à l'autre."),
    ("pantoufles", "pantoufles", r"pantoufle|slipper", "pantoufles", "Pantoufles chaudes pour homme, femme et enfants : un petit cadeau qui fait toujours plaisir, souvent en rabais sur Amazon.ca.", "Une semelle rigide est pratique si tu sors souvent sur la galerie ou dans le garage."),
    ("chandails-cotons-ouates", "chandails et cotons ouatés", r"hoodie|sweatshirt|chandail|\bpull\b|sweater|cardigan", "coton ouaté", "Cotons ouatés, chandails en tricot et cardigans pour homme, femme et ados : les rabais du moment sur Amazon.ca.", "Les tailles américaines sont souvent plus grandes : vérifie le tableau des tailles."),
    ("jeans", "jeans", r"\bjeans?\b", "jeans", "Jeans Levi's, Wrangler, Lee et autres marques connues, pour homme, femme et enfants, en rabais sur Amazon.ca.", "Note la coupe (droite, ajustée, évasée) en plus de la taille : c'est elle qui fait la différence."),
    ("tuques-mitaines", "tuques, mitaines et foulards", r"tuque|beanie|mitaine|\bgants?\b|gloves|mittens|foulard|scarf", "tuque", "Tuques, mitaines, gants et foulards pour passer l'hiver au chaud : de petits prix et de bons rabais sur Amazon.ca.", "Les mitaines gardent les doigts plus au chaud que les gants pour les grands froids."),
    ("parfums", "parfums", r"parfum|perfume|eau de toilette|cologne|fragrance", "parfum", "Parfums et eaux de toilette pour elle et pour lui : un cadeau classique, souvent en rabais sur Amazon.ca.", "Achète de préférence quand le vendeur est Amazon, pour être sûr de l'authenticité."),
    ("maquillage", "maquillage", r"mascara|lipstick|rouge à lèvres|fond de teint|foundation|eyeliner|maquillage|makeup", "maquillage", "Mascara, rouges à lèvres, fonds de teint et palettes : les rabais beauté du moment sur Amazon.ca.", "Pour un fond de teint, garde le même numéro de teinte que d'habitude pour ne pas être déçue."),
    ("soins-peau", "soins de la peau", r"sérum|serum|crème|cream|moisturizer|hydratant|skincare|nettoyant", "soins de la peau", "Sérums, crèmes hydratantes et nettoyants de marques connues : les rabais soins de la peau sur Amazon.ca, triés pour toi.", "Les formats doubles reviennent souvent moins cher au millilitre."),
    ("cuisine", "articles de cuisine", r"couteau|knife|knives|poêle|frying pan|casserole|cookware|batterie de cuisine", "batterie de cuisine", "Poêles, casseroles, batteries de cuisine et couteaux : les rabais d'Amazon.ca pour cuisiner mieux.", "Vérifie que la poêle est compatible avec ta cuisinière, surtout si elle est à induction."),
    ("outils", "outils", r"drill|perceuse|tournevis|screwdriver|tool set|coffret d'outils|dewalt|milwaukee|makita|ryobi", "outils", "Perceuses, coffrets d'outils, DeWalt, Milwaukee, Makita, Ryobi : les rabais d'outils sur Amazon.ca, une idée cadeau sûre pour lui (ou pour elle).", "Pour les outils sans fil, reste dans la même marque de piles : c'est là qu'on économise le plus."),
    ("animaux", "chiens et chats", r"\bdog\b|chien|\bcat\b|\bchat\b|litter|litière|pet\b", "chien chat", "Jouets, lits, griffoirs, litières et accessoires pour chiens et chats : les rabais d'Amazon.ca pour gâter tes animaux.", "Pour la nourriture, garde la même formule : un changement brusque peut déranger l'estomac de ton animal."),
    ("tele-et-son", "téléviseurs et son", r"\btv\b|télévision|television|projecteur|projector|soundbar|barre de son", "téléviseur", "Téléviseurs, barres de son et projecteurs : les rabais d'Amazon.ca pour le salon, juste à temps pour les soirées cinéma.", "Mesure ton meuble avant d'acheter un téléviseur : la taille annoncée est la diagonale de l'écran."),
    ("valises", "valises et sacs de voyage", r"valise|luggage|carry-on|suitcase", "valise", "Valises cabine, valises rigides et sacs de voyage : les rabais d'Amazon.ca pour tes voyages de la relâche.", "Vérifie les dimensions acceptées en cabine par ta compagnie aérienne avant d'acheter."),
    ("sacs-a-main", "sacs à main", r"sac à main|handbag|purse|crossbody|tote", "sac à main", "Sacs à main, sacs bandoulière et fourre-tout de marques connues : un cadeau pour elle qui fait toujours plaisir, en rabais sur Amazon.ca.", "Regarde les photos des clients pour voir la vraie taille du sac."),
]

SAISONS = [
    ("amazon-quebec", "Amazon au Québec", "Rabais Amazon au Québec : les vrais deals de la semaine",
     "Rabais Amazon au Québec : les deals de la semaine",
     "Rabais Flash QC, c'est une petite équipe du Québec qui trie chaque jour des milliers de rabais d'Amazon.ca. On garde ceux qui valent le clic : vrais prix vérifiés, gros pourcentages, marques connues. Ici, les meilleurs de la semaine, toutes catégories confondues.",
     None),
]

SEUIL_INDEX = 4  # moins de 4 produits : la page reste en ligne, mais en noindex et hors sitemap


def generer(b):
    """b = module build (helpers et données). Écrit docs/rabais/... et retourne les slugs indexables."""
    now = datetime.datetime.now(datetime.timezone.utc)
    hors = b.HORS_SAISON(now)
    an = b.NOW.year
    mois = f"{b.MOIS[b.NOW.month - 1]} {an}"
    scan = [x for x in b.catalogue_public() if not b._JUNK.search(x["title"])]
    deals = [d for d in b.DEALS if not b._JUNK.search(f'{d.get("brand", "")} {d.get("name", "")}') and d.get("cat") != "halloween"]

    def tri(L):
        L = sorted(L, key=lambda x: -b._score(x, now))
        return b._varier(L) if hasattr(b, "_varier") else L

    sujets = []  # (slug, kind, nom, prices, autres, meta)
    for slug, nom, rx, q, intro, conseil in MARQUES + PRODUITS:
        r = re.compile(rx, re.I)
        kind = "marque" if (slug, nom, rx, q, intro, conseil) in MARQUES else "produit"
        def matches(name,cat):
            name = name.replace("’","'")
            if not r.search(name): return False
            if kind == "marque":
                if slug in ("shark","samsung","sony","garmin","ninja","dyson","anker","philips","nespresso","keurig","oral-b"):
                    return bool(r.search(name.strip()[:20])) and cat != "jouets"
                return True
            if slug == "animaux": return cat == "animaux"
            if slug == "outils": return cat in ("maison","plein-air","tech") and not re.search(r'toy|makeup|nail drill|dentist',name,re.I)
            if slug == "aspirateurs": return cat in ("maison","plein-air") and not re.search(r'sealer|insulated|storage|thermos|bottle|vacuum bags|mug|tumbler|flask|replacement|food saver|trimmer',name,re.I)
            if slug == "tele-et-son": return cat == "tech" and not re.search(r'mount|stand|remote control|cable|adapter',name,re.I)
            if slug in ("tuques-mitaines","bottes","manteaux-vestes","chandails-cotons-ouates","pantoufles","jeans","sacs-a-main"): return cat in ("homme","femme","enfants","plein-air")
            if slug in ("soins-peau","parfums","maquillage"): return cat=="beaute"
            if slug in ("cuisine","friteuses-a-air","machines-a-cafe"): return cat=="maison"
            if slug == "montres-intelligentes": return cat=="tech" and not re.search(r'protector|strap|replacement|band for|charger|chronograph',name,re.I)
            return True
        P = tri([x for x in scan if matches(x["title"],x.get("cat"))])[:48]
        vus = {x["asin"] for x in P}
        A = b.order([d for d in deals if matches(f'{d.get("brand", "")} {d.get("name", "")}',d.get("cat")) and d.get("asin") not in vus])[:24]
        sujets.append((slug, kind, nom, P, A, {"q": q, "intro": intro, "conseil": conseil}))
    for slug, nom, title, h1, intro, cats in SAISONS:
        P = tri([x for x in scan if not cats or x.get("cat") in cats])[:60]
        sujets.append((slug, "saison", nom, P, [], {"title": title.format(an=an), "h1": h1.format(an=an), "intro": intro}))

    def lien(s): return f"/rabais/{s}/"
    total = {s[0]: len(s[3]) + len(s[4]) for s in sujets}
    indexables = []

    def stats(P):
        if not P: return None
        eco = max((b._eco(x) for x in P), default=0)
        return {"n": len(P), "pct": max((x.get("pct") or 0) for x in P), "eco": eco, "bas": min(x["price"] for x in P)}

    def faq_for(kind, nom, st, an):
        lab = nom if kind != "produit" else f"les {nom}"
        F = []
        if st:
            F.append((f"Y a-t-il des rabais sur {lab} en ce moment?",
                      f"Oui. En date du {b.TODAY}, on a {st['n']} produit{'s' if st['n'] > 1 else ''} avec un prix vérifié, avec des rabais allant jusqu'à {st['pct']} %"
                      + (f" et une économie qui atteint {b._eco_txt(st['eco'])}." if st["eco"] >= 1 else ".")
                      + " Les prix changent souvent : vérifie toujours le prix final sur Amazon.ca."))
        else:
            F.append((f"Y a-t-il des rabais sur {lab} en ce moment?",
                      f"Les rabais changent plusieurs fois par jour. Si aucun prix vérifié n'apparaît sur cette page, utilise les liens « Voir tous les rabais » : ils ouvrent les offres en cours sur Amazon.ca."))
        F.append(("Comment vous vérifiez les prix?",
                  "On lit le prix de chaque deal sur un outil de suivi des prix d'Amazon et on affiche la date de vérification sur chaque carte. Après 72 heures sans nouvelle vérification, le prix disparaît du site."))
        F.append(("Est-ce que je paie plus cher en passant par Rabais Flash QC?",
                  "Non. Tu paies exactement le prix d'Amazon.ca. Si tu achètes après avoir cliqué un de nos liens, Amazon nous verse une petite commission, sans frais pour toi."))
        return F

    out_dir = b.OUT / "rabais"
    for slug, kind, nom, P, A, m in sujets:
        st = stats(P)
        n = total[slug]
        url = f"{b.DOMAIN}/rabais/{slug}/"
        if kind == "saison":
            title, h1, intro_long = m["title"], m["h1"], m["intro"]
            desc = (f"{len(P)} rabais avec prix vérifié" + (f", jusqu'à -{st['pct']} %" if st else "") + f". {nom} : on trie les deals d'Amazon.ca pour le Québec, mis à jour chaque jour.") if P else intro_long
        else:
            lab = nom if kind == "marque" else nom[0].upper() + nom[1:]
            title = (f"Rabais {nom} : {st['n']} deals vérifiés ({mois})" if st and st["n"] >= 3 else f"Rabais {nom} sur Amazon.ca ({mois})")
            h1 = f"{lab} en rabais" if kind == "produit" else f"Rabais {nom} du moment"
            intro_long = m["intro"]
            desc = (f"{lab} en rabais sur Amazon.ca : {st['n']} prix vérifiés, jusqu'à -{st['pct']} %. Trié pour le Québec, mis à jour chaque jour." if st
                    else f"{lab} en rabais sur Amazon.ca, triés pour le Québec et mis à jour chaque jour. Vrais prix, marques connues.")
        desc = desc[:155]

        body = f'<p class="small"><a href="/">Accueil</a> › <a href="/rabais/">Rabais par marque et par produit</a> › {b.e(nom)}</p>'
        body += f'<p>{b.e(intro_long)}</p>'
        if st:
            body += (f'<p class="note">📊 <b>{st["n"]}</b> prix vérifié{"s" if st["n"] > 1 else ""} · jusqu\'à <b>-{st["pct"]} %</b>'
                     + (f' · plus grosse économie : <b>{b._eco_txt(st["eco"])}</b>' if st["eco"] >= 1 else "")
                     + f' · à partir de <b>{b._money(st["bas"])}</b></p>')
        if P:
            body += (f'<section class="topbox" aria-label="Rabais avec prix vérifié"><h2>⚡ {b.e(nom)} : les rabais avec prix vérifié</h2>'
                     '<p class="topsub">Triés du meilleur au moins bon : gros %, économie en dollars et fraîcheur du prix.</p>'
                     f'<ul class="deals">{"".join(b.rfd_card(x) for x in P)}</ul></section>')
        if A:
            body += (f'<h2>Encore plus de {b.e(nom)} à surveiller</h2><p class="topsub">Le prix de ces produits change souvent : clique pour voir le prix actuel sur Amazon.ca.</p>'
                     f'<ul class="deals">{"".join(b.deal_html(d) for d in A)}</ul>')
        if kind != "saison":
            q = m["q"]
            body += (f'<h2>🔥 Voir tous les rabais {b.e(nom)} sur Amazon.ca</h2><p class="more">'
                     f'<a href="{b.e(b._az(q))}" target="_blank" rel="sponsored nofollow noopener">Tous les deals {b.e(nom)} en cours</a>'
                     f'<a href="{b.e(b.sp(q))}" target="_blank" rel="sponsored nofollow noopener">{b.e(nom)} livrés avec Prime</a>'
                     f'<a href="{b.e(b.sp(q, 50))}" target="_blank" rel="sponsored nofollow noopener">{b.e(nom)} sous 50 $</a></p>')
            body += ('<h2>Nos conseils avant d\'acheter</h2><ul>'
                     f'<li>{b.e(m["conseil"])}</li>'
                     '<li>Le rabais affiché sur Amazon peut changer à tout moment : si un deal te tente, ne le laisse pas traîner dans ton panier.</li>'
                     '<li>Regarde qui est le vendeur (Amazon, la marque ou un vendeur tiers) et la politique de retour.</li></ul>')
        else:
            body += ('<h2>🔥 Voir directement sur Amazon.ca</h2><p class="more">'
                     f'<a href="https://www.amazon.ca/-/fr/deals?tag={b.TAG}" target="_blank" rel="sponsored nofollow noopener">Toutes les offres du jour d\'Amazon.ca</a>'
                     f'<a href="{b.e(b.sp("cadeau", 25))}" target="_blank" rel="sponsored nofollow noopener">Cadeaux sous 25 $ avec Prime</a>'
                     f'<a href="{b.e(b.sp("cadeau", 50, 25))}" target="_blank" rel="sponsored nofollow noopener">Cadeaux de 25 $ à 50 $</a></p>')
        F = faq_for(kind, nom, st, an)
        body += '<h2>Questions fréquentes</h2>' + "".join(f"<h3>{b.e(qq)}</h3><p>{b.e(rr)}</p>" for qq, rr in F)
        # maillage interne : même famille d'abord, puis les saisons et les guides
        soeurs = [s for s in sujets if s[1] == kind and s[0] != slug and total[s[0]] >= SEUIL_INDEX][:12]
        body += (f'<h2>À voir aussi</h2><p class="more">' + "".join(f'<a href="{lien(s[0])}">{b.e(s[2] if s[1] != "produit" else s[2][0].upper() + s[2][1:])}</a>' for s in soeurs)
                 + "".join(f'<a href="{lien(s[0])}">{b.e(s[2])}</a>' for s in sujets if s[1] == "saison" and s[0] != slug)
                 + '<a href="/rabais/">Toutes les marques et tous les produits</a><a href="/idees-cadeaux/">Idées cadeaux</a><a href="/recherche/">🔎 Chercher un rabais</a></p>')

        html = b.page(f"rabais/{slug}", title, h1, desc, [], extra=body)
        html = html.replace('<ul class="deals"><li class="empty">On est en train de dénicher les prochains deals pour cette section. Reviens bientôt!</li></ul>', "")
        for x in P:
            if not x.get("img_url"): continue
            # La vignette est un lien affilié distinct du portrait éditorial.
            tile = (f'<a class="qc-feature" href="https://www.amazon.ca/dp/{b.e(x["asin"])}?tag={b.TAG}" target="_blank" rel="sponsored nofollow noopener">'
                    f'<img alt="{b.e(x["title"][:100])}" src="{b.e(x["img_url"])}" width="104" height="104" onerror="this.parentElement.hidden=true">'
                    f'<span>−{int(x["pct"])} % · Amazon ↗</span></a>')
            html = html.replace("</header>",tile+"</header>",1)
            break
        html = re.sub(r'<li class="deal" data-asin="([A-Z0-9]+)"',r'<li class="deal" id="\1" data-asin="\1"',html)
        ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": h1, "description": desc, "url": url, "inLanguage": "fr-CA",
               "dateModified": str(b.NOW.date()),
               "mainEntity": {"@type": "ItemList", "numberOfItems": len(P) + len(A),
                              "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": x["title"][:110], "url": f"{url}#{x['asin']}"} for i, x in enumerate(P[:30])]}},
              {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": qq, "acceptedAnswer": {"@type": "Answer", "text": rr}} for qq, rr in F]},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": "Accueil", "item": b.DOMAIN + "/"},
                  {"@type": "ListItem", "position": 2, "name": "Rabais par marque et par produit", "item": b.DOMAIN + "/rabais/"},
                  {"@type": "ListItem", "position": 3, "name": nom, "item": url}]}]
        extra_head = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in ld)
        if n < SEUIL_INDEX and kind != "saison":
            extra_head = '<meta name="robots" content="noindex,follow">' + extra_head
        else:
            indexables.append(f"rabais/{slug}")
        b.write(f"rabais/{slug}", html.replace("</head>", extra_head + "</head>", 1))

    # carrefour /rabais/
    def grille(kind):
        L = sorted([s for s in sujets if s[1] == kind and total[s[0]] >= SEUIL_INDEX], key=lambda s: -len(s[3]))
        return "".join(f'<a href="{lien(s[0])}"><b>{b.e(s[2] if kind != "produit" else s[2][0].upper() + s[2][1:])}</b>'
                       f'<small>{(str(len(s[3])) + " prix vérifiés") if s[3] else "Voir les rabais"}</small></a>' for s in L)
    css = ('<style>.rbx{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:10px 0 20px}@media (min-width:700px){.rbx{grid-template-columns:repeat(4,1fr)}}'
           '.rbx a{display:flex;flex-direction:column;gap:2px;padding:12px;border-radius:14px;text-decoration:none;color:#2A0508;background:#FFF8E1;border:2px solid #FFC21A}'
           '.rbx b{font-size:17px}.rbx small{color:#5C5C5C;font-size:14px}</style>')
    hub = (css + '<p>Choisis une marque ou un type de produit : chaque page regroupe les rabais d\'Amazon.ca qui passent notre tri, avec le prix vérifié et la date de vérification.</p>'
           '<h2>Les aubaines de la semaine</h2><div class="rbx">' + grille("saison") + '</div>'
           '<h2>🏷️ Par marque</h2><div class="rbx">' + grille("marque") + '</div>'
           '<h2>🛍️ Par produit</h2><div class="rbx">' + grille("produit") + '</div>')
    hub_html = b.simple("rabais", f"Rabais Amazon.ca par marque et par produit ({mois}) | Rabais Flash QC", "Rabais par marque et par produit", hub)
    hub_html = hub_html.replace('<meta name="description" content="">',
                                f'<meta name="description" content="{b.e("LEGO, Levi’s, Columbia, Dyson, friteuses à air, bottes, écouteurs : tous les rabais Amazon.ca triés par marque et par produit, mis à jour chaque jour.")}">')
    b.write("rabais", hub_html)
    return ["rabais"] + indexables


def liens_accueil(b):
    """Bloc de maillage pour l'accueil : marques et produits les plus fournis."""
    return ('<h2>🏷️ Rabais par marque et par produit</h2><p class="more">'
            + "".join(f'<a href="/rabais/{s}/">{b.e(n)}</a>' for s, n, *_ in MARQUES[:12])
            + "".join(f'<a href="/rabais/{s}/">{b.e(n[0].upper() + n[1:])}</a>' for s, n, *_ in PRODUITS[:8])
            + '<a href="/sport/">Sport et remise en forme</a><a href="/rabais/">Tout voir →</a></p>')
