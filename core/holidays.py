"""Amerikaanse feestdagen en halve dagen (pure Python, geen extra pakketten).

Gebruik: op deze New Yorkse datums sluit de goudmarkt (CME/brokers) vaak vroeg of de hele dag. De bot gebruikt dit
ALLEEN om 'geen ticks na 12:00 NY' als GESLOTEN (feestdag) te zien in plaats van VEROUDERD; handel blijft in beide
gevallen geblokkeerd. Exacte sluitingstijden verschillen per broker, daarom bewust geen vaste tijden.
"""
from __future__ import annotations

from datetime import date, timedelta


def _nth_weekday(y, m, wd, n):
    d = date(y, m, 1)
    d += timedelta(days=(wd - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(y, m, wd):
    d = date(y, m + 1, 1) - timedelta(days=1) if m < 12 else date(y, 12, 31)
    return d - timedelta(days=(d.weekday() - wd) % 7)


def _observed(d):
    return d - timedelta(days=1) if d.weekday() == 5 else d + timedelta(days=1) if d.weekday() == 6 else d


def easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month = (h + l_ - 7 * m + 114) // 31
    day = (h + l_ - 7 * m + 114) % 31 + 1
    return date(y, month, day)


def us_special_days(y: int) -> dict[date, str]:
    tg = _nth_weekday(y, 11, 3, 4)
    days = {
        _observed(date(y, 1, 1)): "Nieuwjaar",
        _nth_weekday(y, 1, 0, 3): "Martin Luther King Day",
        _nth_weekday(y, 2, 0, 3): "Presidents Day",
        easter(y) - timedelta(days=2): "Goede Vrijdag",
        _last_weekday(y, 5, 0): "Memorial Day",
        _observed(date(y, 7, 4)): "Independence Day",
        _nth_weekday(y, 9, 0, 1): "Labor Day",
        tg: "Thanksgiving",
        tg + timedelta(days=1): "Black Friday (halve dag)",
        date(y, 12, 24): "Kerstavond (halve dag)",
        _observed(date(y, 12, 25)): "Kerstmis",
        date(y, 12, 31): "Oudejaarsdag (halve dag)",
    }
    if y >= 2022:
        days[_observed(date(y, 6, 19))] = "Juneteenth"
    return {d: n for d, n in days.items() if d.weekday() < 5}


def special_day(ny_date: date) -> str | None:
    return us_special_days(ny_date.year).get(ny_date)
