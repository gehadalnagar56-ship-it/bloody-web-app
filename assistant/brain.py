"""The assistant's brain: it turns an Arabic question into an Arabic answer.

Owner: the assistant part. Two functions matter:

    build_context(connection, role, bank_id, hospital_id)   what this person may see
    answer(question, context)                              the one place an answer comes from

``answer`` is rule based and reads only the context it is handed, so it needs no
network, no API key and cannot fail during a demo. It is also the seam for a
language model later: keep ``build_context`` as it is, and replace the body of
``answer`` with a call to a model, passing the same context as the data the
model is allowed to use. Nothing else in the project has to change.

The context never contains another organization's private rows. It holds the
caller's own stock, own requests and own donors, plus the network directory
(centre names, cities and what they have in stock), which the map already shows
to every signed-in person.
"""
import re

from data.compatibility import donor_types_for, normalize
from data.donors import ELIGIBLE_AFTER_DAYS, eligibility
from data.queries import banks_that_can_serve

BLOOD_TYPE_PATTERN = re.compile(r"\b(ab|a|b|o)\s*([+-])", re.IGNORECASE)

HELP_TEXT = (
    "أقدر أساعدك في الحاجات دي:\n"
    "• إزاي أعمل طلب دم\n"
    "• إزاي أوافق على طلب أو ألغيه\n"
    "• مخزوني كام من كل فصيلة\n"
    "• مين عنده فصيلة معينة\n"
    "• إيه الطلبات المعلقة عندي\n"
    "• المتبرعين وأهليتهم"
)


def find_blood_type(question):
    """'A+' anywhere in the question, or '' when there is none."""
    match = BLOOD_TYPE_PATTERN.search(question or "")
    if match is None:
        return ""
    return normalize(match.group(1) + match.group(2))


def build_context(connection, role, bank_id=None, hospital_id=None):
    """Everything the assistant is allowed to say, gathered once per question."""
    context = {"role": role, "bank_id": bank_id, "hospital_id": hospital_id}

    if bank_id is not None:
        rows = connection.execute(
            """
            SELECT bt.type_name, COALESCE(bs.quantity, 0) AS quantity
            FROM Blood_Types bt
            LEFT JOIN Bank_Stock bs
              ON bs.type_id = bt.type_id AND bs.bank_id = ?
            ORDER BY bt.type_id
            """,
            (bank_id,),
        ).fetchall()
        context["stock"] = {row["type_name"]: row["quantity"] for row in rows}

    if hospital_id is not None:
        rows = connection.execute(
            """
            SELECT bt.type_name, COALESCE(hs.quantity, 0) AS quantity
            FROM Blood_Types bt
            LEFT JOIN Hospital_Stock hs
              ON hs.type_id = bt.type_id AND hs.hospital_id = ?
            ORDER BY bt.type_id
            """,
            (hospital_id,),
        ).fetchall()
        context["stock"] = {row["type_name"]: row["quantity"] for row in rows}

    if bank_id is not None or hospital_id is not None:
        column = "accepted_by" if bank_id is not None else "hospital_id"
        value = bank_id if bank_id is not None else hospital_id
        rows = connection.execute(
            """
            SELECT r.request_id, bt.type_name, r.quantity, r.urgency, r.status,
                   h.hospital_name
            FROM Requests r
            JOIN Blood_Types bt ON bt.type_id = r.type_id
            JOIN Hospitals h ON h.hospital_id = r.hospital_id
            WHERE r.{} = ? AND r.status = 'Pending'
            ORDER BY r.request_date DESC
            """.format(column),
            (value,),
        ).fetchall()
        context["pending"] = [dict(row) for row in rows]

    if role == "Bank_Staff":
        donors = connection.execute(
            "SELECT donor_name, last_donation_date FROM Donors"
        ).fetchall()
        context["donors"] = [
            dict(row, **eligibility(row["last_donation_date"])) for row in donors
        ]

    if role == "System_Admin":
        context["network"] = {
            "banks": connection.execute("SELECT COUNT(*) AS c FROM Banks").fetchone()["c"],
            "hospitals": connection.execute(
                "SELECT COUNT(*) AS c FROM Hospitals"
            ).fetchone()["c"],
            "pending_requests": connection.execute(
                "SELECT COUNT(*) AS c FROM Requests WHERE status = 'Pending'"
            ).fetchone()["c"],
            "pending_accounts": connection.execute(
                "SELECT COUNT(*) AS c FROM Users WHERE account_status = 'Pending'"
            ).fetchone()["c"],
        }

    return context


