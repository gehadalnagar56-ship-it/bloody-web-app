(function () {
  "use strict";

  var profile = { name: "Hospital", city: "Not set", address: "Not set", phone: "" };

  var form = document.getElementById("bloodRequestForm");
  var bloodType = document.getElementById("bloodType");
  var units = document.getElementById("requestUnits");
  var urgency = document.getElementById("requestUrgency");
  var phone = document.getElementById("contactPhone");
  var notes = document.getElementById("requestNotes");
  var requestMessage = document.getElementById("requestMessage");

  function showTab(tabId) {
    var tab = document.getElementById(tabId);
    if (tab) {
      bootstrap.Tab.getOrCreateInstance(tab).show();
    }
  }

  function showToast(message, isError) {
    var toast = document.getElementById("toast");
    toast.textContent = message;
    toast.className = "toast-message alert shadow show " +
      (isError ? "alert-danger" : "alert-success");
    window.setTimeout(function () {
      toast.classList.remove("show");
    }, 2600);
  }

  function escapeText(value) {
    var element = document.createElement("span");
    element.textContent = value == null ? "" : value;
    return element.innerHTML;
  }

  function formatDate(value) {
    var date = new Date(value);
    return isNaN(date.getTime())
      ? "-"
      : date.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  }

  function statusBadge(status) {
    return '<span class="request-status-badge status-' + escapeText(status) + '">' +
      escapeText(status) + "</span>";
  }

  function normalizeRequestStatus(status) {
    if (status === "pending") return "Pending";
    if (status === "accepted") return "Approved";
    if (status === "rejected") return "Cancelled";
    return status || "Pending";
  }

  function renderTables() {
    fetch("/api/hospital/requests")
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) throw new Error(body.message || "Could not load requests.");
          return body;
        });
      })
      .then(function (data) {
        var requests = (data.requests || []).map(function (request) {
          return {
            id: request.request_id,
            hospitalName: request.hospital_name,
            bloodType: request.type_name,
            units: request.quantity,
            urgency: request.urgency || "routine",
            status: normalizeRequestStatus(request.status),
            createdAt: request.request_date
          };
        }).sort(function (a, b) {
          return new Date(b.createdAt) - new Date(a.createdAt);
        });
    var pending = requests.filter(function (request) {
      return normalizeRequestStatus(request.status) === "Pending";
    }).length;
    var accepted = requests.filter(function (request) {
      return normalizeRequestStatus(request.status) === "Approved";
    }).length;

    document.getElementById("allRequestCount").textContent = requests.length;
    document.getElementById("pendingRequestCount").textContent = pending;
    document.getElementById("acceptedRequestCount").textContent = accepted;

    var recentBody = document.getElementById("recentRequestRows");
    var requestBody = document.getElementById("requestRows");
    if (requests.length === 0) {
      recentBody.innerHTML = '<tr><td colspan="5" class="text-center text-secondary py-4">No requests yet.</td></tr>';
      requestBody.innerHTML = '<tr><td colspan="6" class="text-center text-secondary py-4">No requests yet.</td></tr>';
      return;
    }

    recentBody.innerHTML = requests.slice(0, 5).map(function (request) {
      return "<tr>" +
        "<td><strong>" + escapeText(request.bloodType) + "</strong></td>" +
        "<td>" + escapeText(request.units) + "</td>" +
        '<td class="request-urgency request-urgency-' + escapeText(request.urgency) + '">' +
        escapeText(request.urgency) + "</td>" +
        "<td>" + formatDate(request.createdAt) + "</td>" +
        "<td>" + statusBadge(request.status) + "</td></tr>";
    }).join("");

    requestBody.innerHTML = requests.map(function (request) {
      var action = "-";
      if (normalizeRequestStatus(request.status) === "Pending") {
        action = '<button class="btn btn-outline-danger btn-sm" type="button" data-cancel-request="' +
          escapeText(request.id) + '">Cancel</button>';
      }
      return "<tr>" +
        "<td><strong>" + escapeText(request.bloodType) + "</strong></td>" +
        "<td>" + escapeText(request.units) + "</td>" +
        '<td class="request-urgency request-urgency-' + escapeText(request.urgency) + '">' +
        escapeText(request.urgency) + "</td>" +
        "<td>" + formatDate(request.createdAt) + "</td>" +
        "<td>" + statusBadge(request.status) + "</td>" +
        "<td>" + action + "</td></tr>";
    }).join("");
    var approvedCount = requests.filter(function (request) {
      return normalizeRequestStatus(request.status) === "Approved";
    }).length;
    if (window.lastApprovedRequestCount !== undefined &&
        approvedCount > window.lastApprovedRequestCount) {
      showToast("Your blood request was approved.");
    }
    window.lastApprovedRequestCount = approvedCount;
      })
      .catch(function (error) {
        console.error("Could not load hospital requests.", error);
      });
  }

  function renderSuppliers(body) {
    var rows = document.getElementById("supplierRows");
    var badge = document.getElementById("suppliersCompatible");
    var compatible = body.compatible_types || [];
    badge.textContent = compatible.length
      ? "From " + compatible.join(", ")
      : "Select a type";

    var banks = body.banks || [];
    if (banks.length === 0) {
      rows.innerHTML = '<tr><td colspan="5" class="text-center text-secondary py-3">' +
        "No donation centre has a compatible blood type in stock right now.</td></tr>";
      return;
    }

    rows.innerHTML = banks.map(function (bank) {
      var types = (bank.matching_types || []).map(function (entry) {
        return escapeText(entry.type_name) + " (" + escapeText(entry.quantity) + ")";
      }).join(", ");
      return "<tr>" +
        "<td><strong>" + escapeText(bank.bank_name) + "</strong></td>" +
        "<td>" + escapeText(bank.city) + "</td>" +
        "<td>" + escapeText(bank.phone || "Not provided") + "</td>" +
        "<td>" + types + "</td>" +
        "<td>" + escapeText(bank.units) + "</td></tr>";
    }).join("");
  }

  function loadSuppliers() {
    var value = bloodType.value;
    if (!value) {
      document.getElementById("supplierRows").innerHTML =
        '<tr><td colspan="5" class="text-center text-secondary py-3">Select a blood type above.</td></tr>';
      document.getElementById("suppliersCompatible").textContent = "Select a type";
      return;
    }

    fetch("/api/hospital/suppliers?bloodType=" + encodeURIComponent(value))
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) throw new Error(body.message || "Could not load suppliers.");
          return body;
        });
      })
      .then(renderSuppliers)
      .catch(function (error) {
        console.error("Could not load the centres that can supply this type.", error);
      });
  }

  function renderProfile() {
    document.querySelectorAll("[data-hospital-name]").forEach(function (element) {
      element.textContent = profile.name;
    });
    document.getElementById("hospitalName").value = profile.name;
    document.getElementById("hospitalCity").value =
      profile.city === "Not set" ? "" : profile.city;
    document.getElementById("hospitalAddress").value =
      profile.address === "Not set" ? "" : profile.address;
    document.getElementById("hospitalPhone").value = profile.phone;
    phone.value = profile.phone;
  }

  function loadProfile() {
    fetch("/api/hospital/profile")
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) throw new Error(body.message || "Could not load profile.");
          return body;
        });
      })
      .then(function (body) {
        profile.name = body.profile.name;
        profile.city = body.profile.city || "Not set";
        profile.address = body.profile.address || "Not set";
        profile.phone = body.profile.phone || "";
        renderProfile();
      })
      .catch(function (error) {
        console.error("Could not load hospital profile.", error);
      });
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();

    var bloodTypeValue = bloodType.value;
    var unitsValue = Number(units.value);
    if (!bloodTypeValue || !Number.isInteger(unitsValue) || unitsValue < 1 || unitsValue > 999) {
      requestMessage.textContent = "Select a blood type and enter 1 to 999 units.";
      requestMessage.className = "form-message error";
      return;
    }

    fetch("/api/hospital/requests", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        bloodType: bloodTypeValue,
        quantity: unitsValue,
        urgency: urgency.value,
        contactPhone: phone.value.trim(),
        notes: notes.value.trim()
      })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            throw new Error(body.message || "Could not send the request.");
          }
          return body;
        });
      })
      .then(function () {
        form.reset();
        urgency.value = "routine";
        phone.value = profile.phone;
        requestMessage.textContent = "Request sent successfully.";
        requestMessage.className = "form-message success";
        renderTables();
        showToast("Blood request sent.");
      })
      .catch(function (error) {
        requestMessage.textContent = error.message;
        requestMessage.className = "form-message error";
      });
  });

  document.getElementById("requestRows").addEventListener("click", function (event) {
    var button = event.target.closest("[data-cancel-request]");
    if (!button) {
      return;
    }
    button.disabled = true;
    fetch("/api/hospital/requests/" +
      encodeURIComponent(button.getAttribute("data-cancel-request")) + "/cancel", {
      method: "POST"
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            throw new Error(body.message || "Could not cancel the request.");
          }
          return body;
        });
      })
      .then(function () {
        renderTables();
        showToast("Request cancelled.");
      })
      .catch(function (error) {
        button.disabled = false;
        requestMessage.textContent = error.message;
        requestMessage.className = "form-message error";
      });
  });

  document.getElementById("hospitalProfileForm").addEventListener("submit", function (event) {
    event.preventDefault();
    var name = document.getElementById("hospitalName").value.trim();
    var city = document.getElementById("hospitalCity").value.trim();
    var address = document.getElementById("hospitalAddress").value.trim();
    var profilePhone = document.getElementById("hospitalPhone").value.trim();
    if (!name || !city) {
      document.getElementById("profileMessage").textContent = "Enter the hospital name and city.";
      document.getElementById("profileMessage").className = "form-message error";
      return;
    }
    profile.name = name;
    profile.city = city;
    profile.address = address || "Not set";
    profile.phone = phone.value.trim();
    fetch("/api/hospital/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: profile.name,
        city: profile.city,
        address: profile.address,
        phone: profilePhone
      })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) throw new Error(body.message || "Could not save profile.");
          return body;
        });
      })
      .then(function () {
        profile.phone = profilePhone;
        renderProfile();
        document.getElementById("profileMessage").textContent = "Changes saved.";
        document.getElementById("profileMessage").className = "form-message success";
      })
      .catch(function (error) {
        document.getElementById("profileMessage").textContent = error.message;
        document.getElementById("profileMessage").className = "form-message error";
      });
  });

  document.getElementById("profileButton").addEventListener("click", function () {
    showTab("profile-tab");
  });
  document.getElementById("newRequestButton").addEventListener("click", function () {
    showTab("request-tab");
  });
  document.getElementById("viewRequestsButton").addEventListener("click", function () {
    showTab("requests-tab");
  });
  document.getElementById("createRequestButton").addEventListener("click", function () {
    showTab("request-tab");
  });

  document.getElementById("logoutLink").addEventListener("click", function (event) {
    event.preventDefault();
    fetch("/api/logout", { method: "POST" })
      .finally(function () {
        window.location.href = "/";
      });
  });

  bloodType.addEventListener("change", loadSuppliers);

  loadProfile();
  loadSuppliers();
  renderTables();
  window.setInterval(renderTables, 5000);
})();
