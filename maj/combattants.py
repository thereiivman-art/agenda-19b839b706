#!/usr/bin/env python3
"""Met à jour combattants.json : taille, bilan, combats et titres des combattants de MMA et de boxe. Sans IA.

Qui : les noms des classements (classements.json) et ceux des affiches d'events.json.
Source : la page Wikipédia de chacun ; à défaut, sa fiche ESPN (MMA seulement).
Une page n'est relue qu'après un combat du calendrier, sinon une fois par mois.

En MMA les affiches ne donnent que le nom de famille : ESPN dit de qui il s'agit. L'appli lit la
correspondance dans classements.json (« combattants » : {sport: {nom de l'affiche: nom complet}}), et ne
charge combattants.json qu'à l'ouverture d'une fiche.

Usage : python3 maj/combattants.py [--essai] [--tout]   (après maj/classements.py ; --tout : sans la limite PAGES)
"""
import gzip
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from html.parser import HTMLParser

import classements
import combat
import maj

FICHIER = maj.RACINE / "combattants.json"
PAGES = 12     # pages lues au plus à chaque passage
RELIRE = 30    # jours entre deux lectures, sans combat au calendrier
COMBATS = 40   # combats gardés, les plus récents
TABLES = {"mma": ("ufc", "pfl", "one"), "boxe": ("wba", "wbc", "ibf", "wbo")}
VIDES = {"script", "style"}


# Nationalités des joueurs de LoL, pour effectifs.py : nom anglais → code des drapeaux.
PAYS_NOMS = {"South Korea": "KR", "China": "CN", "Taiwan": "TW", "Japan": "JP", "Vietnam": "VN", "France": "FR", "Germany": "DE", "Spain": "ES", "Italy": "IT",
             "Belgium": "BE", "Netherlands": "NL", "Denmark": "DK", "Sweden": "SE", "Norway": "NO", "Finland": "FI", "Poland": "PL", "Czech Republic": "CZ",
             "Slovakia": "SK", "Slovenia": "SI", "Croatia": "HR", "Serbia": "RS", "Greece": "GR", "Turkey": "TR", "Portugal": "PT", "Romania": "RO",
             "Bulgaria": "BG", "Lithuania": "LT", "Latvia": "LV", "Estonia": "EE", "Ukraine": "UA", "Russia": "RU", "United Kingdom": "GB", "England": "GB",
             "Ireland": "IE", "Austria": "AT", "Switzerland": "CH", "Hungary": "HU", "Kosovo": "XK", "United States": "US", "Canada": "CA", "Mexico": "MX",
             "Brazil": "BR", "Argentina": "AR", "Chile": "CL", "Colombia": "CO", "Peru": "PE", "Australia": "AU", "New Zealand": "NZ", "Hong Kong": "HK",
             "Bosnia and Herzegovina": "BA", "Israel": "IL", "Iceland": "IS", "Malaysia": "MY", "Singapore": "SG", "Philippines": "PH"}


# ---------- Page de Wikipédia ----------

class Page(HTMLParser):
    """Tableaux d'une page : [{titre: rubrique, lignes: [[(balise, texte)]]}], et la date de naissance."""
    def __init__(self, source):
        super().__init__()
        self.tableaux, self.pile, self.rubrique, self.naissance = [], [], "", ""
        self.titre = self.muet = None  # rubrique en cours de lecture ; balise dont on ignore le contenu
        self.cache = 0
        self.feed(source)

    def ajoute(self, texte):
        if self.titre is not None:
            self.titre += texte
        elif self.pile and self.pile[-1]["cellule"] is not None:
            self.pile[-1]["cellule"][1] += texte

    def handle_starttag(self, balise, attributs):
        classe = dict(attributs).get("class") or ""
        if self.muet:
            self.cache += balise == self.muet
            return
        if balise in VIDES or (balise == "sup" and "reference" in classe):
            self.muet, self.cache = balise, 1
        elif balise in ("h2", "h3", "h4"):
            self.titre = ""
        elif balise == "table":
            self.pile.append({"titre": self.rubrique, "classe": classe, "lignes": [], "cellule": None})
        elif balise in ("br", "li"):
            self.ajoute("\n")
        elif self.pile and balise == "tr":
            self.pile[-1]["lignes"].append([])
            self.pile[-1]["cellule"] = None
        elif self.pile and balise in ("td", "th") and self.pile[-1]["lignes"]:
            hauteur = dict(attributs).get("rowspan") or "1"
            self.pile[-1]["cellule"] = [balise, "", int(hauteur) if hauteur.isdigit() else 1]
            self.pile[-1]["lignes"][-1].append(self.pile[-1]["cellule"])

    def handle_endtag(self, balise):
        if self.muet:
            self.cache -= balise == self.muet
            if not self.cache:
                self.muet = None
        elif balise in ("h2", "h3", "h4") and self.titre is not None:
            self.rubrique, self.titre = self.titre.strip(), None
        elif balise == "table" and self.pile:
            tableau = self.pile.pop()
            self.tableaux.append({"titre": tableau["titre"], "classe": tableau["classe"],
                                  "lignes": etale([[(b, propre(t), h) for b, t, h in l] for l in tableau["lignes"] if l])})
        elif balise in ("td", "th") and self.pile:
            self.pile[-1]["cellule"] = None

    def handle_data(self, texte):
        if not self.muet:
            self.ajoute(texte.replace("\n", " "))


