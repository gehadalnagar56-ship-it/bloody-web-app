"""Tests for the shared rules: blood-type compatibility, donor eligibility, dates."""
import unittest
from datetime import date, datetime, timedelta

from data.compatibility import (
    DONOR_TYPES,
    donor_types_for,
    is_compatible,
    normalize,
    recipient_types_for,
)
from data.dates import parse_date, parse_timestamp
from data.donors import ELIGIBLE_AFTER_DAYS, eligibility, next_eligible_date


class CompatibilityTests(unittest.TestCase):
    def test_every_type_can_receive_from_itself(self):
        for type_name in DONOR_TYPES:
            self.assertIn(type_name, donor_types_for(type_name))

    def test_the_table_matches_the_medical_rule(self):
        self.assertEqual(donor_types_for("O-"), ("O-",))
        self.assertEqual(donor_types_for("O+"), ("O-", "O+"))
        self.assertEqual(donor_types_for("A+"), ("O-", "O+", "A-", "A+"))
        self.assertEqual(donor_types_for("A-"), ("O-", "A-"))
        self.assertEqual(donor_types_for("B+"), ("O-", "O+", "B-", "B+"))
        self.assertEqual(donor_types_for("AB-"), ("O-", "A-", "B-", "AB-"))
        self.assertEqual(len(donor_types_for("AB+")), 8)

    def test_the_reverse_table_is_the_same_rule(self):
        for recipient, donors in DONOR_TYPES.items():
            for donor in donors:
                self.assertIn(recipient, recipient_types_for(donor))
        self.assertEqual(
            recipient_types_for("O-"),
            ("A+", "A-", "AB+", "AB-", "B+", "B-", "O+", "O-"),
        )

    def test_names_are_normalised_before_lookup(self):
        self.assertEqual(normalize(" a+ "), "A+")
        self.assertEqual(normalize("O\u2212"), "O-")
        self.assertEqual(normalize("Z-"), "")
        self.assertEqual(normalize(None), "")
        self.assertEqual(donor_types_for(" a+ "), donor_types_for("A+"))

    def test_compatibility_reads_the_right_way_round(self):
        self.assertTrue(is_compatible("O-", "AB+"))
        self.assertTrue(is_compatible("A+", "AB+"))
        self.assertFalse(is_compatible("AB+", "O-"))
        self.assertFalse(is_compatible("A+", "B+"))


class DonorEligibilityTests(unittest.TestCase):
    def test_a_donor_with_no_recorded_donation_is_eligible(self):
        result = eligibility(None)
        self.assertTrue(result["eligible"])
        self.assertIsNone(result["next_eligible_date"])

    def test_the_rule_is_ninety_days(self):
        self.assertEqual(ELIGIBLE_AFTER_DAYS, 90)
        last_donation = date(2026, 5, 1)
        earliest_next = last_donation + timedelta(days=90)
        self.assertEqual(next_eligible_date(last_donation), earliest_next)

        one_day_early = eligibility(last_donation, earliest_next - timedelta(days=1))
        self.assertFalse(one_day_early["eligible"])
        self.assertEqual(one_day_early["days_remaining"], 1)

        on_the_day = eligibility(last_donation, earliest_next)
        self.assertTrue(on_the_day["eligible"])
        self.assertEqual(on_the_day["days_remaining"], 0)

        long_after = eligibility(last_donation, earliest_next + timedelta(days=30))
        self.assertTrue(long_after["eligible"])
        self.assertEqual(long_after["days_remaining"], 0)

    def test_the_stored_text_date_is_read_before_the_rule(self):
        result = eligibility("2026-05-01 08:30:00", date(2026, 5, 2))
        self.assertFalse(result["eligible"])
        self.assertEqual(result["last_donation_date"], "2026-05-01")


class DateParsingTests(unittest.TestCase):
    def test_reads_both_database_shapes(self):
        self.assertEqual(
            parse_timestamp("2026-12-18 17:07:00"),
            datetime(2026, 12, 18, 17, 7),
        )
        self.assertEqual(
            parse_timestamp("2026-12-18 17:07:00.123456+00"),
            datetime(2026, 12, 18, 17, 7, 0, 123456),
        )
        self.assertEqual(
            parse_timestamp("2026-12-18T17:07:00Z"),
            datetime(2026, 12, 18, 17, 7),
        )
        self.assertEqual(
            parse_timestamp("2026-12-18T19:07:00+02:00"),
            datetime(2026, 12, 18, 17, 7),
        )

    def test_unreadable_values_come_back_as_none(self):
        for value in (None, "", "not a date", "18/12/2026"):
            self.assertIsNone(parse_timestamp(value), value)
            self.assertIsNone(parse_date(value), value)

    def test_dates_are_read_with_or_without_a_time(self):
        self.assertEqual(parse_date("2026-12-18"), date(2026, 12, 18))
        self.assertEqual(parse_date("2026-12-18 23:59:59"), date(2026, 12, 18))
