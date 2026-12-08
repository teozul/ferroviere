from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from ferroviere.providers import rfi
from ferroviere.services import station_boards


class StationSearchTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_search_ranking_and_station_cache(self):
        stations = [
            rfi.Station("2416", "ROMA TERMINI"),
            rfi.Station("2385", "ROMA TIBURTINA"),
            rfi.Station("683", "BOLOGNA CENTRALE"),
        ]
        with patch.object(rfi, "get_stations", return_value=stations) as fetch:
            for query, station_id in (
                ("Róma tib", "2385"),
                ("2416", "2416"),
                ("centrale bologna", "683"),
            ):
                with self.subTest(query=query):
                    self.assertEqual(
                        station_boards.search_stations(query)[0].id,
                        station_id,
                    )
        fetch.assert_called_once_with()
