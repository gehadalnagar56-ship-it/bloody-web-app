var loginView = document.getElementById("loginView");
var registerView = document.getElementById("registerView");
var forgotView = document.getElementById("forgotView");
var accountType = "hospital";
function showPage(pageName) {
  var oldPage = loginView;
  if (!registerView.hidden) {
    oldPage = registerView;
  }
  if (!forgotView.hidden) {
    oldPage = forgotView;
  }
  if (oldPage.id == "loginView" && pageName == "login") {
    return;
  }
  if (oldPage.id == "registerView" && pageName == "register") {
    return;
  }
  if (oldPage.id == "forgotView" && pageName == "forgot") {
    return;
  }
  oldPage.classList.add("page-leaving");
  setTimeout(function () {
    loginView.hidden = true;
    registerView.hidden = true;
    forgotView.hidden = true;
    oldPage.classList.remove("page-leaving");
    if (pageName == "login") {
      loginView.hidden = false;
    }
    if (pageName == "register") {
      registerView.hidden = false;
    }
    if (pageName == "forgot") {
      forgotView.hidden = false;
    }
    window.scrollTo(0, 0);
  }, 220);
}
function showToast(message) {
  var toast = document.getElementById("toast");
  toast.textContent = message;
  toast.classList.add("show");
  setTimeout(function () {
    toast.classList.remove("show");
  }, 2600);
}
function setError(input, message, errorElement) {
  errorElement.textContent = message;
  if (message == "") {
    input.parentElement.classList.remove("invalid");
  } else {
    input.parentElement.classList.add("invalid");
  }
}
function validEmail(email) {
  if (email == "") {
    return "Enter your email address.";
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return "Enter a valid email address.";
  }
  return "";
}
var tabs = document.querySelectorAll(".tab");
for (var i = 0; i < tabs.length; i++) {
  tabs[i].onclick = function () {
    for (var j = 0; j < tabs.length; j++) {
      tabs[j].classList.remove("active");
      tabs[j].setAttribute("aria-selected", "false");
    }
    this.classList.add("active");
    this.setAttribute("aria-selected", "true");
    accountType = this.getAttribute("data-type");
  };
}
var loginForm = document.getElementById("loginForm");
var email = document.getElementById("email");
var password = document.getElementById("password");
var remember = document.getElementById("remember");

