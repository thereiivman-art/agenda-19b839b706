"""Classements des sports de combat, pour classements.py : UFC, champions PFL, ONE et boxe.

- UFC : classement officiel (jury de médias), repris par Wikipédia avec les pays et les bilans.
  Celui d'ESPN est figé en 2021.
- PFL et ONE : champions en titre, chez Wikipédia (aucun classement gratuit trouvé).
- Boxe : champions WBA, WBC, IBF et WBO, chez openboxing.org (hommes) et Wikipédia (femmes).

Une page dont la mise en forme a changé lève une erreur : l'ancien classement reste en place.
"""
import re
import urllib.parse
from datetime import datetime

import maj

WIKIPEDIA = "https://en.wikipedia.org/w/api.php?"
OPENBOXING = "https://openboxing.org/api/reigns/all/index.json"
PREMIERS = 5  # combattants gardés par catégorie de l'UFC, en plus du champion
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")

MMA = {"heavyweight": "Poids lourds", "light heavyweight": "Mi-lourds", "middleweight": "Poids moyens",
       "welterweight": "Mi-moyens", "lightweight": "Poids légers", "featherweight": "Poids plumes",
       "bantamweight": "Poids coqs", "flyweight": "Poids mouches", "strawweight": "Poids pailles",
       "atomweight": "Poids atomes"}
DISCIPLINES = {"mixed martial arts": "MMA", "kickboxing": "Kickboxing", "muay thai": "Muay-thaï",
               "submission grappling": "Grappling"}
# De la plus lourde à la plus légère ; les deux dernières n'existent pas dans toutes les fédérations.
BOXE = {"heavyweight": "Poids lourds", "bridgerweight": "Poids bridger", "cruiserweight": "Lourds-légers",
        "light heavyweight": "Mi-lourds", "super middleweight": "Super-moyens", "middleweight": "Poids moyens",
        "super welterweight": "Super-welters", "welterweight": "Poids welters",
        "super lightweight": "Super-légers", "lightweight": "Poids légers",
        "super featherweight": "Super-plumes", "featherweight": "Poids plumes",
        "super bantamweight": "Super-coqs", "bantamweight": "Poids coqs",
        "super flyweight": "Super-mouches", "flyweight": "Poids mouches",
        "light flyweight": "Mi-mouches", "minimumweight": "Poids pailles",
        "light minimumweight": "Poids atomes"}

# Code ou nom de pays de Wikipédia : code à deux lettres, comme les fichiers de drapeaux/.
PAYS = {
    "ALB": "AL", "ALG": "DZ", "ARG": "AR", "ARM": "AM", "AUS": "AU", "AUT": "AT", "AZE": "AZ", "BAN": "BD",
    "BEL": "BE", "BHR": "BH", "BIH": "BA", "BLR": "BY", "BRA": "BR", "BUL": "BG", "CAN": "CA", "CHI": "CL",
    "CHN": "CN", "CMR": "CM", "COL": "CO", "CPV": "CV", "CRO": "HR", "CUB": "CU", "CZE": "CZ", "DEN": "DK",
    "DOM": "DO", "DRC": "CD", "ECU": "EC", "EGY": "EG", "ESP": "ES", "EST": "EE", "FIN": "FI", "FRA": "FR",
    "GBR": "GB", "GEO": "GE", "GER": "DE", "Guam": "GU", "HUN": "HU", "INA": "ID", "IND": "IN", "IRE": "IE",
    "IRL": "IE", "IRN": "IR", "IRQ": "IQ", "ITA": "IT", "Ireland": "IE", "JAM": "JM", "JAP": "JP", "JOR": "JO",
    "JPN": "JP", "Japan": "JP", "KAZ": "KZ", "KGZ": "KG", "KOR": "KR", "LBN": "LB", "LIT": "LT", "LTU": "LT", "MAR": "MA",
    "MAS": "MY", "MDA": "MD", "MEX": "MX", "MGL": "MN", "MMR": "MM", "MNG": "MN", "Myanmar": "MM", "NED": "NL",
    "NEP": "NP", "NGA": "NG", "NGR": "NG", "NLD": "NL", "NOR": "NO", "NZL": "NZ", "Netherlands": "NL",
    "New Zealand": "NZ", "Nigeria": "NG", "PAN": "PA", "PER": "PE", "PHI": "PH", "PHL": "PH", "POL": "PL",
    "POR": "PT", "PRT": "PT", "PUR": "PR", "ROU": "RO", "RSA": "ZA", "RUS": "RU", "SER": "RS", "SRB": "RS",
    "SUI": "CH", "SUR": "SR", "SVK": "SK", "SWE": "SE", "SYR": "SY", "THA": "TH", "TJK": "TJ", "TUN": "TN",
    "TUR": "TR", "UAE": "AE", "UGA": "UG", "UKR": "UA", "URU": "UY", "USA": "US", "UZB": "UZ",
    "Uzbekistan": "UZ", "VEN": "VE", "VIE": "VN", "ZAF": "ZA", "ZWE": "ZW",
    "ENG": "GB", "SCO": "GB", "WAL": "GB", "NIR": "GB",  # drapeaux/ n'a pas ceux des nations britanniques
}


