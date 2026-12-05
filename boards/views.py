import re

from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from django.views.decorators.vary import vary_on_headers

from . import rfi


@require_safe
@never_cache
@vary_on_headers("HX-Request")
def home(request):
    query = request.GET.get("q", "").strip()[:100]
    station_id = request.GET.get("station", "")
    mode = request.GET.get("mode", "departures")
    if mode not in ("arrivals", "departures") or (
        station_id and not re.fullmatch(r"[0-9]{1,12}", station_id)
    ):
        return HttpResponseBadRequest("Invalid station or board type.")

    context = {"query": query, "station_id": station_id, "mode": mode}
    if query:
        try:
            context["stations"] = rfi.search_stations(query)
        except rfi.RfiUnavailable as error:
            context["search_error"] = str(error)

    if station_id:
        try:
            context["board"] = rfi.get_board(station_id, mode)
        except rfi.RfiUnavailable as error:
            context["board_error"] = str(error)

    template = "boards/results.html" if request.headers.get("HX-Request") == "true" else "boards/home.html"
    return render(request, template, context)


@require_safe
def health(request):
    return HttpResponse("ok", content_type="text/plain")
