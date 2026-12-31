// Quoi envoyer, à qui et quand. Aucun accès au réseau : tout se teste avec `node --test`.
import {BROADCASTERS, compOf, compKey, compLabel, feedersOf, hasTime, joinTitle, maskedTitle, teamKeys} from "./partage.js";

const MINUTE = 60000;
const FIN_DE_NUIT = 5;    // comme NIGHT_END dans index.html : la nuit appartient à la veille
const FIN_DU_SILENCE = 8; // l'option « pas la nuit » se tait de minuit à 8 h
export const DELAIS = [5, 15, 60, "veille"];

/* ---------- Heures de Paris ---------- */

// "2027-01-02 21:00"
export function aParis(ms){ return new Date(ms).toLocaleString("sv-SE", {timeZone:"Europe/Paris"}).slice(0, 16); }
function decalage(ms){ return Date.parse(aParis(ms).replace(" ", "T") + "Z") - Math.floor(ms / MINUTE) * MINUTE; }
export function depuisParis(date, heure){
  const brut = Date.parse(`${date}T${heure}Z`);
  return brut - decalage(brut - decalage(brut));
}
function jourAvant(date){ return new Date(Date.parse(date + "T12:00Z") - 86400000).toISOString().slice(0, 10); }
function deNuit(e){ return hasTime(e) ? Number(e.time.slice(0, 2)) < FIN_DE_NUIT : /nuit du \d+ au \d+/.test(e.title); }
export function jourDe(e){ return deNuit(e) ? jourAvant(e.date) : e.date; }

/* ---------- Réglages envoyés par l'appli ---------- */

const texte = v => typeof v === "string" && v.length < 100;
const liste = (v, garde) => Array.isArray(v) ? v.filter(garde).slice(0, 300) : [];

// Ne garde que ce qui est attendu : la requête peut venir de n'importe qui.
export function nettoie(r){
  r = r && typeof r === "object" ? r : {};
  const evenements = {};
  for(const [id, delais] of Object.entries(r.evenements || {}).slice(0, 300))
    if(texte(id)) evenements[id] = liste(delais, d => DELAIS.includes(d));
  return {
    delais: liste(r.delais, d => DELAIS.includes(d)),
    equipes: liste(r.equipes, texte),
    competitions: liste(r.competitions, texte),
    pilotes: liste(r.pilotes, texte), // compétitions des pilotes suivis
    coupees: liste(r.coupees, texte),
    importants: !!r.importants, matin: !!r.matin, resumes: !!r.resumes, silence: !!r.silence,
    masque: r.masque !== false, vus: liste(r.vus, texte), // résultats masqués dans l'appli, sauf ceux déjà vus
    evenements
  };
}

function interesse(e, r){
  const cle = compKey(e.sport, e.competition);
  if(r.coupees.includes(cle)) return false;
  const suivi = teamKeys(e).some(k => r.equipes.includes(k));
  if(e.followOnly && !suivi) return false; // premiers tours de tennis
  // Des compétitions choisies dans un sport : les matchs à ne pas manquer des autres ne comptent plus. Même règle que notifDelays.
  const restreint = r.competitions.some(c => c.startsWith(e.sport + "::"));
  return (r.importants && !!e.important && !restreint) || r.competitions.includes(cle) || r.pilotes.includes(cle) || suivi;
}
function choisi(e, r){ return e.id in r.evenements ? r.evenements[e.id].length > 0 : interesse(e, r); }

/* ---------- Messages ---------- */

// « Demi-finale, affiche masquée » tant que l'affiche dévoilerait un qualifié. Même règle que hiddenNames dans index.html.
// Un abonnement enregistré avant ce réglage n'a ni masque ni vus : il est masqué.
function ligne(e, r, evenements){
  const vus = r.vus || [];
  if(r.masque === false || vus.includes("t:" + e.id)) return joinTitle(maskedTitle(e, []));
  return joinTitle(maskedTitle(e, feedersOf(e, evenements).map(f => !!f && !vus.includes(f.id))));
}

