#!/usr/bin/env python3
"""Met à jour effectifs.json (joueurs et coachs) et compos.json (matchs de rugby chez ESPN). Sans IA.

- rugby : page Wikipédia de chaque club et de chaque sélection ;
- LoL : page de chaque équipe ; à défaut PandaScore, sans le coach ;
- foot, tennis et natation : le coach seulement, page de l'équipe ou du sportif ;
- hand et volley : pages « … squads » des derniers tournois, une seule page pour toutes les sélections ;
  la page de chaque sélection donne le coach du moment, et l'effectif s'il manque.

Les équipes sont celles d'events.json. Une page est relue chaque semaine, chaque jour pour un tournoi proche.
compos.json : {id du match: "ligue/match" chez ESPN}. L'appli y lit elle-même les compositions, à jour jusqu'au coup d'envoi.

Usage : python3 maj/effectifs.py [--essai] [--tout]
"""
import json
import os
import re
import sys
import urllib.parse
from datetime import date, datetime, timedelta

import classements
import maj
from combattants import PAYS_NOMS, Page, en_poste, noms_affiche, propre, telecharge

FICHIER = maj.RACINE / "effectifs.json"
FICHES = maj.RACINE / "fiches.json"
COMPOS = maj.RACINE / "compos.json"
PAGES = 16    # pages lues au plus à chaque passage
RELIRE = 7    # jours entre deux lectures
ANCIEN = 700  # jours : au-delà, l'effectif d'un tournoi n'est plus montré

# Page Wikipédia des clubs, quand ce n'est pas leur nom dans l'appli.
CLUBS = {
    "ASM Clermont": "ASM Clermont Auvergne", "LOU Rugby": "Lyon OU", "Montpellier HR": "Montpellier Hérault Rugby", "RC Toulon": "RC Toulonnais",
    "Union Bordeaux-Bègles": "Union Bordeaux Bègles", "Black Lion": "Black Lion (rugby union)",
    "Bulls": "Bulls (rugby union)", "Cheetahs": "Cheetahs (rugby union)", "Connacht": "Connacht Rugby", "Dragons": "Dragons RFC",
    "Harlequins": "Harlequin F.C.", "Leinster": "Leinster Rugby", "Lions": "Lions (United Rugby Championship)", "Munster": "Munster Rugby",
    "Ospreys": "Ospreys (rugby union)", "Saracens": "Saracens F.C.", "Sharks": "Sharks (rugby union)", "Ulster": "Ulster Rugby", "Zebre": "Zebre Parma",
}
FOOT = {
    "AS Monaco": "AS Monaco FC", "Arsenal": "Arsenal F.C.", "Aston Villa": "Aston Villa F.C.", "Bodø/Glimt": "FK Bodø/Glimt", "Bayern Munich": "FC Bayern Munich",
    "Club Bruges": "Club Brugge KV", "FC Barcelone": "FC Barcelona", "Fenerbahçe": "Fenerbahçe S.K. (football)", "Galatasaray": "Galatasaray S.K. (football)",
    "AEK Athènes": "AEK Athens F.C.", "LASK Linz": "LASK", "Liverpool": "Liverpool F.C.", "Manchester City": "Manchester City F.C.",
    "Manchester United": "Manchester United F.C.", "Napoli": "SSC Napoli", "RC Strasbourg": "RC Strasbourg Alsace", "Real Madrid": "Real Madrid CF",
    "Sabah FK": "Sabah FC (Azerbaijan)", "Shakhtar Donetsk": "FC Shakhtar Donetsk", "Slavia Prague": "SK Slavia Prague", "Slovan Bratislava": "ŠK Slovan Bratislava",
    "Stade Rennais": "Stade Rennais FC", "Villarreal": "Villarreal CF",
}
LOL = {"T1": "T1 (esports)"}
SANS_PAGE = {"LOS", "LYON", "Shifters"}  # PandaScore seulement
MEMES = {"ASM Clermont Auvergne": "ASM Clermont", "Clermont Auvergne": "ASM Clermont", "Montpellier Hérault Rugby": "Montpellier HR",
         "Gloucester": "Gloucester Rugby", "Emirates Lions": "Lions"}  # SAME_TEAM dans index.html

