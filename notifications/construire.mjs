// Écrit partage.js : les passages d'index.html utiles au service de notifications
// (noms des compétitions, chaînes, découpe des titres), pour ne pas les tenir à jour en double.
import {readFileSync, writeFileSync} from "node:fs";

const page = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const passages = [...page.matchAll(/\/\/#partagé\n([\s\S]*?)\/\/#fin/g)].map(m => m[1]);
if(passages.length !== 6) throw new Error(`6 passages partagés attendus dans index.html, ${passages.length} trouvés`);
writeFileSync(new URL("partage.js", import.meta.url),
  "// Fichier produit par construire.mjs, ne pas modifier.\n" + passages.join("\n") +
  "\nexport {BROADCASTERS, compOf, compKey, compLabel, feedersOf, hasTime, joinTitle, maskedTitle, oneLine, teamKeys};\n");
