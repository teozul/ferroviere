from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

NOW = datetime(2026, 12, 15, 10, 25, tzinfo=ZoneInfo("Europe/Rome"))
STOPS = (
    {"name": "ROMA", "arrival": "", "departure": "10:00"},
    {"name": "FIRENZE", "arrival": "10:20", "departure": "10:20"},
    {"name": "MILANO", "arrival": "10:40", "departure": ""},
)


class PositionViewTests(SimpleTestCase):
    def board(self, operator):
        row = dict(
            operator=operator,
            category="AV",
            number="123",
            time="10:00",
            location="MILANO",
            platform="4",
            delay_minutes="10",
            on_time=False,
            stops=[],
            notes="",
            delay_note="",
        )
        return dict(
            station_name="ROMA",
            updated="15/12/2026 10:25:00",
            messages=[],
            rows=[row],
        )

    @patch("ferroviere.services.position.timezone.now", return_value=NOW)
    @patch("ferroviere.providers.busone.lookup_routes")
    @patch("ferroviere.providers.rfi.get_board")
    def test_italo_board_uses_delay_and_passenger_uses_timetable(
        self, board, routes, clock
    ):
        from ferroviere.providers.busone import ScheduledRoute

        board.return_value = self.board("Italo")
        routes.return_value = (ScheduledRoute(STOPS),)
        response = self.client.get(
            "/", {"station": "1888", "train": "123"}, HTTP_HX_REQUEST="true"
        )
        passenger = self.client.get(
            "/passenger/", {"operator": "italo", "train": "123"}
        )
        self.assertContains(response, "Posizione stimata 10:10")
        self.assertContains(passenger, "Posizione stimata 10:20")
        self.assertNotContains(response, "Ultimo rilevamento")

    @patch("ferroviere.services.position.timezone.now", return_value=NOW)
    @patch("ferroviere.providers.viaggiatreno.train_details")
    @patch("ferroviere.providers.viaggiatreno.find_departures")
    @patch("ferroviere.providers.rfi.get_board")
    def test_trenitalia_board_and_passenger_show_estimate_without_actuals(
        self, board, departures, details, clock
    ):
        from ferroviere.providers.viaggiatreno import Departure

        board.return_value = self.board("Trenitalia")
        departures.return_value = (
            Departure("123", "S08400", "1765789200000", "Roma"),
        )
        details.return_value = dict(stops=STOPS, delay=10, cancelled=False)
        response = self.client.get("/", {"station": "1888", "train": "123"})
        passenger = self.client.get(
            "/passenger/", {"operator": "trenitalia", "train": "123"}
        )
        self.assertContains(response, "Posizione stimata 10:10")
        self.assertContains(passenger, "Posizione stimata 10:10")

    @patch("ferroviere.services.position.timezone.now", return_value=NOW)
    @patch("ferroviere.providers.viaggiatreno.train_details")
    def test_confirmed_position_has_no_estimate(self, details, clock):
        details.return_value = dict(
            stops=(dict(STOPS[0], last_observed_at="10:10"), *STOPS[1:]),
            delay=10,
            cancelled=False,
        )
        response = self.client.get(
            "/passenger/",
            {
                "operator": "trenitalia",
                "train": "123",
                "origin": "S08400",
                "departure": "1765789200000",
            },
        )
        self.assertContains(response, "Ultimo rilevamento 10:10")
        self.assertNotContains(response, "Posizione stimata")