def page(titre):
    """Texte source d'une page de Wikipédia."""
    return maj.lire(WIKIPEDIA + urllib.parse.urlencode(
        {"action": "parse", "prop": "wikitext", "format": "json", "formatversion": 2, "redirects": 1,
         "page": titre}))["parse"]["wikitext"]


def jour(texte):
    """« 2026-11-14 » ou « November 14, 2026 » (ou « Nov 14, 2026 ») en français."""
    texte = texte.strip()
    d = (datetime.strptime(texte, "%Y-%m-%d") if texte[:4].isdigit()
         else datetime.strptime(re.sub(r"^([A-Z][a-z]{2})[a-z]*\.?", r"\1", texte), "%b %d, %Y"))
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def sans_notes(texte):
    return re.sub(r"<ref[^>/]*/>|<ref.*?</ref>", "", texte, flags=re.S)


def cellules(ligne):
    """Cellules d'une ligne de tableau (une par ligne de texte), sans leurs attributs."""
    return [re.sub(r"^[|!]\s*(?:\w+=(?:\"[^\"]*\"|[^\s|\"]+)\s*)+\|(?!\|)|^[|!]", "", c).strip()
            for c in ligne.split("\n") if re.match(r"[|!](?![-}])", c)]


def texte(cellule):
    """Texte affiché d'une cellule, jusqu'au premier retour à la ligne."""
    cellule = re.sub(r"\{\{flagicon\|[^}]*\}\}|\{\{nowrap\|", "", cellule)
    cellule = re.split(r"<br\s*/?>|\{\{small", cellule)[0]
    cellule = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", cellule)
    return re.sub(r"\{\{.*?\}\}|<[^>]*>|'{2,}|\}\}", "", cellule).replace("&nbsp;", " ").strip()


def pays(cellule):
    code = re.search(r"\{\{flagicon\|([^}|]*)", cellule)
    return PAYS.get(code[1].strip()) if code else None


def ligne(nom, valeurs=(), rang="", detail="", drapeau=None):
    resultat = {"rang": rang, "nom": nom, "valeurs": list(valeurs)}
    if detail:
        resultat["detail"] = detail
    if drapeau:
        resultat["pays"] = drapeau
    return resultat


def champion(categorie, nom, depuis, drapeau=None):
    return ligne(nom, detail=f"{categorie} · depuis le {jour(depuis)}", drapeau=drapeau)


def vacant(categorie):
    return ligne("Titre vacant", detail=categorie)


def titres(groupes):
    """Table des champions, d'après {nom du groupe: lignes}."""
    return {"saison": "Champions en titre", "colonnes": [], "paliers": [],
            "groupes": [{"nom": nom, "lignes": lignes} for nom, lignes in groupes.items() if lignes]}


# ---------- MMA ----------

def table_ufc(source):
    """Champion et premiers de chaque catégorie.

    La page donne le classement calculé avec Meta, puis celui du jury : le dernier lu l'emporte,
    et l'autre prendra le relais si celui du jury disparaît.
    """
    categories, sorties = {}, []
    for section in re.split(r"\n(?===)", sans_notes(source)):
        titre = re.match(r"={3}\s*(Women's )?([\w ]+?)\s*={3}", section)
        if not titre or titre[2].lower() not in MMA:
            continue
        lignes = []
        for bloc in section.split("\n|-")[1:]:
            c = cellules(bloc.split("\n|}")[0])
            if len(c) < 4 or not pays(c[1]) and "flagicon" not in c[1]:
                continue
            place, bilan = re.sub(r"\{\{Tooltip\|(\w+)\|.*?\}\}", r"\1", c[0]), re.match(r"[\d–-]+", texte(c[3]))
            if place.isdigit() or re.match(r"\d+ \(T\)", place):
                rang, detail = int(place.split()[0]), ""
                if rang > PREMIERS:
                    continue
            else:
                rang = "C"
                detail = ("Championne" if titre[1] else "Champion") + (" par intérim" if place != "C" else "")
            lignes.append(ligne(texte(c[2]), [bilan[0].replace("-", "–") if bilan else ""], rang, detail, pays(c[1])))
        if len(lignes) < PREMIERS:
            raise ValueError(f"UFC : {titre[0]} illisible")
        nom = MMA[titre[2].lower()] + (" femmes" if titre[1] else "")
        categories[nom] = lignes
        sortie = re.search(r"Rankings released on (\w+ \d+, \d+)", section)
        if sortie:
            sorties.append(datetime.strptime(sortie[1], "%B %d, %Y"))
    if len(categories) < 8 or not sorties:
        raise ValueError(f"UFC : {len(categories)} catégories lues")
    return {"saison": f"Classement du {jour(max(sorties).strftime('%Y-%m-%d'))}", "colonnes": ["V–D"], "paliers": [],
            "groupes": [{"nom": nom, "lignes": lignes} for nom, lignes in categories.items()]}


