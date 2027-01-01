"""python3 -m unittest discover -s maj"""
import unittest
from datetime import date
from unittest import mock

import effectifs


def page(html):
    return effectifs.PageEquipe(html)


def lol(titre, pseudos, suite=""):
    lignes = "".join(f"<tr><td>{p}</td><td>Nom {p}</td><td>France</td></tr>" for p in pseudos)
    return f'<table class="toccolours sortable"><tr><th colspan="3">{titre}</th></tr><tr><th>Handle</th><th>Name</th><th>Nationality</th></tr>{lignes}</table>{suite}'


class Rugby(unittest.TestCase):
    def test_club(self):
        postes = ["Props", "Hookers", "Locks", "Back row", "Scrum-halves", "Fly-halves", "Centres", "Wings"]
        def effectif(titre, prefixe):
            blocs = "".join(f"<p><b>{p}</b></p><ul>" + "".join(f"<li>{prefixe} {p[:3]}{i}{' (c)' if i == 0 else ''}</li>" for i in range(3)) + "</ul>" for p in postes)
            return f'<table class="wikitable"><tr><th>{titre}</th></tr><tr><td>{blocs}</td></tr></table>'
        html = ('<table class="infobox"><tr><th>Coach</th><td>Ugo Mola (since 2015)</td></tr></table>'
                + effectif("Stade Toulousain Espoirs squad", "Jeune") + effectif("Stade Toulousain 2026–27 Top 14 squad", "Jean"))
        p = page(html)
        resultat = effectifs.rugby_club(p)
        self.assertEqual(resultat["saison"], "2026-27")
        self.assertEqual(len(resultat["joueurs"]), 24)
        self.assertEqual(resultat["joueurs"][0], {"nom": "Jean Pro0", "poste": "Piliers"})
        self.assertEqual(effectifs.entraineur(p), "Ugo Mola")

    def test_selection(self):
        lignes = "".join(f'<tr><td>Joueur {i}</td><td>{"Half-back" if i else "Prop"}</td><td>(1998-0{1 + i % 9}-02) 2 January 1998 (age 28)</td><td>{i}</td><td>Toulouse</td></tr>' for i in range(20))
        html = f"<h2>Current squad</h2><table><tr><th>Player</th><th>Position</th><th>Date of birth (Age)</th><th>Caps</th><th>Club/province</th></tr>{lignes}</table>"
        joueurs = effectifs.rugby_selection(page(html))["joueurs"]
        self.assertEqual(joueurs[0], {"nom": "Joueur 0", "poste": "Piliers", "ne": "1998-01-02", "club": "Toulouse"})
        self.assertEqual(joueurs[1]["poste"], "Demis de mêlée")

    def test_poste_de_coach_vacant(self):
        self.assertEqual(effectifs.entraineur(page('<table class="infobox"><tr><th>Head coach</th><td>Vacant</td></tr></table>')), "")


class Lol(unittest.TestCase):
    def test_le_bon_jeu(self):
        html = lol("Counter-Strike 2", "abcde") + lol("League of Legends (LFL)", "fghij") + lol("League of Legends (LEC)", "klmno")
        joueurs = effectifs.lol(page(html))["joueurs"]
        self.assertEqual([(j["pseudo"], j["poste"]) for j in joueurs], [("k", "Top"), ("l", "Jungle"), ("m", "Mid"), ("n", "Bot"), ("o", "Support")])
        self.assertEqual(joueurs[0]["pays"], "FR")

    def test_effectif_incomplet_ou_autre_jeu(self):
        self.assertIsNone(effectifs.lol(page(lol("League of Legends", "ab") + lol("Valorant", "abcde"))))

    def test_coach(self):
        roster = '<table class="toccolours"><tr><th colspan="2">T1 League of Legends roster</th></tr><tr><td></td><td>Head coach<br>Kim "Roach" Kang-hee<br>Assistant coach(es)<br>X</td></tr></table>'
        html = '<table class="sortable"><tr><th>Role</th><th>Handle</th><th>Name</th><th>Nationality</th></tr>' + "".join(
            f"<tr><td>{r}</td><td>{p}</td><td>Nom</td><td>South Korea</td></tr>" for r, p in
            [("Support", "Keria"), ("Top", "Zeus"), ("Top", "Vieux (I)"), ("Jungle", "Oner"), ("Mid", "Faker"), ("Bot", "Peyz")]) + "</table>" + roster
        equipe = effectifs.lol(page(html))
        self.assertEqual(equipe["coach"], 'Kim "Roach" Kang-hee')
        self.assertEqual([j["pseudo"] for j in equipe["joueurs"]], ["Zeus", "Oner", "Faker", "Peyz", "Keria"])

    def test_pandascore(self):
        joueurs = [{"name": n, "first_name": "A", "last_name": n, "role": r, "nationality": "FR", "active": True} for n, r in zip("abcde", ["sup", "adc", "mid", "jun", "top"])]
        with mock.patch("maj.lire", return_value=[{"name": "Shifters Academy", "players": joueurs}, {"name": "Shifters", "players": joueurs}]) as lire:
            equipe = effectifs.pandascore(["Shifters"], "cle")["Shifters"]
        self.assertEqual([(j["pseudo"], j["poste"]) for j in equipe["joueurs"]], [("e", "Top"), ("d", "Jungle"), ("c", "Mid"), ("b", "Bot"), ("a", "Support")])
        self.assertNotIn("cle", lire.call_args.args[0])


