(function () {
  "use strict";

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

  function showToast(message, isError) {
    var toast = document.getElementById("adminToast");
    toast.textContent = message;
    toast.className = "toast-message alert shadow show " +
      (isError ? "alert-danger" : "alert-success");
    window.setTimeout(function () {
      toast.classList.remove("show");
    }, 2600);
  }

  function showTab(tabId) {
    var tab = document.getElementById(tabId);
    if (tab) {
      bootstrap.Tab.getOrCreateInstance(tab).show();
    }
  }

  function roleLabel(role) {
    if (role === "Hospital_Staff") {
      return "Hospital";
    }
    if (role === "Bank_Staff") {
      return "Donation Center";
    }
    return role || "Organization";
  }

  function renderAll() {
    fetch("/api/admin/dashboard")
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            throw new Error(body.message || "Could not load admin data.");
          }
          return body;
        });
      })
      .then(function (data) {
        var pendingUsers = data.pendingUsers || [];
        var organizations = data.organizations || [];
        var requests = data.requests || [];
        var donors = data.donors || [];

        document.getElementById("pendingAccountCount").textContent = pendingUsers.length;
        document.getElementById("pendingAccountBadge").textContent = pendingUsers.length;
        document.getElementById("hospitalCount").textContent = organizations.filter(function (row) {
          return row.type === "Hospital";
        }).length;
        document.getElementById("centerCount").textContent = organizations.filter(function (row) {
          return row.type === "Donation Center";
        }).length;
        document.getElementById("donorCount").textContent = donors.length;

        document.getElementById("overviewAccountRows").innerHTML = pendingUsers.length
          ? pendingUsers.slice(0, 5).map(function (account) {
              return "<tr><td><strong>" + escapeText(account.username) + "</strong></td>" +
                "<td>" + escapeText(roleLabel(account.role)) + "</td>" +
                '<td><span class="account-status status-Pending">Pending</span></td></tr>';
            }).join("")
          : '<tr><td colspan="3" class="text-center text-secondary py-4">No account requests.</td></tr>';

        document.getElementById("accountRows").innerHTML = pendingUsers.length
          ? pendingUsers.map(function (account) {
              return "<tr><td><strong>" + escapeText(account.organization_name || account.username) + "</strong></td>" +
                "<td>" + escapeText(account.username) + "</td>" +
                "<td>" + escapeText(account.phone || "-") + "</td>" +
                "<td>" + escapeText(roleLabel(account.role)) + "</td>" +
                '<td><span class="account-status status-Pending">Pending</span></td>' +
                '<td><button class="btn btn-success btn-sm me-1" type="button" data-account-action="Approved" data-account-id="' +
                escapeText(account.user_id) + '">Approve</button>' +
                '<button class="btn btn-outline-danger btn-sm" type="button" data-account-action="Rejected" data-account-id="' +
                escapeText(account.user_id) + '">Reject</button></td></tr>';
            }).join("")
          : '<tr><td colspan="6" class="text-center text-secondary py-4">No account requests.</td></tr>';

        document.getElementById("organizationRows").innerHTML = organizations.length
          ? organizations.map(function (row) {
              var kind = row.type === "Hospital" ? "hospital" : "bank";
              var latitude = row.latitude == null ? "" : row.latitude;
              var longitude = row.longitude == null ? "" : row.longitude;
              return '<tr data-organization-row data-kind="' + escapeText(kind) +
                '" data-organization-id="' + escapeText(row.id) + '">' +
                "<td><strong>" + escapeText(row.name) + "</strong></td>" +
                "<td>" + escapeText(row.type) + "</td>" +
                "<td>" + escapeText(row.city) + "</td>" +
                "<td>" + escapeText(row.address) + "</td>" +
                '<td><div class="d-flex gap-1">' +
                '<input class="form-control form-control-sm" data-latitude type="number" step="0.0001" ' +
                'aria-label="Latitude" value="' + escapeText(latitude) + '">' +
                '<input class="form-control form-control-sm" data-longitude type="number" step="0.0001" ' +
                'aria-label="Longitude" value="' + escapeText(longitude) + '">' +
                '<button class="btn btn-outline-danger btn-sm" type="button" data-save-location>Save</button>' +
                "</div></td></tr>";
            }).join("")
          : '<tr><td colspan="5" class="text-center text-secondary py-4">No organizations yet.</td></tr>';

        document.getElementById("overviewRequestRows").innerHTML = requests.length
          ? requests.slice(0, 5).map(function (row) {
              return "<tr><td>" + escapeText(row.hospital_name) + "</td>" +
                "<td><strong>" + escapeText(row.type_name) + "</strong></td>" +
                '<td><span class="blood-status status-' + escapeText(row.status) + '">' +
                escapeText(row.status) + "</span></td></tr>";
            }).join("")
          : '<tr><td colspan="3" class="text-center text-secondary py-4">No blood requests.</td></tr>';

        document.getElementById("adminRequestRows").innerHTML = requests.length
          ? requests.map(function (row) {
              return "<tr><td><strong>" + escapeText(row.hospital_name) + "</strong></td>" +
                "<td>" + escapeText(row.type_name) + "</td>" +
                "<td>" + escapeText(row.quantity) + "</td>" +
                "<td>" + escapeText(row.urgency || "routine") + "</td>" +
                "<td>" + formatDate(row.request_date) + "</td>" +
                '<td><span class="blood-status status-' + escapeText(row.status) + '">' +
                escapeText(row.status) + "</span></td></tr>";
            }).join("")
          : '<tr><td colspan="6" class="text-center text-secondary py-4">No blood requests.</td></tr>';

        document.getElementById("adminDonorRows").innerHTML = donors.length
          ? donors.map(function (row) {
              return "<tr><td>" + escapeText(row.donor_id) + "</td>" +
                "<td><strong>" + escapeText(row.donor_name) + "</strong></td>" +
                "<td>" + escapeText(row.phone) + "</td></tr>";
            }).join("")
          : '<tr><td colspan="3" class="text-center text-secondary py-4">No registered donors.</td></tr>';
      })
      .catch(function (error) {
        document.getElementById("accountMessage").textContent = error.message;
      });
  }

  document.getElementById("accountRows").addEventListener("click", function (event) {
    var button = event.target.closest("[data-account-action]");
    if (!button) {
      return;
    }

    var accountId = button.getAttribute("data-account-id");
    var status = button.getAttribute("data-account-action");
    var action = status === "Approved" ? "approve" : "reject";
    fetch("/api/admin/users/" + encodeURIComponent(accountId) + "/" + action, {
      method: "POST"
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            throw new Error(body.message || "Could not update the account.");
          }
          return body;
        });
      })
      .then(function () {
        document.getElementById("accountMessage").textContent =
          "Account " + status.toLowerCase() + " successfully.";
        renderAll();
        showToast("Account " + status.toLowerCase() + ".");
      })
      .catch(function (error) {
        document.getElementById("accountMessage").textContent = error.message;
      });
  });

  document.getElementById("organizationRows").addEventListener("click", function (event) {
    var button = event.target.closest("[data-save-location]");
    if (!button) {
      return;
    }

    var row = button.closest("[data-organization-row]");
    var kind = row.getAttribute("data-kind");
    var organizationId = row.getAttribute("data-organization-id");
    var latitude = row.querySelector("[data-latitude]").value.trim();
    var longitude = row.querySelector("[data-longitude]").value.trim();

    if (latitude === "" || longitude === "") {
      showToast("Enter a latitude and a longitude.", true);
      return;
    }

    button.disabled = true;
    fetch("/api/admin/organizations/" + encodeURIComponent(kind) + "/" +
      encodeURIComponent(organizationId) + "/coordinates", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ latitude: latitude, longitude: longitude })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            throw new Error(body.message || "Could not save the location.");
          }
          return body;
        });
      })
      .then(function () {
        button.disabled = false;
        showToast("Map pin saved.");
      })
      .catch(function (error) {
        button.disabled = false;
        showToast(error.message, true);
      });
  });

  document.getElementById("viewAccountsButton").addEventListener("click", function () {
    showTab("accounts-tab");
  });

  document.getElementById("heroViewAccountsButton").addEventListener("click", function () {
    showTab("accounts-tab");
  });

  document.getElementById("logoutLink").addEventListener("click", function (event) {
    event.preventDefault();
    fetch("/api/logout", { method: "POST" })
      .finally(function () {
        window.location.href = "/";
      });
  });

  renderAll();
})();
