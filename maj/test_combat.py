"""Tests hors ligne : python3 -m unittest discover maj"""
import unittest

import combat as c


def categorie(titre, champion="C", premier="Tom Aspinall"):
    rangs = "".join(f"\n|-\n! {n}\n| {{{{flagicon|USA}}}}\n| {premier if n == 1 else f'Numéro {n}'}\n| align=center| 15–3<br>(1 NC)"
                    for n in range(1, 8))
    return (f"\n=== {titre} ===\nRankings released on December 12, 2026, after [[UFC 335]].<ref>a\n|b</ref>\n{{|\n! Rank\n|-"
            f"\n! style=\"background:gold\"|{{{{Tooltip|{champion}|Champion}}}}\n| {{{{flagicon|FRA}}}}\n| [[Ciryl Gane (fighter)|Ciryl Gane]]"
            f"\n| align=\"center\" | 15-2{rangs}\n|}}")


class Ufc(unittest.TestCase):
    TITRES = ["Heavyweight", "Light Heavyweight", "Middleweight", "Welterweight", "Lightweight", "Featherweight",
              "Bantamweight", "Women's Flyweight"]

    def test_table(self):
        source = "".join(map(categorie, self.TITRES)) + categorie("Heavyweight", "IC", "Du jury")
        table = c.table_ufc(source)
        self.assertEqual(table["saison"], "Classement du 12 décembre 2026")
        lourds, femmes = table["groupes"][0]["lignes"], table["groupes"][-1]
        self.assertEqual(lourds[0], {"rang": "C", "nom": "Ciryl Gane", "valeurs": ["15–2"],
                                     "detail": "Champion par intérim", "pays": "FR"})
        self.assertEqual((lourds[1]["nom"], len(lourds)), ("Du jury", 6))
        self.assertEqual((femmes["nom"], femmes["lignes"][0]["detail"]), ("Poids mouches femmes", "Championne"))

    def test_page_illisible(self):
        with self.assertRaises(ValueError):
            c.table_ufc(categorie("Heavyweight"))


class Champions(unittest.TestCase):
    def test_pfl(self):
        def bloc(nom, organisation="PFL"):
            return (f"\n|-\n|(fighter)|{{{{flagicon|FRA}}}}<br>{{{{small|French}}}}\n|{nom}"
                    f"\n|[[Organisation|{organisation}]]\n|August 1, 2026 \t\n|2")
        source = ("==Men==\n===Bantamweight (135 lb, 61 kg)===\n{|" + bloc("Autre", "UFC") + bloc("[[Taylor Lapilus]]")
                  + bloc("''Vacant''") * 3 + "\n|}\n==Women==\n===Flyweight (125 lb)===" + bloc("B"))
        hommes, femmes = c.table_pfl(source)["groupes"]
        self.assertEqual(hommes["lignes"][:2], [
            {"rang": "", "nom": "Taylor Lapilus", "valeurs": [], "detail": "Poids coqs · depuis le 1er août 2026", "pays": "FR"},
            {"rang": "", "nom": "Titre vacant", "valeurs": [], "detail": "Poids coqs"}])
        self.assertEqual((femmes["nom"], femmes["lignes"][0]["detail"]), ("Femmes", "Poids mouches · depuis le 1er août 2026"))

    def test_one_champion_sur_deux_lignes(self):
        def bloc(categorie, tenant="", depuis="Jun 19, 2026"):
            return f"\n|-\n! align=left |{categorie}<br />{{{{small|{{{{convert|225|lb}}}}}}}}{tenant}\n| align=center |[[Soirée|{depuis}]]\n| align=center |\n|0"
        vacants = bloc("Heavyweight", "\n| rowspan=\"4\" | ''Vacant''") + "".join(map(bloc, ("Middleweight", "Welterweight", "Lightweight")))
        source = ("\n{|\n|+ Men\n!Division\n|-\n! colspan=\"5\" align=center |Mixed martial arts" + vacants
                  + "\n|-\n! colspan=\"5\" align=center |Kickboxing" + bloc("Heavyweight", "\n| rowspan=2|{{nowrap|{{flagicon|UKR}} [[Roman Kryklia]]}}")
                  + bloc("Light Heavyweight", depuis="Nov 16, 2019") + "\n|}")
        mma, kick = c.table_one(source)["groupes"]
        self.assertEqual([l["nom"] for l in mma["lignes"]], ["Titre vacant"] * 4)
        self.assertEqual([(l["nom"], l["detail"], l["pays"]) for l in kick["lignes"]],
                         [("Roman Kryklia", "Poids lourds · depuis le 19 juin 2026", "UA"),
                          ("Roman Kryklia", "Mi-lourds · depuis le 16 novembre 2019", "UA")])


class Boxe(unittest.TestCase):
    def test_super_champion_avant_regular(self):
        def regne(code, poids, nom, en_cours=True):
            return {"period": {"begins": "2026-12-11", "current": en_cours}, "champion": {"name": {"first": "A", "last": nom}},
                    "title": {"weight": {"class": poids}, "org": {"name": {"abbreviation": code}}}}
        regnes = [regne(f, p.title(), "Autre") for f in ("WBA", "WBC", "IBF", "WBO") for p in list(c.BOXE)[2:12]]
        regnes += [regne("WBAS", "Heavyweight", "Joshua"), regne("WBAR", "Heavyweight", "Gassiev"),
                   regne("WBC", "Heavyweight", "Ancien", False)]
        lignes = c.champions_boxe(regnes)
        self.assertEqual((lignes["wba"][0]["nom"], lignes["wba"][0]["detail"]), ("A Joshua", "Poids lourds · depuis le 11 décembre 2026"))
        self.assertEqual(lignes["wbc"][0]["nom"], "Titre vacant")

    def test_championnes(self):
        cellule = '\n| rowspan="2" align="center" |[[Caroline Dubois (boxer)|Caroline Dubois]]<br>14–0–1<ref name=x/><br>December 11, 2024<ref>du\n|March 1, 2025</ref>'
        source = "".join(f"\n== {p.capitalize()} (1 lb) ==\n{{{{WBCstart}}}}" + "\n| align=\"center\" |vacant" + cellule * 4 + "\n|-" + cellule + "{{end}}"
                         for p in list(c.BOXE)[2:12])
        lignes = c.championnes_boxe(source)
        self.assertEqual(lignes["wba"][0]["nom"], "Titre vacant")
        self.assertEqual((lignes["wbo"][0]["nom"], lignes["wbo"][0]["detail"]), ("Caroline Dubois", "Lourds-légers · depuis le 11 décembre 2024"))
        self.assertEqual(len(lignes["wbc"]), 10)