class Selections(unittest.TestCase):
    def test_volley(self):
        lignes = "".join(f"<li>{i} Joueur Numéro{i}{' (c)' if i == 3 else ''} {p}</li>" for i, p in enumerate(["OS", "S", "L", "OP", "MB", "OH", "MB", "S", "OS", "L"], 1))
        html = f"<h3>France</h3><p>Head coach: Andrea Giani</p><ul>{lignes}</ul><h3>Narnia</h3><ul>{lignes}</ul>"
        resultat = effectifs.selections(html, "volley")
        self.assertEqual(list(resultat), ["France"])
        self.assertEqual(resultat["France"]["coach"], "Andrea Giani")
        self.assertEqual(len(resultat["France"]["joueurs"]), 10)
        self.assertEqual(resultat["France"]["joueurs"][0], {"nom": "Joueur Numéro2", "numero": "2", "poste": "Passe"})

    def test_hand(self):
        lignes = "".join(f"<tr><td>{i}</td><td>GK</td><td>Gardien {i}</td><td>(1990-05-01) 1 May 1990 (aged 36)</td><td>1.97 m</td><td>12</td><td>3</td><td>Paris (loan)</td></tr>" for i in range(1, 12))
        html = f"<h3>Germany</h3><p>Head coach: Alfreð Gíslason</p><table><tr><th>No.</th><th>Pos.</th><th>Name</th><th>Date of birth (age)</th><th>Height</th><th>App.</th><th>Goals</th><th>Club</th></tr>{lignes}</table>"
        self.assertEqual(effectifs.selections(html, "handball")["Allemagne"]["joueurs"][0],
                         {"nom": "Gardien 1", "poste": "But", "numero": "1", "ne": "1990-05-01", "taille": 197, "selections": 12, "buts": 3, "club": "Paris"})

    def test_tournois_du_plus_recent_au_plus_ancien(self):
        titres = [p[0] for p in effectifs.pages_tournois("handball", {"Hommes"}, date(2026, 12, 31))]
        self.assertEqual(titres[0], "2027 World Men's Handball Championship squads")
        self.assertNotIn("2028 European Men's Handball Championship squads", titres)


class Compositions(unittest.TestCase):
    def test_numero_espn(self):
        base = {"sport": "rugby", "competition": "top14", "status": "upcoming", "time": "21:00"}
        evenements = [{**base, "id": "a", "title": "Stade Toulousain – RC Toulon (J15)", "date": "2027-01-03"},
                      {**base, "id": "loin", "title": "Stade Toulousain – RC Toulon (J20)", "date": "2027-03-03"}]
        cotes = [{"homeAway": "away", "team": {"displayName": "RC Toulon"}}, {"homeAway": "home", "team": {"displayName": "Stade Toulousain"}}]
        with mock.patch("maj.lire", return_value={"events": [{"id": "77", "date": "2027-01-03T20:00Z", "competitions": [{"competitors": cotes}]}]}) as lire:
            self.assertEqual(effectifs.compos(evenements, date(2026, 12, 31), {}), {"a": "270559/77"})
            self.assertEqual(effectifs.compos(evenements, date(2026, 12, 31), {"a": "1/2", "vieux": "1/3"}), {"a": "1/2"})
        self.assertEqual(lire.call_count, 1)


class Coachs(unittest.TestCase):
    def test_en_poste(self):
        jour = date(2027, 1, 1)
        for texte, attendu in {"Juan Carlos Ferrero (2019–2025)\nSamuel López (2024–present)": "Samuel López", "Bob Bowman, Nicolas Castel": "Bob Bowman et Nicolas Castel",
                               "Carlos Martínez Comet (Dec 2025-)": "Carlos Martínez Comet", "Jean Dupont (2019–21, 2023)": "", "": ""}.items():
            self.assertEqual(effectifs.en_poste(texte, jour), attendu)

    def test_homonyme(self):
        boite = '<table class="infobox"><tr><th>{}</th><td>x</td></tr><tr><th>Coach(es)</th><td>Jean Dupont</td></tr></table>'
        self.assertEqual(effectifs.coach_sportif(boite.format("Prize money"), "tennis"), "Jean Dupont")
        self.assertIsNone(effectifs.coach_sportif(boite.format("Political party"), "tennis"))

    def test_lec_seulement_si_l_effectif_est_a_jour(self):
        ligne = "<tr><td>{}</td><td>Spring 2013</td><td>A</td><td>B</td><td>C</td><td>D</td><td>{}</td><td>Coach {}</td></tr>"
        html = ('<table><tr><th rowspan="2">Team</th><th rowspan="2">Debut</th><th colspan="5">Roster</th><th rowspan="2">Head coach</th></tr>'
                "<tr><th>Top</th><th>Jungle</th><th>Mid</th><th>Bot</th><th>Support</th></tr>" + ligne.format("Un", "E", 1) + ligne.format("Deux", "Z", 2) + "</table>")
        equipes = {f"esport::{n}": [{"joueurs": [{"pseudo": p} for p in "abcde"]}] for n in ("Un", "Deux")}
        self.assertEqual(effectifs.coachs_lec(page(html), equipes), {"Un": "Coach 1"})


if __name__ == "__main__":
    unittest.main()
