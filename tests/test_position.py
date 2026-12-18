from datetime import date, datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from ferroviere.services.position import estimate_position
from ferroviere.services.trips import (
    LookupRequest,
    Route,
    TripLookup,
    TripProvider,
    lookup_trip,
)


class PositionTests(SimpleTestCase):
    def test_active_route_uses_delay_and_does_not_change_original_stops(self):
        stops = (
            {"name": "Roma", "departure": "10:00"},
            {"name": "Orte", "arrival": "10:30", "departure": "10:35"},
            {"name": "Firenze", "arrival": "11:30"},
        )
        now = datetime(2026, 12, 15, 10, 40, tzinfo=ZoneInfo("Europe/Rome"))

        result = estimate_position(stops, date(2026, 12, 15), 15, now)

        self.assertEqual(result[0]["estimated_at"], "10:15")
        self.assertNotIn("estimated_at", result[1])
        self.assertNotIn("estimated_at", stops[0])

    def test_confirmed_position_takes_priority(self):
        stops = (
            {
                "name": "Roma",
                "departure": "10:00",
                "last_observed_at": "10:01",
            },
            {"name": "Firenze", "arrival": "11:00"},
        )
        now = datetime(2026, 12, 15, 10, 30, tzinfo=ZoneInfo("Europe/Rome"))

        result = estimate_position(stops, date(2026, 12, 15), now=now)

        self.assertEqual(result[0]["last_observed_at"], "10:01")
        self.assertNotIn("estimated_at", result[0])

    def test_extended_schedule_crosses_midnight(self):
        stops = (
            {"name": "Roma", "departure": "23:50"},
            {"name": "Orte", "arrival": "00:20", "arrival_day_offset": 1},
            {"name": "Firenze", "arrival": "01:00", "arrival_day_offset": 1},
        )
        now = datetime(2026, 12, 16, 0, 30, tzinfo=ZoneInfo("Europe/Rome"))

        result = estimate_position(stops, date(2026, 12, 15), now=now)

        self.assertEqual(result[1]["estimated_at"], "00:20")
        self.assertNotIn("estimated_at", result[0])

    def test_inactive_and_cancelled_routes_have_no_estimate(self):
        stops = (
            {"name": "Roma", "departure": "10:00"},
            {"name": "Firenze", "arrival": "11:00"},
        )
        now = datetime(2026, 12, 15, 10, 30, tzinfo=ZoneInfo("Europe/Rome"))

        past = estimate_position(stops, date(2026, 12, 14), now=now)
        future = estimate_position(stops, date(2026, 12, 16), now=now)
        cancelled = estimate_position(
            stops, date(2026, 12, 15), now=now, cancelled=True
        )

        self.assertNotIn("estimated_at", past[0])
        self.assertNotIn("estimated_at", future[0])
        self.assertNotIn("estimated_at", cancelled[0])

    def test_invalid_times_do_not_produce_estimate(self):
        stops = (
            {"name": "Roma", "departure": "bad"},
            {"name": "Firenze", "arrival": "99:90"},
        )
        now = datetime(2026, 12, 15, 10, 30, tzinfo=ZoneInfo("Europe/Rome"))

        result = estimate_position(stops, date(2026, 12, 15), now=now)

        self.assertNotIn("estimated_at", result[0])
        self.assertNotIn("estimated_at", result[1])

    def test_schedule_without_explicit_offset_rolls_into_next_day(self):
        stops = (
            {"name": "Roma", "departure": "23:50"},
            {"name": "Orte", "arrival": "00:20"},
            {"name": "Firenze", "arrival": "01:00"},
        )
        now = datetime(2026, 12, 16, 0, 30, tzinfo=ZoneInfo("Europe/Rome"))

        result = estimate_position(stops, date(2026, 12, 15), now=now)

        self.assertEqual(result[1]["estimated_at"], "00:20")

    def test_invalid_provider_time_values_are_ignored(self):
        stops = (
            {"name": "Roma", "departure_timestamp": "bad"},
            {"name": "Orte", "arrival": 123},
            {"name": "Firenze", "arrival": "11:00"},
        )
        now = datetime(2026, 12, 15, 10, 30, tzinfo=ZoneInfo("Europe/Rome"))

        result = estimate_position(stops, date(2026, 12, 15), now=now)

        self.assertTrue(all("estimated_at" not in stop for stop in result))

    def test_past_provider_timestamps_do_not_mark_today(self):
        stops = (
            {"name": "Roma", "departure_timestamp": 1797238800000},
            {"name": "Firenze", "arrival_timestamp": 1797242400000},
        )
        now = datetime(2026, 12, 16, 10, 30, tzinfo=ZoneInfo("Europe/Rome"))

        result = estimate_position(stops, date(2026, 12, 16), now=now)

        self.assertTrue(all("estimated_at" not in stop for stop in result))

    @patch("ferroviere.services.position.timezone.now")
    def test_simultaneously_active_variants_have_no_estimate(self, clock):
        clock.return_value = datetime(
            2026, 12, 15, 10, 30, tzinfo=ZoneInfo("Europe/Rome")
        )
        routes = (
            Route(
                (
                    {"name": "Roma", "departure": "10:00"},
                    {"name": "Firenze", "arrival": "11:00"},
                )
            ),
            Route(
                (
                    {"name": "Roma", "departure": "10:10"},
                    {"name": "Bologna", "arrival": "11:10"},
                )
            ),
        )
        provider = TripProvider(
            "test", "Test", frozenset(), lambda _: TripLookup(routes=routes)
        )

        result = lookup_trip(
            provider, LookupRequest("123", date(2026, 12, 15))
        )

        self.assertTrue(
            all(
                "estimated_at" not in stop
                for route in result.routes
                for stop in route.stops
            )
        )

    def test_unrepresentable_delay_has_no_estimate(self):
        stops = (
            {"name": "Roma", "departure": "10:00"},
            {"name": "Firenze", "arrival": "11:00"},
        )
        now = datetime(2026, 12, 15, 10, 30, tzinfo=ZoneInfo("Europe/Rome"))

        result = estimate_position(stops, date(2026, 12, 15), 10**30, now)

        self.assertTrue(all("estimated_at" not in stop for stop in result))
