import re
from datetime import datetime
from zoneinfo import ZoneInfo

from django.http import HttpResponse, HttpResponseBadRequest, QueryDict
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from django.views.decorators.vary import vary_on_headers

from ..providers.rfi import RfiResponseError, RfiUnavailable
from ..services import station_boards, trips

RFI_UNAVAILABLE = "I dati di RFI sono temporaneamente indisponibili. Riprova."
TRIP_ERROR_MESSAGES = {
    trips.TripError.INVALID_DEPARTURE: "Scegli una partenza valida.",
    trips.TripError.DETAILS_UNAVAILABLE: (
        "I dettagli in tempo reale di questa partenza non sono disponibili."
    ),
}
ROME = ZoneInfo("Europe/Rome")


def _board_date(updated):
    try:
        return datetime.strptime(updated, "%d/%m/%Y %H:%M:%S").date()
    except ValueError:
        return timezone.localdate(timezone=ROME)


@require_safe
@never_cache
@vary_on_headers("HX-Request")
def home(request):
    query = request.GET.get("q", "").strip()[:100]
    station_id = request.GET.get("station", "")
    mode = request.GET.get("mode", "departures")
    train_number = request.GET.get("train", "")
    if mode not in ("arrivals", "departures") or (
        station_id and not re.fullmatch(r"[0-9]{1,12}", station_id)
    ):
        return HttpResponseBadRequest(
            "Stazione o tipo di tabellone non valido."
        )
    if train_number and (not station_id or len(train_number) > 40):
        return HttpResponseBadRequest("Selezione del treno non valida.")

    context = {"query": query, "station_id": station_id, "mode": mode}
    board_params = QueryDict(mutable=True)
    board_params.update(q=query, station=station_id, mode=mode)
    context["board_params"] = board_params
    context["trip_params"] = board_params
    if query:
        try:
            context["stations"] = station_boards.search_stations(query)
        except RfiResponseError:
            context["search_error"] = (
                "Impossibile leggere l’elenco delle stazioni RFI."
            )
        except RfiUnavailable:
            context["search_error"] = RFI_UNAVAILABLE

    if station_id:
        try:
            board, position, row = station_boards.load_board(
                station_id, mode, train_number
            )
        except RfiResponseError:
            context["board_error"] = "Impossibile leggere il tabellone RFI."
        except RfiUnavailable:
            context["board_error"] = RFI_UNAVAILABLE
        else:
            context["board"] = board
            if row is not None:
                context["selected_train_position"] = position
                provider = trips.board_provider(row)
                if provider:
                    context["trip"] = _trip_context(
                        request,
                        train_number,
                        provider,
                        _board_date(board["updated"]),
                        _board_delay(row),
                    )
            elif train_number:
                context["missing_train"] = train_number

    template = (
        "ferroviere/results.html"
        if request.headers.get("HX-Request") == "true"
        else "ferroviere/home.html"
    )
    return render(request, template, context)


def _board_delay(row):
    if row.get("on_time"):
        return 0
    delay = str(row.get("delay_minutes") or "")
    return int(delay) if delay.isdecimal() else None


def _trip_context(
    request, train_number, provider, service_date, board_delay=None
):
    trip = trips.lookup_trip(
        provider,
        trips.LookupRequest(
            train_number,
            service_date,
            request.GET.get("origin", ""),
            request.GET.get("departure", ""),
            board_delay,
        ),
    )
    return {
        "number": train_number,
        "routes": trip.routes,
        "departures": trip.departures,
        "operator": provider.slug,
        "schedule_only": provider.schedule_only,
        "attribution": provider.attribution,
        "attribution_url": provider.attribution_url,
        "error": (
            provider.unavailable_message
            if trip.error == trips.TripError.PROVIDER_UNAVAILABLE
            else TRIP_ERROR_MESSAGES.get(trip.error)
        ),
    }


@require_safe
@never_cache
def passenger(request):
    train_number = request.GET.get("train", "").strip()
    operator = request.GET.get("operator", trips.default_provider().slug)
    provider = trips.get_provider(operator)
    context = {
        "train_number": train_number,
        "operator": operator if provider else trips.default_provider().slug,
        "providers": trips.PROVIDERS,
        "trip_params": QueryDict(),
    }
    if not provider:
        context["trip"] = {"error": "Scegli un operatore valido."}
    elif trips.valid_train_number(train_number):
        context["trip"] = _trip_context(
            request, train_number, provider, timezone.localdate(timezone=ROME)
        )
    elif train_number:
        context["trip"] = {
            "error": (
                "Inserisci il numero del treno riportato sul biglietto "
                "usando solo cifre."
            )
        }
    return render(request, "ferroviere/passenger.html", context)


@require_safe
def health(request):
    return HttpResponse("ok", content_type="text/plain")