def answer(question, context):
    """One answer for one question.

    Returns ``{"reply", "intent"}``. Replace this function with a model call to
    swap the backend; the context above is the data it would be given.
    """
    text = (question or "").strip().lower()
    if not text:
        return {"reply": HELP_TEXT, "intent": "help"}

    role = context.get("role")

    if _asks_for_stock(text):
        return _stock_answer(text, context)
    if _asks_who_has(text):
        return _who_has_answer(text, context)
    if _asks_pending(text):
        return _pending_answer(context)
    if _asks_approve(text):
        return {"reply": _approve_help(role), "intent": "approve_help"}
    if _asks_cancel(text):
        return {"reply": _cancel_help(role), "intent": "cancel_help"}
    if _asks_new_request(text):
        return {"reply": _request_help(role), "intent": "request_help"}
    if _asks_donors(text):
        return _donor_answer(text, context)
    if _asks_mail(text):
        return {"reply": _mail_help(), "intent": "mail_help"}
    if _asks_network(text) and role == "System_Admin":
        return _network_answer(context)

    return {"reply": HELP_TEXT, "intent": "help"}


def _asks_for_stock(text):
    return any(word in text for word in ("مخزون", "المخزن", "كام وحدة", "stock", "عندي كام"))


def _asks_who_has(text):
    return any(
        word in text
        for word in ("مين عنده", "مين عندها", "مين يقدر", "فين ألاقي", "who has", "which bank")
    )


def _asks_pending(text):
    return any(word in text for word in ("معلق", "مستني", "منتظر", "pending", "طلباتي"))


def _asks_approve(text):
    return any(word in text for word in ("أوافق", "اوافق", "موافقة", "اقبل", "approve"))


def _asks_cancel(text):
    return any(word in text for word in ("ألغي", "الغاء", "إلغاء", "cancel"))


def _asks_new_request(text):
    return any(word in text for word in ("أعمل طلب", "اعمل طلب", "طلب دم", "أطلب", "اطلب", "create request"))


def _asks_donors(text):
    return any(word in text for word in ("متبرع", "متبرعين", "متبرع تاني", "donor", "أهلية", "اهلية"))


def _asks_mail(text):
    return any(word in text for word in ("إيميل", "ايميل", "بريد", "mail", "email"))


def _asks_network(text):
    return any(word in text for word in ("الشبكة", "إحصائيات", "احصائيات", "نظرة عامة", "stats", "network"))


def _stock_answer(text, context):
    stock = context.get("stock")
    if not stock:
        return {
            "reply": "المخزون بيتعرض لحساب بنك الدم أو المستشفى. حسابك مش تابع لمؤسسة.",
            "intent": "stock_help",
        }
    blood_type = find_blood_type(text)
    if blood_type:
        quantity = stock.get(blood_type, 0)
        return {
            "reply": "عندك {} وحدة من {}.".format(quantity, blood_type),
            "intent": "stock_of_type",
        }
    lines = ["المخزون بتاعك دلوقتي:"]
    for type_name in sorted(stock):
        lines.append("• {} : {} وحدة".format(type_name, stock[type_name]))
    return {"reply": "\n".join(lines), "intent": "stock"}


def _who_has_answer(text, context):
    blood_type = find_blood_type(text)
    if not blood_type:
        return {
            "reply": "اكتب الفصيلة مع السؤال، مثلاً: مين عنده A+؟",
            "intent": "who_has_help",
        }
    banks = context.get("suppliers_for") or []
    compatible = donor_types_for(blood_type)
    if not banks:
        return {
            "reply": "مفيش بنك دم عنده فصيلة متوافقة مع {} دلوقتي. "
            "الفصايل اللي تنفع: {}.".format(blood_type, "، ".join(compatible)),
            "intent": "who_has",
        }
    lines = ["الطلبات من {} ممكن تتخدم من: {}.".format(blood_type, "، ".join(compatible)), ""]
    for bank in banks[:6]:
        lines.append(
            "• {} ({}) : {} وحدة".format(
                bank["bank_name"], bank["city"], bank["units"]
            )
        )
    return {"reply": "\n".join(lines), "intent": "who_has"}


def _pending_answer(context):
    pending = context.get("pending")
    if pending is None:
        return {
            "reply": "الطلبات المعلقة بتظهر لحساب بنك الدم أو المستشفى.",
            "intent": "pending_help",
        }
    if not pending:
        return {"reply": "مفيش طلبات معلقة عندك دلوقتي.", "intent": "pending"}
    lines = ["عندك {} طلب معلق:".format(len(pending))]
    for row in pending[:8]:
        lines.append(
            "• {} وحدة {} من {} ({})".format(
                row["quantity"], row["type_name"], row["hospital_name"], row["urgency"]
            )
        )
    return {"reply": "\n".join(lines), "intent": "pending"}


