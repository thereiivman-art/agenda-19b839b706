"""Tests de combattants.py : python3 -m unittest discover maj"""
import unittest
from datetime import date

import combattants as c

BOXEUR = """<table class="infobox"><tr><th>Nickname(s)</th><td>The Test<sup class="reference">[1]</sup></td></tr>
<tr><th>Born</th><td><span class="bday">1990-02-03</span></td></tr><tr><th>Height</th><td>5&nbsp;ft 11&nbsp;in (180&nbsp;cm)</td></tr>
<tr><th>Reach</th><td>71 in (180 cm)</td></tr><tr><th>Weight(s)</th><td>Middleweight<br>Light-heavyweight</td></tr>
<tr><th>Stance</th><td>Southpaw</td></tr></table>
<h2>Exhibition boxing record</h2><table><tr><th>No.</th><th>Result</th><th>Opponent</th><th>Date</th></tr>
<tr><td>1</td><td>Win</td><td>Un Youtubeur</td><td>1 Jan 2027</td></tr></table>
<h2>Professional boxing record</h2><table class="wikitable"><tr><th>No.</th><th>Result</th><th>Record</th><th>Opponent</th><th>Type</th>
<th>Round, time</th><th>Date</th><th>Location</th><th>Notes</th></tr>
<tr><td>3</td><td>Loss</td><td>2–1</td><td>C</td><td>UD</td><td>12</td><td>3 Dec 2026</td><td>X</td>
<td>Lost WBA (Super), and WBC super-middleweight titles</td></tr>
<tr><td>2</td><td>Win</td><td>2–0</td><td>B</td><td>TKO</td><td>3 (12), 1:00</td><td>23 May 2026</td><td>X</td>
<td>Retained WBC super-middleweight title;<br>Won WBA (Super) super-middleweight title</td></tr>
<tr><td>1</td><td>Win</td><td>1–0</td><td>A</td><td>KO</td><td>1 (4)</td><td>1 Jan 2025</td><td>X</td>
<td>Won WBC Silver and vacant WBC interim super-middleweight titles</td></tr></table>"""

KICK = """<h2>Freestyle wrestling record</h2><table><tr><th>Res.</th><th>Opponent</th><th>Date</th></tr>
<tr><td>Win</td><td>Z</td><td>2026-12-19</td></tr></table>
<h2>Kickboxing record</h2><table><tr><th>Date</th><th>Result</th><th>Opponent</th><th>Event</th><th>Method</th><th>Round</th></tr>
<tr><td rowspan="2">2026-01-02</td><td>Win</td><td>B</td><td>ONE 1</td><td>Decision (Unanimous)</td><td>5</td></tr>
<tr><td>Win</td><td>A</td><td>ONE 1</td><td>KO (Head kick)</td><td>1</td></tr>
<tr><td colspan="6">Wins the ONE Lightweight Kickboxing World Championship.</td></tr></table>"""


class Pages(unittest.TestCase):
    def test_boxeur(self):
        f = c.lit_page(BOXEUR, "boxe")
        self.assertEqual((f["surnom"], f["ne"], f["taille"], f["allonge"], f["garde"]), ("The Test", "1990-02-03", 180, 180, "gaucher"))
        self.assertEqual(f["poids"], "Super-moyens, 76,2 kg au plus")  # celui du dernier titre, pas le plus lourd de la page
        self.assertEqual((f["bilan"], f["ko"]), ([2, 1, 0, 0], 2))
        self.assertEqual(f["titres"], [["2026", "WBA super-moyens"], ["2025", "WBC super-moyens par intérim"]])
        self.assertEqual(f["combats"][0], ["2026-12-03", "C", "D", "décision unanime", 12, "perd les titres WBA et WBC super-moyens"])
        self.assertEqual(f["combats"][1][5], "conserve le titre WBC super-moyens ; gagne le titre WBA super-moyens")

    def test_kickboxing_et_autres_sports(self):
        f = c.lit_page(KICK, "mma")  # la lutte, plus récente, ne compte pas ; deux combats le même soir
        self.assertEqual([x[1:5] for x in f["combats"]], [["B", "V", "décision unanime", 5], ["A", "V", "KO", 1]])
        self.assertEqual(f["titres"], [["2026", "ONE poids légers kickboxing"]])
        self.assertIsNone(c.lit_page("<p>Une ville</p>", "mma"))

    def test_titres(self):
        self.assertEqual(c.enjeu("Won the vacant UFC Women's Flyweight Championship. Performance of the Night.", "mma"),
                         (["UFC poids mouches"], "gagne le titre UFC poids mouches"))
        self.assertEqual(c.enjeu("Welterweight debut. UFC title eliminator.", "mma"), ([], ""))
        self.assertEqual(c.enjeu("Won vacant WBO Inter-Continental and IBF European lightweight titles", "boxe"), ([], ""))


class Qui(unittest.TestCase):
    def test_noms(self):
        tables = {"ufc": {"groupes": [{"lignes": [{"nom": n} for n in ("Natália Silva", "Jean Silva", "Ciryl Gane")]}]},
                  "one": {"groupes": [{"lignes": [{"nom": "Joshua Pacio"}]}]},
                  "wbc": {"groupes": [{"lignes": [{"nom": "Canelo Alvarez"}]}]}}
        evenements = [
            {"sport": "mma", "competition": "ufc", "title": "UFC 332 — Silva vs. Wang 2 (titre vacant)", "date": "2026-10-04", "status": "finished"},
            {"sport": "mma", "competition": "one", "title": "ONE 1 — Gane vs. Pacio", "date": "2026-10-05", "status": "finished"},
            {"sport": "boxe", "competition": "wbc", "title": "Canelo Álvarez – Christian Mbilli (titre WBC)", "date": "2026-10-31", "status": "finished"}]
        soiree = lambda e: ["Natalia Silva", "Wang Cong"] if e["competition"] == "ufc" else []
        self.assertEqual(c.qui(evenements, tables, {}, soiree), {
            "mma": {"Gane": "Ciryl Gane", "Jean Silva": "Jean Silva", "Pacio": "Joshua Pacio", "Silva": "Natália Silva", "Wang": "Wang Cong"},
            "boxe": {"Canelo Álvarez": "Canelo Alvarez", "Christian Mbilli": "Christian Mbilli"}})

    def test_relire(self):
        jour, f = date(2027, 1, 10), {"vu": "2027-01-05", "combats": [["2026-06-01"]]}
        self.assertTrue(c.a_relire(None, None, jour))
        self.assertFalse(c.a_relire(f, None, jour))
        self.assertTrue(c.a_relire(f, "2027-01-09", jour))    # combat pas encore sur sa page
        self.assertFalse(c.a_relire({**f, "combats": [["2027-01-08"]]}, "2027-01-09", jour))
        self.assertTrue(c.a_relire({**f, "vu": "2026-12-01"}, None, jour))


if __name__ == "__main__":
    unittest.main()
