import json
import re
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

API_URL = "https://www.viaggiatreno.it/infomobilita/resteasy/viaggiatreno"
ROME = ZoneInfo("Europe/Rome")
TRENITALIA_BRANDS = {
    "TRENITALIA",
    "FRECCIAROSSA",
    "FRECCIARGENTO",
    "FRECCIABIANCA",
    "INTERCITY",
    "INTERCITY NOTTE",
}


def valid_train_number(number):
    return bool(re.fullmatch(r"[0-9]{1,6}", number))


def supports_board_train(train):
    return (
        train["operator"].upper() in TRENITALIA_BRANDS
        and train["category"].upper() != "BUS"
        and valid_train_number(train["number"])
    )


def valid_run(origin, departure):
    return bool(
        re.fullmatch(r"S[0-9]{5}", origin)
        and re.fullmatch(r"[0-9]{13}", departure)
    )


def fetch(path):
    request = Request(
        f"{API_URL}/{path}",
        headers={"User-Agent": "Mozilla/5.0 (compatible; Ferroviere/1.0)"},
    )
    with urlopen(request, timeout=5) as response:
        return response.read().decode("utf-8").strip()


def find_runs(number):
    data = fetch(f"cercaNumeroTrenoTrenoAutocomplete/{number}")
    runs = {}
    for line in data.splitlines():
        label, _, key = line.partition("|")
        match = re.fullmatch(
            r"([0-9]{1,6})-(S[0-9]{5})-([0-9]{13})", key.strip()
        )
        if match and int(match[1]) == int(number):
            query = urlencode(
                {"train": match[1], "origin": match[2], "departure": match[3]}
            )
            runs[query] = label.strip() or match[1]
    if data and not runs:
        raise ValueError("Unexpected ViaggiaTreno search response.")
    return runs


def clock_time(timestamp):
    if (
        isinstance(timestamp, int)
        and not isinstance(timestamp, bool)
        and 0 < timestamp < 10**13
    ):
        return datetime.fromtimestamp(timestamp / 1000, tz=ROME).strftime(
            "%H:%M"
        )
    return ""


def train_details(number, origin, departure):
    data = fetch(f"andamentoTreno/{origin}/{number}/{departure}")
    if not data:
        return None

    details = json.loads(data)
    if not isinstance(details, dict) or not isinstance(
        details.get("fermate"), list
    ):
        raise ValueError("Unexpected ViaggiaTreno detail response.")

    return {
        "status": "Soppresso" if details.get("tipoTreno") == "ST" else "",
        "delay": details.get("ritardo"),
        "stops": [
            {
                "name": stop["stazione"],
                "arrival": clock_time(stop.get("arrivo_teorico")),
                "departure": clock_time(stop.get("partenza_teorica")),
                "actual_arrival": clock_time(stop.get("arrivoReale")),
                "actual_departure": clock_time(stop.get("partenzaReale")),
                "cancelled": stop.get("actualFermataType") == 3,
            }
            for stop in details["fermate"]
            if isinstance(stop, dict) and stop.get("stazione")
        ],
    }