function chaine(e){
  const ids = (e.watch ? e : compOf(e.sport, e.competition)).watch || [];
  const b = ids.map(id => BROADCASTERS[id]).find(Boolean);
  return b ? " sur " + b.label.replace(/ \(.*/, "") : "";
}
function competition(e){ return compLabel(e).replace(/ \(.*/, ""); }
function quand(e, delai){
  if(delai !== "veille") return `Dans ${delai === 60 ? "1 h" : delai + " min"}, à ${e.time}`;
  return deNuit(e) ? `Dans la nuit de demain, à ${e.time}` : `Demain à ${e.time}`;
}
function enListe(lignes){
  return lignes.length <= 5 ? lignes.join("\n") : lignes.slice(0, 4).join("\n") + `\net ${lignes.length - 4} autres`;
}

// Chaque message : {cles, titre, corps, id}. Les clés évitent d'envoyer deux fois la même chose.
export function aEnvoyer(evenements, r, maintenant){
  const messages = [], paris = aParis(maintenant), aujourdhui = paris.slice(0, 10), heure = Number(paris.slice(11, 13));
  const silence = r.silence && heure < FIN_DU_SILENCE;

  const groupes = new Map(); // même délai et même heure de début
  for(const e of evenements){
    if(e.status !== "upcoming" || !hasTime(e)) continue;
    const perso = e.id in r.evenements;
    if(silence && !perso) continue;
    const debut = depuisParis(e.date, e.time);
    for(const delai of perso ? r.evenements[e.id] : interesse(e, r) ? r.delais : []){
      const prevu = delai === "veille" ? depuisParis(jourAvant(jourDe(e)), "20:00") : debut - delai * MINUTE;
      // 10 minutes de marge si un envoi échoue ; au-delà, le rappel n'a plus de sens.
      if(maintenant < prevu || maintenant >= debut || maintenant - prevu >= 10 * MINUTE) continue;
      const g = `${delai}|${debut}`;
      if(!groupes.has(g)) groupes.set(g, []);
      groupes.get(g).push({cle:`${e.id}|${delai}|${debut}`, e, delai});
    }
  }
  for(const g of groupes.values()){
    if(g.length >= 3) messages.push({ // un samedi de Top 14 : un seul message
      cles:g.map(x => x.cle), titre:`${g.length} rendez-vous`, corps:quand(g[0].e, g[0].delai) + "\n" + enListe(g.map(x => ligne(x.e, r, evenements)))
    });
    else for(const {cle, e, delai} of g) messages.push({
      cles:[cle], titre:ligne(e, r, evenements), corps:`${quand(e, delai)}${chaine(e)} (${competition(e)})`, id:e.id
    });
  }

  if(r.matin && heure === 9 && Number(paris.slice(14, 16)) < 30){
    const jour = evenements.filter(e => e.status !== "finished" && jourDe(e) === aujourdhui && choisi(e, r))
      .sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time));
    if(jour.length) messages.push({
      cles:[`matin|${aujourdhui}`], titre:jour.length > 1 ? `Aujourd'hui : ${jour.length} rendez-vous` : "Aujourd'hui",
      corps:enListe(jour.map(e => (hasTime(e) ? e.time + " " : "") + ligne(e, r, evenements))), id:jour.length === 1 ? jour[0].id : undefined
    });
  }
  return messages;
}

// Résumés vidéo parus depuis la dernière fois. Jamais le score.
export function resumesAEnvoyer(evenements, r, nouveaux){
  if(!r.resumes) return [];
  const vus = evenements.filter(e => nouveaux.includes(e.id) && choisi(e, r));
  if(vus.length >= 3) return [{cles:vus.map(e => "resume|" + e.id), titre:`${vus.length} résumés disponibles`, corps:enListe(vus.map(e => ligne(e, r, evenements)))}];
  return vus.map(e => ({cles:["resume|" + e.id], titre:"Résumé disponible", corps:`${ligne(e, r, evenements)} (${competition(e)})`, id:e.id}));
}

// Les évènements des jours utiles. Le match qu'une affiche dévoilerait peut être plus ancien : on note
// seulement son identifiant avant de couper, pour garder un calendrier léger.
export function fenetre(evenements, de, a){
  return evenements.filter(e => e.date >= de && e.date <= a && compOf(e.sport, e.competition))
    .map(e => ({...e, feeders:feedersOf(e, evenements).map(f => f && {id:f.id})}));
}

/* ---------- Mises à jour du calendrier ---------- */

// Heures de Paris où lancer chaque action de .github/workflows : après les matchs du soir, au réveil
// (nuits américaines), à midi et avant la soirée.
const HORAIRES = {
  maj: ["06:30", "12:40", "18:40", "23:25"],
  resumes: ["07:10", "12:15", "19:10", "23:40"],
  tennis: ["00:50", "03:50", "06:50", "09:50", "13:20", "15:50", "19:20", "21:50"]
};
const MOIS_TENNIS = [1, 2, 5, 6, 7, 8, 9]; // l'action s'arrête d'elle-même hors d'un Grand Chelem
export function actionsALancer(maintenant){
  const paris = aParis(maintenant), heure = paris.slice(11), mois = Number(paris.slice(5, 7));
  return Object.keys(HORAIRES).filter(a => HORAIRES[a].includes(heure) && (a !== "tennis" || MOIS_TENNIS.includes(mois)));
}
