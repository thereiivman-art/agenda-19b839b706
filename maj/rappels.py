"""Écrit rappels/<id>-<minutes>.ics : un fichier de calendrier avec alerte par match à venir.

L'iPhone n'ouvre la fiche « Ajouter au calendrier » que depuis un vrai fichier en ligne,
pas depuis un fichier fabriqué dans la page : d'où ces fichiers. L'alerte vient ensuite
du calendrier du téléphone, même quand l'appli est fermée.
"""
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

RACINE = Path(__file__).resolve().parent.parent
SITE = "https://thereiivman-art.github.io/matchenda/"
DELAIS = (5, 15, 60)  # minutes avant le début ; les mêmes que RAPPELS dans index.html
PARIS = ZoneInfo("Europe/Paris")


def texte(valeur):
    for avant, apres in (("\\", "\\\\"), (";", "\\;"), (",", "\\,"), ("\n", "\\n")):
        valeur = valeur.replace(avant, apres)
    return valeur


def plie(ligne):
    """Coupe à 75 octets, comme le demande le format, sans couper un caractère."""
    lignes, courante = [], ""
    for c in ligne:
        if len((courante + c).encode()) > 75:
            lignes.append(courante)
            courante = " "
        courante += c
    return "\r\n".join(lignes + [courante])


def fichier(e, minutes):
    debut = datetime.fromisoformat(f"{e['date']}T{e['time']}").replace(tzinfo=PARIS).astimezone(timezone.utc)
    utc = "%Y%m%dT%H%M%SZ"
    lignes = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Matchenda//FR", "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{e['id']}@matchenda",
        f"DTSTAMP:{debut.strftime(utc)}",  # fixe, pour ne pas réécrire les fichiers chaque jour
        f"DTSTART:{debut.strftime(utc)}",
        f"DTEND:{(debut + timedelta(hours=2)).strftime(utc)}",
        f"SUMMARY:{texte(e['title'])}",
        f"LOCATION:{texte(e.get('venue') or '')}",
        f"URL:{SITE}#{e['id']}",
        "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{texte(e['title'])}", f"TRIGGER:-PT{minutes}M", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(plie(ligne) for ligne in lignes) + "\r\n"


def fichiers(evenements):
    return {f"{e['id']}-{m}.ics": fichier(e, m)
            for e in evenements if e["status"] == "upcoming" and ":" in e["time"] and e["time"] != "--:--"
            for m in DELAIS}


def main():
    evenements = json.loads((RACINE / "events.json").read_text(encoding="utf-8"))["events"]
    dossier = RACINE / "rappels"
    shutil.rmtree(dossier, ignore_errors=True)
    dossier.mkdir()
    ecrits = fichiers(evenements)
    for nom, contenu in ecrits.items():
        (dossier / nom).write_bytes(contenu.encode())
    print(len(ecrits), "fichiers de rappel")


if __name__ == "__main__":
    main()