var emailError = document.getElementById("emailError");
var passwordError = document.getElementById("passwordError");
loginForm.onsubmit = function (event) {
  event.preventDefault();
  var emailText = email.value.trim();
  var passwordText = password.value;
  var emailMessage = emailText == "" ? "Enter your username or email address." : "";
  var passwordMessage = "";
  if (passwordText == "") {
    passwordMessage = "Enter your password.";
  } else if (passwordText.length < 6) {
    passwordMessage = "Password must be at least 6 characters.";
  }
  setError(email, emailMessage, emailError);
  setError(password, passwordMessage, passwordError);
  if (emailMessage != "" || passwordMessage != "") {
    return;
  }
  if (remember.checked) {
    localStorage.setItem("bloodnet_email", emailText);
    localStorage.setItem("bloodnet_type", accountType);
  } else {
    localStorage.removeItem("bloodnet_email");
    localStorage.removeItem("bloodnet_type");
  }
  fetch("/api/login", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      username: emailText,
      password: passwordText,
      accountRole: accountType
    }).toString()
  })
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) {
          throw new Error(body.message || "Login failed.");
        }
        return body;
      });
    })
    .then(function (body) {
      showToast("Logged in successfully");
      setTimeout(function () {
        window.location.href = body.redirect;
      }, 500);
    })
    .catch(function (error) {
      setError(password, error.message, passwordError);
    });
};
email.oninput = function () {
  setError(email, "", emailError);
};
password.oninput = function () {
  setError(password, "", passwordError);
};
document.getElementById("togglePassword").onclick = function () {
  var icon = this.querySelector("i");
  if (password.type == "password") {
    password.type = "text";
    icon.className = "fa-solid fa-eye";
  } else {
    password.type = "password";
    icon.className = "fa-solid fa-eye-slash";
  }
};
document.getElementById("createAccount").onclick = function () {
  var nameInput = document.getElementById("name");
  if (accountType == "hospital") {
    document.getElementById("registerTitle").textContent = "Create Hospital Account";
    document.getElementById("registerSubtitle").textContent = "Join the Bloody Web community as a hospital";
    nameInput.placeholder = "Hospital Name";
  } else {
    document.getElementById("registerTitle").textContent = "Create Donation Center Account";
    document.getElementById("registerSubtitle").textContent = "Join the Bloody Web community as a donation center";
    nameInput.placeholder = "Donation Center Name";
  }
  showPage("register");
  window.location.hash = "register-" + accountType;
};
document.getElementById("backToLogin").onclick = function () {
  showPage("login");
  window.location.hash = "login";
};
document.getElementById("forgot").onclick = function (event) {
  event.preventDefault();
  resetForgotFlow();
  showPage("forgot");
  window.location.hash = "forgot";
};
document.getElementById("backToLoginFromForgot").onclick = function () {
  resetForgotFlow();
  showPage("login");
  window.location.hash = "login";
};
var forgotRequestForm = document.getElementById("forgotRequestForm");
var forgotCodeStep = document.getElementById("forgotCodeStep");
var forgotResetForm = document.getElementById("forgotResetForm");
var forgotEmail = document.getElementById("forgotEmail");
var forgotEmailError = document.getElementById("forgotEmailError");
var forgotSubtitle = document.getElementById("forgotSubtitle");
var forgotNotice = document.getElementById("forgotNotice");
var resetCode = document.getElementById("resetCode");
var resetCodeError = document.getElementById("resetCodeError");
var newPassword = document.getElementById("newPassword");
var newPasswordError = document.getElementById("newPasswordError");
var confirmNewPassword = document.getElementById("confirmNewPassword");
var confirmNewPasswordError = document.getElementById("confirmNewPasswordError");
var resetEmail = "";
function resetForgotFlow() {
  forgotRequestForm.reset();
  forgotResetForm.reset();
  forgotRequestForm.hidden = false;
  forgotCodeStep.hidden = true;
  forgotEmail.value = "";
  resetEmail = "";
  forgotSubtitle.textContent = "Enter the email address linked to your account. We will email you a reset code.";
  forgotNotice.textContent = "";
  setError(forgotEmail, "", forgotEmailError);
  setError(resetCode, "", resetCodeError);
  setError(newPassword, "", newPasswordError);
  setError(confirmNewPassword, "", confirmNewPasswordError);
}
function requestResetCode(emailAddress) {
  return fetch("/api/password-reset/request", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: emailAddress })
  }).then(function (response) {
    return response.json().then(function (body) {
      if (!response.ok) {
        throw new Error(body.message || "Could not send the reset code.");
      }
      return body;
    });
  });
}
forgotRequestForm.onsubmit = function (event) {
  event.preventDefault();
  var emailText = forgotEmail.value.trim();
  var emailMessage = validEmail(emailText);
  setError(forgotEmail, emailMessage, forgotEmailError);
  if (emailMessage != "") {
    return;
  }

  var submitButton = forgotRequestForm.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  requestResetCode(emailText)
    .then(function (body) {
      resetEmail = emailText;
      forgotNotice.textContent = body.message;
      forgotRequestForm.hidden = true;
      forgotCodeStep.hidden = false;
    })
    .catch(function (error) {
      forgotSubtitle.textContent = error.message;
    })
    .then(function () {
      submitButton.disabled = false;
    });
};
document.getElementById("resendResetCode").onclick = function () {
  var resendButton = this;
  resendButton.disabled = true;
  requestResetCode(resetEmail)
    .then(function (body) {
      forgotNotice.textContent = body.message;
    })
    .catch(function (error) {
      forgotNotice.textContent = error.message;
    })
    .then(function () {
      resendButton.disabled = false;
    });
};
forgotResetForm.onsubmit = function (event) {
  event.preventDefault();
  var codeText = resetCode.value.trim();
  var valid = true;
  if (!/^\d{6}$/.test(codeText)) {
    setError(resetCode, "Enter the six-digit code from your email.", resetCodeError);
    valid = false;
  } else {
    setError(resetCode, "", resetCodeError);
  }
  if (newPassword.value.length < 8) {
    setError(newPassword, "Password must be at least 8 characters.", newPasswordError);
    valid = false;
  } else {
    setError(newPassword, "", newPasswordError);
  }
  if (confirmNewPassword.value != newPassword.value) {
    setError(confirmNewPassword, "Passwords do not match.", confirmNewPasswordError);
    valid = false;
  } else {
    setError(confirmNewPassword, "", confirmNewPasswordError);
  }
  if (!valid) {
    return;
  }

  var submitButton = forgotResetForm.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  fetch("/api/password-reset/confirm", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: resetEmail,
      code: codeText,
      new_password: newPassword.value
    })
  })
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) {
          throw new Error(body.message || "Could not reset the password.");
        }
        return body;
      });
    })
    .then(function (body) {
      showToast(body.message);
      resetForgotFlow();
      showPage("login");
      window.location.hash = "login";
    })
    .catch(function (error) {
      forgotNotice.textContent = error.message;
    })
    .then(function () {
      submitButton.disabled = false;
    });
};
forgotEmail.oninput = function () {
  setError(forgotEmail, "", forgotEmailError);
  forgotSubtitle.textContent = "Enter the email address linked to your account. We will email you a reset code.";
};
resetCode.oninput = function () {
  setError(resetCode, "", resetCodeError);
};
newPassword.oninput = function () {
  setError(newPassword, "", newPasswordError);
};
confirmNewPassword.oninput = function () {
  setError(confirmNewPassword, "", confirmNewPasswordError);
};
var registerForm = document.getElementById("registerForm");
var registerPassword = document.getElementById("registerPassword");
var confirmPassword = document.getElementById("confirmPassword");
document.getElementById("toggleRegisterPassword").onclick = function () {
  var icon = this.querySelector("i");
  if (registerPassword.type == "password") {
    registerPassword.type = "text";
    icon.className = "fa-solid fa-eye";
  } else {
    registerPassword.type = "password";
    icon.className = "fa-solid fa-eye-slash";
  }
};
registerForm.onsubmit = function (event) {
  event.preventDefault();
  var nameInput = document.getElementById("name");
  var registerEmail = document.getElementById("registerEmail");
  var phoneInput = document.getElementById("phone");
  var nameError = document.getElementById("nameError");
  var registerEmailError = document.getElementById("registerEmailError");
  var phoneError = document.getElementById("phoneError");
  var registerPasswordError = document.getElementById("registerPasswordError");
  var confirmPasswordError = document.getElementById("confirmPasswordError");
  var valid = true;
  var nameText = nameInput.value.trim();
  var registerEmailText = registerEmail.value.trim();
  var phoneText = phoneInput.value.trim();
  if (nameText == "") {
    setError(nameInput, "Enter the organization name.", nameError);
    valid = false;
  } else {
    setError(nameInput, "", nameError);
  }
  var registerEmailMessage = validEmail(registerEmailText);
  setError(registerEmail, registerEmailMessage, registerEmailError);
  if (registerEmailMessage != "") {
    valid = false;
  }
  if (phoneText == "") {
    setError(phoneInput, "Enter a phone number.", phoneError);
    valid = false;
  } else if (phoneText.replace(/\D/g, "").length < 7 ||
      phoneText.replace(/\D/g, "").length > 15 ||
      !/^[0-9+().\-\s]+$/.test(phoneText)) {
    setError(phoneInput, "Enter a valid phone number.", phoneError);
    valid = false;
  } else {
    setError(phoneInput, "", phoneError);
  }
  if (registerPassword.value == "") {
    setError(registerPassword, "Create a password.", registerPasswordError);
    valid = false;
  } else if (registerPassword.value.length < 8) {
    setError(registerPassword, "Password must be at least 8 characters.", registerPasswordError);
    valid = false;
  } else {
    setError(registerPassword, "", registerPasswordError);
  }
  if (confirmPassword.value == "") {
    setError(confirmPassword, "Confirm your password.", confirmPasswordError);
    valid = false;
  } else if (confirmPassword.value != registerPassword.value) {
    setError(confirmPassword, "Passwords do not match.", confirmPasswordError);
    valid = false;
  } else {
    setError(confirmPassword, "", confirmPasswordError);
  }
  if (!valid) {
    return;
  }
  var role = accountType == "hospital" ? "Hospital_Staff" : "Bank_Staff";
  fetch("/api/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: nameText,
      email: registerEmailText,
      phone: phoneText,
      password: registerPassword.value,
      role: role
    })
  })
    .then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) {
          throw new Error(body.message || "Registration failed.");
        }
        return body;
      });
    })
    .then(function (body) {
      localStorage.setItem("bloodnet_email", registerEmailText);
      localStorage.setItem("bloodnet_type", accountType);
      showToast(body.message || "Account created and waiting for approval.");
      setTimeout(function () {
        showPage("login");
        window.location.hash = "login";
      }, 900);
    })
    .catch(function (error) {
      showToast(error.message);
    });
};
var registerInputs = registerForm.querySelectorAll("input");
for (var k = 0; k < registerInputs.length; k++) {
  registerInputs[k].oninput = function () {
    var fieldGroup = this.parentElement.parentElement;
    var errorText = fieldGroup.querySelector(".error");
    this.parentElement.classList.remove("invalid");
    if (errorText != null) {
      errorText.textContent = "";
    }
  };
}
var savedEmail = localStorage.getItem("bloodnet_email");
var savedType = localStorage.getItem("bloodnet_type");
if (savedEmail != null) {
  email.value = savedEmail;
  remember.checked = true;
}

if (savedType != null) {
  var savedTab = document.querySelector('.tab[data-type="' + savedType + '"]');
  if (savedTab != null) {
    savedTab.click();
  }
}

if (window.location.hash == "#register-donation") {
  document.querySelector('.tab[data-type="donation"]').click();
  document.getElementById("createAccount").click();
} else if (window.location.hash == "#register-hospital") {
  document.querySelector('.tab[data-type="hospital"]').click();
  document.getElementById("createAccount").click();
} else if (window.location.hash == "#forgot") {
  loginView.hidden = true;
  registerView.hidden = true;
  forgotView.hidden = false;
} else {
  loginView.hidden = false;
  registerView.hidden = true;
  forgotView.hidden = true;
}
