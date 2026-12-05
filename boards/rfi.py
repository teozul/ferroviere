import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlencode
from urllib.request import urlopen

from bs4 import BeautifulSoup
from django.core.cache import cache

BASE_URL = "https://iechub.rfi.it/ArriviPartenze/"
TRENITALIA_BRANDS = {
    "TRENITALIA", "FRECCIAROSSA", "FRECCIARGENTO", "FRECCIABIANCA",
    "INTERCITY", "INTERCITY NOTTE",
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
        raise RfiUnavailable("RFI is temporarily unavailable. Please try again.") from error


def normalize(value):
    decomposed = unicodedata.normalize("NFD", value)
    unaccented = "".join(char for char in decomposed if not unicodedata.combining(char))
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
        raise RfiUnavailable("The RFI station list could not be read.")
    cache.set("rfi-stations", stations, timeout=3600)
    return stations


def search_stations(query):
    term = normalize(query)
    matches = []
    for station in get_stations():
        if term in (station.id, station.search_name):
            score = 0
        elif station.search_name.startswith(term):
            score = 1
        elif all(token in station.search_name for token in term.split()):
            score = 2
        else:
            continue
        matches.append((score, station))
    matches.sort(key=lambda match: (match[0], match[1].search_name, match[1].id))
    return [station for _, station in matches[:8]]


def get_board(station_id, mode):
    params = urlencode({"placeId": station_id, "arrivals": str(mode == "arrivals")})
    document = fetch_html(f"{BASE_URL}ArrivalsDepartures/Monitor?{params}")
    table = document.select_one("#monitor")
    caption = table.select_one("caption") if table else None
    station = re.search(
        r"stazione di\s+(.+)$", caption.get("aria-label", "") if caption else "", re.I
    )
    if not station:
        raise RfiUnavailable("The RFI board could not be read.")

    updated = re.search(
        r"aggiornato il\s+(\d{2}/\d{2}/\d{4})\s+alle ore\s+(\d{2}:\d{2}:\d{2})",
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
            if (train := parse_row(row))["number"] or train["time"] or train["location"]
        ],
    }


def parse_row(row):
    operator_image = row.select_one("[id=RVettore] img")
    operator = (
        (operator_image.get("alt", "").strip() if operator_image else "")
        or node_text(row.select_one("[id=RVettore]"))
    )
    number = node_text(row.select_one("[id=RTreno]"))
    category = row.select_one("[id=RCategoria] img")
    delay = row.select_one("[id=RRitardo]")
    details = row.select_one("[id=RDettagli]")
    popup = details.select_one(".FermateSuccessivePopupStyle") if details else None

    delay_text = node_text(delay)
    delay_label = delay.get("aria-label", "").strip() if delay else ""
    if delay_text:
        delay_label = f"+{delay_text} min"
    elif delay_label.strip('"').casefold() == "nessuno":
        delay_label = "On time"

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
                stops.extend(stop for stop in route.split(" - ") if stop)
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
        "viaggiatreno": operator.upper() in TRENITALIA_BRANDS
        and bool(re.fullmatch(r"[0-9]{1,6}", number)),
        "location": node_text(row.select_one("[id=RStazione] div"))
        or node_text(row.select_one("[id=RStazione]")),
        "time": node_text(row.select_one("[id=ROrario]")),
        "platform": node_text(row.select_one("[id=RBinario] div"))
        or node_text(row.select_one("[id=RBinario]")),
        "delay": delay_label or "Delay unavailable",
        "stops": stops,
        "notes": notes if notes.strip('"').casefold() != "nessuna" else "",
    }