# Sélections : nom anglais de Wikipédia → nom de l'appli.
SELECTIONS = {**classements.NATIONS, **{nom: nom for nom in ("Angola", "Canada", "France", "Iran", "Kenya", "Kuwait", "Portugal", "Qatar", "Uruguay", "Cuba", "Ukraine")},
              "Argentina": "Argentine", "Bahrain": "Bahreïn", "Brazil": "Brésil", "Chile": "Chili", "China": "Chine", "Colombia": "Colombie",
              "Czech Republic": "Tchéquie", "Dominican Republic": "République dominicaine", "Japan": "Japon", "Kuwait": "Koweït", "Mexico": "Mexique",
              "Puerto Rico": "Porto Rico", "Russia": "Russie", "Saudi Arabia": "Arabie saoudite", "South Korea": "Corée du Sud", "Thailand": "Thaïlande",
              "United States": "États-Unis"}

# Du plus récent au plus ancien dans une même année.
TOURNOIS = {
    "handball": [("{} World Women's Handball Championship squads", "Femmes", "Mondial", 12), ("{} European Women's Handball Championship squads", "Femmes", "Euro", 12),
                 ("{} World Men's Handball Championship squads", "Hommes", "Mondial", 1), ("{} European Men's Handball Championship squads", "Hommes", "Euro", 1)],
    "volley": [("{} FIVB Men's Volleyball World Championship squads", "Hommes", "Coupe du monde", 9), ("{} FIVB Women's Volleyball World Championship squads", "Femmes", "Coupe du monde", 8),
               ("{} Men's European Volleyball Championship squads", "Hommes", "Euro", 9), ("{} Women's European Volleyball Championship squads", "Femmes", "Euro", 8),
               ("{} FIVB Men's Volleyball Nations League squads", "Hommes", "Ligue des Nations", 6), ("{} FIVB Women's Volleyball Nations League squads", "Femmes", "Ligue des Nations", 6)],
}

# Postes, dans l'ordre d'affichage.
POSTES = {
    "rugby": {"Piliers": ("prop", "props"), "Talonneurs": ("hooker", "hookers"), "Deuxième ligne": ("lock", "locks"),
              "Troisième ligne": ("back row", "flanker", "flankers", "number 8", "number 8s", "number eight", "no. 8", "loose forward", "loose forwards", "back-row"),
              "Demis de mêlée": ("scrum-half", "scrum-halves", "scrum half", "scrumhalf", "scrumhalves", "half-back", "half-backs", "halfback", "halfbacks"),
              "Demis d'ouverture": ("fly-half", "fly-halves", "fly half", "flyhalf", "flyhalves", "first five-eighth", "first five-eighths", "first five"),
              "Centres": ("centre", "centres", "center", "second five-eighth", "midfielder", "midfielders"), "Ailiers": ("wing", "wings", "winger", "outside back", "outside backs"),
              "Arrières": ("fullback", "fullbacks", "full-back"), "Polyvalents": ("utility back", "utility backs", "utility forward", "utility forwards", "utility")},
    "handball": {"But": ("gk",), "Ailes": ("lw", "rw", "w"), "Base arrière": ("lb", "rb", "b", "bp"), "Demi-centre": ("cb",), "Pivot": ("p", "lp")},
    "volley": {"Passe": ("s",), "Réception-attaque": ("oh", "ws", "os"), "Pointe": ("op", "opp", "o"), "Centre": ("mb", "m"), "Libero": ("l",)},
    "esport": {"Top": ("top",), "Jungle": ("jungle", "jungler", "jun"), "Mid": ("mid",), "Bot": ("bot", "adc", "bottom"), "Support": ("support", "sup")},
}


