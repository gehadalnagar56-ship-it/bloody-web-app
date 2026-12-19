/* The service worker. Owner: the shared shell.
 *
 * It caches the shell (the styles, the scripts, the icons and the offline page)
 * so the app opens when the connection drops. Everything else, and every API
 * call, goes to the network first: a cached answer about blood stock would be
 * worse than an honest "you are offline".
 */
var CACHE_NAME = "bloodyweb-shell-v1";
var SHELL = [
  "/offline.html",
  "/manifest.webmanifest",
  "/vendor/bootstrap.min.css",
  "/vendor/bootstrap.bundle.min.js",
  "/vendor/fontawesome/css/all.min.css",
  "/shared/js/csrf.js",
  "/shared/js/i18n.js",
  "/shared/js/pwa.js",
  "/shared/icons/icon-192.png",
  "/shared/icons/icon-512.png"
];

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE_NAME).then(function (cache) {
      return cache.addAll(SHELL).catch(function () {
        /* one missing file must not stop the worker from installing */
      });
    }).then(function () {
      return self.skipWaiting();
    })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (names) {
      return Promise.all(names.map(function (name) {
        return name === CACHE_NAME ? null : caches.delete(name);
      }));
    }).then(function () {
      return self.clients.claim();
    })
  );
});

self.addEventListener("fetch", function (event) {
  var request = event.request;
  if (request.method !== "GET") {
    return;
  }
  var url = new URL(request.url);
  if (url.origin !== self.location.origin) {
    return;
  }
  if (url.pathname.indexOf("/api/") === 0) {
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request).catch(function () {
        return caches.match("/offline.html");
      })
    );
    return;
  }

  event.respondWith(
    caches.match(request).then(function (cached) {
      if (cached) {
        return cached;
      }
      return fetch(request).then(function (response) {
        if (response.ok && SHELL.indexOf(url.pathname) !== -1) {
          var copy = response.clone();
          caches.open(CACHE_NAME).then(function (cache) {
            cache.put(request, copy);
          });
        }
        return response;
      });
    })
  );
});
