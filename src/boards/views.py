import re
from urllib.parse import urlencode

from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from django.views.decorators.vary import vary_on_headers

from ferroviere.providers.rfi import RfiResponseError, RfiUnavailable
from ferroviere.services import station_boards, trips

RFI_UNAVAILABLE = "I dati di RFI sono temporaneamente indisponibili. Riprova."
TRIP_ERROR_MESSAGES = {
    trips.TripError.INVALID_DEPARTURE: "Scegli una partenza valida.",
    trips.TripError.DETAILS_UNAVAILABLE: (
        "I dettagli in tempo reale di questa partenza non sono disponibili."
    ),
    trips.TripError.PROVIDER_UNAVAILABLE: (
        "I dati di ViaggiaTreno sono temporaneamente indisponibili."
    ),
}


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
                if trips.supports_board_train(row):
                    context["trip"] = _trip_context(request, train_number)
                    board_query = urlencode(
                        {"q": query, "station": station_id, "mode": mode}
                    )
                    context["trip_url"] = f"?{board_query}&"
            elif train_number:
                context["missing_train"] = train_number

    template = (
        "boards/results.html"
        if request.headers.get("HX-Request") == "true"
        else "boards/home.html"
    )
    return render(request, template, context)


def _trip_context(request, train_number):
    trip = trips.lookup_trip(
        train_number,
        request.GET.get("origin", ""),
        request.GET.get("departure", ""),
    )
    return {
        "number": train_number,
        "details": trip.details,
        "departures": trip.departures,
        "error": TRIP_ERROR_MESSAGES.get(trip.error),
    }


@require_safe
@never_cache
def passenger(request):
    train_number = request.GET.get("train", "").strip()
    context = {"train_number": train_number, "trip_url": "?"}
    if trips.valid_train_number(train_number):
        context["trip"] = _trip_context(request, train_number)
    elif train_number:
        context["trip"] = {
            "error": (
                "Inserisci il numero del treno riportato sul biglietto "
                "usando solo cifre."
            )
        }
    return render(request, "boards/passenger.html", context)


@require_safe
def health(request):
    return HttpResponse("ok", content_type="text/plain")