def _donor_answer(text, context):
    donors = context.get("donors")
    if donors is None:
        return {
            "reply": "قايمة المتبرعين موجودة في صفحة بنك الدم.",
            "intent": "donor_help",
        }
    if not donors:
        return {
            "reply": "مفيش متبرعين مسجلين لسه. تروحي لصفحة المتبرعين وتضيفي واحد.",
            "intent": "donors",
        }
    eligible = [donor for donor in donors if donor["eligible"]]
    waiting = len(donors) - len(eligible)
    lines = [
        "عندك {} متبرع، منهم {} يقدر يتبرع دلوقتي و{} لسه مستني.".format(
            len(donors), len(eligible), waiting
        ),
        "المتبرع يقدر يتبرع تاني بعد {} يوم من آخر تبرع.".format(ELIGIBLE_AFTER_DAYS),
    ]
    for donor in donors[:5]:
        if donor["eligible"]:
            state = "جاهز"
        else:
            state = "مستني {} يوم".format(donor["days_remaining"])
        lines.append("• {} : {}".format(donor["donor_name"], state))
    return {"reply": "\n".join(lines), "intent": "donors"}


def _network_answer(context):
    network = context.get("network") or {}
    return {
        "reply": (
            "الشبكة فيها {} بنك دم و{} مستشفى.\n"
            "طلبات معلقة: {}\n"
            "حسابات مستنية موافقة: {}"
        ).format(
            network.get("banks", 0),
            network.get("hospitals", 0),
            network.get("pending_requests", 0),
            network.get("pending_accounts", 0),
        ),
        "intent": "network",
    }


def _request_help(role):
    if role == "Hospital_Staff":
        return (
            "من صفحة Hospital، اختاري Blood Request.\n"
            "1. اختاري الفصيلة.\n"
            "2. اكتبي عدد الوحدات من 1 لـ999.\n"
            "3. اختاري الأولوية: روتين أو عاجل أو حرج.\n"
            "4. سيبيني تليفون للتواصل واضغطي Send Request.\n\n"
            "وبعد ما تختاري الفصيلة، هتلاقي تحت الفورم جدول بيقولك أي بنك دم عنده فصيلة تنفع."
        )
    return "إنشاء الطلبات من شغل المستشفى. حسابك مش حساب مستشفى."


def _approve_help(role):
    if role == "Bank_Staff":
        return (
            "من صفحة بنك الدم، تبي Requests.\n"
            "كل طلب فيه زرار Accept و Cancel.\n"
            "قبل ما تضغطي Accept، شوفي عمود Compatible: بيقولك الفصايل اللي تنفع "
            "وكام وحدة عندك منها. لو مش كفاية، الزرار هيرفض ويقولك كام المتاح.\n\n"
            "الموافقة بتخصم من المخزون وبتضيف لمخزون المستشفى في نفس اللحظة."
        )
    return "الموافقة على الطلبات من شغل بنك الدم. حسابك مش حساب بنك دم."


def _cancel_help(role):
    if role == "Bank_Staff":
        return (
            "لو الطلب لسه Pending، زرار Cancel بيلغيه.\n"
            "ولو أنت اللي وافقت عليه، نفس الزرار بيرجّع الوحدات للمخزون بالظبط. "
            "لو المستشفى صرفت الوحدات خلاص، الإلغاء بيترفض."
        )
    return "إلغاء الطلبات من شغل بنك الدم. المستشفى تقدر تلغي طلبها وهي لسه Pending."


def _mail_help():
    return (
        "الطلبات العاجلة والحرجة بتتبعت منها إيميل لبنوك الدم اللي عندها فصيلة متوافقة، "
        "بس لما إعدادات الإيميل تكون متظبطة. لو مش متظبطة، الطلب بيتسجل عادي من غير إيميل."
    )


def answer_question(connection, question, role, bank_id=None, hospital_id=None):
    """Gather the context, then answer. This is what the route calls."""
    context = build_context(connection, role, bank_id, hospital_id)
    blood_type = find_blood_type(question or "")
    if blood_type and _asks_who_has((question or "").lower()):
        context["suppliers_for"] = banks_that_can_serve(connection, blood_type)
    result = answer(question, context)
    result["blood_type"] = blood_type or None
    return result
