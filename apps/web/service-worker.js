/* KOOORA PRO PWA shell. Never cache authenticated or community API responses. */
/* Iteration 52: grouped league feed, full Arabic re-render, lazy team map. */
/* v48: force-replace every cached shell so all returning visitors pick up the TDZ-fixed app.js immediately (the v47 SWR refresh alone left one stale load). 
   v47 (redesign fix): the shell was cache-FIRST while this file stayed
   byte-identical across the redesign deploys, so returning visitors were
   served the pre-redesign app.js/style.css from the v46 cache forever and
   the new sections rendered empty. The cache name is bumped (the activate
   handler deletes v46) and shell assets are now stale-while-revalidate:
   instant from cache, always refreshed from the network in the background. */
const CACHE_NAME='kooora-pro-shell-v49';
const SHELL=['/','/index.html','/style.css','/app.js','/manifest.webmanifest','/offline.html','/icons/icon.svg','/icons/icon-192.png','/icons/icon-512.png','/fonts/cairo-arabic.woff2','/fonts/cairo-latin.woff2'];
self.addEventListener('install',event=>{
 event.waitUntil(caches.open(CACHE_NAME).then(cache=>cache.addAll(SHELL)).then(()=>self.skipWaiting()));
});
self.addEventListener('activate',event=>{
 event.waitUntil((async()=>{
  const keys=await caches.keys();
  await Promise.all(keys.filter(key=>key.startsWith('kooora-pro-shell-')&&key!==CACHE_NAME).map(key=>caches.delete(key)));
  await self.clients.claim();
 })());
});
self.addEventListener('fetch',event=>{
 const request=event.request;
 if(request.method!=='GET')return;
 const url=new URL(request.url);
 if(url.origin!==self.location.origin)return;
 // Public match catalogue only: network first, last successful response as offline fallback.
 if(url.pathname==='/api/matches'){
  event.respondWith((async()=>{
   const cache=await caches.open(CACHE_NAME);
   try{
    const response=await fetch(request);
    if(response.ok)await cache.put(request,response.clone());
    return response;
   }catch(_error){return (await cache.match(request))||new Response(JSON.stringify({items:[],source:'offline-cache-unavailable',offline:true}),{headers:{'Content-Type':'application/json'}});}
  })());return;
 }
 // App shell: cache first for fast launches, network fallback for navigation.
 if(request.mode==='navigate'){
  event.respondWith((async()=>{
   try{return await fetch(request);}catch(_error){return (await caches.match(request))||(await caches.match('/offline.html'));}
  })());return;
 }
 if(SHELL.includes(url.pathname)){
  event.respondWith((async()=>{
   const cache=await caches.open(CACHE_NAME);
   const cached=await cache.match(request);
   const refresh=fetch(request).then(response=>{
    if(response.ok)cache.put(request,response.clone());
    return response;
   }).catch(()=>null);
   if(cached){event.waitUntil(refresh);return cached;}
   return (await refresh)||new Response('offline',{status:503});
  })());return;
 }
});
self.addEventListener('push',event=>{
 let payload={};try{payload=event.data?event.data.json():{};}catch(_){payload={body:event.data?event.data.text():'New football update'};}
 event.waitUntil(self.registration.showNotification(payload.title||'KOOORA PRO',{
  body:payload.body||'There is a new update for a match you follow.',
  icon:'/icons/icon-192.png',badge:'/icons/icon-192.png',
  tag:payload.tag||payload.event_id||'kooora-update',
  data:{url:payload.url||'/',match_id:payload.match_id||null}
 }));
});
self.addEventListener('notificationclick',event=>{
 event.notification.close();const target=event.notification.data?.url||'/';
 event.waitUntil((async()=>{
  const windows=await clients.matchAll({type:'window',includeUncontrolled:true});
  for(const client of windows){if('focus'in client){await client.focus();if(target!=='/')client.navigate(target);return;}}
  if(clients.openWindow)await clients.openWindow(target);
 })());
});
