"""Tests hors ligne : python3 -m unittest discover maj"""
import unittest

import rappels


def ev(**autres):
    return {"id": "evt-1", "title": "Pau – Sale, J4 ; Hameau", "venue": "Pau", "date": "2027-01-16",
            "time": "14:00", "status": "upcoming", **autres}


class Rappels(unittest.TestCase):
    def test_un_fichier_par_delai(self):
        self.assertEqual(list(rappels.fichiers([ev()])), ["evt-1-5.ics", "evt-1-15.ics", "evt-1-60.ics"])

    def test_ni_termine_ni_sans_horaire(self):
        self.assertEqual(rappels.fichiers([ev(status="finished"), ev(time="--:--")]), {})

    def test_heure_de_paris_en_utc(self):
        self.assertIn("DTSTART:20270116T130000Z\r\n", rappels.fichier(ev(), 15))
        self.assertIn("DTSTART:20270716T120000Z\r\n", rappels.fichier(ev(date="2027-07-16"), 15))

    def test_alerte_et_texte(self):
        f = rappels.fichier(ev(), 15)
        self.assertIn("TRIGGER:-PT15M\r\n", f)
        self.assertIn("SUMMARY:Pau – Sale\\, J4 \\; Hameau\r\n", f)

    def test_lignes_de_75_octets(self):
        f = rappels.fichier(ev(title="é" * 200), 5)
        self.assertTrue(all(len(ligne.encode()) <= 75 for ligne in f.split("\r\n")))
        self.assertIn("é" * 200, f.replace("\r\n ", ""))


if __name__ == "__main__":
    unittest.main()
