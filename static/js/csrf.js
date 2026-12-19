/* The CSRF token, for every page. Owner: the shared shell.
 *
 * The server hands out a token at GET /api/csrf-token and keeps it in the
 * session. This file makes sure the page has one, then adds it as a header to
 * every request that changes something. Because it wraps window.fetch before
 * any page script runs, no page has to remember to do it.
 */
(function () {
  "use strict";

  var COOKIE_NAME = "csrf_token";
  var HEADER = "X-CSRF-Token";
  var SAFE_METHODS = { GET: true, HEAD: true, OPTIONS: true };

  function readCookie() {
    var parts = document.cookie ? document.cookie.split(";") : [];
    for (var i = 0; i < parts.length; i++) {
      var pair = parts[i].trim().split("=");
      if (pair[0] === COOKIE_NAME) {
        return decodeURIComponent(pair.slice(1).join("="));
      }
    }
    return "";
  }

  if (!readCookie()) {
    fetch("/api/csrf-token").catch(function () {
      /* the page still loads; a post will simply be refused until it succeeds */
    });
  }

  var nativeFetch = window.fetch ? window.fetch.bind(window) : null;
  if (!nativeFetch) {
    return;
  }

  window.fetch = function (input, init) {
    var options = init ? Object.assign({}, init) : {};
    var url = typeof input === "string" ? input : (input && input.url) || "";
    var method = (options.method || (input && input.method) || "GET").toUpperCase();
    var sameOrigin = url.indexOf("http") !== 0 ||
      url.indexOf(window.location.origin) === 0;

    if (sameOrigin && !SAFE_METHODS[method]) {
      var token = readCookie();
      if (token) {
        var headers = Object.assign({}, options.headers || {});
        headers[HEADER] = token;
        options.headers = headers;
      }
    }

    return nativeFetch(input, options);
  };
})();