def poste(sport, texte):
    texte = texte.lower().strip(" .()")
    return next((fr for fr, noms in POSTES[sport].items() if texte in noms), "")


class PageEquipe(Page):
    """Page, plus le texte de chaque rubrique hors des tableaux : {rubrique: texte}."""
    def __init__(self, source):
        self.textes = {}
        super().__init__(source)

    def ajoute(self, texte):
        super().ajoute(texte)
        if self.titre is None and not self.pile:
            self.textes[self.rubrique] = self.textes.get(self.rubrique, "") + texte

    def handle_starttag(self, balise, attributs):
        if balise in ("p", "dt", "dd", "ul", "div") and not self.muet:
            self.ajoute("\n")
        super().handle_starttag(balise, attributs)


def joueur(nom, **champs):
    nom = re.sub(r"\s*\((?:c|cc|vc|fr|captain|vice-captain|w)\)|[*†‡|]", "", nom, flags=re.I).strip()
    return {"nom": nom, **{k: v for k, v in champs.items() if v}}


def range_joueurs(joueurs, sport):
    ordre = list(POSTES[sport])
    return sorted(joueurs, key=lambda j: ordre.index(j["poste"]) if j.get("poste") else 99)


def entraineur(page, titres=("head coach", "coach", "coach(es)", "director of rugby")):
    boite = next((t for t in page.tableaux if "infobox" in t["classe"]), {"lignes": []})
    infos = {l[0][1].lower(): l[1][1] for l in boite["lignes"] if len(l) == 2}
    nom = re.split(r"\n| \(", next((infos[t] for t in titres if infos.get(t)), ""))[0].strip()
    return "" if nom.lower() in ("vacant", "vacat", "tbd", "tba") else nom.replace(" & ", " et ")


# Ce qui prouve que la page est bien celle du sportif, et pas d'un homonyme.
PREUVES = {"tennis": ("prize money", "plays"), "natation": ("strokes", "college team", "sport")}


def coach_sportif(source, sport):
    """Coach d'un joueur de tennis ou d'un nageur, None si la page parle de quelqu'un d'autre."""
    boite = next((t for t in PageEquipe(source).tableaux if "infobox" in t["classe"]), {"lignes": []})
    infos = {l[0][1].lower().replace("(es)", "").rstrip("s:") + ("s" if l[0][1].lower() in ("plays", "strokes") else ""): l[1][1] for l in boite["lignes"] if len(l) == 2}
    if not any(p in infos for p in PREUVES[sport]):
        return None
    return en_poste(infos.get("coach", ""))


# ---------- Rugby ----------

def rugby_club(page):
    """Le premier effectif de la page : l'équipe première précède les espoirs."""
    for t in page.tableaux:
        if re.search(r"academy|espoirs|women|former|currie", t["titre"] + " " + (t["lignes"][0][0][1] if t["lignes"] else ""), re.I):
            continue
        joueurs, courant = [], ""
        for ligne in t["lignes"]:
            for _, cellule in ligne:
                courant = ""
                for nom in cellule.split("\n"):
                    nouveau = poste("rugby", nom)
                    if nouveau:
                        courant = nouveau
                    elif courant and len(nom) < 45 and " " in nom and not re.search(r"denotes|source|coach", nom, re.I):
                        joueurs.append(joueur(nom, poste=courant))
        if len({j["poste"] for j in joueurs}) >= 6 and len(joueurs) >= 23:
            uniques = {j["nom"]: j for j in joueurs}
            saison = re.search(r"20\d\d[–-]\d\d", " ".join(c[1] for c in t["lignes"][0]))
            return {"saison": saison[0].replace("–", "-") if saison else "", "joueurs": range_joueurs(uniques.values(), "rugby")}
    return None


COLONNES = {"player": "nom", "name": "nom", "handle": "pseudo", "pos": "poste", "position": "poste", "role": "poste", "no": "numero", "#": "numero",
            "date of birth (age)": "ne", "date of birth": "ne", "height": "taille", "caps": "selections", "app": "selections", "apps": "selections",
            "goals": "buts", "club": "club", "club/province": "club", "franchise/province": "club", "nationality": "pays"}


