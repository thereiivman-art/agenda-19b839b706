#!/usr/bin/env python3
"""Met à jour fiches.json : ce que montrent les fiches des sportifs, en plus d'events.json. Sans IA.

- courses : place de chaque pilote à chaque course (API MotoGP, ESPN pour la F1), deux dernières saisons ;
- tennis : derniers matchs de chaque joueur suivi par classements.json, tous tournois ATP et WTA (ESPN) ;
- foot : effectif des clubs de Ligue 1 et chiffres de chaque joueur en championnat (ESPN).

Ce qui est déjà enregistré n'est pas redemandé : seules les courses et les semaines nouvelles sont lues.
L'appli ne charge ce fichier qu'à l'ouverture d'une fiche ou d'une recherche.

Usage : python3 maj/fiches.py [--essai]   (après maj/classements.py)
"""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import classements
import maj

FICHIER = maj.RACINE / "fiches.json"
SAISONS = 2        # saisons de courses gardées
MATCHS = 10        # matchs gardés par joueur de tennis
DEBUT_TENNIS = 180  # jours lus la première fois
PAS_TENNIS = 4     # un tournoi dure au moins cinq jours : un jour sur quatre suffit pour les voir tous


# ---------- Courses ----------

def ajoute_course(saisons, annee, epreuve, places):
    """Range {nom: place} dans la bonne saison. places[nom][i] est la place à la course i ; 0 : au départ mais pas classé ; None : absent."""
    saison = next((s for s in saisons if s["saison"] == str(annee)), None)
    if saison is None:
        saison = {"saison": str(annee), "epreuves": [], "places": {}}
        saisons.append(saison)
        saisons.sort(key=lambda s: s["saison"])
        del saisons[:-SAISONS]
    rang = len(saison["epreuves"])
    saison["epreuves"].append(epreuve)
    for nom in {*saison["places"], *places}:
        ligne = saison["places"].setdefault(nom, [])
        ligne.extend([None] * (rang - len(ligne)) + [places.get(nom)])


def connues(saisons):
    return {e["id"] for s in saisons for e in s["epreuves"]}


# Code du Grand Prix dans l'API MotoGP : nom français, comme dans events.json.
GP_MOTO = {"THA": "Thaïlande", "ARG": "Argentine", "AME": "Amériques", "USA": "États-Unis", "QAT": "Qatar", "BRA": "Brésil",
           "SPA": "Espagne", "FRA": "France", "GBR": "Grande-Bretagne", "ARA": "Aragon", "ITA": "Italie", "NED": "Pays-Bas",
           "GER": "Allemagne", "CZE": "Tchéquie", "AUT": "Autriche", "HUN": "Hongrie", "CAT": "Catalogne",
           "RSM": "Saint-Marin", "JPN": "Japon", "INA": "Indonésie", "AUS": "Australie", "MAL": "Malaisie",
           "POR": "Portugal", "VAL": "Valence"}
# Pilotes écrits autrement dans les résultats que dans la liste des titulaires.
ALIAS = {"Mario Aji": "Mario Suryo Aji", "Zonta Vd Goorbergh": "Zonta Van Den Goorbergh"}


def courses_moto(courses, aujourdhui):
    base = maj.MOTOGP + "results/"
    ids = {s["year"]: s["id"] for s in maj.lire(base + "seasons")}
    annee = aujourdhui.year
    # En janvier, la saison finie peut encore manquer (première lecture) ; ensuite elle est déjà connue.
    annees = [a for a in (annee - 1, annee) if a in ids and (a == annee or not courses.get("motogp"))]
    for a in annees:
        gps = sorted((g for g in maj.lire(f"{base}events?seasonUuid={ids[a]}&isFinished=true") if not g["test"]),
                     key=lambda g: g["date_start"])
        categories = {c["name"].strip("™"): c["id"] for c in maj.lire(f"{base}categories?seasonUuid={ids[a]}")}
        for gp in gps:
            for comp, nom in classements.MOTO.items():
                saisons = courses.setdefault(comp, [])
                deja = connues(saisons)
                if any(i.startswith(gp["id"]) for i in deja) or nom not in categories:
                    continue
                seances = maj.lire(f"{base}sessions?eventUuid={gp['id']}&categoryUuid={categories[nom]}")
                voulues = [s for s in seances if s["type"] in ("SPR", "RAC") and s["status"] == "FINISHED"]
                if not any(s["type"] == "RAC" for s in voulues):
                    continue  # la course du dimanche n'a pas eu lieu : on relira tout plus tard
                # Course arrêtée puis relancée : plusieurs séances RAC, la dernière donne le résultat.
                for s in {s["type"]: s for s in sorted(voulues, key=lambda s: s["date"])}.values():
                    lignes = maj.lire(f"{base}session/{s['id']}/classification?test=false").get("classification") or []
                    if len(lignes) < 3:
                        continue
                    ajoute_course(saisons, a, {"id": f"{gp['id']}-{s['type']}", "date": s["date"][:10], "nom": GP_MOTO.get(gp["short_name"], gp["name"].title()),
                                               "sprint": s["type"] == "SPR"},
                                  {ALIAS.get(l["rider"]["full_name"], l["rider"]["full_name"]): l["position"] or 0 for l in lignes})


