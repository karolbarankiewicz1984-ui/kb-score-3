/* Static application shell only. Never cache or intercept private reports. */
const CACHE = "kb3-owner-panel-shell-v08-t1610";
const ROOT = new URL("./", self.location.href);
const FILES = ["index.html","native.html","panel-common.js","research-leaders.js","manifest.webmanifest","icon.svg"];
const urls = FILES.map(name => new URL(name,ROOT).href);
self.addEventListener("install", event => {
 event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(urls.map(url=>new Request(url,{cache:"reload"})))));
});
self.addEventListener("activate", event => {
 event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith("kb3-owner-panel-shell-")&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()));
});
self.addEventListener("fetch", event => {
 const r=event.request;
 if(r.method!=="GET")return;
 const url=new URL(r.url);
 if(url.origin!==ROOT.origin||url.search||url.hash)return;
 if(r.mode==="navigate"&&(url.href===ROOT.href||url.href===urls[0])){
  event.respondWith(caches.open(CACHE).then(async cache=>(await cache.match(urls[0]))||fetch(urls[0])));
 }else if(urls.includes(url.href)){
  event.respondWith(caches.open(CACHE).then(async cache=>(await cache.match(url.href))||fetch(r)));
 }
});