def lit_tableau(t, sport):
    """Joueurs d'un tableau à une ligne par joueur, [] si ce n'en est pas un."""
    entetes, joueurs = None, []
    for ligne in t["lignes"]:
        textes = [c[1].replace("\n", " ").strip() for c in ligne]
        noms = [COLONNES.get(x.lower().rstrip(".")) for x in textes]
        if "nom" in noms and (sport == "esport" or "poste" in noms):
            entetes = noms
            continue
        if not entetes or len(textes) < len(entetes) or len(set(textes)) == 1:
            continue
        v = {n: x for n, x in zip(entetes, textes) if n}
        naissance = re.search(r"\d{4}-\d\d-\d\d", v.get("ne", ""))
        taille = re.search(r"([12])[.,](\d\d)", v.get("taille", ""))
        chiffre = lambda c: int(v[c]) if re.fullmatch(r"\d+", v.get(c, "")) else 0
        place = poste(sport, v.get("poste", ""))
        if sport != "esport" and not place:
            continue
        joueurs.append(joueur(v["nom"], poste=place, numero=v.get("numero", "") if v.get("numero", "").isdigit() else "", ne=naissance[0] if naissance else "",
                              taille=int(taille[1] + taille[2]) if taille else 0, selections=chiffre("selections"), buts=chiffre("buts"),
                              club=re.sub(r"\s*\(.*\)$", "", v.get("club", "")), pseudo=v.get("pseudo", ""), pays=PAYS_NOMS.get(v.get("pays", ""), "")))
    return joueurs


def rugby_selection(page):
    for t in page.tableaux:
        joueurs = lit_tableau(t, "rugby")
        if len(joueurs) >= 20:
            return {"joueurs": range_joueurs(joueurs, "rugby")}
    return None


# ---------- LoL ----------

def lol(page):
    """L'équipe première de LoL. Ces clubs jouent à plusieurs jeux : le tableau, ou celui qui le suit, doit nommer le bon."""
    for i, t in enumerate(page.tableaux):
        lignes = t["lignes"]
        titre = lignes[0][0][1] if lignes and lignes[0] else ""
        suite = page.tableaux[i + 1]["lignes"] if i + 1 < len(page.tableaux) else []
        if not re.fullmatch(r"League of Legends( \((LEC|LCK|LPL|LCS|LTA|LTA North|LTA South|CBLOL)\))?", titre):
            postes = {j.get("poste") for j in lit_tableau(t, "esport")}
            if not (suite and suite[0] and suite[0][0][1].endswith("League of Legends roster")) and postes != set(POSTES["esport"]):
                continue
        joueurs = [j for j in lit_tableau(t, "esport") if j.get("pseudo") and not re.search(r"\((I|S)\)", j["pseudo"])]
        if len(joueurs) < 5:
            continue
        if len(joueurs) == 5 and not any(j.get("poste") for j in joueurs):  # sans colonne de poste, ils sont donnés du top au support
            for j, place in zip(joueurs, POSTES["esport"]):
                j["poste"] = place
        texte = " ".join(c[1].replace("\n", " ") for l in suite for c in l)
        m = re.search(r"Head coach\s+(.{3,60}?)(?= Assistant| Strategic| Analyst| Position| Legend| Roster| Performance| Coach|$)", texte)
        return {"coach": m[1].strip() if m else "", "joueurs": range_joueurs(joueurs, "esport")}
    return None


