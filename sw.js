// Affiche les notifications envoyées par notifications/worker.js. Ne garde aucune page en
// mémoire : l'appli se met à jour en relisant sa page en ligne (voir checkUpdate dans index.html).
self.addEventListener("install", function(){ self.skipWaiting(); });

self.addEventListener("push", function(ev){
  var n = ev.data.json().notification;
  ev.waitUntil(self.registration.showNotification(n.title, {body:n.body, lang:n.lang, tag:n.tag, icon:"logo-512.png", data:n.navigate}));
});

self.addEventListener("notificationclick", function(ev){
  ev.notification.close();
  var url = ev.notification.data;
  ev.waitUntil(self.clients.matchAll({type:"window", includeUncontrolled:true}).then(function(pages){
    if(!pages.length) return self.clients.openWindow(url);
    pages[0].postMessage({open:url}); // l'appli est déjà là : elle ouvre la fiche elle-même
    return pages[0].focus();
  }));
});
