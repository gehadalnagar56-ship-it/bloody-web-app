var centerName = "Donation Center";
var centerCity = "Not set";
var centerAddress = "Not set";
var centerPhone = "";
var centerId = "";
window.bankStockState = "loading";

fetch("/api/donation-center/profile")
  .then(function (response) {
    return response.json().then(function (body) {
      if (!response.ok) throw new Error(body.message || "Could not load profile.");
      return body;
    });
  })
  .then(function (body) {
    if (body.profile) {
      centerId = body.profile.id;
      centerName = body.profile.name;
      centerCity = body.profile.city || "Not set";
      centerAddress = body.profile.address || "Not set";
      centerPhone = body.profile.phone || "";
      updatePage();
      var bankName = document.getElementById("bankName");
      var bankCity = document.getElementById("bankCity");
      var bankAddress = document.getElementById("bankAddress");
      var bankPhone = document.getElementById("bankPhone");
      if (bankName) bankName.value = centerName;
      if (bankCity) bankCity.value = centerCity === "Not set" ? "" : centerCity;
      if (bankAddress) bankAddress.value = centerAddress === "Not set" ? "" : centerAddress;
      if (bankPhone) bankPhone.value = centerPhone;
    }
  })
  .catch(function (error) {
    console.error("Could not load donation center profile.", error);
  });

function updateFields(selector, value) {
  var fields = document.querySelectorAll(selector);

  for (var i = 0; i < fields.length; i++) {
    fields[i].textContent = value;
  }
}

function updatePage() {
  updateFields("[data-center-name]", centerName);
  updateFields("[data-center-id]", centerId);
  updateFields("[data-center-city]", centerCity);
  updateFields("[data-center-address]", centerAddress);
  updateFields("[data-center-phone]", centerPhone || "Not set");
}

updatePage();

window.refreshBankStock = function () {
  window.bankStockState = "loading";
  var stockButton = document.getElementById("openStockDialog");
  if (stockButton) stockButton.disabled = true;

  return fetch("/api/donation-center/stock")
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || "Could not load stock.");
        return body;
      });
    })
    .then(function (body) {
      (body.stock || []).forEach(function (item) {
        var card = document.querySelector(
          '.inventory-item[data-blood-type="' + item.type_name + '"]'
        );
        if (card) {
          card.querySelector("[data-units]").textContent = item.quantity;
        }
      });
      window.bankStockState = "loaded";
      if (stockButton) stockButton.disabled = false;
      if (typeof updateSummary === "function") updateSummary();
    })
    .catch(function (error) {
      console.error("Could not load bank stock.", error);
      window.bankStockState = "failed";
      if (typeof updateSummary === "function") updateSummary();
      if (typeof showMessage === "function") {
        showMessage("Could not load blood stock. Refresh the page to try again.", true);
      }
    });
};

window.refreshBankStock();

var profileForm = document.getElementById("profileForm");

if (profileForm) {
  var bankName = document.getElementById("bankName");
  var bankCity = document.getElementById("bankCity");
  var bankAddress = document.getElementById("bankAddress");
  var bankPhone = document.getElementById("bankPhone");
  var saveMessage = document.getElementById("saveMessage");

  bankName.value = centerName;
  bankCity.value = centerCity;
  bankPhone.value = centerPhone;

  if (centerAddress !== "Not set") {
    bankAddress.value = centerAddress;
  }

  profileForm.onsubmit = function (event) {
    event.preventDefault();

    var newName = bankName.value.trim();
    var newCity = bankCity.value.trim();
    var newAddress = bankAddress.value.trim();
    var newPhone = bankPhone.value.trim();

    if (newName === "" || newCity === "") {
      saveMessage.textContent = "Enter the center name and city.";
      saveMessage.className = "ms-2 text-danger";
      return;
    }

    if (newAddress === "") {
      newAddress = "Not set";
    }

    fetch("/api/donation-center/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: newName,
        city: newCity,
        address: newAddress,
        phone: newPhone
      })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) throw new Error(body.message || "Could not save changes.");
          return body;
        });
      })
      .then(function () {
        centerName = newName;
        centerCity = newCity;
        centerAddress = newAddress;
        centerPhone = newPhone;
        updatePage();
        saveMessage.textContent = "Changes saved.";
        saveMessage.className = "ms-2 text-success";
      })
      .catch(function (error) {
        console.error("Could not save donation center details.", error);
        saveMessage.textContent = error.message;
        saveMessage.className = "ms-2 text-danger";
      });
  };
}