def coachs_lec(page, equipes):
    """{équipe: coach} de la page du championnat européen, seulement si son effectif est celui d'aujourd'hui : elle date parfois d'un an."""
    resultat = {}
    for t in page.tableaux:
        tete = [c[1] for c in t["lignes"][1]] if len(t["lignes"]) > 1 else []
        if "Head coach" not in tete or "Support" not in tete:
            continue
        for ligne in t["lignes"][2:]:
            noms = [c[1] for c in ligne]  # « Head coach » est à cheval sur les deux lignes d'en-tête : sa case vient en dernier
            actuels = {j["pseudo"].lower() for x in equipes.get(f"esport::{noms[0]}", []) for j in x["joueurs"] if j.get("pseudo")}
            if len(noms) == len(tete) and actuels and {n.lower() for n in noms[2:7]} == actuels:
                resultat[noms[0]] = noms[7]
    return resultat


def pandascore(equipes, cle):
    """Équipes de LoL sans page Wikipédia : joueurs actifs et postes."""
    resultat = {}
    for nom in equipes:
        lot = maj.lire("https://api.pandascore.co/lol/teams?" + urllib.parse.urlencode({"search[name]": nom, "per_page": 20}), Authorization=f"Bearer {cle}")
        e = next((x for x in lot if maj.simplifie(x["name"]) == maj.simplifie(nom) and x.get("players")), None)
        if e:
            joueurs = [joueur(" ".join(filter(None, (p.get("first_name"), p.get("last_name")))) or p["name"], pseudo=p["name"], poste=poste("esport", p.get("role") or ""),
                              pays=p.get("nationality") if re.fullmatch(r"[A-Z]{2}", p.get("nationality") or "") else "") for p in e["players"] if p.get("active", True)]
            if len(joueurs) >= 5:
                resultat[nom] = {"joueurs": range_joueurs(joueurs, "esport")}
    return resultat


# ---------- Hand et volley ----------

def selections(source, sport):
    """{équipe: {coach, joueurs}} d'une page « … squads »."""
    page, resultat = PageEquipe(source), {}
    for titre in dict.fromkeys([*page.textes, *(t["titre"] for t in page.tableaux)]):
        nom = SELECTIONS.get(titre.strip())
        if not nom:
            continue
        texte = propre(page.textes.get(titre, ""))
        joueurs = max((lit_tableau(t, sport) for t in page.tableaux if t["titre"] == titre), key=len, default=[])
        if not joueurs and sport == "volley":  # liste : « 11 Antoine Brizard S »
            for ligne in texte.split("\n"):
                m = re.match(r"(\d+)\s+(.+?)\s*\(?\b(MB|OH|OS|OPP|OP|L|S|WS|M|O)\b\)?\s*(?:\(c\))?$", re.sub(r"\s*\(c\)", "", ligne))
                if m:
                    joueurs.append(joueur(m[2].strip(" –-("), numero=m[1], poste=poste(sport, m[3])))
        coach = re.search(r"(?:Head )?[Cc]oach:\s*([^\n]+)", texte)
        if len(joueurs) >= 10:
            resultat[nom] = {"coach": re.sub(r"\s*\(.*", "", coach[1]).strip() if coach else "", "joueurs": range_joueurs(joueurs, sport)}
    return resultat


def pages_tournois(sport, genres, aujourdhui):
    """[(titre, genre, libellé, date approximative)], du plus récent au plus ancien, commençant avant un mois."""
    liste = [(modele.format(a), genre, f"{nom} {a}", date(a, mois, 1)) for a in range(aujourdhui.year - 1, aujourdhui.year + 2)
             for modele, genre, nom, mois in TOURNOIS[sport] if genre in genres]
    return sorted((p for p in liste if p[3] <= aujourdhui + timedelta(days=30) and (aujourdhui - p[3]).days < ANCIEN), key=lambda p: p[3], reverse=True)


# ---------- Compositions ----------

LIGUES = {comp: config["espn"].split("/")[1] for comp, config in {**classements.TABLES_ESPN, **maj.COMPETITIONS}.items() if config["espn"].startswith("rugby/")}
LIGUES.update({"nations": "17567", "xvfrance": "289234"})


