/* The shared map. Owner: the data part.
 *
 * Both the hospital desk and the donation-centre desk include this file and a
 * container with id="organizationMap". Leaflet and the OpenStreetMap tiles come
 * from a CDN in the page, so nothing here adds a Python dependency.
 *
 * If Leaflet did not load (no internet, or a blocked CDN) the panel says so in
 * Arabic and the rest of the page keeps working.
 */
(function () {
  "use strict";

  var container = document.getElementById("organizationMap");
  if (!container) {
    return;
  }

  container.style.height = "360px";
  container.style.borderRadius = ".75rem";
  container.style.background = "#f7f1f2";
  container.style.zIndex = "0";

  function say(text) {
    container.textContent = text;
    container.style.display = "flex";
    container.style.alignItems = "center";
    container.style.justifyContent = "center";
    container.style.color = "#766b70";
    container.style.fontSize = ".9rem";
  }

  if (typeof window.L === "undefined") {
    say("الخريطة محتاجة إنترنت. باقي الصفحة شغالة عادي.");
    return;
  }

  var map = window.L.map(container, {
    scrollWheelZoom: false,
    attributionControl: true
  }).setView([26.8206, 30.8025], 6);

  window.L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: "&copy; OpenStreetMap contributors"
  }).addTo(map);

  function escapeText(value) {
    var element = document.createElement("span");
    element.textContent = value == null ? "" : String(value);
    return element.innerHTML;
  }

  function popupHtml(organization, isBank) {
    var lines = ["<strong>" + escapeText(organization.name) + "</strong>"];
    if (organization.city) {
      lines.push(escapeText(organization.city));
    }
    if (organization.phone) {
      lines.push(escapeText(organization.phone));
    }
    if (isBank) {
      var stock = organization.stock || [];
      if (stock.length === 0) {
        lines.push("<em>No blood in stock</em>");
      } else {
        var types = stock.map(function (entry) {
          return escapeText(entry.type_name) + " (" + escapeText(entry.quantity) + ")";
        });
        lines.push("In stock: " + types.join(", "));
      }
    }
    return lines.join("<br>");
  }

  function addPins(organizations, isBank, color) {
    (organizations || []).forEach(function (organization) {
      if (organization.latitude == null || organization.longitude == null) {
        return;
      }
      window.L.circleMarker([organization.latitude, organization.longitude], {
        radius: 8,
        weight: 2,
        color: "#ffffff",
        fillColor: color,
        fillOpacity: 0.95
      })
        .addTo(map)
        .bindPopup(popupHtml(organization, isBank));
    });
  }

  fetch("/api/map/organizations")
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || "Could not load the map.");
        return body;
      });
    })
    .then(function (body) {
      addPins(body.banks, true, "#c2183a");
      addPins(body.hospitals, false, "#1f6f8b");

      var points = (body.banks || []).concat(body.hospitals || []);
      if (points.length > 0) {
        map.fitBounds(
          points.map(function (point) {
            return [point.latitude, point.longitude];
          }),
          { padding: [30, 30], maxZoom: 11 }
        );
      }

      var legend = document.createElement("p");
      legend.className = "text-secondary small mt-2 mb-0";
      legend.textContent =
        "Red pins are donation centres, blue pins are hospitals. " +
        "Locations are approximate city points until an admin sets the exact position.";
      container.parentNode.appendChild(legend);
    })
    .catch(function (error) {
      console.error("Could not load the map.", error);
      say("تعذّر تحميل الخريطة دلوقتي.");
    });
})();
