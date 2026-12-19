/* The Arabic assistant panel. Owner: the assistant part.
 *
 * A page only adds one script tag pointing at this file. This file builds the
 * button, the panel and the messages itself, so no page needs extra markup. The
 * answers come from POST /api/assistant/ask, which decides what this account is
 * allowed to know.
 */
(function () {
  "use strict";

  var button = document.createElement("button");
  button.type = "button";
  button.id = "assistantButton";
  button.textContent = "مساعد";
  button.setAttribute("aria-label", "Open the assistant");
  button.style.cssText =
    "position:fixed;bottom:1.2rem;right:1.2rem;z-index:1050;border:0;border-radius:999px;" +
    "padding:.7rem 1.1rem;background:#c2183a;color:#fff;font-weight:700;cursor:pointer;" +
    "box-shadow:0 6px 18px rgba(0,0,0,.18);font-family:inherit;font-size:.95rem;";

  var panel = document.createElement("section");
  panel.id = "assistantPanel";
  panel.setAttribute("dir", "rtl");
  panel.setAttribute("lang", "ar");
  panel.setAttribute("aria-live", "polite");
  panel.style.cssText =
    "position:fixed;bottom:4.6rem;right:1.2rem;z-index:1051;width:min(340px,calc(100vw - 2.4rem));" +
    "max-height:min(70vh,520px);display:none;flex-direction:column;background:#fff;" +
    "border-radius:1rem;box-shadow:0 12px 34px rgba(0,0,0,.22);overflow:hidden;" +
    "font-family:inherit;text-align:right;";

  var header = document.createElement("div");
  header.style.cssText =
    "display:flex;align-items:center;justify-content:space-between;padding:.7rem .9rem;" +
    "background:#c2183a;color:#fff;font-weight:700;";
  header.textContent = "المساعد";

  var closeButton = document.createElement("button");
  closeButton.type = "button";
  closeButton.textContent = "✕";
  closeButton.setAttribute("aria-label", "Close the assistant");
  closeButton.style.cssText =
    "border:0;background:transparent;color:#fff;font-size:1rem;cursor:pointer;line-height:1;";
  header.appendChild(closeButton);

  var messages = document.createElement("div");
  messages.id = "assistantMessages";
  messages.style.cssText =
    "padding:.8rem;overflow-y:auto;flex:1;display:flex;flex-direction:column;gap:.5rem;" +
    "font-size:.9rem;line-height:1.6;color:#302830;";

  var form = document.createElement("form");
  form.style.cssText = "display:flex;gap:.4rem;padding:.6rem;border-top:1px solid #f0e7e9;";

  var input = document.createElement("input");
  input.type = "text";
  input.placeholder = "اسألي عن الطلبات أو المخزون";
  input.setAttribute("aria-label", "Your question");
  input.maxLength = 300;
  input.style.cssText =
    "flex:1;border:1px solid #e3d8db;border-radius:.6rem;padding:.5rem .6rem;font-family:inherit;" +
    "font-size:.9rem;text-align:right;";

  var sendButton = document.createElement("button");
  sendButton.type = "submit";
  sendButton.textContent = "إرسال";
  sendButton.style.cssText =
    "border:0;border-radius:.6rem;padding:.5rem .8rem;background:#c2183a;color:#fff;" +
    "font-weight:700;cursor:pointer;font-family:inherit;font-size:.9rem;";

  form.appendChild(input);
  form.appendChild(sendButton);
  panel.appendChild(header);
  panel.appendChild(messages);
  panel.appendChild(form);

  document.body.appendChild(button);
  document.body.appendChild(panel);

  function bubble(text, fromUser) {
    var element = document.createElement("div");
    element.textContent = text;
    element.style.cssText =
      "max-width:88%;padding:.5rem .7rem;border-radius:.8rem;white-space:pre-line;" +
      (fromUser
        ? "align-self:flex-start;background:#f7e9ec;color:#7a1730;"
        : "align-self:flex-end;background:#f4f4f6;color:#302830;");
    messages.appendChild(element);
    messages.scrollTop = messages.scrollHeight;
    return element;
  }

  function openPanel() {
    panel.style.display = "flex";
    if (!messages.childElementCount) {
      bubble(
        "أهلاً. اسأليني بالعربي عن الطلبات أو المخزون أو المتبرعين، " +
          "مثلاً: مخزوني كام من A+؟ أو: إزاي أوافق على طلب؟",
        false
      );
    }
    input.focus();
  }

  button.addEventListener("click", function () {
    if (panel.style.display === "flex") {
      panel.style.display = "none";
    } else {
      openPanel();
    }
  });

  closeButton.addEventListener("click", function () {
    panel.style.display = "none";
  });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var question = input.value.trim();
    if (!question) {
      return;
    }
    bubble(question, true);
    input.value = "";
    sendButton.disabled = true;

    fetch("/api/assistant/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: question })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            throw new Error(body.message || "تعذّر الوصول للمساعد.");
          }
          return body;
        });
      })
      .then(function (body) {
        bubble(body.reply, false);
      })
      .catch(function (error) {
        bubble(error.message || "تعذّر الوصول للمساعد دلوقتي.", false);
      })
      .then(function () {
        sendButton.disabled = false;
        input.focus();
      });
  });
})();