def etale(lignes):
    """Répète une cellule sur toutes les lignes qu'elle couvre (rowspan) : plusieurs combats le même soir."""
    suites, resultat = {}, []  # {colonne: (cellule, lignes restantes)}
    for ligne in lignes:
        pleine, reste = [], list(ligne)
        while reste or len(pleine) in suites:
            if len(pleine) in suites:
                cellule, encore = suites.pop(len(pleine))
            else:
                b, t, h = reste.pop(0)
                cellule, encore = (b, t), h
            if encore > 1:
                suites[len(pleine)] = (cellule, encore - 1)
            pleine.append(cellule)
            if len(pleine) > 60:
                break
        resultat.append(pleine)
    return resultat


def propre(texte):
    lignes = (re.sub(r"\[[^\]]{1,4}\]", "", re.sub(r"[ \xa0\u202f\t]+", " ", l)).strip() for l in texte.split("\n"))
    return "\n".join(l for l in lignes if l)


def jour(texte):
    """« 23 May 2026 », « May 23, 2026 » ou « 2026-05-23 » : date ISO, ou "" si illisible."""
    texte = re.sub(r"\b([A-Z][a-z]{2})[a-z]*\.?", r"\1", texte.split("\n")[0].strip())
    for forme in ("%d %b %Y", "%b %d, %Y", "%b %d %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texte, forme).date().isoformat()
        except ValueError:
            pass
    return ""


DECISIONS = {"unanimous": "décision unanime", "split": "décision partagée", "majority": "décision majoritaire"}
METHODES = {"KO": "KO", "TKO": "KO technique", "RTD": "abandon", "UD": "décision unanime", "SD": "décision partagée",
            "MD": "décision majoritaire", "PTS": "décision", "TD": "décision technique", "DQ": "disqualification",
            "NC": "sans décision", "KO/TKO": "KO"}


def methode(texte):
    texte = texte.replace("\n", " ")
    if texte.upper() in METHODES:
        return METHODES[texte.upper()]
    bas = texte.lower()
    if "submission" in bas or bas.startswith("sub"):
        return "soumission"
    if "technical decision" in bas:
        return "décision technique"
    if "decision" in bas:
        return next((fr for en, fr in DECISIONS.items() if en in bas), "décision")
    if "disqual" in bas or bas.startswith("dq"):
        return "disqualification"
    if "no contest" in bas or bas.startswith("nc"):
        return "sans décision"
    if "tko" in bas:
        return "KO technique"
    if "ko" in bas.split(" ")[0] or "knockout" in bas:
        return "KO"
    if "corner" in bas or "retire" in bas:
        return "abandon"
    return "décision" if "draw" in bas else ""


# ---------- Titres ----------

# Titres secondaires d'une grande fédération (régionaux, jeunes, honorifiques) : pas des titres mondiaux.
SECONDAIRE = (r"(?:international|(?:inter-?)?continental|youth|silver|francophone|oriental|asia\w*|pacific|latino|global|fedelatin|"
              r"mediterranean|european|fedebol|fedecentro|fecarbox|world youth|baltic|usa|u\.s\.|usnbc|united states|americas|diamond|"
              r"franchise|gold|african?|china|australasia\w*|north american|nabf|nabo|naba|caribbean|eurasia|gulf|middle east|balkan|"
              r"intermediate|bridge)\b")
FEDERATION = re.compile(r"\b(WBA|WBC|IBF|WBO)\b(?:\s*\((\w+)\))?(?!\s+(?:female\s+)?" + SECONDAIRE + ")", re.I)
ANCIENS = {"junior middleweight": "super welterweight", "light middleweight": "super welterweight",
           "junior welterweight": "super lightweight", "light welterweight": "super lightweight",
           "junior lightweight": "super featherweight", "junior featherweight": "super bantamweight",
           "junior bantamweight": "super flyweight", "junior flyweight": "light flyweight",
           "strawweight": "minimumweight", "atomweight": "light minimumweight", "mini flyweight": "minimumweight",
           "light heavyweight": "light heavyweight"}
POIDS_BOXE = re.compile(r"\b(" + "|".join(sorted({*combat.BOXE, *ANCIENS}, key=len, reverse=True)) + r")\b")
POIDS_MMA = re.compile(r"\b(" + "|".join(sorted(combat.MMA, key=len, reverse=True)) + r")\b")
ORGANISATION = re.compile(r"\b(UFC|PFL|ONE|Bellator|Strikeforce|PRIDE|WEC|KSW|Rizin|GLORY)\b", re.I)
VERBE = re.compile(r"\b(won|wins|regain(?:ed|s)|captured|retain(?:ed|s)|defend(?:ed|s)|lost|loses|for the|for vacant)\b", re.I)


def titres_boxe(note):
    """[(verbe, titre)] : « Won WBA (Super) and WBC heavyweight titles » donne deux titres gagnés."""
    texte, trouves, verbe = note.replace("-", " ").replace("\n", " "), [], ""
    morceaux = VERBE.split(re.sub(r"inter continental", "intercontinental", texte, flags=re.I))
    for i in range(1, len(morceaux), 2):
        verbe, suite = morceaux[i].lower(), morceaux[i + 1]
        for f in FEDERATION.finditer(suite):
            poids = POIDS_BOXE.search(suite.lower(), f.end())
            if not poids:
                continue
            nom = combat.BOXE[ANCIENS.get(poids[1], poids[1])]
            entre = suite[:f.end()].lower().rsplit(",", 1)[-1] + suite[f.end():poids.start()].lower().split(",")[0].split(" and ")[0]
            detail = " (Regular)" if (f[2] or "").lower() == "regular" else " par intérim" if "interim" in entre else ""
            trouves.append((verbe, f"{f[1].upper()} {bas(nom)}{detail}"))
    return trouves


def titres_mma(note):
    trouves = []
    morceaux = VERBE.split(note.replace("\n", " "))
    for i in range(1, len(morceaux), 2):
        phrase = re.split(r"\.(?:\s|$)", morceaux[i + 1])[0]
        organisation = ORGANISATION.search(phrase)
        if not organisation or not re.search(r"championship|title|tournament", phrase, re.I) or re.search(r"contender|eliminator|qualif", phrase, re.I):
            continue
        poids = POIDS_MMA.search(phrase.lower())
        discipline = next((fr for en, fr in combat.DISCIPLINES.items() if en in phrase.lower() and fr != "MMA"), "")
        nom = {"glory": "GLORY", "one": "ONE", "pride": "PRIDE"}.get(organisation[1].lower(), organisation[1])
        if not poids and "bmf" not in phrase.lower():
            continue
        categorie = "BMF" if "bmf" in phrase.lower() else bas(combat.MMA[poids[1]])
        trouves.append((morceaux[i].lower(), " ".join(m for m in (nom, categorie, discipline.lower(), "par intérim" if "interim" in phrase.lower() else "",
                                                               "(tournoi)" if re.search(r"tournament|grand prix", phrase, re.I) else "") if m)))
    return trouves


def bas(nom):
    return nom[0].lower() + nom[1:]


def reunit(titres):
    """« WBA poids lourds », « IBF poids lourds » : « WBA et IBF poids lourds »."""
    par_poids = {}
    for titre in titres:
        organisation, suite = titre.split(" ", 1)
        par_poids.setdefault(suite, []).append(organisation)
    return ", ".join((" et ".join([", ".join(o[:-1]), o[-1]]) if len(o) > 1 else o[0]) + " " + suite for suite, o in par_poids.items())


def enjeu(note, sport):
    """(titres gagnés ce jour-là, enjeu du combat en quelques mots)."""
    trouves = (titres_boxe if sport == "boxe" else titres_mma)(note)
    groupes = {}
    for verbe, titre in trouves:
        sens = ("gagne" if verbe.startswith(("won", "wins", "regain", "capture")) else "conserve" if verbe.startswith(("retain", "defend"))
                else "perd" if verbe in ("lost", "loses") else "en jeu")
        if titre not in groupes.setdefault(sens, []):
            groupes[sens].append(titre)
    mots = {"gagne": "gagne le titre ", "conserve": "conserve le titre ", "perd": "perd le titre ", "en jeu": "pour le titre "}
    phrases = [mots[s].replace("le titre", "les titres" if len(t) > 1 else "le titre") + reunit(t) for s, t in groupes.items()]
    return groupes.get("gagne", []), " ; ".join(phrases)


# ---------- Fiche ----------

def mesure(texte):
    """Taille ou allonge en centimètres."""
    m = re.search(r"([\d.]+)\s*(cm|m)\b", texte)
    return m and round(float(m[1]) * (1 if m[2] == "cm" else 100)) or None


ISSUES = {"win": "V", "loss": "D", "draw": "N", "nc": "X", "no contest": "X"}


def combats(tableau, sport):
    """Combats d'un tableau de palmarès, le plus récent d'abord : [[jour, adversaire, issue, méthode, round, enjeu, titres, bilan]]."""
    entetes, trouves = None, []
    for ligne in tableau["lignes"]:
        textes = [t.replace("\n", " ") for _, t in ligne]
        noms = [t.lower().rstrip(".") for t in textes]
        if "opponent" in noms and ("result" in noms or "res" in noms):
            entetes = {{"res": "result", "type": "method", "rd": "round", "rd, time": "round", "round, time": "round"}.get(n, n): i for i, n in enumerate(noms)}
            continue
        if not entetes:
            continue
        if len(ligne) == 1 and trouves:  # kickboxing : « Won the ONE … title » sur une ligne à part, sous le combat
            gagnes, texte = enjeu(textes[0], sport)
            trouves[-1][5], trouves[-1][6] = trouves[-1][5] or texte, trouves[-1][6] or gagnes
            continue
        def colonne(nom):
            i = entetes.get(nom)
            return textes[i] if i is not None and i < len(textes) else ""
        quand, issue = jour(colonne("date")), ISSUES.get(colonne("result").lower())
        if not quand or not issue:
            continue
        gagnes, texte = enjeu(colonne("notes"), sport)
        rond = re.match(r"\d+", colonne("round"))
        trouves.append([quand, re.sub(r"\s*\((c|ic)\)$", "", colonne("opponent")), issue, methode(colonne("method")),
                        int(rond[0]) if rond else 0, texte, gagnes if issue == "V" else [], colonne("record")])
    return sorted(trouves, key=lambda c: c[0], reverse=True)


def bilan(liste):
    """[victoires, défaites, nuls, sans décision] : celui de la page, sinon compté."""
    chiffres = re.match(r"(\d+)\s*[–-]\s*(\d+)(?:\s*[–-]\s*(\d+))?(?:\s*\((\d+)\s*NC\))?", liste[0][7]) if liste else None
    return [int(n or 0) for n in chiffres.groups()] if chiffres else [sum(c[2] == i for c in liste) for i in "VDNX"]


LIMITES = {"Poids bridger": 101.6, "Lourds-légers": 90.7, "Mi-lourds": 79.4, "Super-moyens": 76.2, "Poids moyens": 72.6,
           "Super-welters": 69.9, "Poids welters": 66.7, "Super-légers": 63.5, "Poids légers": 61.2, "Super-plumes": 59,
           "Poids plumes": 57.2, "Super-coqs": 55.3, "Poids coqs": 53.5, "Super-mouches": 52.2, "Poids mouches": 50.8,
           "Mi-mouches": 49, "Poids pailles": 47.6, "Poids atomes": 46.3}
GARDES = {"orthodox": "droitier", "southpaw": "gaucher", "switch": "alterne les deux gardes"}


def poids(texte, sport, liste):
    """Boxe : la catégorie du dernier titre disputé depuis deux ans, sinon la plus lourde de la page, et sa limite.
    MMA : le poids donné par la page."""
    if sport == "boxe":
        recents = [c[5].lower() for c in liste if c[5] and int(liste[0][0][:4]) - int(c[0][:4]) <= 2]
        for texte_titre in recents:
            nom = next((n for n in sorted(LIMITES, key=len, reverse=True) if n.lower() in texte_titre), "Poids lourds" if "poids lourds" in texte_titre else "")
            if nom:
                return nom + (f", {str(LIMITES[nom]).replace('.', ',')} kg au plus" if nom in LIMITES else ", plus de 90,7 kg")
        noms = POIDS_BOXE.findall(texte.lower().replace("-", " "))
        if not noms:
            return ""
        nom = combat.BOXE[ANCIENS.get(noms[-1], noms[-1])]
        return nom + (f", {str(LIMITES[nom]).replace('.', ',')} kg au plus" if nom in LIMITES else ", plus de 90,7 kg")
    kilos = re.search(r"([\d.]+)\s*kg", texte)
    return f"{round(float(kilos[1]))} kg" if kilos else ""


def regroupe(titres):
    """Une ligne par année et par catégorie : [["2023", "WBA, WBC et IBF super-coqs"]]."""
    lignes = {}
    for annee, titre in titres:
        lignes.setdefault((annee, titre.split(" ", 1)[1]), []).append(titre)
    return [[annee, reunit(list(dict.fromkeys(t)))] for (annee, _), t in lignes.items()]


DECEDES = {"Abdulmanap Nurmagomedov", "Norifumi Yamamoto"}  # entraîneurs que Wikipédia cite encore


def en_poste(texte, aujourdhui=None):
    """Noms d'une case « Coach » ou « Trainer » encore en place, deux au plus : « A (2019–2025), B (2024–present) » → « B »."""
    annee, gardes, dates = (aujourdhui or date.today()).year, [], False
    for bloc in re.split(r"\n|(?:[,;/]| & | and )(?![^(]*\))", texte):
        nom, _, periode = re.sub(r"\[[^\]]*\]", "", bloc).partition("(")
        nom = re.sub(r"^(Head coach|Coach|Trainer)s?\s*[:–-]\s*", "", nom).strip(" :–-")
        fin = re.findall(r"(?:19|20)\d\d", periode)
        ouverte = not fin or re.search(r"present|current|since|from|[–-]\s*\)?\s*$", periode, re.I) or int(fin[-1]) > annee
        if ouverte and re.fullmatch(r"[^\d)]{4,40}", nom) and " " in nom and nom.lower() not in ("to be announced", "to be determined") and nom not in gardes and nom not in DECEDES:
            if re.search(r"\bcoach\b", nom, re.I):
                continue  # « BJJ coach - … » : un adjoint
            gardes.append(nom)
            dates = dates or bool(fin)
    # Avec des dates, la liste va du plus ancien au plus récent ; sans date, l'entraîneur principal vient en premier.
    return " et ".join(gardes[-2:] if dates else gardes[:2])


def fiche(liste, **champs):
    """Ce que garde combattants.json ; les champs vides sont omis."""
    titres = regroupe([[c[0][:4], t] for c in liste for t in c[6]])
    garde = {**champs, "bilan": bilan(liste), "ko": sum(c[2] == "V" and c[3] in ("KO", "KO technique", "abandon") for c in liste),
             "soumissions": sum(c[2] == "V" and c[3] == "soumission" for c in liste), "titres": titres,
             "combats": [c[:6] if c[5] else c[:5] for c in liste[:COMBATS]]}
    return {k: v for k, v in garde.items() if v}


def lit_page(source, sport):
    """Fiche d'après une page de Wikipédia, ou None si ce n'est pas celle d'un combattant de ce sport."""
    page = Page(source)
    naissance = re.search(r'class="bday"[^>]*>(\d{4}-\d\d-\d\d)', source)
    boite = next((t for t in page.tableaux if "infobox" in t["classe"]), {"lignes": []})
    infos = {l[0][1].lower().replace("(s)", ""): l[1][1] for l in boite["lignes"] if len(l) == 2}
    listes = []
    for t in page.tableaux:
        titre = t["titre"].lower()
        if re.search(r"amateur|exhibition|grappling|wrestling|sambo|judo|pankration|submission|bare.?knuckle", titre) or (sport == "boxe" and re.search(r"kick|martial|muay", titre)) or \
           (sport == "mma" and "box" in titre and "kick" not in titre):
            continue
        liste = combats(t, sport)
        if liste:
            listes.append(liste)
    if not listes:
        return None
    liste = max(listes, key=lambda l: l[0][0])  # plusieurs disciplines : celle du dernier combat
    surnom = re.split(r"\n|,|;", next((infos[c] for c in ("nickname", "nicknames", "other names") if c in infos), ""))[0].split(" (")[0].strip(' "“”')
    return fiche(liste, surnom=surnom if len(surnom) < 40 else "", ne=naissance[1] if naissance else "", taille=mesure(infos.get("height", "")),
                 allonge=mesure(infos.get("reach", "")), poids=poids(infos.get("weight", "") or infos.get("division", ""), sport, liste),
                 garde=next((fr for en, fr in GARDES.items() if en in infos.get("stance", "").lower()), ""),
                 coach=en_poste(infos.get("trainer", "")))


def telecharge(titre):
    """Page de Wikipédia, "" si elle n'existe pas."""
    adresse = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(titre.replace(" ", "_"))
    time.sleep(1)
    for essai in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(adresse, headers={"User-Agent": "calendar-updater/1.0", "Accept-Encoding": "gzip"}), timeout=15) as r:
                corps = r.read()
                return (gzip.decompress(corps) if r.headers.get("Content-Encoding") == "gzip" else corps).decode("utf-8")
        except urllib.error.HTTPError as erreur:
            if erreur.code == 404:
                return ""
            if essai == 4:
                raise
            attente = erreur.headers.get("Retry-After") or ""
            time.sleep(min(int(attente), 60) + 1 if attente.isdigit() else 20 if erreur.code == 429 else 5)
        except OSError:
            if essai == 4:
                raise
            time.sleep(5)


