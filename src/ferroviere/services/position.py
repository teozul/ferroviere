from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

ROME = ZoneInfo("Europe/Rome")


def _scheduled_time(stop, field, service_date, previous):
    timestamp = stop.get(f"{field}_timestamp")
    if timestamp is not None:
        if type(timestamp) not in (int, float):
            return None
        try:
            return datetime.fromtimestamp(timestamp / 1000, ROME)
        except ValueError, OverflowError, OSError:
            return None
    value = stop.get(field, "")
    if not isinstance(value, str) or not value:
        return None
    try:
        hours, minutes = map(int, value.split(":"))
        if hours < 0 or not 0 <= minutes < 60:
            return None
        offset = stop.get(f"{field}_day_offset", hours // 24)
        result = datetime.combine(
            service_date, time(hours % 24, minutes), ROME
        )
        result += timedelta(days=offset)
        if previous and result < previous and not offset:
            result += timedelta(days=(previous.date() - result.date()).days)
            if result < previous:
                result += timedelta(days=1)
        return result
    except ValueError, TypeError, OverflowError:
        return None


def estimate_position(
    stops, service_date, delay=None, now=None, cancelled=False
):
    result = tuple(dict(stop) for stop in stops)
    if cancelled or any(stop.get("last_observed_at") for stop in stops):
        return result
    now = (now or timezone.now()).astimezone(ROME)
    delay = delay if type(delay) is int else 0
    try:
        delay = timedelta(minutes=delay)
    except OverflowError:
        return result
    events = []
    previous = None
    for index, stop in enumerate(stops):
        if stop.get("cancelled"):
            continue
        for field in ("arrival", "departure"):
            scheduled = _scheduled_time(stop, field, service_date, previous)
            if scheduled is not None:
                previous = scheduled
                try:
                    events.append((scheduled + delay, index))
                except OverflowError:
                    return result
    if len({index for _, index in events}) < 2:
        return result
    first_index, last_index = events[0][1], events[-1][1]
    start = max(event[0] for event in events if event[1] == first_index)
    end = min(event[0] for event in events if event[1] == last_index)
    if not start <= now < end:
        return result
    reached = [event for event in events if event[0] <= now]
    if reached:
        scheduled, index = reached[-1]
        result[index]["estimated_at"] = scheduled.strftime("%H:%M")
    return result
