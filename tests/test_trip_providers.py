from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings


class TripProviderTests(SimpleTestCase):
    @override_settings(ROOT_ROUTE_PROVIDER="italo")
    @patch("ferroviere.services.trips.busone.lookup_routes", return_value=())
    def test_default_provider_is_configurable(self, lookup):
        response = self.client.get("/passenger/", {"train": "123"})
        self.assertContains(response, "Nessun orario programmato")
        lookup.assert_called_once()

    @patch("ferroviere.services.station_boards.load_board")
    def test_registered_provider_works_on_both_pages(self, board):
        from ferroviere.services import trips

        lookup = Mock(
            return_value=trips.TripLookup(
                routes=(
                    trips.Route(
                        stops=(
                            {"name": "MILANO", "departure": "09:00"},
                            {"name": "BOLOGNA", "departure": "09:55"},
                            {"name": "ROMA", "arrival": "11:00"},
                        )
                    ),
                )
            )
        )
        provider = trips.TripProvider(
            "example",
            "Example",
            frozenset({"EXAMPLE"}),
            lookup,
            schedule_only=True,
        )
        row = {
            "operator": "EXAMPLE",
            "category": "EC",
            "number": "123",
            "time": "10:00",
            "location": "ROMA",
            "platform": "4",
            "stops": [],
        }
        board.return_value = (
            {
                "station_name": "ROMA",
                "updated": "15/12/2026 10:00:00",
                "rows": [row],
            },
            1,
            row,
        )
        with patch.object(trips, "PROVIDERS", (*trips.PROVIDERS, provider)):
            passenger = self.client.get(
                "/passenger/", {"train": "123", "operator": "example"}
            )
            home = self.client.get("/", {"station": "1888", "train": "123"})
        self.assertContains(passenger, "MILANO")
        self.assertContains(home, "MILANO")
        self.assertContains(passenger, 'value="example" checked')
        self.assertEqual(lookup.call_count, 2)