def wikipedia(nom, sport):
    for titre in (nom, f"{nom} ({'boxer' if sport == 'boxe' else 'fighter'})"):
        source = telecharge(titre)
        trouve = source and lit_page(source, sport)
        if trouve:
            return {**trouve, "page": titre}
    return None


# ---------- ESPN (MMA) ----------

def lit_espn(reponse):
    a, liste = reponse["athlete"], []
    for c in (reponse.get("eventsMap") or {}).values():
        issue = {"W": "V", "L": "D", "D": "N"}.get(c.get("gameResult"), "X")
        if not c.get("opponent") or not c.get("status", {}).get("result"):
            continue
        ligue = ORGANISATION.search(c["name"]) if c.get("titleFight") else None
        texte = f"combat pour un titre {ligue[0]}" if ligue else ""
        liste.append([maj.heure_paris(c["gameDate"][:16] + "Z")[0], c["opponent"]["displayName"], issue, methode(c["status"]["result"]["displayName"]),
                      c["status"].get("period") or 0, texte, [], ""])
    liste = sorted({(c[0], c[1]): c for c in liste}.values(), key=lambda c: c[0], reverse=True)
    if not liste:
        return None
    pouces = lambda t: round(2.54 * sum(float(n) * f for n, f in zip(re.findall(r"[\d.]+", t), (12, 1) if "'" in t else (1,)))) or None
    livres = re.match(r"[\d.]+", a.get("displayWeight", ""))
    resultat = fiche(liste, surnom=a.get("nickname", ""), taille=pouces(a.get("displayHeight", "")), allonge=pouces(a.get("displayReach", "")),
                     ne="-".join(f"{int(n):02}" for n in reversed(a["displayDOB"].split("/"))) if a.get("displayDOB") else "",
                     poids=f"{round(float(livres[0]) * 0.4536)} kg" if livres else "",
                     garde=GARDES.get(a.get("stance", {}).get("text", "").lower(), ""))
    officiel = next((s["displayValue"] for s in a.get("statsSummary", {}).get("statistics", []) if s["name"] == "wins-losses-draws"), "")
    if re.fullmatch(r"\d+-\d+-\d+", officiel):
        resultat["bilan"] = [int(n) for n in officiel.split("-")] + [0]
    return resultat


