const files=['/','/ui.js','/manifest.webmanifest']
self.oninstall=e=>e.waitUntil(caches.open('shell1').then(c=>c.addAll(files)))
self.onfetch=e=>{
 if(files.includes(new URL(e.request.url).pathname)) e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)))
}
