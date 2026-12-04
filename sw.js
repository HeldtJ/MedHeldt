'use strict';

const CACHE_VERSION = 'v2';
const CORE_CACHE = 'medheldt-core-' + CACHE_VERSION;
const PLAT_CACHE = 'medheldt-plataformas-' + CACHE_VERSION;

const CORE_ASSETS = [
  './',
  './index.html',
  './instalar.html',
  './catalogo.json',
  './manifest.webmanifest',
  './assets/Medhelt_Icon.jpg',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-512-maskable.png',
  './icons/apple-touch-icon.png',
  './icons/favicon-32.png',
  './favicon.ico'
];

let pendingUpdate = null;

function resolveScopedUrl(rel) {
  return new URL(rel, self.registration.scope).href;
}

async function responsesDiffer(prevRes, nextRes) {
  if (!prevRes || !nextRes) return false;
  const prevEtag = prevRes.headers.get('etag');
  const nextEtag = nextRes.headers.get('etag');
  if (prevEtag && nextEtag && prevEtag !== nextEtag) {
    return true;
  }
  try {
    const [bufA, bufB] = await Promise.all([
      prevRes.clone().arrayBuffer(),
      nextRes.clone().arrayBuffer()
    ]);
    if (bufA.byteLength !== bufB.byteLength) return true;
    const viewA = new Uint8Array(bufA);
    const viewB = new Uint8Array(bufB);
    for (let i = 0; i < viewA.length; i++) {
      if (viewA[i] !== viewB[i]) return true;
    }
    return false;
  } catch (err) {
    const prevLm = prevRes.headers.get('last-modified');
    const nextLm = nextRes.headers.get('last-modified');
    return Boolean(prevLm && nextLm && prevLm !== nextLm);
  }
}

async function broadcastUpdate(url) {
  pendingUpdate = { url: url, ts: Date.now() };
  const clientsList = await self.clients.matchAll({
    type: 'window',
    includeUncontrolled: false
  });
  for (const client of clientsList) {
    client.postMessage({ type: 'NOVA_VERSAO', url: url });
  }
}

function offlinePlatformResponse() {
  const html = `<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Sem conexão — MedHeldt</title>
<style>
  :root { color-scheme: light dark; }
  body {
    margin: 0;
    min-height: 100vh;
    display: grid;
    place-items: center;
    padding: 1.5rem;
    font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
    background: #f7f6f2;
    color: #1b1f27;
  }
  @media (prefers-color-scheme: dark) {
    body { background: #0f1218; color: #e8eaee; }
    .card { background: #171b23 !important; border-color: #2a303b !important; }
  }
  .card {
    max-width: 460px;
    width: 100%;
    padding: 1.5rem;
    border-radius: 16px;
    background: #ffffff;
    border: 1px solid #e3e0d8;
    box-sizing: border-box;
  }
  h1 { margin: 0 0 .6rem; font-size: 1.45rem; font-family: Georgia, serif; }
  p { margin: 0 0 1.1rem; line-height: 1.6; }
  a.btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-height: 44px;
    padding: .55rem 1.15rem;
    border-radius: 12px;
    background: #2457c5;
    color: #ffffff;
    text-decoration: none;
    font-weight: 600;
  }
</style>
</head>
<body>
  <main class="card">
    <h1>Plataforma ainda não salva no dispositivo</h1>
    <p>Você está sem conexão com a internet e esta plataforma ainda não foi aberta antes neste aparelho para ficar salva no cache offline.</p>
    <p>Conecte-se à internet e abra esta plataforma uma vez para poder usá-la depois sem conexão.</p>
    <a class="btn" href="./index.html">Voltar ao Início</a>
  </main>
</body>
</html>`;
  return new Response(html, {
    status: 503,
    statusText: 'Service Unavailable',
    headers: { 'Content-Type': 'text/html; charset=utf-8' }
  });
}

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CORE_CACHE);
    await Promise.all(
      CORE_ASSETS.map(async (rel) => {
        const fullUrl = resolveScopedUrl(rel);
        const req = new Request(fullUrl, { cache: 'no-store' });
        const res = await fetch(req);
        if (!res.ok) {
          throw new Error('Falha ao armazenar recurso inicial: ' + fullUrl + ' (' + res.status + ')');
        }
        await cache.put(fullUrl, res);
      })
    );
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(
      keys
        .filter((k) => (k.startsWith('medheldt-') || k.startsWith('projeto-heldt-')) && k !== CORE_CACHE && k !== PLAT_CACHE)
        .map((k) => caches.delete(k))
    );
    await self.clients.claim();
  })());
});

