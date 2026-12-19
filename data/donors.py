"""Donor eligibility. Owner: the data part.

The rule in one place: a person may donate whole blood again 90 days after
their last donation. Nothing about blood type lives here; type matching is in
``data.compatibility``.

    from data.donors import eligibility

``eligibility`` takes the stored last-donation date and returns a plain
dictionary, so a route can put it straight into a JSON answer and the
donation-centre page can show it without doing the arithmetic itself.
"""
from datetime import timedelta

from data.dates import parse_date, today

ELIGIBLE_AFTER_DAYS = 90


def next_eligible_date(last_donation_date):
    """The first day this donor may donate again, or None if they never have."""
    last_donation = parse_date(last_donation_date)
    if last_donation is None:
        return None
    return last_donation + timedelta(days=ELIGIBLE_AFTER_DAYS)


def eligibility(last_donation_date, on_date=None):
    """Whether the donor may donate on ``on_date`` (today by default).

    The answer always carries ``eligible`` so a caller can branch on one key.
    A donor with no recorded donation is eligible: nothing says they cannot.
    """
    last_donation = parse_date(last_donation_date)
    reference_day = parse_date(on_date) or today()
    if last_donation is None:
        return {
            "eligible": True,
            "days_remaining": 0,
            "last_donation_date": None,
            "next_eligible_date": None,
            "eligible_after_days": ELIGIBLE_AFTER_DAYS,
        }

    earliest_next = last_donation + timedelta(days=ELIGIBLE_AFTER_DAYS)
    days_remaining = (earliest_next - reference_day).days
    if days_remaining < 0:
        days_remaining = 0
    return {
        "eligible": earliest_next <= reference_day,
        "days_remaining": days_remaining,
        "last_donation_date": last_donation.isoformat(),
        "next_eligible_date": earliest_next.isoformat(),
        "eligible_after_days": ELIGIBLE_AFTER_DAYS,
    }