def courses_f1(courses, aujourdhui):
    saisons = courses.setdefault("f1", [])
    for annee in (aujourdhui.year - 1, aujourdhui.year) if not saisons else (aujourdhui.year,):
        for gp in maj.lire(f"{maj.ESPN}racing/f1/scoreboard?limit=100&dates={annee}").get("events", []):
            for seance in gp["competitions"]:
                code = maj.SEANCES_F1.get(seance["type"]["abbreviation"], ("",))[0]
                identifiant, etat = f"{gp['id']}-{code}", seance["status"]["type"]
                pilotes = seance.get("competitors") or []
                if (code not in ("sprint", "course") or not etat.get("completed") or len(pilotes) < 3
                        or etat["name"] in ("STATUS_CANCELED", "STATUS_POSTPONED") or identifiant in connues(saisons)):
                    continue
                ajoute_course(saisons, annee, {"id": identifiant, "date": maj.heure_paris(seance["date"])[0],
                                               "nom": maj.lieu_f1(gp)[0], "sprint": code == "sprint"},
                              {p["athlete"]["displayName"]: p["order"] for p in pilotes})


# ---------- Tennis ----------

TOURS = {**maj.TOURS_TENNIS, "Round of 16": "8e de finale", "Round of 32": "16e de finale", "Round of 64": "32e de finale",
         "Round of 128": "64e de finale", "Quarterfinals": "quart de finale", "Semifinals": "demi-finale", "Finals": "finale",
         "Round Robin": "poule"}


def nom_tour(nom):
    return "qualifications" if nom.startswith("Qualifying") else TOURS.get(nom, "")


def matchs_tennis(tournois, joueurs):
    """[(joueur, [jour, tournoi, tour, adversaire, "V" ou "D", score vu du joueur])] pour les joueurs suivis."""
    grands = {t["id"]: t["nom"] for t in maj.TOURNOIS_TENNIS.values()}
    for tournoi in tournois:
        nom = grands.get(tournoi["id"].split("-")[0], tournoi["name"])
        for groupe in tournoi.get("groupings", []):
            if groupe["grouping"]["slug"] not in maj.SIMPLES:
                continue
            for r in groupe["competitions"]:
                duo, etat = r["competitors"], r["status"]["type"]
                if (not etat.get("completed") or len(duo) != 2 or etat["name"] in ("STATUS_CANCELED", "STATUS_POSTPONED")
                        or not any(j.get("winner") for j in duo)):
                    continue
                suite = {"STATUS_RETIRED": " (abandon)", "STATUS_WALKOVER": "forfait"}.get(etat["name"], "")
                for moi, lui in (duo, duo[::-1]):
                    if moi["athlete"]["displayName"] not in joueurs:
                        continue
                    sets = zip(moi.get("linescores") or [], lui.get("linescores") or [])
                    jeux = " ".join(f"{int(a['value'])}-{int(b['value'])}" for a, b in sets)
                    yield moi["athlete"]["displayName"], [
                        maj.heure_paris(r["date"])[0], nom, nom_tour(r["round"]["displayName"]),
                        lui["athlete"]["displayName"], "V" if moi.get("winner") else "D", (jeux + suite).strip()]


def tennis(anciens, joueurs, vu, aujourdhui):
    """Lit les tournois depuis la dernière lecture (vu) et garde les derniers matchs de chacun."""
    depuis = date.fromisoformat(vu) - timedelta(days=PAS_TENNIS) if vu else aujourdhui - timedelta(days=DEBUT_TENNIS)
    jours = [depuis + timedelta(days=n) for n in range(0, (aujourdhui - depuis).days, PAS_TENNIS)] + [aujourdhui]
    adresses = [f"{maj.ESPN}tennis/{circuit}/scoreboard?dates={j:%Y%m%d}" for j in jours for circuit in ("atp", "wta")]
    fiches = {nom: {(m[0], m[3]): m for m in matchs} for nom, matchs in anciens.items() if nom in joueurs}

    def lit(adresse):  # le tri se fait ici : les réponses pèsent jusqu'à 2 Mo
        return list(matchs_tennis(maj.lire(adresse).get("events", []), joueurs))
    with ThreadPoolExecutor(4) as equipe:
        for trouves in equipe.map(lit, adresses):
            for nom, match in trouves:
                fiches.setdefault(nom, {})[match[0], match[3]] = match
    return {nom: sorted(m.values(), key=lambda x: x[0], reverse=True)[:MATCHS] for nom, m in sorted(fiches.items())}


