from dataclasses import dataclass
from datetime import date
from enum import Enum, auto

from ..providers import busone, viaggiatreno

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
    BUSONE_UNAVAILABLE = auto()


@dataclass(frozen=True)
class TripLookup:
    departures: tuple[viaggiatreno.Departure, ...] = ()
    details: dict | None = None
    error: TripError | None = None
    scheduled_routes: tuple = ()


def valid_train_number(number: str) -> bool:
    return viaggiatreno.valid_train_number(number)


def supports_board_train(train):
    return (
        train["operator"].upper() in TRENITALIA_BRANDS
        and train["category"].upper() != "BUS"
        and valid_train_number(train["number"])
    )


def is_italo_train(train):
    return (
        train["operator"].upper()
        in {"ITALO", "NTV", "ITALO ALTA VELOCITÀ", "ITALO ALTA VELOCITA'"}
        and train["category"].upper() != "BUS"
        and valid_train_number(train["number"])
    )


def lookup_italo(number: str, service_date: date) -> TripLookup:
    try:
        return TripLookup(
            scheduled_routes=busone.lookup_routes(number, service_date)
        )
    except busone.BusOneUnavailable:
        return TripLookup(error=TripError.BUSONE_UNAVAILABLE)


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
        elif not viaggiatreno.valid_departure(origin, departure):
            return TripLookup(error=TripError.INVALID_DEPARTURE)

        details = viaggiatreno.train_details(number, origin, departure)
    except viaggiatreno.ViaggiaTrenoUnavailable:
        return TripLookup(error=TripError.PROVIDER_UNAVAILABLE)
    if details is None:
        return TripLookup(error=TripError.DETAILS_UNAVAILABLE)
    return TripLookup(details=details)
