// Envoi d'une notification web : chiffrement RFC 8291 et signature VAPID (RFC 8292),
// avec le seul WebCrypto. Le service de notifications du téléphone ne peut pas lire le contenu.
const enc = new TextEncoder();

export function versBase64url(octets){ return btoa(String.fromCharCode(...new Uint8Array(octets))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); }
export function depuisBase64url(s){ return Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0)); }
function colle(...morceaux){
  const tout = new Uint8Array(morceaux.reduce((n, m) => n + m.length, 0));
  let i = 0;
  for(const m of morceaux){ tout.set(m, i); i += m.length; }
  return tout;
}
async function hkdf(sel, cle, info, longueur){
  const k = await crypto.subtle.importKey("raw", cle, "HKDF", false, ["deriveBits"]);
  return new Uint8Array(await crypto.subtle.deriveBits({name:"HKDF", hash:"SHA-256", salt:sel, info}, k, longueur * 8));
}

export async function chiffre(message, p256dh, auth){
  const cleTelephone = depuisBase64url(p256dh);
  const courbe = {name:"ECDH", namedCurve:"P-256"};
  const paire = await crypto.subtle.generateKey(courbe, true, ["deriveBits"]);
  const clePublique = new Uint8Array(await crypto.subtle.exportKey("raw", paire.publicKey));
  const secret = new Uint8Array(await crypto.subtle.deriveBits(
    {name:"ECDH", public:await crypto.subtle.importKey("raw", cleTelephone, courbe, false, [])}, paire.privateKey, 256));
  const ikm = await hkdf(depuisBase64url(auth), secret, colle(enc.encode("WebPush: info\0"), cleTelephone, clePublique), 32);
  const sel = crypto.getRandomValues(new Uint8Array(16));
  const cle = await crypto.subtle.importKey("raw", await hkdf(sel, ikm, enc.encode("Content-Encoding: aes128gcm\0"), 16), "AES-GCM", false, ["encrypt"]);
  const nonce = await hkdf(sel, ikm, enc.encode("Content-Encoding: nonce\0"), 12);
  const corps = new Uint8Array(await crypto.subtle.encrypt({name:"AES-GCM", iv:nonce}, cle, colle(enc.encode(message), [2])));
  return colle(sel, [0, 0, 16, 0], [clePublique.length], clePublique, corps); // taille de bloc : 4096
}

export async function nouvellesCles(){
  const paire = await crypto.subtle.generateKey({name:"ECDSA", namedCurve:"P-256"}, true, ["sign", "verify"]);
  return {publique:versBase64url(await crypto.subtle.exportKey("raw", paire.publicKey)), privee:await crypto.subtle.exportKey("jwk", paire.privateKey)};
}

async function signature(adresse, cles, site){
  const json = o => versBase64url(enc.encode(JSON.stringify(o)));
  const jeton = json({typ:"JWT", alg:"ES256"}) + "." + json({aud:new URL(adresse).origin, exp:Math.floor(Date.now() / 1000) + 12 * 3600, sub:site});
  const cle = await crypto.subtle.importKey("jwk", cles.privee, {name:"ECDSA", namedCurve:"P-256"}, false, ["sign"]);
  const signe = await crypto.subtle.sign({name:"ECDSA", hash:"SHA-256"}, cle, enc.encode(jeton));
  return `vapid t=${jeton}.${versBase64url(signe)}, k=${cles.publique}`;
}

// Format « declarative web push » : l'iPhone (iOS 18.4 et suivants) l'affiche même sans réveiller sw.js.
export async function envoie(abonne, message, cles, site){
  const charge = JSON.stringify({web_push:8030, notification:{
    title:message.titre, body:message.corps, lang:"fr", tag:message.cles[0], navigate:site + (message.id ? "#" + message.id : "")
  }});
  return fetch(abonne.adresse, {
    method:"POST",
    headers:{Authorization:await signature(abonne.adresse, cles, site), "Content-Encoding":"aes128gcm", "Content-Type":"application/octet-stream", TTL:"900", Urgency:"high"},
    body:await chiffre(charge, abonne.p256dh, abonne.auth)
  });
}
