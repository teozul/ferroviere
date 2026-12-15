from datetime import date
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from ferroviere.providers import busone


def timetable(extra_files=None):
    files = {
        "trips.txt": (
            "trip_id,service_id,trip_short_name,route_id\nT,S,9951,R\n"
        ),
        "routes.txt": "route_id,route_type\nR,101\n",
        "stops.txt": "stop_id,stop_name\nA,Torino\nB,Salerno\n",
        "stop_times.txt": (
            "trip_id,stop_id,stop_sequence,arrival_time,departure_time\n"
            "T,B,10,22:42:00,22:42:00\nT,A,2,15:30:00,15:30:00\n"
        ),
        "calendar_dates.txt": "service_id,date,exception_type\nS,20261215,1\n",
    }
    files.update(extra_files or {})
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


class BusOneTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    @override_settings(BUSONE_CLIENT="test", BUSONE_USE="personal")
    def test_routes_use_service_date_and_numeric_stop_order(self):
        with patch.object(
            busone, "_download", return_value=timetable()
        ) as fetch:
            routes = busone.lookup_routes("9951", date(2026, 12, 15))
            self.assertEqual(
                routes[0].stops,
                (
                    {
                        "name": "Torino",
                        "arrival": "15:30",
                        "departure": "15:30",
                    },
                    {
                        "name": "Salerno",
                        "arrival": "22:42",
                        "departure": "22:42",
                    },
                ),
            )
            self.assertEqual(
                busone.lookup_routes("9951", date(2026, 12, 16)), ()
            )
            fetch.assert_called_once()

    @override_settings(BUSONE_CLIENT="test", BUSONE_USE="personal")
    def test_multiple_runs_and_after_midnight_times(self):
        data = timetable(
            {
                "trips.txt": (
                    "trip_id,service_id,trip_short_name,route_id\n"
                    "T,S,9951,R\nU,S,9951,R\n"
                ),
                "stop_times.txt": (
                    "trip_id,stop_id,stop_sequence,arrival_time,departure_time\n"
                    "T,A,1,24:21:00,24:25:00\nU,B,1,15:30:00,15:30:00\n"
                ),
            }
        )
        with patch.object(busone, "_download", return_value=data):
            routes = busone.lookup_routes("9951", date(2026, 12, 15))
        self.assertEqual(len(routes), 2)
        self.assertEqual(routes[0].stops[0]["arrival"], "00:21")
        self.assertEqual(routes[0].stops[0]["departure"], "00:25")

    @override_settings(BUSONE_CLIENT="test", BUSONE_USE="personal")
    def test_invalid_archive_is_not_cached(self):
        with patch.object(
            busone, "_download", side_effect=[b"invalid", timetable()]
        ):
            with self.assertRaises(busone.BusOneUnavailable):
                busone.lookup_routes("9951", date(2026, 12, 15))
            self.assertTrue(busone.lookup_routes("9951", date(2026, 12, 15)))

    @override_settings(BUSONE_CLIENT="", BUSONE_USE="personal")
    def test_missing_client_prevents_network_request(self):
        with patch.object(busone, "urlopen") as fetch:
            with self.assertRaises(busone.BusOneUnavailable):
                busone.lookup_routes("9951", date(2026, 12, 15))
        fetch.assert_not_called()

    @override_settings(
        BUSONE_CLIENT="test/app; contact", BUSONE_USE="personal"
    )
    def test_download_identifies_client(self):
        response = BytesIO(timetable())
        with patch.object(busone, "urlopen", return_value=response) as fetch:
            busone.lookup_routes("9951", date(2026, 12, 15))
        request = fetch.call_args.args[0]
        self.assertEqual(
            request.get_header("X-busone-client"), "test/app; contact"
        )
        self.assertEqual(request.get_header("X-busone-use"), "personal")

    @override_settings(BUSONE_CLIENT="test", BUSONE_USE="personal")
    def test_download_uses_descriptive_user_agent(self):
        with patch.object(
            busone, "urlopen", return_value=BytesIO(timetable())
        ) as fetch:
            busone.lookup_routes("9951", date(2026, 12, 15))
        request = fetch.call_args.args[0]
        self.assertEqual(
            request.get_header("User-agent"),
            "Ferroviere/0.1 (+https://ferroviere.onrender.com/)",
        )

    @override_settings(BUSONE_CLIENT="test", BUSONE_USE="personal")
    def test_truncated_csv_is_not_cached(self):
        truncated = timetable(
            {
                "stop_times.txt": (
                    "trip_id,stop_id,arrival_time,departure_time,stop_sequence\n"
                    "T,A,15:30:00,15:30:00\n"
                )
            }
        )
        with patch.object(
            busone, "_download", side_effect=[truncated, timetable()]
        ):
            with self.assertRaises(busone.BusOneUnavailable):
                busone.lookup_routes("9951", date(2026, 12, 15))
            self.assertTrue(busone.lookup_routes("9951", date(2026, 12, 15)))

    @override_settings(BUSONE_CLIENT="test", BUSONE_USE="personal")
    def test_bus_trips_are_excluded(self):
        data = timetable(
            {
                "routes.txt": "route_id,route_type\nR,101\nB,3\n",
                "trips.txt": (
                    "trip_id,service_id,trip_short_name,route_id\n"
                    "T,S,9951,R\nU,S,9951,B\n"
                ),
                "stop_times.txt": (
                    "trip_id,stop_id,stop_sequence,arrival_time,departure_time\n"
                    "T,A,1,15:30:00,15:30:00\nU,unknown,invalid,invalid,invalid\n"
                ),
            }
        )
        with patch.object(busone, "_download", return_value=data):
            routes = busone.lookup_routes("9951", date(2026, 12, 15))
        self.assertEqual(len(routes), 1)
        self.assertEqual(routes[0].stops[0]["name"], "Torino")