def espn(nom):
    url = f"{classements.ESPN}common/v3/"
    trouves = maj.lire(f"{url}search?limit=5&type=player&query={urllib.parse.quote(nom)}").get("items", [])
    joueur = next((j for j in trouves if j["sport"] == "mma" and maj.simplifie(j["displayName"]) == maj.simplifie(nom)), None)
    return lit_espn(maj.lire(f"{url}sports/mma/athletes/{joueur['id']}")) if joueur else None


# ---------- Qui ----------

def noms_affiche(e):
    """Les deux noms d'une affiche, comme splitTitle dans index.html."""
    titre = re.sub(r"\s*\([^()]*(\([^()]*\)[^()]*)*\)\s*$", "", re.sub(r" ; .*$", "", re.sub(r"\s*\([^()]*(\([^()]*\)[^()]*)*\)\s*$", "", e["title"])))
    duo = re.split(r" – | vs\. ", titre.split(" — ")[-1])
    return [re.sub(r" \d$", "", n.split(" : ")[-1]) if e["sport"] == "mma" else n for n in duo] if len(duo) == 2 else []


def contient(complet, court):
    return f" {maj.simplifie(court)} " in f" {maj.simplifie(complet)} "


def affiche_espn(e):
    """Noms complets des combattants d'une soirée UFC ou PFL."""
    if e["competition"] not in ("ufc", "pfl"):
        return []
    veille = date.fromisoformat(e["date"]) - timedelta(days=1)
    soirees = maj.lire(f"{maj.ESPN}mma/{e['competition']}/scoreboard?dates={veille:%Y%m%d}-{e['date'].replace('-', '')}").get("events", [])
    return [j["athlete"]["displayName"] for s in soirees for c in s["competitions"] for j in c["competitors"] if j.get("athlete")]


