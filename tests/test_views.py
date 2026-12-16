import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
from django.core.cache import cache
from django.template.loader import render_to_string
from django.test import SimpleTestCase, override_settings

from ferroviere.providers import rfi

FIXTURES = Path(__file__).parent / "fixtures"


def rfi_document(url):
    if url == rfi.BASE_URL:
        filename = "station_list"
    else:
        filename = "arrivals" if "arrivals=True" in url else "departures"
    return BeautifulSoup(
        (FIXTURES / f"{filename}.html").read_text(), "html.parser"
    )


class FerroviereViewTests(SimpleTestCase):
    def test_stop_checkpoints_highlight_only_confirmed_observation(self):
        html = render_to_string(
            "ferroviere/stops.html",
            {
                "stops": [
                    {"name": "PIACENZA"},
                    {"name": "PONTENURE", "last_observed_at": "22:18"},
                    {"name": "CADEO"},
                ]
            },
        )
        page = BeautifulSoup(html, "html.parser")
        stops = page.select(".trip-stop")
        self.assertEqual(len(stops), 3)
        self.assertEqual(page.select(".trip-stop-observed"), [stops[1]])
        self.assertIn(
            "Ultimo rilevamento 22:18", stops[1].get_text(" ", strip=True)
        )

    def test_stop_list_marks_only_the_last_observed_stop(self):
        html = render_to_string(
            "ferroviere/stops.html",
            {
                "stops": [
                    {"name": "PIACENZA"},
                    {"name": "PONTENURE", "last_observed_at": "22:18"},
                    {"name": "CADEO"},
                ]
            },
        )
        stops = BeautifulSoup(html, "html.parser").select(".trip-stop")
        labels = [stop.get_text(" ", strip=True) for stop in stops]
        self.assertEqual(
            labels, ["PIACENZA", "PONTENURE Ultimo rilevamento 22:18", "CADEO"]
        )

    def test_passenger_lookup_offers_italo_operator(self):
        response = self.client.get("/passenger/")
        self.assertContains(response, 'name="operator"')
        self.assertContains(response, "Italo")

    def test_passenger_operator_choices_preserve_selection(self):
        cases = (
            (None, "trenitalia"),
            ("italo", "italo"),
            ("unknown", "trenitalia"),
        )
        for operator, selected in cases:
            with self.subTest(operator=operator):
                params = {} if operator is None else {"operator": operator}
                response = self.client.get("/passenger/", params)
                page = BeautifulSoup(response.content, "html.parser")
                group = page.select_one("form fieldset")
                self.assertIsNotNone(group)
                self.assertEqual(
                    group.legend.get_text(strip=True), "Operatore"
                )
                choices = group.select('input[type="radio"][name="operator"]')
                self.assertEqual(
                    [choice["value"] for choice in choices],
                    ["trenitalia", "italo"],
                )
                self.assertEqual(
                    [
                        choice["value"]
                        for choice in choices
                        if choice.has_attr("checked")
                    ],
                    [selected],
                )
                for choice in choices:
                    self.assertIsNotNone(
                        group.select_one(f'label[for="{choice["id"]}"]')
                    )

    @patch("ferroviere.services.trips.busone.lookup_routes")
    @patch("ferroviere.services.trips.viaggiatreno.find_departures")
    def test_italo_lookup_shows_scheduled_stops(self, trenitalia, busone):
        busone.return_value = (
            SimpleNamespace(
                stops=(
                    {"name": "TORINO", "departure": "15:30"},
                    {"name": "SALERNO", "arrival": "22:42"},
                )
            ),
        )
        response = self.client.get(
            "/passenger/", {"train": "9951", "operator": "italo"}
        )
        self.assertContains(response, "Orari programmati")
        self.assertContains(response, "TORINO")
        self.assertContains(response, "SALERNO")
        busone.assert_called_once()
        trenitalia.assert_not_called()

    @patch("ferroviere.services.trips.busone.lookup_routes")
    @patch("ferroviere.services.station_boards.load_board")
    def test_italo_board_uses_scheduled_stops_and_keeps_rfi_platform(
        self, board, busone
    ):
        row = {
            "operator": "ITALO",
            "category": "ALTA VELOCITA'",
            "number": "9951",
            "time": "22:05",
            "location": "SALERNO",
            "platform": "4",
            "stops": [],
        }
        board.return_value = (
            {
                "station_name": "NAPOLI CENTRALE",
                "updated": "15/12/2026 22:04:00",
                "rows": [row],
            },
            1,
            row,
        )
        busone.return_value = (
            SimpleNamespace(stops=({"name": "SALERNO", "arrival": "22:42"},)),
        )
        for headers in ({}, {"HX-Request": "true"}):
            with self.subTest(headers=headers):
                response = self.client.get(
                    "/", {"station": "1888", "train": "9951"}, headers=headers
                )
                self.assertContains(response, "Binario 4")
                self.assertContains(response, "Orari programmati")
                self.assertContains(response, "SALERNO")
        self.assertEqual(busone.call_args.args[1].isoformat(), "2026-12-15")

    @patch("ferroviere.services.trips.busone.lookup_routes")
    @patch("ferroviere.services.trips.viaggiatreno.find_departures")
    def test_invalid_operator_does_not_query_providers(
        self, trenitalia, busone
    ):
        response = self.client.get(
            "/passenger/", {"train": "9951", "operator": "unknown"}
        )
        self.assertContains(response, "Scegli un operatore valido.")
        trenitalia.assert_not_called()
        busone.assert_not_called()

    @patch("ferroviere.services.trips.busone.lookup_routes")
    def test_italo_lookup_shows_each_scheduled_variant(self, busone):
        busone.return_value = (
            SimpleNamespace(
                stops=(
                    {"name": "TORINO", "departure": "15:30"},
                    {"name": "ROMA"},
                )
            ),
            SimpleNamespace(
                stops=(
                    {"name": "MILANO", "departure": "16:30"},
                    {"name": "SALERNO"},
                )
            ),
        )
        response = self.client.get(
            "/passenger/", {"train": "9951", "operator": "italo"}
        )
        self.assertContains(response, "Ci sono più corse")
        for station in ("TORINO", "ROMA", "MILANO", "SALERNO"):
            self.assertContains(response, station)

    @patch("ferroviere.services.trips.busone.lookup_routes")
    @patch("ferroviere.services.station_boards.load_board")
    def test_italo_board_keeps_rfi_stops_when_busone_is_unavailable(
        self, board, busone
    ):
        from ferroviere.providers.busone import BusOneUnavailable

        row = {
            "operator": "NTV",
            "category": "ALTA VELOCITA'",
            "number": "9951",
            "time": "22:05",
            "location": "SALERNO",
            "platform": "4",
            "stops": [{"name": "SALERNO", "time": "22:42"}],
        }
        board.return_value = (
            {"station_name": "NAPOLI CENTRALE", "updated": "", "rows": [row]},
            1,
            row,
        )
        busone.side_effect = BusOneUnavailable
        response = self.client.get("/", {"station": "1888", "train": "9951"})
        self.assertContains(response, "Binario 4")
        self.assertContains(response, "Gli orari di BusOne")
        self.assertContains(response, "Dal tabellone RFI")

    @override_settings(WHITENOISE_USE_FINDERS=True)
    def test_home_screen_app_can_open_ferroviere(self):
        response = self.client.get("/passenger/")
        page = BeautifulSoup(response.content, "html.parser")
        manifest_link = page.select_one('link[rel="manifest"]')
        touch_icon = page.select_one('link[rel="apple-touch-icon"]')
        self.assertIsNotNone(manifest_link)
        self.assertIsNotNone(touch_icon)
        served_manifest = self.client.get(manifest_link["href"])
        self.assertEqual(served_manifest.status_code, 200)
        self.assertEqual(
            served_manifest.headers["Content-Type"],
            "application/manifest+json",
        )
        manifest = json.loads(b"".join(served_manifest.streaming_content))
        self.assertEqual(manifest["display"], "standalone")
        self.assertContains(
            self.client.get(manifest["start_url"]), "Cerca una stazione"
        )
        for path in (
            touch_icon["href"],
            *(icon["src"] for icon in manifest["icons"]),
        ):
            image = self.client.head(path)
            self.assertEqual(image.status_code, 200)
            self.assertEqual(image.headers["Content-Type"], "image/png")

    def test_navigation_and_search_forms_are_in_italian(self):
        board = self.client.get("/")
        self.assertContains(board, '<html lang="it">')
        self.assertContains(board, "Cerca una stazione")
        lookup = self.client.get("/passenger/")
        self.assertContains(
            lookup, "<title>Ferroviere · Ricerca treno</title>", html=True
        )
        self.assertContains(
            lookup,
            '<label for="train-number">Numero del treno</label>',
            html=True,
        )
        for response, description in (
            (board, "Arrivi e partenze in tempo reale"),
            (lookup, "Inserisci il numero del treno"),
        ):
            content = BeautifulSoup(response.content, "html.parser")
            title = content.find("h1", string="Ferroviere")
            self.assertIsNotNone(title)
            navigation = title.find_next("nav")
            self.assertIsNotNone(navigation)
            self.assertEqual(
                [link.get_text(strip=True) for link in navigation.select("a")],
                ["Tabellone", "Ricerca treno"],
            )
            self.assertIn(description, navigation.find_next("p").get_text())

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    @patch("ferroviere.providers.rfi.fetch_html", side_effect=rfi_document)
    def test_search_finds_calalzo_by_common_name_and_cortina_prefix(self, _):
        response = self.client.get("/", {"q": "Calalzo di Cadore - Cortina"})
        page = BeautifulSoup(response.content, "html.parser")
        self.assertEqual(
            [
                link.get_text(" ", strip=True)
                for link in page.select(".stations a")
            ],
            ["CALALZO PIEVE CADORE CORTINA 792"],
        )

        response = self.client.get(
            "/", {"q": "Corti"}, headers={"HX-Request": "true"}
        )
        page = BeautifulSoup(response.content, "html.parser")
        self.assertEqual(
            [
                link.get_text(" ", strip=True)
                for link in page.select(".stations a")
            ],
            ["CALALZO PIEVE CADORE CORTINA 792", "BOLOGNA CORTICELLA 673"],
        )

    @patch("ferroviere.providers.rfi.fetch_html", side_effect=rfi_document)
    def test_search_and_boards_with_and_without_htmx(self, fetch):
        search = self.client.get(
            "/", {"q": "roma tib"}, headers={"HX-Request": "true"}
        )
        self.assertNotContains(search, "<!doctype html>")
        self.assertContains(search, "ROMA TIBURTINA")
        self.assertIn("HX-Request", search.headers["Vary"])

        departures = self.client.get("/", {"q": "roma tib", "station": "2385"})
        self.assertContains(departures, "<!doctype html>")
        self.assertContains(departures, "TRENITALIA RV")
        self.assertContains(departures, "Per ROMA TERMINI")
        self.assertContains(departures, "Binario 16")
        self.assertContains(departures, "In orario")
        self.assertContains(
            departures, "station=2385&amp;mode=departures&amp;train=4155"
        )
        self.assertNotContains(departures, "Prossime fermate")
        self.assertContains(departures, "Cambio carrozza")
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
            "Da ROMA TERMINI",
            "21/03/2026 17:54:17",
            "LAVORI SULLA LINEA AD ALTA VELOCITÀ",
            "+5 min",
            "Cambio materiale",
        ):
            self.assertContains(arrivals, label)
        fetch.assert_called_with(
            f"{rfi.BASE_URL}ArrivalsDepartures/Monitor?placeId=2385&arrivals=True"
        )

    @patch("ferroviere.providers.rfi.fetch_html", side_effect=rfi_document)
    def test_board_links_preserve_search_with_reserved_characters(self, _):
        response = self.client.get(
            "/",
            {"q": "Roma & Tib", "station": "2385"},
            headers={"HX-Request": "true"},
        )
        page = BeautifulSoup(response.content, "html.parser")
        links = page.select(".stations a, .panel nav a, .board-trains a")
        self.assertTrue(links)
        for link in links:
            self.assertEqual(
                parse_qs(urlsplit(link["href"]).query)["q"], ["Roma & Tib"]
            )

    @patch("ferroviere.providers.rfi.fetch_html", side_effect=rfi_document)
    def test_shareable_train_selection(self, _):
        url = "/?station=2385&mode=departures&train=4155"
        with patch(
            "ferroviere.providers.viaggiatreno.urlopen",
            side_effect=TimeoutError,
        ):
            for headers in ({}, {"HX-Request": "true"}):
                with self.subTest(headers=headers):
                    response = self.client.get(url, headers=headers)
                    self.assertContains(
                        response, 'aria-expanded="true">4155</a>'
                    )
                    self.assertContains(
                        response, "<strong>ROMA TERMINI</strong>", html=True
                    )
                    self.assertContains(response, "Orario 18:38")
                    self.assertContains(
                        response,
                        "I dati di ViaggiaTreno sono temporaneamente "
                        "indisponibili.",
                    )
        expired = self.client.get("/?station=2385&mode=departures&train=1234")
        self.assertContains(
            expired, "Il treno 1234 non è più presente sul tabellone."
        )

    def test_known_run_displays_stops_and_status_inside_ferroviere(self):
        payload = (
            b'{"ritardo": 115, "fermate": '
            b'[{"stazione": "BOLZANO"}, {"stazione": "ROMA TERMINI"}]}'
        )
        with patch(
            "urllib.request.OpenerDirector.open", return_value=BytesIO(payload)
        ) as fetch:
            response = self.client.get(
                "/passenger/",
                {
                    "train": "8529",
                    "origin": "S02520",
                    "departure": "1796425200000",
                },
            )
        self.assertContains(response, "BOLZANO")
        self.assertContains(response, "ROMA TERMINI")
        self.assertContains(response, "115 min di ritardo")
        self.assertNotContains(response, 'href="https://www.viaggiatreno.it')
        self.assertIn(
            "/andamentoTreno/S02520/8529/1796425200000",
            fetch.call_args.args[0].full_url,
        )

    def test_frecciarossa_arrival_uses_live_details_without_rfi_stops(self):
        document = BeautifulSoup(
            """
            <table id="monitor">
              <caption aria-label="Elenco dei treni in arrivo
                nella stazione di ROMA TIBURTINA"></caption>
              <tr name="treno">
                <td id="RVettore"><img alt="FRECCIAROSSA"></td>
                <td id="RTreno">8529</td><td id="RStazione">BOLZANO</td>
              </tr>
            </table>
            """,
            "html.parser",
        )
        with (
            patch(
                "ferroviere.providers.rfi.fetch_html", return_value=document
            ),
            patch(
                "ferroviere.providers.viaggiatreno.train_details",
                return_value={
                    "stops": [{"name": "ORA"}],
                },
            ),
        ):
            response = self.client.get(
                "/?station=2385&mode=arrivals&train=8529"
                "&origin=S02026&departure=1796425200000"
            )
        self.assertContains(response, "<strong>ORA</strong>", html=True)

    def test_single_match_opens_stops_without_a_selection(self):
        payloads = [
            BytesIO(b"8529 - BOLZANO - 05/12/26|8529-S02026-1796425200000"),
            BytesIO(
                b'{"fermate": [{"stazione": "BOLZANO"}, {"stazione": "ORA"}]}'
            ),
        ]
        with patch(
            "ferroviere.providers.viaggiatreno.urlopen", side_effect=payloads
        ):
            response = self.client.get("/passenger/", {"train": "8529"})
        self.assertContains(response, "<strong>ORA</strong>", html=True)
        self.assertNotContains(response, "Scegli una partenza")

    @patch("ferroviere.providers.rfi.fetch_html", side_effect=rfi_document)
    def test_arrivals_and_departures_load_the_same_stops_inline(self, _):
        for mode, number in (("arrivals", "20517"), ("departures", "4155")):
            with self.subTest(mode=mode):
                payloads = [
                    BytesIO(
                        (
                            f"{number} - ORIGIN - 05/12/26|"
                            f"{number}-S02026-1796425200000"
                        ).encode()
                    ),
                    BytesIO(
                        b'{"ritardo": 5, "fermate": '
                        b'[{"stazione": "VENEZIA MESTRE"}]}'
                    ),
                ]
                with patch(
                    "ferroviere.providers.viaggiatreno.urlopen",
                    side_effect=payloads,
                ):
                    response = self.client.get(
                        "/",
                        {"station": "2385", "mode": mode, "train": number},
                        headers={"HX-Request": "true"},
                    )
                self.assertContains(
                    response, "<strong>VENEZIA MESTRE</strong>", html=True
                )
                self.assertContains(response, "5 min di ritardo")
                self.assertNotContains(response, "View live details for")

    @patch("ferroviere.providers.rfi.fetch_html", side_effect=rfi_document)
    def test_multiple_departures_keep_the_station_and_board_in_selection_links(
        self, _
    ):
        payload = (
            b"20517 - ORTE - 05/12/26|20517-S02026-1796425200000\n"
            b"20517 - ORTE - 06/12/26|20517-S02026-1796511600000"
        )
        with patch(
            "ferroviere.providers.viaggiatreno.urlopen",
            return_value=BytesIO(payload),
        ):
            response = self.client.get(
                "/",
                {
                    "q": "roma tib",
                    "station": "2385",
                    "mode": "arrivals",
                    "train": "20517",
                },
            )
        self.assertContains(response, "Scegli una partenza")
        page = BeautifulSoup(response.content, "html.parser")
        links = [
            link["href"] for link in page.select(".train-details .stations a")
        ]
        self.assertEqual(len(links), 2)
        with patch(
            "ferroviere.providers.viaggiatreno.urlopen",
            return_value=BytesIO(b'{"fermate": [{"stazione": "ORTE"}]}'),
        ):
            selected = self.client.get("/" + links[1])
        self.assertContains(selected, "<strong>ORTE</strong>", html=True)
        destination = BeautifulSoup(selected.content, "html.parser")
        selected_card = destination.find(id=urlsplit(links[1]).fragment)
        self.assertIsNotNone(selected_card)
        self.assertIn("ORTE", selected_card.get_text())

    def test_provider_failure_stays_on_ferroviere(self):
        with patch(
            "urllib.request.OpenerDirector.open", side_effect=TimeoutError
        ):
            response = self.client.get("/passenger/", {"train": "8529"})
        self.assertContains(
            response,
            "I dati di ViaggiaTreno sono temporaneamente indisponibili.",
        )
        self.assertNotContains(response, 'href="https://www.viaggiatreno.it')

    def test_empty_and_unavailable_train_results_are_distinct(self):
        run = {"origin": "S02520", "departure": "1796425200000"}
        cases = [
            ({}, b"", "Nessuna partenza trovata per il treno 8529."),
            (run, b"", "I dettagli in tempo reale di questa partenza"),
            (run, b"not JSON", "I dati di ViaggiaTreno sono temporaneamente"),
        ]
        for params, payload, message in cases:
            with (
                self.subTest(message=message),
                patch(
                    "urllib.request.OpenerDirector.open",
                    return_value=BytesIO(payload),
                ),
            ):
                response = self.client.get(
                    "/passenger/", {"train": "8529", **params}
                )
                self.assertContains(response, message)

    def test_cancelled_trip_shows_italian_status(self):
        payload = b'{"tipoTreno": "ST", "ritardo": 5, "fermate": []}'
        with patch(
            "urllib.request.OpenerDirector.open", return_value=BytesIO(payload)
        ):
            response = self.client.get(
                "/passenger/",
                {
                    "train": "8529",
                    "origin": "S02520",
                    "departure": "1796425200000",
                },
            )
        self.assertContains(response, "Soppresso")
        self.assertNotContains(response, "5 min di ritardo")

    def test_invalid_run_identifiers_do_not_call_the_provider(self):
        with patch("urllib.request.OpenerDirector.open") as fetch:
            response = self.client.get(
                "/passenger/",
                {
                    "train": "8529",
                    "origin": "invalid",
                    "departure": "1796425200000",
                },
            )
        self.assertContains(response, "Scegli una partenza valida.")
        fetch.assert_not_called()

    @patch("ferroviere.providers.rfi.urlopen", side_effect=TimeoutError)
    def test_outage_message_and_retry(self, _):
        response = self.client.get(
            "/", {"q": "roma"}, headers={"HX-Request": "true"}
        )
        self.assertContains(
            response, "I dati di RFI sono temporaneamente indisponibili"
        )
        with patch(
            "ferroviere.providers.rfi.fetch_html", side_effect=rfi_document
        ):
            self.assertContains(
                self.client.get("/", {"q": "roma"}), "ROMA TERMINI"
            )

    def test_padding_is_hidden_and_real_service_without_platform_remains(self):
        document = BeautifulSoup(
            """
            <table id="monitor">
              <caption aria-label="Elenco dei treni in arrivo
                nella stazione di BELLUNO"></caption>
              <tr name="treno" id="VE722">
                <td id="RTreno">VE722</td><td id="ROrario">23:22</td>
                <td id="RStazione">CONEGLIANO</td>
                <td id="RRitardo" aria-label='"Nessuno"'></td>
                <td id="RDettagli" aria-label='"Nessuna"'></td>
              </tr>
              <tr name="treno">
                <td id="RTreno"> </td><td id="ROrario"></td>
                <td id="RStazione"></td>
                <td id="RRitardo" aria-label='"Nessuno"'></td>
                <td id="RBinario" aria-label='"NonDisponibile"'></td>
                <td id="RDettagli" aria-label='"Nessuna"'></td>
              </tr>
            </table>
            """,
            "html.parser",
        )
        with patch(
            "ferroviere.providers.rfi.fetch_html", return_value=document
        ):
            response = self.client.get(
                "/", {"station": "625", "mode": "arrivals"}
            )
        self.assertContains(response, 'class="train"', count=1)
        self.assertContains(response, "VE722")
        self.assertContains(response, "Da CONEGLIANO")
        self.assertContains(response, "Binario da definire", count=1)
        self.assertContains(response, "In orario", count=1)
        self.assertNotContains(response, "Nessuna")

    @patch("ferroviere.providers.rfi.fetch_html")
    def test_invalid_params_and_health_do_not_contact_source(self, fetch):
        self.assertEqual(
            self.client.get("/", {"station": "../other"}).status_code, 400
        )
        self.assertEqual(
            self.client.get("/", {"mode": "other"}).status_code, 400
        )
        self.assertContains(self.client.get("/health/"), "ok")
        fetch.assert_not_called()

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_health_is_available_to_http_probe(self):
        self.assertEqual(self.client.get("/").status_code, 301)
        self.assertContains(self.client.get("/health/"), "ok")

    @patch(
        "ferroviere.providers.rfi.fetch_html",
        return_value=BeautifulSoup("<div>missing table</div>", "html.parser"),
    )
    def test_unrecognized_board_is_reported(self, _):
        self.assertContains(
            self.client.get("/", {"station": "2385"}),
            "Impossibile leggere il tabellone RFI.",
        )