# ---------- Foot ----------

POSTES = {"G": "Gardien", "D": "Défenseur", "M": "Milieu", "F": "Attaquant"}
CHIFFRES = ("appearances", "totalGoals", "goalAssists", "yellowCards", "redCards")


def joueur_foot(j):
    """{nom, poste, numero, chiffres: [matchs, buts, passes, jaunes, rouges, arrêts, buts encaissés]} ; les deux derniers pour un gardien."""
    blocs = ((j.get("statistics") or {}).get("splits") or {}).get("categories") or []
    stats = {s["name"]: int(s.get("value") or 0) for b in blocs for s in b["stats"]}
    poste = (j.get("position") or {}).get("abbreviation", "")
    fiche = {"nom": j["displayName"], "poste": POSTES.get(poste, "")}
    if j.get("jersey"):
        fiche["numero"] = j["jersey"]
    if stats:
        fiche["chiffres"] = [stats.get(c, 0) for c in CHIFFRES + (("saves", "goalsConceded") if poste == "G" else ())]
    return fiche


def foot(anciens):
    base = f"{maj.ESPN}soccer/fra.1/teams"
    clubs = [t["team"] for t in maj.lire(base)["sports"][0]["leagues"][0]["teams"]]
    effectifs, saison = {}, ""
    for club in clubs:
        nom = maj.equipe("football", club["displayName"]) or club["displayName"]
        reponse = maj.lire(f"{base}/{club['id']}/roster")
        joueurs = [joueur_foot(j) for j in reponse.get("athletes", [])]
        saison = re.match(r"[\d-]*", reponse.get("season", {}).get("displayName", ""))[0] or saison
        ordre = list(POSTES.values())
        effectifs[nom] = sorted(joueurs, key=lambda j: (ordre.index(j["poste"]) if j["poste"] else 9, j["nom"])) or anciens.get(nom, [])
    return {"saison": saison, "clubs": effectifs}


def main():
    aujourdhui = datetime.now(maj.PARIS).date()
    fiches = json.loads(FICHIER.read_text(encoding="utf-8")) if FICHIER.exists() else {}
    pilotes = json.loads(classements.FICHIER.read_text(encoding="utf-8")).get("pilotes", {})
    joueurs = {nom for circuit in classements.TENNIS for nom in pilotes.get(circuit, [])}
    courses, vu, pannes = fiches.setdefault("courses", {}), fiches.setdefault("vu", {}), {}
    jour = aujourdhui.isoformat()

    def lit_tennis():
        fiches["tennis"] = tennis(fiches.get("tennis", {}), joueurs, vu.get("tennis"), aujourdhui)
        vu["tennis"] = jour

    def lit_foot():
        if vu.get("foot") != jour:  # 18 pages de 200 Ko : une fois par jour
            fiches["foot"] = foot(fiches.get("foot", {}).get("clubs", {}))
            vu["foot"] = jour
    for nom, source in (("MotoGP", lambda: courses_moto(courses, aujourdhui)), ("Formule 1", lambda: courses_f1(courses, aujourdhui)),
                        ("Tennis", lit_tennis), ("Ligue 1", lit_foot)):
        try:
            source()
        except Exception as erreur:  # une source en panne ne doit pas bloquer les autres
            pannes[nom] = f"{type(erreur).__name__} {erreur}"
    fiches["pannes"], alerte = maj.suivi_pannes(fiches.get("pannes", {}), pannes, aujourdhui)
    corps = ",\n".join(f"{json.dumps(cle)}:{json.dumps(fiches[cle], ensure_ascii=False, separators=(',', ':'))}" for cle in sorted(fiches))
    maj.ecrit(FICHIER, f"{{\n{corps}\n}}\n", "--essai" in sys.argv)
    for nom, erreur in pannes.items():
        print(f"::warning::fiches {nom} en panne depuis le {fiches['pannes'][nom]} : {erreur}")
    return 1 if alerte else 0


if __name__ == "__main__":
    sys.exit(main())