def compos(evenements, aujourdhui, anciennes):
    """Numéro ESPN des matchs de rugby, d'il y a deux semaines à dans dix jours."""
    proches = [e for e in evenements if e["sport"] == "rugby" and e["competition"] in LIGUES
               and -14 <= (date.fromisoformat(e["date"]) - aujourdhui).days <= 10 and maj.affiche(e)]
    gardes = {e["id"]: anciennes[e["id"]] for e in proches if e["id"] in anciennes}
    for ligue, jour in sorted({(LIGUES[e["competition"]], e["date"]) for e in proches if e["id"] not in gardes}):
        for b in maj.lire(f"{maj.ESPN}rugby/{ligue}/scoreboard?dates={jour.replace('-', '')}").get("events", []):
            cotes = {c["homeAway"]: maj.equipe("rugby", c["team"]["displayName"]) for c in b["competitions"][0]["competitors"]}
            paire = (cotes.get("home"), cotes.get("away"))
            for e in proches:
                if LIGUES[e["competition"]] == ligue and maj.affiche(e) == paire and maj.jours(e["date"], b["date"][:10]) <= 1:
                    gardes[e["id"]] = f"{ligue}/{b['id']}"
    return dict(sorted(gardes.items()))


# ---------- Tout ----------

def equipes_de(evenements):
    """{sport: [équipes]} des matchs du calendrier, et les genres des tournois de hand et de volley."""
    noms, genres = {}, {}
    for e in evenements:
        if e["sport"] not in POSTES and e["sport"] not in ("football", "natation"):
            continue
        for nom in e.get("athletes") or noms_affiche(e):
            nom = MEMES.get(nom.split(" : ")[-1], nom.split(" : ")[-1])
            if not re.match(r"\d(er|e) |[A-Z]\d$", nom) or nom == "T1":
                noms.setdefault(e["sport"], {})[nom] = True
        genres.setdefault(e["sport"], set()).update(g.capitalize() for g in re.findall(r"\b(hommes|femmes)\b", e["title"]))
    return {s: sorted(n) for s, n in noms.items()}, genres