def famille(nom):
    """« Khalil Rountree Jr. » : « Rountree Jr. » ; « Dricus du Plessis » : « du Plessis »."""
    m = re.search(r"(?:\s)((?:(?:du|de|da|dos|van|von|di|della|el|al|la)\s)*\S+(?:\s(?:Jr|Sr)\.?)?)$", nom, re.I)
    return m[1] if m else nom


def qui(evenements, tables, connus, cherche=affiche_espn):
    """{sport: {nom de l'affiche: nom complet}}. Les autres combattants des classements ont aussi une clé,
    leur nom de famille en MMA pour qu'une future affiche tombe dessus."""
    noms = {}
    for sport, comps in TABLES.items():
        classes = [l["nom"] for c in comps for g in tables.get(c, {}).get("groupes", []) for l in g["lignes"] if l["nom"] != "Titre vacant"]
        classes = list(dict.fromkeys(classes))
        cles = {}
        for e in sorted((e for e in evenements if e["sport"] == sport), key=lambda e: e["date"]):
            courts = noms_affiche(e)
            if sport == "boxe":
                for court in courts:
                    if " " in court:
                        cles[court] = next((n for n in classes if maj.simplifie(n) == maj.simplifie(court)), court)
                continue
            manquants = [c for c in courts if c not in connus.get("mma", {}) or e["status"] == "upcoming"]
            carte = cherche(e) if manquants else []
            ligue = [l["nom"] for g in tables.get(e["competition"], {}).get("groupes", []) for l in g["lignes"]]
            for court in courts:
                choix = [n for n in carte if contient(n, court)]
                table = [n for n in classes if contient(n, court)]
                if choix:  # le combat principal est le dernier de la soirée ; l'écriture du classement (Sergey, Natália) l'emporte
                    cles[court] = next((n for n in table if maj.simplifie(n)[:4] == maj.simplifie(choix[-1])[:4]), choix[-1])
                elif court in connus.get("mma", {}):
                    cles[court] = connus["mma"][court]
                else:  # ONE : pas de soirée chez ESPN, seulement ses champions
                    table = [n for n in ligue if maj.simplifie(famille(n)) == maj.simplifie(court)]
                    if len(table) == 1:
                        cles[court] = table[0]
        for nom in classes:
            if maj.simplifie(nom) in {maj.simplifie(n) for n in cles.values()}:
                continue
            court = famille(nom) if sport == "mma" else nom
            libre = court not in cles and sum(famille(n) == court for n in classes) == 1
            cles[court if libre or sport == "boxe" else nom] = nom
        noms[sport] = dict(sorted(cles.items()))
    return noms


