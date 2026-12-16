"""Resolve wall times offline using the system IANA database, including DST."""
from datetime import datetime, timezone
import json
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones


def clocks(zones, now=None):
    now = now or datetime.now(timezone.utc)
    result = []
    for name in zones[:4]:
        try:
            local = now.astimezone(ZoneInfo(name))
        except (TypeError, ValueError, ZoneInfoNotFoundError, OSError):
            continue
        offset = local.strftime("%z")
        result.append(dict(zone=name, city=name.rsplit("/",1)[-1].replace("_", " "),
                           hour=local.strftime("%H:%M"), short=local.strftime("%I:%M %p").lstrip("0"),
                           offset="UTC"+offset[:3]+":"+offset[3:], day=6 <= local.hour < 18))
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["--list"]:
        print(json.dumps(sorted(available_timezones())))
    else:
        print(json.dumps(clocks(sys.argv[1:])))

