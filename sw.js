// lookads.lk service worker — public shell only.
// Never cache Supabase, auth, admin, or any API/non-GET request.
const CACHE='lookads-shell-v1';
const SHELL=['/','/index.html','/manifest.webmanifest','/icon.svg','/offline.html','/robots.txt'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{
  const url=new URL(e.request.url);
  if(e.request.method!=='GET')return;
  if(url.hostname.endsWith('supabase.co'))return;
  if(url.pathname.startsWith('/admin'))return;
  if(url.pathname.includes('/auth/')||url.pathname.includes('/rest/')||url.pathname.includes('/storage/'))return;
  if(url.origin!==location.origin)return;
  if(e.request.mode==='navigate'){
    e.respondWith(fetch(e.request).then(r=>{const copy=r.clone();caches.open(CACHE).then(c=>c.put('/index.html',copy));return r}).catch(()=>caches.match('/index.html').then(r=>r||caches.match('/offline.html'))));
    return;
  }
  e.respondWith(caches.match(e.request).then(hit=>hit||fetch(e.request).then(r=>{if(r.ok&&SHELL.includes(url.pathname)){const copy=r.clone();caches.open(CACHE).then(c=>c.put(e.request,copy))}return r})));
});
