"""Statistici pe lună / an: granițele perioadelor și conversia între ora locală și UTC.

`plays.played_at` e în UTC (CURRENT_TIMESTAMP din SQLite). Utilizatorul gândește în ora locală
(în container TZ=Europe/Chisinau), deci o perioadă „noiembrie 2026” înseamnă 1 nov 00:00 → 1 dec 00:00
ora LOCALĂ, transformate în UTC aici, în Python. Nu folosim 'localtime' din SQLite: pe Windows ignoră
numele de fus orar din TZ, iar testele ar număra altfel decât serverul.
"""

import datetime as dt
import logging

log = logging.getLogger("music_bot.stats")

PERIODS = ("month", "year")
SQL_TS = "%Y-%m-%d %H:%M:%S"


class BadPeriod(ValueError):
    """Perioadă invalidă, din viitor sau dinaintea primei ascultări."""


# ---------------------------------------------------------------- ora locală ↔ UTC (înlocuibile în teste)

def local_to_utc(local: dt.datetime) -> str:
    """Moment local (naiv) → text UTC comparabil cu plays.played_at."""
    return local.astimezone(dt.timezone.utc).strftime(SQL_TS)


def to_local(utc_text: str) -> dt.datetime:
    """plays.played_at (UTC) → moment local naiv."""
    utc = dt.datetime.strptime(utc_text[:19], SQL_TS).replace(tzinfo=dt.timezone.utc)
    return utc.astimezone().replace(tzinfo=None)


def today() -> dt.date:
    return dt.date.today()


# ---------------------------------------------------------------- perioade

def bounds(period: str, year: int, month: int | None = None) -> tuple[dt.datetime, dt.datetime]:
    """(început inclusiv, sfârșit exclusiv), ca momente locale."""
    if period == "year":
        return dt.datetime(year, 1, 1), dt.datetime(year + 1, 1, 1)
    start = dt.datetime(year, month, 1)
    end = dt.datetime(year + (month == 12), month % 12 + 1, 1)
    return start, end


def utc_bounds(period: str, year: int, month: int | None = None) -> tuple[str, str]:
    start, end = bounds(period, year, month)
    return local_to_utc(start), local_to_utc(end)


def shift(period: str, year: int, month: int | None, delta: int) -> tuple[int, int | None]:
    """Perioada anterioară (delta=-1) sau următoare (delta=+1)."""
    if period == "year":
        return year + delta, None
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def _key(period: str, year: int, month: int | None) -> tuple[int, int]:
    return (year, month or 1) if period == "month" else (year, 1)


def first_period(period: str, first_day: dt.date) -> tuple[int, int | None]:
    return (first_day.year, first_day.month) if period == "month" else (first_day.year, None)


def current_period(period: str) -> tuple[int, int | None]:
    now = today()
    return (now.year, now.month) if period == "month" else (now.year, None)


def resolve(period: str | None, year: str | None, month: str | None, first_day: dt.date) -> dict:
    """Validează parametrii din /api/stats și întoarce perioada + navigarea (has_prev / has_next)."""
    period = period or "month"
    if period not in PERIODS:
        raise BadPeriod(f"period={period!r}")
    cur_y, cur_m = current_period(period)
    try:
        y = int(year) if year not in (None, "") else cur_y
        m = (int(month) if month not in (None, "") else cur_m) if period == "month" else None
    except ValueError as exc:
        raise BadPeriod("year/month nu sunt numere") from exc
    if period == "month" and not 1 <= m <= 12:
        raise BadPeriod(f"month={m}")
    if not 1970 <= y <= 9999:
        raise BadPeriod(f"year={y}")
    first_y, first_m = first_period(period, first_day)
    here, lo, hi = _key(period, y, m), _key(period, first_y, first_m), _key(period, cur_y, cur_m)
    if here > hi:
        raise BadPeriod("perioadă din viitor")
    if here < lo:
        raise BadPeriod("perioadă dinaintea primei ascultări")
    return {"period": period, "year": y, "month": m, "has_prev": here > lo, "has_next": here < hi}


def activity_keys(period: str, year: int, month: int | None) -> list[str]:
    """Toate „căsuțele” graficului: zilele lunii („AAAA-LL-ZZ”) sau lunile anului („AAAA-LL”)."""
    if period == "year":
        return [f"{year}-{m:02d}" for m in range(1, 13)]
    start, end = bounds("month", year, month)
    return [(start + dt.timedelta(days=i)).strftime("%Y-%m-%d") for i in range((end - start).days)]


def bucket(period: str, played_at: list[str], year: int, month: int | None) -> list[dict]:
    """Numărul de ascultări pe zi / lună (ora locală), cu zerouri pentru căsuțele goale."""
    fmt = "%Y-%m" if period == "year" else "%Y-%m-%d"
    counts = dict.fromkeys(activity_keys(period, year, month), 0)
    for ts in played_at:
        key = to_local(ts).strftime(fmt)
        if key in counts:
            counts[key] += 1
    return [{"key": k, "plays": n} for k, n in counts.items()]
