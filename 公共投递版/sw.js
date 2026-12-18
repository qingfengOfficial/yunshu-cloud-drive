/* 云枢 · 离线 PWA Service Worker (E69)
   仅接管同源 GET 静态外壳：页面网络优先并回退缓存，图标/清单缓存优先；
   所有接口请求（/files、/auth、/s/… 数据等）一律放行，不缓存任何用户数据。 */
const E69_VERSION = 'ys-e69-v1';
const SHELL_CACHE = E69_VERSION + '-shell';
const SHELL_URLS = ['/', '/landing', '/manifest.json', '/icon.svg'];
const OFFLINE_HTML = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>离线 · 云枢</title><style>html,body{margin:0;height:100%}body{display:grid;place-items:center;background:#faf6ed;color:#2b2118;font:15px/1.7 "Noto Serif SC","Songti SC",Georgia,serif}.card{width:min(460px,84vw);padding:34px 30px;border:1px solid #d9cbb4;border-radius:16px;background:#fffdf8;box-shadow:0 24px 60px -38px rgba(46,34,20,.55)}.seal{display:inline-grid;place-items:center;width:38px;height:38px;border-radius:10px;background:#b4472e;color:#faf6ed;font-size:20px;margin-bottom:16px}h1{font-size:22px;margin:0 0 8px}p{margin:0 0 20px;color:#6f5f4d}button{appearance:none;border:1px solid #b4472e;background:#b4472e;color:#fffaf2;padding:10px 22px;border-radius:999px;font:inherit;cursor:pointer}button:hover{filter:brightness(1.05)}small{display:block;margin-top:14px;color:#94836f}</style></head><body><main class="card"><div class="seal">云</div><h1>当前离线</h1><p>暂时没有网络连接。已缓存的页面仍可打开；云枢的档案与上传操作需要联网后才能继续。</p><button type="button" onclick="location.reload()">重新连接</button><small>Offline · Yunshu cached pages remain available.</small></main></body></html>';

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(SHELL_CACHE);
    await Promise.all(SHELL_URLS.map(async url => {
      try{
        const res = await fetch(new Request(url, { cache: 'reload' }));
        if (res && res.ok) await cache.put(url, res.clone());
      }catch(_){}
    }));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(k => k.startsWith('ys-e69-') && k !== SHELL_CACHE).map(k => caches.delete(k)));
    await self.clients.claim();
  })());
});

function notify(type){
  try{ self.clients.matchAll({ includeUncontrolled: true, type: 'window' }).then(cs => cs.forEach(c => { try{ c.postMessage({ type }); }catch(_){} })); }catch(_){}
}

function offlineResponse(){
  return new Response(OFFLINE_HTML, {
    status: 503,
    headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
  });
}

self.addEventListener('message', event => {
  if (event.data && event.data.type === 'e69-skip-waiting') { try{ self.skipWaiting(); }catch(_){} }
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  let url;
  try{ url = new URL(req.url); }catch(_){ return; }
  if (url.origin !== self.location.origin) return;
  const path = url.pathname;
  if (path === '/sw.js') return;

  /* 静态资源：清单与图标缓存优先、后台更新 */
  if (path === '/manifest.json' || path === '/icon.svg'){
    event.respondWith((async () => {
      const cache = await caches.open(SHELL_CACHE);
      const cached = await cache.match(path);
      const fresh = fetch(req).then(res => { if (res && res.ok) cache.put(path, res.clone()); return res; }).catch(() => null);
      if (cached) return cached;
      const res = await fresh;
      return res || new Response('', { status: 504 });
    })());
    return;
  }

  const isShell = path === '/' || path === '/index.html' || path === '/landing' || path === '/landing.html';
  const isNav = req.mode === 'navigate' || (req.headers.get('accept') || '').includes('text/html');
  if (isShell){
    const cacheKey = (path === '/' || path === '/index.html') ? '/' : '/landing';
    event.respondWith((async () => {
      const cache = await caches.open(SHELL_CACHE);
      try{
        const res = await fetch(req);
        if (res && res.ok){ cache.put(cacheKey, res.clone()); notify('e69-online'); }
        return res;
      }catch(_){
        notify('e69-offline');
        const cached = await cache.match(cacheKey);
        return cached || offlineResponse();
      }
    })());
    return;
  }
  if (isNav){
    /* 其他页面导航（例如分享页）：联网时正常走网络，绝不缓存；断网时给离线提示页 */
    event.respondWith((async () => {
      try{ return await fetch(req); }
      catch(_){ notify('e69-offline'); return offlineResponse(); }
    })());
  }
  /* 其余（API、下载、上传等）不拦截 */
});
