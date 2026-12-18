import json
import re
from dataclasses import dataclass
from datetime import datetime
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

API_URL = "https://www.viaggiatreno.it/infomobilita/resteasy/viaggiatreno"
ROME = ZoneInfo("Europe/Rome")
_TRAIN_NUMBER_PATTERN = re.compile(r"[0-9]{1,6}")
_ORIGIN_ID_PATTERN = re.compile(r"S[0-9]{5}")
_DEPARTURE_TIMESTAMP_PATTERN = re.compile(r"[0-9]{13}")
_DEPARTURE_KEY_PATTERN = re.compile(
    rf"({_TRAIN_NUMBER_PATTERN.pattern})-({_ORIGIN_ID_PATTERN.pattern})"
    rf"-({_DEPARTURE_TIMESTAMP_PATTERN.pattern})"
)
_SUPPRESSED_TRAIN_TYPE = "ST"
_SUPPRESSED_STOP_TYPE = 3


def valid_departure(origin, timestamp):
    return bool(
        _ORIGIN_ID_PATTERN.fullmatch(origin)
        and _DEPARTURE_TIMESTAMP_PATTERN.fullmatch(timestamp)
    )


class ViaggiaTrenoUnavailable(Exception):
    pass


@dataclass(frozen=True)
class Departure:
    number: str
    origin: str
    timestamp: str
    label: str


def fetch(path):
    request = Request(
        f"{API_URL}/{path}",
        headers={"User-Agent": "Mozilla/5.0 (compatible; Ferroviere/1.0)"},
    )
    try:
        with urlopen(request, timeout=5) as response:
            return response.read().decode("utf-8").strip()
    except (OSError, ValueError) as error:
        raise ViaggiaTrenoUnavailable(
            "Could not fetch ViaggiaTreno data."
        ) from error


def find_departures(number: str) -> tuple[Departure, ...]:
    data = fetch(f"cercaNumeroTrenoTrenoAutocomplete/{number}")
    departures = {}
    for line in data.splitlines():
        label, _, key = line.partition("|")
        match = _DEPARTURE_KEY_PATTERN.fullmatch(key.strip())
        if match and int(match[1]) == int(number):
            key = match.groups()
            departures[key] = Departure(*key, label=label.strip() or match[1])
    if data and not departures:
        raise ViaggiaTrenoUnavailable("Unexpected train search response.")
    return tuple(departures.values())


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

    try:
        details = json.loads(data)
    except json.JSONDecodeError as error:
        raise ViaggiaTrenoUnavailable("Invalid train details JSON.") from error
    if not isinstance(details, dict) or not isinstance(
        details.get("fermate"), list
    ):
        raise ViaggiaTrenoUnavailable("Unexpected train details response.")

    train_cancelled = details.get("tipoTreno") == _SUPPRESSED_TRAIN_TYPE
    stops = []
    latest_observation = None
    now = datetime.now(ROME).timestamp() * 1000
    for stop in details["fermate"]:
        if not isinstance(stop, dict) or not stop.get("stazione"):
            continue
        cancelled = stop.get("actualFermataType") == _SUPPRESSED_STOP_TYPE
        stops.append(
            {
                "name": stop["stazione"],
                "arrival": clock_time(stop.get("arrivo_teorico")),
                "departure": clock_time(stop.get("partenza_teorica")),
                "actual_arrival": clock_time(stop.get("arrivoReale")),
                "actual_departure": clock_time(stop.get("partenzaReale")),
                "cancelled": cancelled,
            }
        )
        for field, timestamp in (
            ("arrival", stop.get("arrivo_teorico")),
            ("departure", stop.get("partenza_teorica")),
        ):
            if stops[-1][field]:
                stops[-1][f"{field}_timestamp"] = timestamp
        if not train_cancelled and not cancelled:
            for timestamp in (
                stop.get("arrivoReale"),
                stop.get("partenzaReale"),
            ):
                if clock_time(timestamp) and timestamp <= now:
                    observation = (timestamp, len(stops) - 1)
                    if (
                        latest_observation is None
                        or observation > latest_observation
                    ):
                        latest_observation = observation
    if latest_observation is not None:
        timestamp, index = latest_observation
        stops[index]["last_observed_at"] = clock_time(timestamp)

    return {
        "cancelled": train_cancelled,
        "delay": details.get("ritardo"),
        "stops": stops,
    }
