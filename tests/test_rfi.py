from unittest import TestCase

from bs4 import BeautifulSoup

from ferroviere.providers.rfi import parse_row


class RfiRowTests(TestCase):
    def test_details_preserve_untimed_stops_and_notes(self):
        row = BeautifulSoup(
            """
            <tr><td id="RDettagli">
              <div class="FermateSuccessivePopupStyle">
                <div class="titoloInfoAggiuntive">Fermate successive</div>
                <div class="testoinfoaggiuntive">
                  FERMA A: ROMA (8:05) - MILANO
                </div>
                <div class="titoloInfoAggiuntive">Informazioni</div>
                <div class="testoinfoaggiuntive">Cambio carrozza</div>
              </div>
            </td></tr>
            """,
            "html.parser",
        ).tr

        train = parse_row(row)

        self.assertEqual(
            train["stops"],
            [{"name": "ROMA", "time": "08:05"}, {"name": "MILANO"}],
        )
        self.assertEqual(train["notes"], "Cambio carrozza")

    def test_empty_details_use_label_and_hide_placeholder(self):
        row = BeautifulSoup(
            '<tr><td id="RDettagli" aria-label=\'"Nessuna"\'></td></tr>',
            "html.parser",
        ).tr

        train = parse_row(row)

        self.assertEqual(train["stops"], [])
        self.assertEqual(train["notes"], "")

    def test_placeholder_text_uses_real_label(self):
        row = BeautifulSoup(
            '<tr><td id="RDettagli" aria-label="Cambio carrozza">'
            "Nessuna</td></tr>",
            "html.parser",
        ).tr

        train = parse_row(row)

        self.assertEqual(train["notes"], "Cambio carrozza")
