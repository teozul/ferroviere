from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from enum import Enum, auto

from django.conf import settings

from ..providers import busone, viaggiatreno
from .position import estimate_position


class TripError(Enum):
    INVALID_DEPARTURE = auto()
    DETAILS_UNAVAILABLE = auto()
    PROVIDER_UNAVAILABLE = auto()


@dataclass(frozen=True)
class Route:
    stops: tuple
    delay: int | None = None
    cancelled: bool = False


@dataclass(frozen=True)
class TripLookup:
    departures: tuple = ()
    routes: tuple[Route, ...] = ()
    error: TripError | None = None


@dataclass(frozen=True)
class LookupRequest:
    number: str
    service_date: date
    origin: str = ""
    departure: str = ""
    board_delay: int | None = None


def _lookup_trenitalia(request: LookupRequest) -> TripLookup:
    try:
        origin, departure = request.origin, request.departure
        if not origin and not departure:
            departures = viaggiatreno.find_departures(request.number)
            if len(departures) != 1:
                return TripLookup(departures=departures)
            origin, departure = departures[0].origin, departures[0].timestamp
        elif not viaggiatreno.valid_departure(origin, departure):
            return TripLookup(error=TripError.INVALID_DEPARTURE)
        details = viaggiatreno.train_details(request.number, origin, departure)
    except viaggiatreno.ViaggiaTrenoUnavailable:
        return TripLookup(error=TripError.PROVIDER_UNAVAILABLE)
    if details is None:
        return TripLookup(error=TripError.DETAILS_UNAVAILABLE)
    return TripLookup(
        routes=(
            Route(
                tuple(details["stops"]),
                details.get("delay"),
                details.get("cancelled", False),
            ),
        )
    )


def _lookup_italo(request: LookupRequest) -> TripLookup:
    try:
        routes = busone.lookup_routes(request.number, request.service_date)
        return TripLookup(
            routes=tuple(Route(tuple(route.stops)) for route in routes)
        )
    except busone.BusOneUnavailable:
        return TripLookup(error=TripError.PROVIDER_UNAVAILABLE)


@dataclass(frozen=True)
class TripProvider:
    slug: str
    label: str
    board_aliases: frozenset[str]
    lookup: Callable[[LookupRequest], TripLookup]
    schedule_only: bool = False
    attribution: str = ""
    attribution_url: str = ""
    unavailable_message: str = "I dati sono temporaneamente indisponibili."


PROVIDERS = (
    TripProvider(
        "trenitalia",
        "Trenitalia",
        frozenset(
            {
                "TRENITALIA",
                "FRECCIAROSSA",
                "FRECCIARGENTO",
                "FRECCIABIANCA",
                "INTERCITY",
                "INTERCITY NOTTE",
            }
        ),
        _lookup_trenitalia,
        unavailable_message=(
            "I dati di ViaggiaTreno sono temporaneamente indisponibili."
        ),
    ),
    TripProvider(
        "italo",
        "Italo",
        frozenset(
            {"ITALO", "NTV", "ITALO ALTA VELOCITÀ", "ITALO ALTA VELOCITA'"}
        ),
        _lookup_italo,
        schedule_only=True,
        attribution="BusOne / Italo",
        attribution_url="https://proxy.busone.app/italo/?lang=it",
        unavailable_message=(
            "Gli orari di BusOne sono temporaneamente indisponibili."
        ),
    ),
)


def valid_train_number(number: str) -> bool:
    return 1 <= len(number) <= 6 and number.isascii() and number.isdigit()


def get_provider(slug):
    return next(
        (provider for provider in PROVIDERS if provider.slug == slug), None
    )


def default_provider():
    return get_provider(settings.ROOT_ROUTE_PROVIDER) or PROVIDERS[0]


def board_provider(train):
    if train["category"].upper() == "BUS" or not valid_train_number(
        train["number"]
    ):
        return None
    operator = train["operator"].upper()
    return next(
        (
            provider
            for provider in PROVIDERS
            if operator in provider.board_aliases
        ),
        None,
    )


def lookup_trip(provider: TripProvider, request: LookupRequest) -> TripLookup:
    trip = provider.lookup(request)
    if any(
        stop.get("last_observed_at")
        for route in trip.routes
        for stop in route.stops
    ):
        return trip
    routes = tuple(
        replace(
            route,
            stops=estimate_position(
                route.stops,
                request.service_date,
                route.delay
                if route.delay is not None
                else request.board_delay,
                cancelled=route.cancelled,
            ),
        )
        for route in trip.routes
    )
    if (
        sum(
            any(stop.get("estimated_at") for stop in route.stops)
            for route in routes
        )
        > 1
    ):
        return trip
    return replace(trip, routes=routes)
