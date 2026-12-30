// Ouvre l'appli dans un vrai navigateur : node --test tests/ecrans.mjs (demande Playwright et Chromium).
// Lancé par .github/workflows/ecrans.yml à chaque pull request.
import assert from "node:assert/strict";
import http from "node:http";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import {after, before, test} from "node:test";
const {chromium, devices} = createRequire(import.meta.url)("playwright");

const RACINE = new URL("../", import.meta.url);
const TYPES = {html:"text/html", js:"text/javascript", json:"application/json", svg:"image/svg+xml", png:"image/png", webmanifest:"application/manifest+json"};
const PREFS = {teams:["rugby::Stade Toulousain", "handball::France"], channels:["canal"]};
const evenements = JSON.parse(readFileSync(new URL("events.json", RACINE), "utf8")).events;
const LIGNE = {id:"essai", sport:"rugby", competition:"top14", title:"Stade Toulousain – RC Toulon (J99)", venue:"Stade", date:"2027-01-02",
  time:"16:00", status:"upcoming", important:true};

let serveur, navigateur, adresse;
before(async () => {
  serveur = http.createServer((demande, reponse) => {
    const chemin = decodeURIComponent(new URL(demande.url, "http://x").pathname).slice(1) || "index.html";
    try {
      const contenu = readFileSync(new URL(chemin, RACINE));
      reponse.writeHead(200, {"Content-Type":TYPES[chemin.split(".").pop()] || "application/octet-stream"}).end(contenu);
    } catch { reponse.writeHead(404).end(); }
  });
  await new Promise(suite => serveur.listen(0, "127.0.0.1", suite));
  adresse = `http://localhost:${serveur.address().port}/`;
  navigateur = await chromium.launch();
});
after(async () => { await navigateur?.close(); serveur?.close(); });

const TELEPHONE = {...devices["iPhone 14"]}, PC = {viewport:{width:1440, height:900}};
delete TELEPHONE.defaultBrowserType;

// Page ouverte à une date fixe, avec la liste de ses erreurs. ajout : évènement ajouté au calendrier.
async function ouvre(t, ecran, {quand = "2027-01-02T10:00:00+01:00", ajout, cache = false} = {}){
  const contexte = await navigateur.newContext({...ecran, locale:"fr-FR", timezoneId:"Europe/Paris", serviceWorkers:cache ? "allow" : "block"});
  t.after(() => contexte.close());
  await contexte.addInitScript(p => localStorage.setItem("agenda-sportif-prefs-v1", JSON.stringify(p)), PREFS);
  const page = await contexte.newPage(), erreurs = [];
  page.on("pageerror", e => erreurs.push(e.message));
  if(ajout) await page.route("**/events.json*", r => r.fulfill({json:{updatedAt:quand, events:[...evenements, ajout]}}));
  if(quand) await page.clock.setFixedTime(new Date(quand));
  await page.goto(adresse);
  await page.locator("#main .hero").waitFor();
  return {page, contexte, erreurs, texte:async () => (await page.locator("#main").innerText()).replace(/\s+/g, " ")};
}

test("chaque compétition du calendrier existe dans l'appli", () => {
  const page = readFileSync(new URL("index.html", RACINE), "utf8");
  const debut = page.indexOf("var SPORTS"), sports = page.slice(debut, page.indexOf("\n  ];", debut));
  const inconnues = [...new Set(evenements.flatMap(e => [e.sport, e.competition]))].filter(id => !sports.includes(`id:"${id}"`));
  assert.deepEqual(inconnues, []);
});

for(const [nom, ecran] of [["téléphone", TELEPHONE], ["PC", PC]]){
  test(`les écrans s'ouvrent sans erreur sur ${nom}`, async t => {
    const {page, erreurs, texte} = await ouvre(t, ecran);
    for(const vue of ["calendar", "results", "settings", "home"]){
      await page.locator(`#tabbar [data-go="${vue}"]`).click();
      await page.waitForTimeout(200);
      assert.ok((await texte()).length > 80, `${vue} est vide`);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${vue} déborde`);
    }
    await page.locator(".hero .open").click();
    await page.locator("#closeSheet").click();
    assert.deepEqual(erreurs, []);
  });
}

test("recherche : une équipe, une date", async t => {
  const {page, erreurs} = await ouvre(t, TELEPHONE, {ajout:{...LIGNE, date:"2027-01-03"}});
  await page.locator('[data-go="search"]').first().click();
  for(const mots of ["toulouse", "demain", "toulon demain"]){
    await page.fill("#query", mots);
    await page.waitForTimeout(200);
    assert.match((await page.locator("#results").innerText()).replace(/\s+/g, " "), /Stade Toulousain – RC Toulon/, mots);
  }
  assert.deepEqual(erreurs, []);
});

test("match commencé : en cours, puis résultat à venir", async t => {
  const pendant = await ouvre(t, TELEPHONE, {quand:"2027-01-02T16:30:00+01:00", ajout:LIGNE});
  assert.match(await pendant.texte(), /en cours/);
  const apres = await ouvre(t, TELEPHONE, {quand:"2027-01-02T20:00:00+01:00", ajout:LIGNE});
  assert.match(await apres.texte(), /16:00 résultat à venir Top 14 Stade Toulousain – RC Toulon/);
});

test("s'ouvre sans réseau", async t => {
  const {page, contexte, texte} = await ouvre(t, TELEPHONE, {quand:null, cache:true});
  await page.evaluate(() => navigator.serviceWorker.ready);
  await contexte.setOffline(true);
  await page.reload();
  await page.locator("#main .hero").waitFor();
  assert.match(await texte(), /^Hors ligne\. Calendrier du /);
});
