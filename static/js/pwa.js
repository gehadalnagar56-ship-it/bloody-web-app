/* Install the app and keep the shell offline. Owner: the shared shell.
 *
 * Registering the service worker is all the page has to do; the worker itself
 * decides what to cache. On a browser without service workers, or when the app
 * is opened straight from a file, this quietly does nothing.
 */
(function () {
  "use strict";

  if (!("serviceWorker" in navigator)) {
    return;
  }
  if (window.location.protocol === "file:") {
    return;
  }

  window.addEventListener("load", function () {
    navigator.serviceWorker.register("/sw.js").catch(function (error) {
      /* the app still works online, it just will not open offline */
      if (window.console) {
        console.warn("Service worker not registered.", error);
      }
    });
  });
})();