def main():
    essai, tout = "--essai" in sys.argv, "--tout" in sys.argv
    aujourdhui = datetime.now(maj.PARIS).date()
    jour = aujourdhui.isoformat()
    evenements = json.loads(maj.EVENTS.read_text(encoding="utf-8"))["events"]
    ancien = json.loads(FICHIER.read_text(encoding="utf-8")) if FICHIER.exists() else {}
    lu, equipes, pannes = ancien.get("lu", {}), ancien.get("equipes", {}), {}
    noms, genres = equipes_de(evenements)
    anglais = {nom: maj.EQUIPES["rugby"][nom][-1] if maj.EQUIPES["rugby"][nom] else nom for nom in list(maj.EQUIPES["rugby"])[:24]}
    anglais["États-Unis"] = "United States"
    anglais["Fidji"] = "Fiji"
    coachs = ancien.get("coachs", {})  # {"handball::France::Hommes": nom}
    a_lire = []  # (page, dernière lecture, jours à attendre, fonction)

    def note(cle, titre, effectif):
        """Remplace l'effectif du même genre ; un tournoi plus ancien ne remplace pas un plus récent."""
        autres = [x for x in equipes.get(cle, []) if x.get("genre", "") != effectif.get("genre", "")]
        actuel = next((x for x in equipes.get(cle, []) if x.get("genre", "") == effectif.get("genre", "")), None)
        if actuel and actuel.get("quand", "") > effectif.get("quand", ""):
            return
        equipes[cle] = sorted([*autres, {k: v for k, v in {**effectif, "page": titre}.items() if v}], key=lambda x: x.get("genre", ""), reverse=True)

    def equipe(sport, nom, titre, lecteur):
        def lit(source):
            page = PageEquipe(source)
            effectif = lecteur(page)
            if not effectif and sport == "esport":
                equipes.pop(f"esport::{nom}", None)
            if effectif:
                note(f"{sport}::{nom}", titre, {"coach": entraineur(page) if sport != "esport" else "", **effectif})
            return bool(effectif)
        a_lire.append((titre, RELIRE, lit))
    for nom in noms.get("rugby", []):
        if nom in anglais:
            equipe("rugby", nom, f"{anglais[nom]} national rugby union team", rugby_selection)
        else:
            equipe("rugby", nom, CLUBS.get(nom, nom), rugby_club)
    for nom in noms.get("esport", []):
        if nom not in SANS_PAGE:
            equipe("esport", nom, LOL.get(nom, nom), lol)
    for sport in TOURNOIS:
        for titre, genre, libelle, quand in pages_tournois(sport, genres.get(sport, set()), aujourdhui):
            def lit(source, sport=sport, titre=titre, genre=genre, libelle=libelle, quand=quand):
                trouvees = selections(source, sport)
                for nom, effectif in trouvees.items():
                    if nom in noms.get(sport, []):
                        note(f"{sport}::{nom}", titre, {**effectif, "genre": genre, "saison": libelle, "quand": quand.isoformat()})
                return bool(trouvees)
            proche = abs((quand - aujourdhui).days) < 45
            a_lire.append((titre, 1 if proche else 30, lit))
    en_anglais = {fr: en for en, fr in reversed(SELECTIONS.items())}
    en_anglais.update({"Turquie": "Turkey", "Tchéquie": "Czech Republic"})
    for sport, nom_anglais in (("handball", "handball"), ("volley", "volleyball")):
        for nom in noms.get(sport, []):
            for genre in sorted(genres.get(sport, set()), reverse=True) if nom in en_anglais else []:
                titre = f"{en_anglais[nom]} {'men' if genre == 'Hommes' else 'women'}'s national {nom_anglais} team"

                def lit(source, cle=f"{sport}::{nom}", sport=sport, titre=titre, genre=genre):
                    page = PageEquipe(source)
                    coachs[f"{cle}::{genre}"] = entraineur(page)
                    joueurs = next((j for j in (lit_tableau(t, sport) for t in page.tableaux) if 12 <= len(j) <= 40), [])
                    if joueurs and not any(x.get("genre") == genre for x in equipes.get(cle, [])):
                        note(cle, titre, {"genre": genre, "joueurs": range_joueurs(joueurs, sport)})
                    return bool(coachs[f"{cle}::{genre}"])
                a_lire.append((titre, 30, lit))
    for nom in noms.get("football", []):
        selection = nom in en_anglais and nom not in maj.EQUIPES["football"]

        def lit(source, cle=f"football::{nom}"):
            coachs[cle] = entraineur(PageEquipe(source), ("head coach", "head coaches", "manager", "coach", "first-team coach"))
            return bool(coachs[cle])
        a_lire.append((("Republic of Ireland" if nom == "Irlande" else en_anglais[nom]) + " national football team" if selection else FOOT.get(nom, nom), RELIRE, lit))
    joueurs = json.loads(FICHES.read_text(encoding="utf-8")).get("tennis", {}) if FICHES.exists() else {}
    for sport, sportifs in (("tennis", joueurs), ("natation", noms.get("natation", []))):
        for nom in sportifs:
            def lit(source, cle=f"{sport}::{nom}", sport=sport, nom=nom):
                trouve = coach_sportif(source, sport)
                if trouve is None and sport == "tennis":
                    trouve = coach_sportif(telecharge(f"{nom} (tennis)"), sport)
                coachs[cle] = trouve or ""
                return trouve is not None
            a_lire.append((nom, 30, lit))

    def lit_lec(source):
        coachs.update({f"esport::{nom}": coach for nom, coach in coachs_lec(PageEquipe(source), equipes).items()})
        return True
    a_lire.append(("League of Legends EMEA Championship", RELIRE, lit_lec))
    dus = [x for x in a_lire if x[0] not in lu or (aujourdhui - date.fromisoformat(lu[x[0]])).days >= x[1]]
    dus.sort(key=lambda x: lu.get(x[0], ""))
    rates = 0
    for titre, _, lit in dus if tout else dus[:PAGES]:
        try:
            source = telecharge(titre)
            print(titre, ":", "lu" if source and lit(source) else "rien trouvé" if source else "page absente", flush=True)
            lu[titre] = jour
        except Exception as erreur:
            pannes["Effectifs"] = f"{titre} : {type(erreur).__name__} {erreur}"
            rates += 1
            if rates == 3:
                break
    cle = os.environ.get("PANDASCORE_TOKEN")
    absentes = [n for n in noms.get("esport", []) if not any(x.get("page") for x in equipes.get(f"esport::{n}", []))]
    if cle and absentes and lu.get("PandaScore") != jour:
        try:
            for nom, effectif in pandascore(absentes, cle).items():
                equipes[f"esport::{nom}"] = [effectif]
            lu["PandaScore"] = jour
        except Exception as erreur:
            pannes["PandaScore"] = f"{type(erreur).__name__} {erreur}"
    # Joueurs de club retenus dans leur sélection : âge, pays et sélections.
    internationaux = {maj.simplifie(j["nom"]): (cle_.split("::")[1], j) for cle_, l in equipes.items() if cle_.split("::")[1] in anglais and cle_.startswith("rugby::")
                      for x in l for j in x["joueurs"]}
    for cle_, l in equipes.items():
        if cle_.startswith("rugby::") and cle_.split("::")[1] not in anglais:
            for j in l[0]["joueurs"]:
                pays, fiche = internationaux.get(maj.simplifie(j["nom"]), ("", {}))
                for champ in ("ne", "selections"):
                    j.pop(champ, None)
                    if fiche.get(champ):
                        j[champ] = fiche[champ]
                j.pop("equipe", None)
                if pays:
                    j["equipe"] = pays
    # Tournoi récent ou à venir : sa page fait foi. Plus ancien : le coach a pu changer depuis.
    limite = (aujourdhui - timedelta(days=90)).isoformat()
    for cle_, l in equipes.items():
        for x in l:
            if x.get("quand", "") < limite and coachs.get(f"{cle_}::{x.get('genre')}"):
                x["coach"] = coachs[f"{cle_}::{x['genre']}"]
        if cle_.startswith("esport::") and not l[0].get("coach") and coachs.get(cle_):
            l[0]["coach"] = coachs[cle_]
    suivis = {f"{s}::{n}" for s, l in (*noms.items(), ("tennis", joueurs)) for n in l}
    coachs = {c: n for c, n in coachs.items() if n and "::".join(c.split("::")[:2]) in suivis}
    voulues = {f"{s}::{n}" for s, l in noms.items() for n in l}
    equipes = {c: l for c, l in sorted(equipes.items()) if c in voulues}
    try:
        anciennes = json.loads(COMPOS.read_text(encoding="utf-8")) if COMPOS.exists() else {}
        maj.ecrit(COMPOS, json.dumps(compos(evenements, aujourdhui, anciennes), ensure_ascii=False, indent=0) + "\n", essai)
    except Exception as erreur:
        pannes["Compositions"] = f"{type(erreur).__name__} {erreur}"
    depuis, alerte = maj.suivi_pannes(ancien.get("pannes", {}), pannes, aujourdhui)
    corps = ",\n".join(f"{json.dumps(c, ensure_ascii=False)}:{json.dumps(l, ensure_ascii=False, separators=(',', ':'))}" for c, l in equipes.items())
    maj.ecrit(FICHIER, f'{{"pannes":{json.dumps(depuis, ensure_ascii=False)},\n"coachs":{json.dumps(dict(sorted(coachs.items())), ensure_ascii=False)},\n"lu":{json.dumps(dict(sorted(lu.items())), ensure_ascii=False)},\n"equipes":{{\n{corps}\n}}}}\n', essai)
    for nom, erreur in pannes.items():
        print(f"::warning::{nom} en panne depuis le {depuis[nom]} : {erreur}")
    return 1 if alerte else 0


if __name__ == "__main__":
    sys.exit(main())
