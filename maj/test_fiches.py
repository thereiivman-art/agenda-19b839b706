import unittest
from datetime import date
from unittest import mock

import fiches


def rencontre(jour, a, b, gagnant, etat="STATUS_FINAL", sets=((6, 4), (7, 5))):
    return {"date": f"{jour}T12:00Z", "status": {"type": {"name": etat, "completed": True}}, "round": {"displayName": "Semifinal"},
            "competitors": [{"athlete": {"displayName": n}, "winner": n == gagnant, "linescores": [{"value": s[i]} for s in sets]}
                            for i, n in enumerate((a, b))]}


def tournoi(*matchs):
    return {"id": "9-2026", "name": "Open de Metz", "groupings": [{"grouping": {"slug": "mens-singles"}, "competitions": list(matchs)}]}


class Fiches(unittest.TestCase):
    def test_courses(self):
        saisons = []
        fiches.ajoute_course(saisons, 2026, {"id": "a"}, {"Un": 1, "Deux": 2})
        fiches.ajoute_course(saisons, 2026, {"id": "b"}, {"Trois": 1, "Un": 0})
        self.assertEqual(saisons[0]["places"], {"Un": [1, 0], "Deux": [2, None], "Trois": [None, 1]})
        fiches.ajoute_course(saisons, 2027, {"id": "c"}, {"Un": 1})
        fiches.ajoute_course(saisons, 2028, {"id": "d"}, {"Un": 1})
        self.assertEqual([s["saison"] for s in saisons], ["2027", "2028"])

    def test_course_relancee(self):
        """Course arrêtée puis relancée : seule la dernière séance compte, et rien n'est redemandé ensuite."""
        def ligne(nom, place):
            return {"rider": {"full_name": nom}, "position": place}

        def lire(url):
            for bout, reponse in (("classification", [ligne("B", 1), ligne("A", 2), ligne("C", None)] if "/r2/" in url else [ligne("A", 1)] * 3),
                                  ("sessions", [{"id": i, "type": "RAC", "status": "FINISHED", "date": f"2026-05-17T1{i[1]}:00"} for i in ("r1", "r2")]),
                                  ("events", [{"id": "gp", "test": False, "date_start": "2026-05-15", "short_name": "CAT", "name": "X"}]),
                                  ("categories", [{"id": "m", "name": "MotoGP™"}]), ("seasons", [{"year": 2026, "id": "s"}])):
                if bout in url:
                    return {"classification": reponse} if bout == "classification" else reponse
        courses = {}
        with mock.patch.object(fiches.maj, "lire", side_effect=lire) as appels:
            fiches.courses_moto(courses, date(2026, 6, 1))
            premiers = appels.call_count
            fiches.courses_moto(courses, date(2026, 6, 1))
        self.assertEqual(courses["motogp"][0]["places"], {"B": [1], "A": [2], "C": [0]})
        self.assertEqual(appels.call_count - premiers, 3)  # saisons, Grands Prix, catégories

    def test_tennis(self):
        page = {"events": [tournoi(rencontre("2026-10-01", "Fils", "Autre", "Autre"),
                                   rencontre("2026-10-03", "Tiers", "Fils", "Fils", "STATUS_RETIRED", ((2, 6),)))]}
        with mock.patch.object(fiches.maj, "lire", return_value=page):
            trouve = fiches.tennis({"Parti": []}, {"Fils"}, "2026-10-02", date(2026, 10, 4))
        self.assertEqual(trouve, {"Fils": [["2026-10-03", "Open de Metz", "demi-finale", "Tiers", "V", "6-2 (abandon)"],
                                           ["2026-10-01", "Open de Metz", "demi-finale", "Autre", "D", "6-4 7-5"]]})

    def test_joueur(self):
        stats = [{"name": "appearances", "value": 14.0}, {"name": "saves", "value": 39.0}, {"name": "goalsConceded", "value": 12.0}]
        j = {"displayName": "Safonov", "jersey": "39", "position": {"abbreviation": "G"}, "statistics": {"splits": {"categories": [{"stats": stats}]}}}
        self.assertEqual(fiches.joueur_foot(j), {"nom": "Safonov", "poste": "Gardien", "numero": "39", "chiffres": [14, 0, 0, 0, 0, 39, 12]})
        self.assertEqual(fiches.joueur_foot({"displayName": "X", "position": None}), {"nom": "X", "poste": ""})


if __name__ == "__main__":
    unittest.main()
