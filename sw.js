// 같은 도메인의 다른 앱 캐시를 지우지 않도록 자기 접두사만 정리함
const CACHE_PREFIX = "kr-office-deadlines-";
const CACHE_NAME = CACHE_PREFIX + "v2";
const SHELL_ASSETS = [
  "./",
  "./index.html",
  "./styles.css",
  "./app.js",
  "./data.js",
  "./live_notices.js",
  "./manifest.json",
  "./icons/icon-180.png",
  "./icons/icon-192.png",
  "./icons/icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS.map((url) => new Request(url, { cache: "reload" })))).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k.startsWith(CACHE_PREFIX) && k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// Network-first: 자동 갱신된 공고가 항상 먼저 보이게 함
self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);
  const own = url.origin === location.origin;
  event.respondWith(
    // GitHub Pages 파일은 브라우저가 10분 동안 옛것을 써서 새 화면에 옛 프로그램이 섞임. 매번 새 파일인지 확인함
    // event.request를 그대로 넘기면 Chrome이 앱을 켤 때 미리 받아 둔 옛 화면을 돌려주므로 주소로 요청함
    fetch(own ? new Request(url, { cache: "no-cache" }) : event.request)
      .then((res) => {
        if (!own || res.status !== 200) return res;
        const copy = res.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(url.origin + url.pathname, copy));
        // 새로고침할 때 브라우저가 메모리에 둔 옛 파일을 쓰지 않게 함
        const headers = new Headers(res.headers);
        headers.set("Cache-Control", "no-cache");
        return new Response(res.body, { status: res.status, headers });
      })
      .catch(() => caches.match(event.request, { ignoreSearch: true })) // 필터가 주소에 붙어 있어도 오프라인에서 열림
  );
});