def table_pfl(source):
    """Champions PFL, dans la liste par catégorie des champions de toutes les organisations."""
    groupes, genre, categorie = {"Hommes": [], "Femmes": []}, "Hommes", ""
    for bloc in re.split(r"\n\|-|\n(?===)", sans_notes(source)):
        titre = re.match(r"(={2,3})\s*([\w ]+?)\s*(?:\(.*\))?\s*={2,3}", bloc)
        if titre:
            genre = {"Men": "Hommes", "Women": "Femmes"}.get(titre[2], genre)
            categorie = titre[2].lower()
        c = cellules(bloc.split("\n|}")[0])
        i = next((i for i, cellule in enumerate(c) if re.search(r"\|PFL\]\]", cellule)), 0)
        if i:
            drapeau = next((pays(cellule) for cellule in c[:i] if "flagicon" in cellule), None)
            groupes[genre].append(vacant(MMA[categorie]) if "vacant" in c[i - 1].lower()
                                  else champion(MMA[categorie], texte(c[i - 1]), texte(c[i + 1]), drapeau))
    if len(groupes["Hommes"]) < 4:
        raise ValueError("champions PFL illisibles")
    return titres(groupes)


def table_one(source):
    """Champions ONE de chaque discipline."""
    groupes = {}
    for genre, tableau in re.findall(r"\n\|\+ (Men|Women)\n(.*?)\n\|\}", sans_notes(source), flags=re.S):
        discipline, tenant, reste = "", "", 0
        for bloc in tableau.split("\n|-")[1:]:
            c = cellules(bloc)
            if len(c) == 1:
                discipline = DISCIPLINES[c[0].lower()] + (" femmes" if genre == "Women" else "")
                continue
            if not reste:  # un champion de deux catégories (ou une suite de titres vacants) n'est écrit qu'une fois
                tenant = c.pop(1)
                portee = re.search(r"\n\|\s*rowspan=\"?(\d+)", bloc)
                reste = int(portee[1]) if portee else 1
            reste -= 1
            categorie = MMA[texte(c[0]).lower()]
            groupes.setdefault(discipline, []).append(
                vacant(categorie) if "vacant" in tenant.lower()
                else champion(categorie, texte(tenant), texte(c[1]), pays(tenant)))
    if len(groupes.get("MMA", [])) < 4:
        raise ValueError("champions ONE illisibles")
    return titres(groupes)


# ---------- Boxe ----------

FEDERATIONS = ("wba", "wbc", "ibf", "wbo")


def champions_boxe(regnes):
    """{fédération: lignes}. La WBA a parfois deux champions : le « super » passe avant le « regular »."""
    en_titre = {}
    for r in regnes:
        if r["period"]["current"] and r["champion"]:
            nom = r["champion"]["name"]
            en_titre[(r["title"]["org"]["name"]["abbreviation"], r["title"]["weight"]["class"].lower())] = (
                f"{nom['first']} {nom['last']}", r["period"]["begins"])
    resultat = {}
    for federation in FEDERATIONS:
        codes = ("WBAS", "WBA", "WBAR") if federation == "wba" else (federation.upper(),)
        lignes, tenus = [], 0
        for categorie, nom in BOXE.items():
            tenant = next((en_titre[(code, categorie)] for code in codes if (code, categorie) in en_titre), None)
            if tenant:
                lignes.append(champion(nom, *tenant))
                tenus += 1
            elif categorie not in ("bridgerweight", "light minimumweight"):
                lignes.append(vacant(nom))
        if tenus < 8:
            raise ValueError(f"boxe : {tenus} champions {federation.upper()}")
        resultat[federation] = lignes
    return resultat


def championnes_boxe(source):
    """{fédération: lignes}. Colonnes de la page : WBA, WBC, IBF, WBO, puis The Ring."""
    resultat = {federation: [] for federation in FEDERATIONS}
    for section in re.split(r"\n(?===)", sans_notes(source)):
        titre = re.match(r"==\s*([\w ]+)", section)
        categorie = BOXE.get(titre[1].strip().lower()) if titre else None
        if not categorie:
            continue
        # Une deuxième ligne de tableau donne les titres secondaires (intérim, « regular »).
        for federation, c in zip(FEDERATIONS, cellules(section.split("\n|-")[0].split("{{end}}")[0])):
            depuis = re.findall(r"[A-Z][a-z]{2,}\.? \d{1,2}, \d{4}", c)
            if depuis:
                resultat[federation].append(champion(categorie, texte(c), depuis[-1]))
            elif "vacant" in c.lower():
                resultat[federation].append(vacant(categorie))
    if not all(len(lignes) >= 8 for lignes in resultat.values()):
        raise ValueError("championnes de boxe illisibles")
    return resultat


def ufc():
    return {"ufc": table_ufc(page("UFC rankings"))}


def pfl():
    return {"pfl": table_pfl(page("List of current mixed martial arts champions"))}


def one():
    return {"one": table_one(page("List of ONE Championship champions"))}


def boxe():
    hommes = champions_boxe(maj.lire(OPENBOXING))
    femmes = championnes_boxe(page("List of current female world boxing champions"))
    return {federation: titres({"Hommes": hommes[federation], "Femmes": femmes[federation]})
            for federation in FEDERATIONS}
