import json
from unittest.mock import patch

from django.test import SimpleTestCase

from ferroviere.providers import viaggiatreno


def train_details(stops, train_type=None):
    with patch.object(
        viaggiatreno,
        "fetch",
        return_value=json.dumps({"fermate": stops, "tipoTreno": train_type}),
    ):
        return viaggiatreno.train_details("123", "S12345", "123")


class TrainObservationTests(SimpleTestCase):
    def test_suppressed_train_has_no_observation_marker(self):
        details = train_details(
            [{"stazione": "A", "arrivoReale": 1577833260000}], "ST"
        )
        self.assertTrue(details["cancelled"])
        self.assertEqual(details["stops"][0]["actual_arrival"], "00:01")
        self.assertNotIn("last_observed_at", details["stops"][0])

    def test_latest_observed_stop_uses_epoch_across_midnight(self):
        stops = train_details(
            [
                {"stazione": "A", "partenzaReale": 1577833140000},
                {"stazione": "B", "arrivoReale": 1577833260000},
                {"stazione": "C", "arrivo_teorico": 1577833380000},
            ]
        )["stops"]
        self.assertNotIn("last_observed_at", stops[0])
        self.assertEqual(stops[1]["last_observed_at"], "00:01")
        self.assertNotIn("last_observed_at", stops[2])

    def test_cancelled_future_and_invalid_events_are_ignored(self):
        stops = train_details(
            [
                {"stazione": "A", "arrivoReale": 1577833260000},
                {
                    "stazione": "B",
                    "partenzaReale": 1577833320000,
                    "actualFermataType": 3,
                },
                {"stazione": "C", "arrivoReale": 4102444800000},
                {"stazione": "D", "arrivoReale": True, "partenzaReale": "123"},
            ]
        )["stops"]
        self.assertEqual(stops[0]["last_observed_at"], "00:01")
        for stop in stops[1:]:
            self.assertNotIn("last_observed_at", stop)

    def test_equal_events_mark_downstream_stop(self):
        stops = train_details(
            [
                {"stazione": "A", "partenzaReale": 1577833260000},
                {"stazione": "B", "arrivoReale": 1577833260000},
            ]
        )["stops"]
        self.assertNotIn("last_observed_at", stops[0])
        self.assertEqual(stops[1]["last_observed_at"], "00:01")
