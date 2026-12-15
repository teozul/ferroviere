import re
import unicodedata

from django.core.cache import cache

from ..providers import rfi

STATION_CATALOG_CACHE_KEY = "station-catalog"
STATION_CONNECTORS = {
    "DI",
    "DA",
    "DEL",
    "DELL",
    "DELLA",
    "DEI",
    "DEGLI",
    "DELLE",
}


def _normalize(value):
    decomposed = unicodedata.normalize("NFD", value)
    unaccented = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    return re.sub(r"[^A-Z0-9]+", " ", unaccented.upper()).strip()


def _station_catalog():
    catalog = cache.get(STATION_CATALOG_CACHE_KEY)
    if catalog is None:
        catalog = [
            (station, _normalize(station.name))
            for station in rfi.get_stations()
        ]
        cache.set(STATION_CATALOG_CACHE_KEY, catalog, timeout=3600)
    return catalog


def search_stations(query: str) -> list[rfi.Station]:
    term = _normalize(query)
    if not term:
        return []

    words = term.split()
    tokens = [
        word for word in words if word not in STATION_CONNECTORS
    ] or words
    matches = []
    for station, name in _station_catalog():
        if term in (station.id, name):
            score = (0, 0)
        elif name.startswith(term):
            score = (1, 0)
        elif all(token in name for token in tokens):
            name_words = name.split()
            suffix_lengths = [
                min(
                    (
                        len(word) - len(token)
                        for word in name_words
                        if word.startswith(token)
                    ),
                    default=None,
                )
                for token in tokens
            ]
            score = (
                (3, 0) if None in suffix_lengths else (2, sum(suffix_lengths))
            )
        else:
            continue
        matches.append((score, name, station.id, station))
    matches.sort(key=lambda match: match[:3])
    return [station for _, _, _, station in matches[:8]]


def load_board(station_id, mode, train_number):
    board = rfi.get_board(station_id, mode)
    if train_number:
        for position, row in enumerate(board["rows"], start=1):
            if row["number"] == train_number:
                return board, position, row
    return board, None, None
