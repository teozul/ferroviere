import re
from urllib.parse import parse_qsl, urlencode

from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from django.views.decorators.vary import vary_on_headers

from . import rfi, viaggiatreno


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
            context["stations"] = rfi.search_stations(query)
        except rfi.RfiUnavailable as error:
            context["search_error"] = str(error)

    if station_id:
        try:
            board = rfi.get_board(station_id, mode)
            context["board"] = board
            if train_number:
                selected_train = next(
                    (
                        (position, row)
                        for position, row in enumerate(board["rows"], start=1)
                        if row["number"] == train_number
                    ),
                    None,
                )
                if selected_train is None:
                    context["missing_train"] = train_number
                else:
                    context["selected_train_position"], row = selected_train
                    if viaggiatreno.supports_board_train(row):
                        context["trip"] = lookup_trip(request, train_number)
                        context["trip_url"] = (
                            "?"
                            + urlencode(
                                {
                                    "q": query,
                                    "station": station_id,
                                    "mode": mode,
                                }
                            )
                            + "&"
                        )
        except rfi.RfiUnavailable as error:
            context["board_error"] = str(error)

    template = (
        "boards/results.html"
        if request.headers.get("HX-Request") == "true"
        else "boards/home.html"
    )
    return render(request, template, context)


def lookup_trip(request, train_number):
    origin = request.GET.get("origin", "")
    departure = request.GET.get("departure", "")
    try:
        if not origin and not departure:
            runs = viaggiatreno.find_runs(train_number)
            if len(runs) != 1:
                return {"runs": runs, "number": train_number}
            run = dict(parse_qsl(next(iter(runs))))
            origin, departure = run["origin"], run["departure"]
        elif not viaggiatreno.valid_run(origin, departure):
            return {"error": "Scegli una partenza valida."}

        details = viaggiatreno.train_details(train_number, origin, departure)
        if details is None:
            return {
                "error": (
                    "I dettagli in tempo reale di questa partenza "
                    "non sono disponibili."
                )
            }
        return {"details": details, "number": train_number}
    except OSError, ValueError:
        return {
            "error": (
                "I dati di ViaggiaTreno sono temporaneamente indisponibili."
            )
        }


@require_safe
@never_cache
def passenger(request):
    train_number = request.GET.get("train", "").strip()
    context = {"train_number": train_number, "trip_url": "?"}
    if viaggiatreno.valid_train_number(train_number):
        context["trip"] = lookup_trip(request, train_number)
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