def a_relire(f, dernier, aujourdhui):
    """dernier : date du dernier combat terminé au calendrier, ou None."""
    if not f:
        return True
    if f["vu"] == aujourdhui.isoformat():
        return False
    vieux = (aujourdhui - date.fromisoformat(f["vu"])).days
    attendu = dernier and date.fromisoformat(dernier) >= aujourdhui - timedelta(days=21)
    connu = f.get("combats") and f["combats"][0][0] >= (date.fromisoformat(dernier) - timedelta(days=2)).isoformat() if dernier else True
    return vieux >= RELIRE or bool(attendu and not connu)


def main():
    aujourdhui = datetime.now(maj.PARIS).date()
    ancien = json.loads(FICHIER.read_text(encoding="utf-8")) if FICHIER.exists() else {}
    donnees = json.loads(classements.FICHIER.read_text(encoding="utf-8"))
    evenements = json.loads(maj.EVENTS.read_text(encoding="utf-8"))["events"]
    fiches, pannes, noms = ancien.get("fiches", {}), {}, donnees.get("combattants", {})
    try:
        noms = qui(evenements, donnees["classements"], noms)
    except Exception as erreur:
        pannes["Noms des combattants"] = f"{type(erreur).__name__} {erreur}"
    voulus = [(f"{sport}::{complet}", sport, court, complet) for sport, cles in noms.items() for court, complet in cles.items()]
    fiches = {cle: fiches[cle] for cle, *_ in voulus if cle in fiches}
    derniers = {(e["sport"], n): e["date"] for e in sorted(evenements, key=lambda e: e["date"]) if e["sport"] in TABLES and e["status"] == "finished"
                for n in noms_affiche(e)}
    lire = [v for v in voulus if a_relire(fiches.get(v[0]), derniers.get((v[1], v[2])), aujourdhui)]
    lire.sort(key=lambda v: fiches.get(v[0], {}).get("vu", ""))
    def garde():
        corps = ",\n".join(f"{json.dumps(c, ensure_ascii=False)}:{json.dumps(f, ensure_ascii=False, separators=(',', ':'))}" for c, f in sorted(fiches.items()))
        maj.ecrit(FICHIER, f'{{"pannes":{json.dumps(depuis, ensure_ascii=False)},"fiches":{{\n{corps}\n}}}}\n', essai)
    rates = 0
    essai, depuis = "--essai" in sys.argv, ancien.get("pannes", {})
    for cle, sport, _, complet in lire if "--tout" in sys.argv else lire[:PAGES]:
        try:
            trouvee = wikipedia(complet, sport) or (espn(complet) if sport == "mma" else None)
        except Exception as erreur:  # on réessaiera au prochain passage
            pannes["Combattants"] = f"{complet} : {type(erreur).__name__} {erreur}"
            rates += 1
            if rates == 3 and "--tout" not in sys.argv:
                break  # source en panne ou saturée : inutile d'insister
            continue
        # Une page devenue illisible ne fait pas perdre ce qu'on savait.
        fiches[cle] = {**(trouvee or {k: v for k, v in fiches.get(cle, {}).items() if k != "vu"}), "vu": aujourdhui.isoformat()}
        print(complet, ":", len(trouvee["combats"]) if trouvee else "rien trouvé", "combats", flush=True)
        garde()  # une longue lecture interrompue n'est pas perdue
    depuis, alerte = maj.suivi_pannes(ancien.get("pannes", {}), pannes, aujourdhui)
    garde()
    donnees["combattants"] = noms
    classements.enregistre(donnees, essai)
    for nom, erreur in pannes.items():
        print(f"::warning::{nom} en panne depuis le {depuis[nom]} : {erreur}")
    return 1 if alerte else 0


if __name__ == "__main__":
    sys.exit(main())
