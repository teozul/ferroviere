import re
from dataclasses import dataclass
from urllib.parse import urlencode
from urllib.request import urlopen

from bs4 import BeautifulSoup

BASE_URL = "https://iechub.rfi.it/ArriviPartenze/"


class RfiUnavailable(Exception):
    pass


class RfiResponseError(RfiUnavailable):
    pass


@dataclass(frozen=True)
class Station:
    id: str
    name: str


def fetch_html(url):
    try:
        with urlopen(url, timeout=5) as response:
            return BeautifulSoup(response.read(), "html.parser")
    except (OSError, ValueError) as error:
        raise RfiUnavailable("Could not fetch RFI data.") from error


def node_text(node):
    return " ".join(node.get_text().split()) if node is not None else ""


def get_stations():
    document = fetch_html(BASE_URL)
    stations = []
    for option in document.select("#ElencoLocalita option[value]"):
        station_id = option["value"].strip()
        name = node_text(option)
        if re.fullmatch(r"[0-9]{1,12}", station_id) and name:
            stations.append(Station(station_id, name))
    if not stations:
        raise RfiResponseError("Could not read the RFI station list.")
    return stations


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
        raise RfiResponseError("Could not read the RFI station board.")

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
        "delay_minutes": delay_text,
        "on_time": delay_label.strip('"').casefold() == "nessuno",
        "delay_note": delay_label,
        "stops": stops,
        "notes": notes if notes.strip('"').casefold() != "nessuna" else "",
    }
