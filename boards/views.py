import re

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
        return HttpResponseBadRequest("Invalid station or board type.")
    if train_number and (not station_id or len(train_number) > 40):
        return HttpResponseBadRequest("Invalid train selection.")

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
                    (row for row in board["rows"] if row["number"] == train_number), None
                )
                context["selected_train"] = selected_train
                if selected_train is None:
                    context["missing_train"] = train_number
                elif viaggiatreno.supports_board_train(selected_train):
                    context["viaggiatreno_train"] = train_number
        except rfi.RfiUnavailable as error:
            context["board_error"] = str(error)

    template = "boards/results.html" if request.headers.get("HX-Request") == "true" else "boards/home.html"
    return render(request, template, context)


@require_safe
@never_cache
def passenger(request):
    train_number = request.GET.get("train", "").strip()
    context = {}
    if viaggiatreno.valid_train_number(train_number):
        context["train_number"] = train_number
        origin = request.GET.get("origin", "")
        departure = request.GET.get("departure", "")
        try:
            if not origin and not departure:
                context["runs"] = viaggiatreno.find_runs(train_number)
            elif viaggiatreno.valid_run(origin, departure):
                context["details"] = viaggiatreno.train_details(train_number, origin, departure)
                if context["details"] is None:
                    context["lookup_error"] = "Live details are unavailable for this run."
            else:
                context["lookup_error"] = "Invalid train run."
        except (OSError, ValueError):
            context["lookup_error"] = "ViaggiaTreno data is temporarily unavailable."
    elif train_number:
        context["lookup_error"] = "Enter the numeric train number from your ticket."
    return render(request, "boards/passenger.html", context)


@require_safe
def health(request):
    return HttpResponse("ok", content_type="text/plain")