self.addEventListener('message', (event) => {
  const data = event.data;
  if (!data || typeof data !== 'object') return;
  if (data.type === 'SKIP_WAITING') {
    pendingUpdate = null;
    self.skipWaiting();
  } else if (data.type === 'CONFIRMAR_ATUALIZACAO') {
    pendingUpdate = null;
  } else if (data.type === 'CLIENTE_PRONTO') {
    if (pendingUpdate && event.source) {
      event.source.postMessage({ type: 'NOVA_VERSAO', url: pendingUpdate.url });
    }
  }
});

async function handleNetworkFirst(event, cacheKey, fallbackUrl, isJson, mirrorUrl) {
  const cache = await caches.open(CORE_CACHE);
  const prevRes = await cache.match(cacheKey);
  try {
    const netRes = await fetch(new Request(event.request, { cache: 'no-store' }));
    if (netRes && netRes.ok) {
      const changed = await responsesDiffer(prevRes, netRes);
      await cache.put(cacheKey, netRes.clone());
      if (mirrorUrl && mirrorUrl !== cacheKey) {
        await cache.put(mirrorUrl, netRes.clone());
      }
      if (changed) {
        event.waitUntil(broadcastUpdate(cacheKey));
      }
      return netRes;
    }
    if (prevRes) return prevRes;
    if (fallbackUrl) {
      const fb = await cache.match(fallbackUrl);
      if (fb) return fb;
    }
    return netRes;
  } catch (err) {
    if (prevRes) return prevRes;
    if (fallbackUrl) {
      const fb = await cache.match(fallbackUrl);
      if (fb) return fb;
    }
    if (isJson) {
      return new Response(JSON.stringify({ erro: 'Sem conexão com a internet.' }), {
        status: 503,
        headers: { 'Content-Type': 'application/json; charset=utf-8' }
      });
    }
    return offlinePlatformResponse();
  }
}

async function revalidatePlatform(cache, cacheKey, request, cachedRes) {
  try {
    const netRes = await fetch(new Request(request, { cache: 'no-store' }));
    if (netRes && netRes.ok) {
      const changed = await responsesDiffer(cachedRes, netRes);
      await cache.put(cacheKey, netRes.clone());
      if (changed) {
        await broadcastUpdate(cacheKey);
      }
    }
  } catch (err) {
    // Sem conexão durante a revalidação em segundo plano; mantém cópia em cache.
  }
}

async function handlePlatformHtml(event, cacheKey) {
  const cache = await caches.open(PLAT_CACHE);
  const cachedRes = await cache.match(cacheKey);
  if (cachedRes) {
    const cachedCopy = cachedRes.clone();
    event.waitUntil(revalidatePlatform(cache, cacheKey, event.request, cachedCopy));
    return cachedRes;
  }
  try {
    const netRes = await fetch(new Request(event.request, { cache: 'no-store' }));
    if (netRes && netRes.ok) {
      await cache.put(cacheKey, netRes.clone());
    }
    return netRes;
  } catch (err) {
    return offlinePlatformResponse();
  }
}

async function handleCoreAsset(event, cacheKey) {
  const cache = await caches.open(CORE_CACHE);
  const cachedRes = await cache.match(cacheKey);
  if (cachedRes) return cachedRes;
  try {
    const netRes = await fetch(new Request(event.request, { cache: 'no-store' }));
    if (netRes && netRes.ok) {
      await cache.put(cacheKey, netRes.clone());
    }
    return netRes;
  } catch (err) {
    return new Response('', { status: 503, statusText: 'Offline' });
  }
}

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;

  const reqUrl = new URL(event.request.url);
  if (reqUrl.origin !== self.location.origin) return;

  const scopeUrl = new URL(self.registration.scope);
  if (!reqUrl.pathname.startsWith(scopeUrl.pathname)) return;

  const relPath = reqUrl.pathname.slice(scopeUrl.pathname.length);
  const cacheKey = reqUrl.origin + reqUrl.pathname;

  if (
    relPath === '' ||
    relPath === 'index.html' ||
    relPath === 'instalar.html' ||
    relPath === 'catalogo.json'
  ) {
    const fallbackUrl =
      relPath === '' ? resolveScopedUrl('./index.html')
        : relPath === 'index.html' ? resolveScopedUrl('./')
        : null;
    const mirrorUrl =
      relPath === '' ? resolveScopedUrl('./index.html')
        : relPath === 'index.html' ? resolveScopedUrl('./')
        : null;
    event.respondWith(handleNetworkFirst(event, cacheKey, fallbackUrl, relPath === 'catalogo.json', mirrorUrl));
    return;
  }

  if (relPath.toLowerCase().endsWith('.html')) {
    event.respondWith(handlePlatformHtml(event, cacheKey));
    return;
  }

  event.respondWith(handleCoreAsset(event, cacheKey));
});
