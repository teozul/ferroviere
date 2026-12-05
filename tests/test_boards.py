from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from boards import rfi

FIXTURES = Path(__file__).parent / "fixtures"


def rfi_document(url):
    if url == rfi.BASE_URL:
        filename = "stationList"
    else:
        filename = "arrivals" if "arrivals=True" in url else "departures"
    return BeautifulSoup((FIXTURES / f"{filename}.html").read_text(), "html.parser")


class BoardTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_search_ranking_and_station_cache(self):
        with patch("boards.rfi.fetch_html", side_effect=rfi_document) as fetch:
            self.assertEqual(rfi.search_stations("Róma tib")[0].id, "2385")
            self.assertEqual(rfi.search_stations("2416")[0].name, "ROMA TERMINI")
            self.assertEqual(rfi.search_stations("centrale bologna")[0].id, "683")
            fetch.assert_called_once_with(rfi.BASE_URL)

    @patch("boards.rfi.fetch_html", side_effect=rfi_document)
    def test_search_and_boards_with_and_without_htmx(self, fetch):
        search = self.client.get("/", {"q": "roma tib"}, headers={"HX-Request": "true"})
        self.assertNotContains(search, "<!doctype html>")
        self.assertContains(search, "ROMA TIBURTINA")
        self.assertIn("HX-Request", search.headers["Vary"])

        departures = self.client.get("/", {"q": "roma tib", "station": "2385"})
        self.assertContains(departures, "<!doctype html>")
        self.assertContains(departures, "TRENITALIA RV")
        self.assertContains(departures, "To ROMA TERMINI")
        self.assertContains(departures, "Platform 16")
        self.assertContains(departures, "On time")
        self.assertContains(departures, "station=2385&amp;mode=departures&amp;train=4155")
        self.assertNotContains(departures, "Upcoming stops")
        self.assertContains(departures, "Carriage change")
        fetch.assert_called_with(
            f"{rfi.BASE_URL}ArrivalsDepartures/Monitor?placeId=2385&arrivals=False"
        )

        arrivals = self.client.get(
            "/",
            {"q": "roma tib", "station": "2385", "mode": "arrivals"},
            headers={"HX-Request": "true"},
        )
        self.assertNotContains(arrivals, "<!doctype html>")
        for label in (
            "From ROMA TERMINI",
            "21/03/2026 17:54:17",
            "WORKS ON THE HIGH SPEED LINE",
            "+5 min",
            "Cambio materiale",
        ):
            self.assertContains(arrivals, label)
        fetch.assert_called_with(
            f"{rfi.BASE_URL}ArrivalsDepartures/Monitor?placeId=2385&arrivals=True"
        )

    @patch("boards.rfi.fetch_html", side_effect=rfi_document)
    def test_shareable_train_selection(self, _):
        url = "/?station=2385&mode=departures&train=4155"
        for headers in ({}, {"HX-Request": "true"}):
            with self.subTest(headers=headers):
                response = self.client.get(url, headers=headers)
                self.assertContains(response, 'aria-expanded="true">4155</a>')
                self.assertContains(response, "<li>ROMA TERMINI (18:38)</li>", html=True)

        fallback = self.client.get("/?station=2385&mode=arrivals&train=20517")
        self.assertContains(fallback, "View live details for 20517")
        self.assertContains(fallback, "/passenger/?train=20517")
        expired = self.client.get("/?station=2385&mode=departures&train=1234")
        self.assertContains(expired, "Train 1234 is no longer listed on this live board.")

    def test_known_run_displays_stops_and_status_inside_ferroviere(self):
        payload = b'{"ritardo": 115, "fermate": [{"stazione": "BOLZANO"}, {"stazione": "ROMA TERMINI"}]}'
        with patch("urllib.request.OpenerDirector.open", return_value=BytesIO(payload)) as fetch:
            response = self.client.get(
                "/passenger/",
                {"train": "8529", "origin": "S02520", "departure": "1796425200000"},
            )
        self.assertContains(response, "BOLZANO")
        self.assertContains(response, "ROMA TERMINI")
        self.assertContains(response, "115 min late")
        self.assertNotContains(response, 'href="https://www.viaggiatreno.it')
        self.assertIn("/andamentoTreno/S02520/8529/1796425200000", fetch.call_args.args[0].full_url)

    def test_frecciarossa_arrival_links_to_viaggiatreno_without_rfi_stops(self):
        document = BeautifulSoup(
            """
            <table id="monitor">
              <caption aria-label="Elenco dei treni in arrivo nella stazione di ROMA TIBURTINA"></caption>
              <tr name="treno">
                <td id="RVettore"><img alt="FRECCIAROSSA"></td>
                <td id="RTreno">8529</td><td id="RStazione">BOLZANO</td>
              </tr>
            </table>
            """,
            "html.parser",
        )
        with patch("boards.rfi.fetch_html", return_value=document):
            response = self.client.get("/?station=2385&mode=arrivals&train=8529")
        self.assertContains(response, 'href="/passenger/?train=8529"')

    def test_number_only_lookup_links_to_internal_run_selection(self):
        payload = b"8529 - BOLZANO - 05/12/26|8529-S02520-1796425200000"
        with patch("urllib.request.OpenerDirector.open", return_value=BytesIO(payload)):
            response = self.client.get("/passenger/", {"train": "8529"})
        self.assertContains(response, 'value="8529"')
        self.assertContains(
            response, '/passenger/?train=8529&amp;origin=S02520&amp;departure=1796425200000'
        )
        self.assertNotContains(response, 'href="https://www.viaggiatreno.it')

    @patch("boards.rfi.fetch_html", side_effect=rfi_document)
    def test_arrival_and_departure_links_use_the_passenger_lookup(self, _):
        for mode, number in (("arrivals", "20517"), ("departures", "4155")):
            with self.subTest(mode=mode):
                board = self.client.get(
                    "/", {"station": "2385", "mode": mode, "train": number},
                    headers={"HX-Request": "true"},
                )
                page = BeautifulSoup(board.content, "html.parser")
                link = page.select_one(".train-details a")
                self.assertIsNotNone(link)
                with patch("urllib.request.OpenerDirector.open", return_value=BytesIO(b"")):
                    response = self.client.get(link["href"])
                self.assertContains(response, f'value="{number}"')
                self.assertNotContains(response, 'href="https://www.viaggiatreno.it')

    def test_provider_failure_stays_on_ferroviere(self):
        with patch("urllib.request.OpenerDirector.open", side_effect=TimeoutError):
            response = self.client.get("/passenger/", {"train": "8529"})
        self.assertContains(response, "ViaggiaTreno data is temporarily unavailable.")
        self.assertNotContains(response, 'href="https://www.viaggiatreno.it')

    def test_invalid_run_identifiers_do_not_call_the_provider(self):
        with patch("urllib.request.OpenerDirector.open") as fetch:
            response = self.client.get(
                "/passenger/", {"train": "8529", "origin": "invalid", "departure": "1796425200000"}
            )
        self.assertContains(response, "Invalid train run.")
        fetch.assert_not_called()

    @patch("boards.rfi.urlopen", side_effect=TimeoutError)
    def test_outage_message_and_retry(self, _):
        response = self.client.get("/", {"q": "roma"}, headers={"HX-Request": "true"})
        self.assertContains(response, "RFI is temporarily unavailable")
        with patch("boards.rfi.fetch_html", side_effect=rfi_document):
            self.assertContains(self.client.get("/", {"q": "roma"}), "ROMA TERMINI")

    def test_padding_is_hidden_and_real_service_without_platform_remains(self):
        document = BeautifulSoup(
            """
            <table id="monitor">
              <caption aria-label="Elenco dei treni in arrivo nella stazione di BELLUNO"></caption>
              <tr name="treno" id="VE722">
                <td id="RTreno">VE722</td><td id="ROrario">23:22</td>
                <td id="RStazione">CONEGLIANO</td>
                <td id="RRitardo" aria-label='"Nessuno"'></td>
                <td id="RDettagli" aria-label='"Nessuna"'></td>
              </tr>
              <tr name="treno">
                <td id="RTreno"> </td><td id="ROrario"></td><td id="RStazione"></td>
                <td id="RRitardo" aria-label='"Nessuno"'></td>
                <td id="RBinario" aria-label='"NonDisponibile"'></td>
                <td id="RDettagli" aria-label='"Nessuna"'></td>
              </tr>
            </table>
            """,
            "html.parser",
        )
        with patch("boards.rfi.fetch_html", return_value=document):
            response = self.client.get("/", {"station": "625", "mode": "arrivals"})
        self.assertContains(response, 'class="train"', count=1)
        self.assertContains(response, "VE722")
        self.assertContains(response, "From CONEGLIANO")
        self.assertContains(response, "Platform TBD", count=1)
        self.assertContains(response, "On time", count=1)
        self.assertNotContains(response, "Nessuna")

    @patch("boards.rfi.fetch_html")
    def test_invalid_params_and_health_do_not_contact_source(self, fetch):
        self.assertEqual(self.client.get("/", {"station": "../other"}).status_code, 400)
        self.assertEqual(self.client.get("/", {"mode": "other"}).status_code, 400)
        self.assertContains(self.client.get("/health/"), "ok")
        fetch.assert_not_called()

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_health_is_available_to_http_probe(self):
        self.assertEqual(self.client.get("/").status_code, 301)
        self.assertContains(self.client.get("/health/"), "ok")

    @patch("boards.rfi.fetch_html", return_value=BeautifulSoup("<div>missing table</div>", "html.parser"))
    def test_unrecognized_board_is_reported(self, _):
        self.assertContains(self.client.get("/", {"station": "2385"}), "The RFI board could not be read.")
