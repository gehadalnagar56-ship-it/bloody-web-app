/* The Arabic switch. Owner: the shared shell.
 *
 * Every page loads this before its own script. It adds one small button that
 * switches the interface between English and Arabic, remembers the choice in
 * localStorage, and translates the visible labels through the dictionary below.
 *
 * English stays the source of truth: the page is written in English, and the
 * Arabic version is a translation laid on top. Switching back puts the original
 * English text back, so nothing is ever lost. Dynamic values that come from the
 * database (names, cities, numbers) are left exactly as they are.
 */
(function () {
  "use strict";

  var STORAGE_KEY = "bloodyweb_language";
  var DEFAULT_LANGUAGE = "en";

  var ARABIC = {
    // navigation and page headings
    "Dashboard": "لوحة التحكم",
    "Blood Request": "طلب دم",
    "My Requests": "طلباتي",
    "Profile": "الملف الشخصي",
    "Home": "الرئيسية",
    "Inventory": "المخزون",
    "Requests": "الطلبات",
    "Logout": "تسجيل الخروج",
    "Administration Dashboard": "لوحة تحكم الإدارة",
    "Welcome Back!": "أهلاً بعودتك",
    "Login to your account": "سجّل الدخول لحسابك",
    "Login": "تسجيل الدخول",
    "Forgot Password?": "نسيت كلمة السر؟",
    "Create Account": "إنشاء حساب",
    "Create New Account": "إنشاء حساب جديد",
    "Create Hospital Account": "إنشاء حساب مستشفى",
    "Send reset code": "أرسل كود الاسترجاع",
    "Reset password": "تغيير كلمة السر",
    "Send a new code": "أرسل كود جديد",
    "Email": "البريد الإلكتروني",
    "Password": "كلمة السر",

    // cards and summaries
    "All Requests": "كل الطلبات",
    "Pending": "منتظر",
    "Accepted": "تمت الموافقة",
    "Recent Requests": "أحدث الطلبات",
    "Total Units": "إجمالي الوحدات",
    "Low Stock": "مخزون منخفض",
    "Registered Donors": "المتبرعين المسجلين",
    "Blood Types": "فصائل الدم",
    "Data Source": "مصدر البيانات",
    "Hospitals": "المستشفيات",
    "Donation Centers": "بنوك الدم",
    "Pending Accounts": "حسابات منتظرة",
    "Account Requests": "طلبات الحسابات",
    "Organizations": "المؤسسات",
    "Exports": "التصدير",
    "Download a CSV file for a report": "نزّل ملف CSV للتقرير",
    "Recently registered organizations": "أحدث المؤسسات المسجلة",
    "Latest hospital activity": "آخر نشاط المستشفيات",
    "Donors registered by donation centers": "المتبرعين المسجلين في بنوك الدم",
    "Map of the network": "خريطة الشبكة",
    "Donation centres and hospitals near you. Click a pin for the name, the phone, and what the centre has in stock.":
      "بنوك الدم والمستشفيات القريبة منك. دوس على أي دبوس يظهرلك الاسم والتليفون واللي متوفر في البنك.",
    "Who can supply this blood type": "مين يقدر يورد الفصيلة دي",
    "A patient can receive blood from these types. Only donation centres that have stock right now are listed.":
      "المريض يقدر ياخد من الفصائل دي. بتظهر بس بنوك الدم اللي عندها مخزون دلوقتي.",

    // forms
    "Create Blood Request": "إنشاء طلب دم",
    "The request will be sent to the donation center.": "الطلب هيتبعت لبنك الدم.",
    "Blood type": "الفصيلة",
    "Units needed": "عدد الوحدات",
    "Priority": "الأولوية",
    "Contact phone": "تليفون للتواصل",
    "Notes": "ملاحظات",
    "Send Request": "أرسل الطلب",
    "Save Changes": "حفظ التعديلات",
    "Add Donor": "إضافة متبرع",
    "Update Stock": "تحديث المخزون",
    "Donor Name": "اسم المتبرع",
    "Last Donation": "آخر تبرع",
    "Unknown": "غير معروف",
    "Hospital Name": "اسم المستشفى",
    "City": "المدينة",
    "Address": "العنوان",
    "Phone": "التليفون",
    "Name": "الاسم",
    "Role": "الدور",

    // tables
    "Hospital": "المستشفى",
    "Type": "الفصيلة",
    "Units": "الوحدات",
    "Received": "وقت الاستلام",
    "Status": "الحالة",
    "Action": "إجراء",
    "Compatible": "الفصائل المتوافقة",
    "Donors": "المتبرعين",
    "Blood Type": "الفصيلة",
    "Available Units": "الوحدات المتاحة",
    "Stock Status": "حالة المخزون",
    "Eligibility": "الأهلية",
    "Donor ID": "رقم المتبرع",
    "Organization": "المؤسسة",
    "Map pin (latitude, longitude)": "مكان الخريطة (خط العرض، خط الطول)",
    "Compatible types in stock": "الفصائل المتوافقة المتاحة",
    "Donation Centre": "بنك الدم",

    // buttons and states
    "View all": "عرض الكل",
    "Refresh": "تحديث",
    "Cancel": "إلغاء",
    "Accept": "موافقة",
    "Approve": "موافقة",
    "Remove": "حذف",
    "Save": "حفظ",
    "Send": "إرسال",
    "View All": "عرض الكل",
    "View Requests": "عرض الطلبات",
    "New Request": "طلب جديد",
    "New blood request": "طلب دم جديد",
    "Routine": "روتين",
    "Urgent": "عاجل",
    "Critical": "حرج",
    "No requests yet.": "مفيش طلبات لسه.",
    "No donors registered yet.": "مفيش متبرعين مسجلين لسه.",
    "No hospital requests yet.": "مفيش طلبات من المستشفيات لسه.",
    "Eligible now": "جاهز للتبرع",
    "No donation recorded": "مفيش تبرع مسجل",
    "Select a blood type above.": "اختاري الفصيلة فوق.",
    "Select a type": "اختاري فصيلة",
    "Stock": "المخزون"
  };

  var original = new WeakMap();
  var current = "en";

  function language() {
    try {
      return window.localStorage.getItem(STORAGE_KEY) || DEFAULT_LANGUAGE;
    } catch (error) {
      return DEFAULT_LANGUAGE;
    }
  }

  function remember(value) {
    try {
      window.localStorage.setItem(STORAGE_KEY, value);
    } catch (error) {
      /* private mode: the page still works, the choice just is not remembered */
    }
  }

  var SELECTOR = [
    "h1", "h2", "h3", "h4", "p", "small", "th", "button", "label", "a",
    "option", ".badge", ".request-status-badge", ".form-message",
    ".request-message"
  ].join(",");

  // The database stores "critical" and "pending"; the dictionary is written the
  // way a person writes them. Look both up.
  function lookup(text) {
    if (ARABIC[text]) {
      return ARABIC[text];
    }
    var titled = text.charAt(0).toUpperCase() + text.slice(1).toLowerCase();
    return ARABIC[titled] || "";
  }

  function ownTextNode(node) {
    // A nav button holds an icon and a label: the icon is not text, so the
    // label is still translatable.
    for (var i = 0; i < node.children.length; i++) {
      if (node.children[i].textContent.trim()) {
        return null;
      }
    }
    for (var j = node.childNodes.length - 1; j >= 0; j--) {
      var child = node.childNodes[j];
      if (child.nodeType === 3 && child.textContent.trim()) {
        return child;
      }
    }
    return null;
  }

  function translatableNodes() {
    var nodes = [];
    var found = document.querySelectorAll(SELECTOR);
    for (var i = 0; i < found.length; i++) {
      if (lookup(found[i].textContent.trim())) {
        nodes.push(found[i]);
      }
    }
    return nodes;
  }

  function translateNode(node) {
    if (!node || node.nodeType !== 1) {
      return;
    }
    var text = node.textContent.trim();
    if (!text) {
      return;
    }
    var translated = lookup(text);
    if (!translated) {
      return;
    }
    var textNode = ownTextNode(node);
    if (textNode !== null) {
      if (!original.has(textNode)) {
        original.set(textNode, textNode.textContent);
      }
      textNode.textContent = textNode.textContent.replace(text, translated);
      return;
    }
    if (node.children.length === 0) {
      if (!original.has(node)) {
        original.set(node, node.textContent);
      }
      node.textContent = translated;
    }
  }

  function translateSubtree(root) {
    if (root.nodeType !== 1) {
      return;
    }
    translateNode(root);
    var found = root.querySelectorAll(SELECTOR);
    for (var i = 0; i < found.length; i++) {
      translateNode(found[i]);
    }
  }

  function toArabic() {
    current = "ar";
    document.documentElement.setAttribute("dir", "rtl");
    document.documentElement.setAttribute("lang", "ar");
    document.body.classList.add("rtl-arabic");
    translatableNodes().forEach(translateNode);
    button.textContent = "English";
  }

  function toEnglish() {
    current = "en";
    document.documentElement.removeAttribute("dir");
    document.documentElement.setAttribute("lang", "en");
    document.body.classList.remove("rtl-arabic");
    translatableNodes().forEach(function (node) {
      var textNode = ownTextNode(node);
      if (textNode !== null && original.has(textNode)) {
        textNode.textContent = original.get(textNode);
      } else if (original.has(node)) {
        node.textContent = original.get(node);
      }
    });
    button.textContent = "العربية";
  }

  var style = document.createElement("style");
  style.textContent =
    "body.rtl-arabic{direction:rtl;text-align:right}" +
    "body.rtl-arabic .table{text-align:right}" +
    "body.rtl-arabic input,body.rtl-arabic textarea,body.rtl-arabic select{text-align:right}" +
    "body.rtl-arabic .navigation-link,body.rtl-arabic .nav-link{text-align:right}" +
    // Every piece of text takes its direction from its own first letter, so an
    // English sentence keeps its full stop at the end and a blood type or a
    // date is never reordered by the right-to-left page around it.
    "body.rtl-arabic h1,body.rtl-arabic h2,body.rtl-arabic h3," +
    "body.rtl-arabic h4,body.rtl-arabic h5,body.rtl-arabic h6," +
    "body.rtl-arabic p,body.rtl-arabic span,body.rtl-arabic strong," +
    "body.rtl-arabic em,body.rtl-arabic small,body.rtl-arabic label," +
    "body.rtl-arabic a,body.rtl-arabic button,body.rtl-arabic li," +
    "body.rtl-arabic td,body.rtl-arabic th,body.rtl-arabic option," +
    "body.rtl-arabic .badge,body.rtl-arabic .request-blood-type," +
    "body.rtl-arabic .request-units,body.rtl-arabic input," +
    "body.rtl-arabic textarea{unicode-bidi:plaintext}";
  document.head.appendChild(style);

  var button = document.createElement("button");
  button.type = "button";
  button.id = "languageButton";
  button.style.cssText =
    "position:fixed;bottom:1.2rem;left:1.2rem;z-index:1050;border:1px solid #c2183a;" +
    "border-radius:999px;padding:.55rem 1rem;background:#fff;color:#c2183a;" +
    "font-weight:700;cursor:pointer;font-family:inherit;font-size:.9rem;" +
    "box-shadow:0 6px 18px rgba(0,0,0,.12);";

  button.addEventListener("click", function () {
    if (language() === "ar") {
      remember("en");
      toEnglish();
    } else {
      remember("ar");
      toArabic();
    }
  });

  function watchForNewContent() {
    if (typeof MutationObserver === "undefined") {
      return;
    }
    var observer = new MutationObserver(function (records) {
      if (current !== "ar") {
        return;
      }
      records.forEach(function (record) {
        for (var i = 0; i < record.addedNodes.length; i++) {
          translateSubtree(record.addedNodes[i]);
        }
      });
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  function start() {
    document.body.appendChild(button);
    watchForNewContent();
    // The desks redraw their tables every few seconds, which puts the English
    // labels back. Re-applying the translation on a timer is cheaper and more
    // reliable than chasing every redraw.
    window.setInterval(function () {
      if (current === "ar") {
        translatableNodes().forEach(translateNode);
      }
    }, 1500);
    if (language() === "ar") {
      toArabic();
    } else {
      button.textContent = "العربية";
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
