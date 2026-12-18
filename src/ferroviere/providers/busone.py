import csv
from dataclasses import dataclass
from datetime import date
from io import BytesIO, TextIOWrapper
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

from django.conf import settings
from django.core.cache import cache

TIMETABLE_URL = "https://proxy.busone.app/italo/gtfs.zip"
MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024
MAX_MEMBER_BYTES = 64 * 1024 * 1024
TIMETABLE_CACHE_KEY = "busone-italo-timetable-v2"


class BusOneUnavailable(Exception):
    pass


@dataclass(frozen=True)
class ScheduledRoute:
    stops: tuple[dict[str, str | int], ...]


def _download():
    if not settings.BUSONE_CLIENT or settings.BUSONE_USE not in (
        "personal",
        "nonprofit",
        "commercial",
    ):
        raise BusOneUnavailable(
            "BusOne client settings are missing or invalid."
        )
    request = Request(
        TIMETABLE_URL,
        headers={
            "User-Agent": "Ferroviere/0.1 (+https://ferroviere.onrender.com/)",
            "X-BusOne-Client": settings.BUSONE_CLIENT,
            "X-BusOne-Use": settings.BUSONE_USE,
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            data = response.read(MAX_DOWNLOAD_BYTES + 1)
    except (OSError, ValueError) as error:
        raise BusOneUnavailable(
            "Could not download the BusOne timetable."
        ) from error
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise BusOneUnavailable("BusOne timetable exceeds the size limit.")
    return data


def _rows(archive, name):
    if archive.getinfo(name).file_size > MAX_MEMBER_BYTES:
        raise BusOneUnavailable("BusOne timetable exceeds the size limit.")
    with archive.open(name) as stream:
        with TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
            yield from csv.DictReader(text)


def _clock_time(value):
    if not value:
        return ""
    hours, minutes, seconds = map(int, value.split(":"))
    if hours < 0 or not 0 <= minutes < 60 or not 0 <= seconds < 60:
        raise ValueError("Invalid stop time.")
    return f"{hours % 24:02d}:{minutes:02d}"


def _stop_times(row, name):
    stop = {"name": name}
    for field in ("arrival", "departure"):
        value = row[f"{field}_time"]
        stop[field] = _clock_time(value)
        if value:
            day_offset = int(value.split(":", 1)[0]) // 24
            if day_offset:
                stop[f"{field}_day_offset"] = day_offset
    return stop


def _parse_timetable(data):
    try:
        with ZipFile(BytesIO(data)) as archive:
            stops = {
                row["stop_id"]: row["stop_name"]
                for row in _rows(archive, "stops.txt")
            }
            dates = {}
            removed_dates = set()
            for row in _rows(archive, "calendar_dates.txt"):
                if row["exception_type"] == "1":
                    dates.setdefault(row["service_id"], set()).add(row["date"])
                elif row["exception_type"] == "2":
                    removed_dates.add((row["service_id"], row["date"]))
                else:
                    raise ValueError("Invalid calendar exception.")
            for service_id, service_date in removed_dates:
                dates.get(service_id, set()).discard(service_date)
            rail_routes = {
                row["route_id"]
                for row in _rows(archive, "routes.txt")
                if row["route_type"] in ("2", "101")
            }
            all_trips = {
                row["trip_id"]: row for row in _rows(archive, "trips.txt")
            }
            trips = {
                trip_id: (row["trip_short_name"], row["service_id"])
                for trip_id, row in all_trips.items()
                if row["route_id"] in rail_routes
            }
            if not stops or not dates or not trips:
                raise ValueError("Incomplete timetable.")
            calls = {}
            for row in _rows(archive, "stop_times.txt"):
                trip_id = row["trip_id"]
                if trip_id not in trips:
                    if trip_id not in all_trips:
                        raise KeyError(trip_id)
                    continue
                calls.setdefault(trip_id, []).append(
                    (
                        int(row["stop_sequence"]),
                        _stop_times(row, stops[row["stop_id"]]),
                    )
                )
            routes = {}
            for trip_id, (number, service_id) in trips.items():
                if trip_id not in calls:
                    raise KeyError(trip_id)
                route = ScheduledRoute(
                    tuple(
                        stop
                        for _, stop in sorted(
                            calls[trip_id], key=lambda call: call[0]
                        )
                    )
                )
                for service_date in dates.get(service_id, ()):
                    routes.setdefault((number, service_date), []).append(route)
            return {key: tuple(value) for key, value in routes.items()}
    except (
        BadZipFile,
        KeyError,
        ValueError,
        TypeError,
        UnicodeError,
        csv.Error,
        OSError,
    ) as error:
        raise BusOneUnavailable("Invalid BusOne timetable.") from error


def lookup_routes(
    number: str, service_date: date
) -> tuple[ScheduledRoute, ...]:
    timetable = cache.get(TIMETABLE_CACHE_KEY)
    if timetable is None:
        timetable = _parse_timetable(_download())
        cache.set(TIMETABLE_CACHE_KEY, timetable, timeout=3600)
    return timetable.get((number, service_date.strftime("%Y%m%d")), ())
