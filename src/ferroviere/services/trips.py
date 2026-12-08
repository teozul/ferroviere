import re
from dataclasses import dataclass
from enum import Enum, auto

from ..providers import viaggiatreno

TRENITALIA_BRANDS = {
    "TRENITALIA",
    "FRECCIAROSSA",
    "FRECCIARGENTO",
    "FRECCIABIANCA",
    "INTERCITY",
    "INTERCITY NOTTE",
}


class TripError(Enum):
    INVALID_DEPARTURE = auto()
    DETAILS_UNAVAILABLE = auto()
    PROVIDER_UNAVAILABLE = auto()


@dataclass(frozen=True)
class TripLookup:
    departures: tuple[viaggiatreno.Departure, ...] = ()
    details: dict | None = None
    error: TripError | None = None


def valid_train_number(number: str) -> bool:
    return bool(re.fullmatch(r"[0-9]{1,6}", number))


def supports_board_train(train):
    return (
        train["operator"].upper() in TRENITALIA_BRANDS
        and train["category"].upper() != "BUS"
        and valid_train_number(train["number"])
    )


def lookup_trip(
    number: str, origin: str = "", departure: str = ""
) -> TripLookup:
    try:
        if not origin and not departure:
            departures = viaggiatreno.find_departures(number)
            if len(departures) != 1:
                return TripLookup(departures=departures)
            selected = departures[0]
            origin, departure = selected.origin, selected.timestamp
        elif not (
            re.fullmatch(r"S[0-9]{5}", origin)
            and re.fullmatch(r"[0-9]{13}", departure)
        ):
            return TripLookup(error=TripError.INVALID_DEPARTURE)

        details = viaggiatreno.train_details(number, origin, departure)
    except viaggiatreno.ViaggiaTrenoUnavailable:
        return TripLookup(error=TripError.PROVIDER_UNAVAILABLE)
    if details is None:
        return TripLookup(error=TripError.DETAILS_UNAVAILABLE)
    return TripLookup(details=details)
