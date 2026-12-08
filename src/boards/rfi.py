import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlencode
from urllib.request import urlopen

from bs4 import BeautifulSoup
from django.core.cache import cache

BASE_URL = "https://iechub.rfi.it/ArriviPartenze/"
STATION_CONNECTORS = {
    "DI",
    "DA",
    "DEL",
    "DELL",
    "DELLA",
    "DEI",
    "DEGLI",
    "DELLE",
}


class RfiUnavailable(Exception):
    pass


@dataclass(frozen=True)
class Station:
    id: str
    name: str
    search_name: str


def fetch_html(url):
    try:
        with urlopen(url, timeout=5) as response:
            return BeautifulSoup(response.read(), "html.parser")
    except (OSError, ValueError) as error:
        raise RfiUnavailable(
            "I dati di RFI sono temporaneamente indisponibili. Riprova."
        ) from error


def normalize(value):
    decomposed = unicodedata.normalize("NFD", value)
    unaccented = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    return re.sub(r"[^A-Z0-9]+", " ", unaccented.upper()).strip()


def node_text(node):
    return " ".join(node.get_text().split()) if node is not None else ""


def get_stations():
    stations = cache.get("rfi-stations")
    if stations is not None:
        return stations

    document = fetch_html(BASE_URL)
    stations = []
    for option in document.select("#ElencoLocalita option[value]"):
        station_id = option["value"].strip()
        name = node_text(option)
        if re.fullmatch(r"[0-9]{1,12}", station_id) and name:
            stations.append(Station(station_id, name, normalize(name)))
    if not stations:
        raise RfiUnavailable(
            "Impossibile leggere l’elenco delle stazioni RFI."
        )
    cache.set("rfi-stations", stations, timeout=3600)
    return stations


def search_stations(query):
    term = normalize(query)
    if not term:
        return []

    words = term.split()
    tokens = [
        word for word in words if word not in STATION_CONNECTORS
    ] or words
    matches = []
    for station in get_stations():
        name = station.search_name
        if term in (station.id, name):
            score = (0, 0)
        elif name.startswith(term):
            score = (1, 0)
        elif all(token in name for token in tokens):
            name_words = name.split()
            suffix_lengths = [
                min(
                    (
                        len(word) - len(token)
                        for word in name_words
                        if word.startswith(token)
                    ),
                    default=None,
                )
                for token in tokens
            ]
            score = (
                (3, 0) if None in suffix_lengths else (2, sum(suffix_lengths))
            )
        else:
            continue
        matches.append((score, station))
    matches.sort(
        key=lambda match: (match[0], match[1].search_name, match[1].id)
    )
    return [station for _, station in matches[:8]]


def get_board(station_id, mode):
    params = urlencode(
        {"placeId": station_id, "arrivals": str(mode == "arrivals")}
    )
    document = fetch_html(f"{BASE_URL}ArrivalsDepartures/Monitor?{params}")
    table = document.select_one("#monitor")
    caption = table.select_one("caption") if table else None
    station = re.search(
        r"stazione di\s+(.+)$",
        caption.get("aria-label", "") if caption else "",
        re.I,
    )
    if not station:
        raise RfiUnavailable("Impossibile leggere il tabellone RFI.")

    updated = re.search(
        r"aggiornato il\s+(\d{2}/\d{2}/\d{4})"
        r"\s+alle ore\s+(\d{2}:\d{2}:\d{2})",
        document.get_text(" "),
        re.I,
    )
    return {
        "station_name": " ".join(station[1].split()),
        "updated": " ".join(updated.groups()) if updated else "",
        "messages": [
            message
            for node in document.select(".marqueeinfosupp > div")
            if (message := node_text(node))
        ],
        "rows": [
            train
            for row in table.select("tr[name=treno]")
            if (train := parse_row(row))["number"]
            or train["time"]
            or train["location"]
        ],
    }


def parse_row(row):
    operator_image = row.select_one("[id=RVettore] img")
    operator = (
        operator_image.get("alt", "").strip() if operator_image else ""
    ) or node_text(row.select_one("[id=RVettore]"))
    number = node_text(row.select_one("[id=RTreno]"))
    category = row.select_one("[id=RCategoria] img")
    delay = row.select_one("[id=RRitardo]")
    details = row.select_one("[id=RDettagli]")
    popup = (
        details.select_one(".FermateSuccessivePopupStyle") if details else None
    )

    delay_text = node_text(delay)
    delay_label = delay.get("aria-label", "").strip() if delay else ""
    if delay_text:
        delay_label = f"+{delay_text} min"
    elif delay_label.strip('"').casefold() == "nessuno":
        delay_label = "In orario"

    stops = []
    notes = node_text(details) if popup is None else ""
    if popup:
        for heading in popup.select(".titoloInfoAggiuntive"):
            body = heading.find_next_sibling()
            if not body or "testoinfoaggiuntive" not in body.get("class", []):
                continue
            content = node_text(body)
            if node_text(heading).casefold() == "fermate successive":
                route = re.sub(r"^FERMA A:\s*", "", content, flags=re.I)
                for stop in filter(None, route.split(" - ")):
                    timed_stop = re.fullmatch(
                        r"(.+?)\s*\(([0-9]{1,2}:[0-9]{2})\)", stop
                    )
                    if timed_stop:
                        stops.append(
                            {
                                "name": timed_stop[1],
                                "time": timed_stop[2].zfill(5),
                            }
                        )
                    else:
                        stops.append({"name": stop})
            elif content:
                notes = " ".join(filter(None, (notes, content)))
    if not notes or notes.strip('"').casefold() == "nessuna":
        notes = details.get("aria-label", "").strip() if details else ""

    return {
        "operator": operator,
        "category": re.sub(
            r"^Categoria\s+",
            "",
            (category.get("alt", "").strip() if category else "")
            or node_text(row.select_one("[id=RCategoria]")),
            flags=re.I,
        ),
        "number": number,
        "location": node_text(row.select_one("[id=RStazione] div"))
        or node_text(row.select_one("[id=RStazione]")),
        "time": node_text(row.select_one("[id=ROrario]")),
        "platform": node_text(row.select_one("[id=RBinario] div"))
        or node_text(row.select_one("[id=RBinario]")),
        "delay": delay_label or "Ritardo non disponibile",
        "stops": stops,
        "notes": notes if notes.strip('"').casefold() != "nessuna" else "",
    }
