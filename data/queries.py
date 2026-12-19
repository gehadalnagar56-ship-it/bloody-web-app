"""Reference reads that more than one part needs. Owner: the data part.

Keep this small. Anything that only one page needs belongs in that part's
routes.py, so this file stays the shared contract instead of a dumping ground.
"""
from data.compatibility import donor_types_for
from data.donors import eligibility


def list_organizations(connection):
    """Every hospital and every donation centre, for the public directory."""
    hospitals = connection.execute(
        "SELECT hospital_id AS id, hospital_name AS name, city, address FROM Hospitals"
    ).fetchall()
    banks = connection.execute(
        "SELECT bank_id AS id, bank_name AS name, city, address FROM Banks"
    ).fetchall()
    return {
        "hospitals": [dict(row) for row in hospitals],
        "banks": [dict(row) for row in banks],
    }


def banks_that_can_serve(connection, type_name):
    """The banks holding stock that a recipient of ``type_name`` can receive.

    A request for A+ can be served from A+, A-, O+ and O-, so this reads the
    compatibility table rather than matching the type name. Only banks with
    something in stock come back, best stocked first.

    Each row is one bank::

        {"bank_id", "bank_name", "city", "address", "phone",
         "units", "matching_types": [{"type_name", "quantity"}, ...]}
    """
    donor_types = donor_types_for(type_name)
    if not donor_types:
        return []

    placeholders = ", ".join("?" for _ in donor_types)
    rows = connection.execute(
        """
        SELECT b.bank_id, b.bank_name, b.city, b.address, b.phone,
               bt.type_name, bs.quantity
        FROM Banks b
        JOIN Bank_Stock bs ON bs.bank_id = b.bank_id
        JOIN Blood_Types bt ON bt.type_id = bs.type_id
        WHERE bt.type_name IN ({}) AND bs.quantity > 0
        ORDER BY b.bank_name, bt.type_name
        """.format(placeholders),
        tuple(donor_types),
    ).fetchall()

    banks = {}
    for row in rows:
        bank = banks.get(row["bank_id"])
        if bank is None:
            bank = {
                "bank_id": row["bank_id"],
                "bank_name": row["bank_name"],
                "city": row["city"],
                "address": row["address"],
                "phone": row["phone"],
                "units": 0,
                "matching_types": [],
            }
            banks[row["bank_id"]] = bank
        bank["units"] += row["quantity"]
        bank["matching_types"].append(
            {"type_name": row["type_name"], "quantity": row["quantity"]}
        )

    return sorted(
        banks.values(),
        key=lambda bank: (-bank["units"], bank["bank_name"]),
    )


def list_donors_with_eligibility(connection, on_date=None):
    """Every donor with their blood type and whether they may donate today."""
    rows = connection.execute(
        """
        SELECT d.donor_id, d.donor_name, d.phone, d.last_donation_date,
               bt.type_name
        FROM Donors d
        LEFT JOIN Blood_Types bt ON bt.type_id = d.type_id
        ORDER BY d.donor_id DESC
        """
    ).fetchall()

    donors = []
    for row in rows:
        donor = dict(row)
        donor["blood_type"] = donor.pop("type_name")
        donor.update(eligibility(donor["last_donation_date"], on_date))
        donor.pop("eligible_after_days", None)
        donors.append(donor)
    return donors


def map_organizations(connection):
    """Every organization that has a pin, for the map on the two desks.

    A bank also carries the blood types it has in stock right now, because that
    is what the person reading the map wants to know before calling. Hospitals
    carry no stock: a hospital's stock is its own business.
    """
    hospitals = connection.execute(
        """
        SELECT hospital_id AS id, hospital_name AS name, city, address, phone,
               latitude, longitude
        FROM Hospitals
        WHERE latitude IS NOT NULL AND longitude IS NOT NULL
        ORDER BY hospital_name
        """
    ).fetchall()
    banks = connection.execute(
        """
        SELECT bank_id AS id, bank_name AS name, city, address, phone,
               latitude, longitude
        FROM Banks
        WHERE latitude IS NOT NULL AND longitude IS NOT NULL
        ORDER BY bank_name
        """
    ).fetchall()
    stock_rows = connection.execute(
        """
        SELECT bs.bank_id, bt.type_name, bs.quantity
        FROM Bank_Stock bs
        JOIN Blood_Types bt ON bt.type_id = bs.type_id
        WHERE bs.quantity > 0
        ORDER BY bt.type_id
        """
    ).fetchall()

    stock_by_bank = {}
    for row in stock_rows:
        stock_by_bank.setdefault(row["bank_id"], []).append(
            {"type_name": row["type_name"], "quantity": row["quantity"]}
        )

    bank_entries = []
    for bank in banks:
        entry = dict(bank)
        entry["stock"] = stock_by_bank.get(bank["id"], [])
        bank_entries.append(entry)

    return {
        "hospitals": [dict(hospital) for hospital in hospitals],
        "banks": bank_entries,
    }
