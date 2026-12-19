"""Blood-type compatibility. Owner: the data part.

One table, one meaning: ``DONOR_TYPES[name]`` is every blood type that a
recipient of ``name`` can safely receive red cells from. An A+ patient can
receive A+, A-, O+ and O-; an AB+ patient can receive all eight; an O- patient
can receive O- only.

Every part that has to answer "who can serve this request?" reads this table
through the helpers below, so the rule lives in one place:

    from data.compatibility import donor_types_for, is_compatible

This is the red-cell rule. Plasma compatibility runs the other way round and
the project does not model plasma, so do not reuse these helpers for it.
"""

DONOR_TYPES = {
    "O-": ("O-",),
    "O+": ("O-", "O+"),
    "A-": ("O-", "A-"),
    "A+": ("O-", "O+", "A-", "A+"),
    "B-": ("O-", "B-"),
    "B+": ("O-", "O+", "B-", "B+"),
    "AB-": ("O-", "A-", "B-", "AB-"),
    "AB+": ("O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"),
}

BLOOD_TYPE_NAMES = tuple(DONOR_TYPES)

# Built once from DONOR_TYPES so the two directions can never disagree.
RECIPIENT_TYPES = {}
for _recipient in DONOR_TYPES:
    for _donor in DONOR_TYPES[_recipient]:
        RECIPIENT_TYPES.setdefault(_donor, set()).add(_recipient)
RECIPIENT_TYPES = {
    donor: tuple(sorted(recipients))
    for donor, recipients in RECIPIENT_TYPES.items()
}
del _recipient, _donor


def normalize(type_name):
    """' a+ ' and 'A−' both come back as 'A+'. Unknown names come back as ''."""
    if type_name is None:
        return ""
    cleaned = str(type_name).strip().upper()
    cleaned = cleaned.replace("\u2212", "-").replace("\u2013", "-")
    cleaned = cleaned.replace(" ", "")
    return cleaned if cleaned in DONOR_TYPES else ""


def donor_types_for(recipient_type):
    """The blood types a recipient of ``recipient_type`` can receive."""
    return DONOR_TYPES.get(normalize(recipient_type), ())


def recipient_types_for(donor_type):
    """The blood types a donor of ``donor_type`` can give to."""
    return RECIPIENT_TYPES.get(normalize(donor_type), ())


def is_compatible(donor_type, recipient_type):
    """Can a person with ``donor_type`` give to a person with ``recipient_type``?"""
    return normalize(donor_type) in donor_types_for(recipient_type)
