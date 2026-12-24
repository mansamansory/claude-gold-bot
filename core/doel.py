"""Doelmeter (opdracht eigenaar 23-12-2026 12:48; sinds 13:09 onderdeel van kantoor 4). ALLEEN METEN: raakt nooit risico, lots, stops of instappen aan.

Fase 1: rekening terug op het startbedrag (saldo én equity ≥ 10.000 = alle verliezen terugverdiend).
Fase 2 start dan vanzelf: gemiddeld Nederlands netto maandsalaris verdienen. Hoofddoel 14 dagen, uiterlijk 1 maand,
daarna een terugblik in Telegram en meteen de volgende periode, maandenlang door (eigenaar 23-12-2026 13:09).
Een periode telt als GOED bij vijf punten: doel gehaald · winstfactor ≥ 1,30 · nooit meer dan 10% onder het begin ·
winst met kopen én verkopen · risico-instellingen niet gewijzigd. Drie goede periodes op rij = consistent. Het doel is een meetlat; de vaste regel 'geen verlies terugwinnen als doel' blijft gelden
voor de handel zelf (CLAUDE.md, 17-12-2026).
"""
from __future__ import annotations

from datetime import timedelta

from core.timeutil import fmt_nl, iso, parse_iso

KEY = "doel_nl_inkomen"
HIST = "doel_historie"
PF_MIN, DIP_MAX_PCT, REEKS = 1.30, 10.0, 3


class Doel:
    def __init__(self, db, tg, cfg: dict, risico: str = ""):
        self.db, self.tg, self.risico = db, tg, risico      # risico = vingerafdruk van de risico-instellingen
        self.start = float(cfg.get("start_usd", 10000.0))
        self.winst = float(cfg.get("winst_usd", 3600.0))
        self.d1, self.d2 = int(cfg.get("hoofd_dagen", 14)), int(cfg.get("max_dagen", 31))
        self.naam, self.start_tekst = cfg.get("naam", "DOEL"), cfg.get("start_tekst") or f"$ {self.start:,.0f} gehaald: alle verliezen zijn terugverdiend."
        self._minuut = None

    def _s(self) -> dict:
        return self.db.get(KEY) or {}

    def step(self, now, acc) -> None:
        m = now.replace(second=0, microsecond=0)
        if acc is None or m == self._minuut:
            return
        self._minuut = m
        s, eq = self._s(), min(acc.balance, acc.equity)         # voorzichtig: open verlies telt mee, open winst niet
        if not s.get("begin"):
            if eq < self.start:
                return
            self._begin(now, eq)
            self._zend(f"🎯 {self.start_tekst}\n"
                       f"Doel: +${self.winst:,.0f} (gemiddeld netto maandsalaris).\n"
                       f"Hoofddoel: {fmt_nl(now + timedelta(days=self.d1))[:10]} · uiterlijk {fmt_nl(now + timedelta(days=self.d2))[:10]}")
            return
        if self.risico != s.get("risico") and not s.get("gewijzigd"):
            s["gewijzigd"] = True
            self.db.set(KEY, s)
        if eq < s["laagste"]:
            s["laagste"] = eq
            self.db.set(KEY, s)
        dagen = now - parse_iso(s["begin"])
        if eq - s["basis"] >= self.winst:
            self._klaar(s, now, eq, "GEHAALD")
        elif dagen >= timedelta(days=self.d2):
            self._klaar(s, now, eq, "NIET GEHAALD")
        elif dagen >= timedelta(days=self.d1) and not s.get("tussen"):
            s["tussen"] = eq
            self.db.set(KEY, s)
            self._zend("⏱ 2 weken voorbij: hoofddoel niet gehaald, we gaan door tot 1 maand.\n" + self._stand(s, eq))

    def _begin(self, now, eq) -> None:
        self.db.set(KEY, {"begin": iso(now), "basis": eq, "laagste": eq, "risico": self.risico})
        self.db.event("INFO", "DOEL_START", f"periode {len(self._hist()) + 1}: basis {eq:.2f}, doel +{self.winst:.0f}")

    def _hist(self) -> list:
        return self.db.get(HIST) or []

    def _reeks(self) -> int:
        n = 0
        for h in reversed(self._hist()):
            if not h["goed"]:
                break
            n += 1
        return n

    def _klaar(self, s, now, eq, uitslag) -> None:
        punten = self._punten(s, now, eq)
        hist = self._hist() + [{"begin": s["begin"], "eind": iso(now), "winst": round(eq - s["basis"], 2), "uitslag": uitslag,
                                "goed": all(ok for ok, _ in punten), "punten": [bool(ok) for ok, _ in punten]}]
        self.db.set(HIST, hist)
        self.db.event("INFO", "DOEL_KLAAR", f"periode {len(hist)}: {uitslag} {eq - s['basis']:+.2f}")
        n = self._reeks()
        self._zend(f"🏁 Periode {len(hist)} afgelopen: {uitslag}\n" + self._stand(s, eq) + "\n" + self._terugblik(s, now) + "\n"
                   + self._lijst(punten) + f"\nGoede periodes op rij: {n} van {REEKS}"
                   + ("\n🏆 CONSISTENT: drie goede periodes op rij." if n == REEKS else "")
                   + f"\nPeriode {len(hist) + 1} begint nu vanaf ${eq:,.0f}. Tijd om samen terug te kijken.")
        self._begin(now, eq)

    def _trades(self, s, now) -> list:
        return self.db.conn.execute(
            "SELECT profit + IFNULL(commission,0) + IFNULL(swap,0), side FROM trades WHERE close_utc>=? AND close_utc<=?",
            (s["begin"], iso(now))).fetchall()

    def _punten(self, s, now, eq) -> list:
        t = self._trades(s, now)
        w, v = sum(x for x, _ in t if x > 0), -sum(x for x, _ in t if x < 0)
        pf = w / v if v else (99.0 if w else 0.0)
        dip = 100 * (s["basis"] - s["laagste"]) / s["basis"]
        k, vk = (sum(x for x, z in t if z == side) for side in ("BUY", "SELL"))
        return [(eq - s["basis"] >= self.winst, f"doel +${self.winst:,.0f}"),
                (pf >= PF_MIN, f"winstfactor {pf:.2f} (min. {PF_MIN:.2f})"),
                (dip <= DIP_MAX_PCT, f"diepste daling {dip:.1f}% (max. {DIP_MAX_PCT:.0f}%)"),
                (k > 0 and vk > 0, f"kopen {k:+,.0f} én verkopen {vk:+,.0f} USD"),
                (not s.get("gewijzigd"), "risico niet gewijzigd")]

    @staticmethod
    def _lijst(punten) -> str:
        return "\n".join(("✅ " if ok else "❌ ") + t for ok, t in punten)

    def _terugblik(self, s, now) -> str:
        r = [x for x, _ in self._trades(s, now)]
        if not r:
            return "Geen gesloten bottrades in deze periode."
        return f"Bottrades: {len(r)} · {100 * sum(x > 0 for x in r) / len(r):.0f}% winst · netto {sum(r):+,.0f} USD"

    def _stand(self, s, eq) -> str:
        w = eq - s["basis"]
        return f"Stand: {w:+,.0f} van +{self.winst:,.0f} USD ({100 * w / self.winst:.0f}%) · diepste punt {s['laagste'] - s['basis']:+,.0f}"

    def _zend(self, t) -> None:
        self.tg.send(f"CLAUDE GOLD BOT · 🏢 {self.naam}\n\n" + t)

    def report(self, now, acc) -> str:
        if acc is None:
            return "Doel: geen verbinding met de rekening."
        s, eq = self._s(), min(acc.balance, acc.equity)
        if not s.get("begin"):
            t = (f"Fase 1: terug naar ${self.start:,.0f}\nNu ${eq:,.0f}, nog ${max(0, self.start - eq):,.0f} te gaan.\n"
                 f"Daarna: +${self.winst:,.0f} in 2 weken, uiterlijk 1 maand, en dan steeds opnieuw.")
        else:
            t = (f"Periode {len(self._hist()) + 1}, dag {(now - parse_iso(s['begin'])).days + 1} van {self.d2} (hoofddoel dag {self.d1})\n"
                 + self._stand(s, eq) + "\n" + self._terugblik(s, now) + "\n" + self._lijst(self._punten(s, now, eq))
                 + f"\nGoede periodes op rij: {self._reeks()} van {REEKS}")
            for k, h in enumerate(self._hist()[-6:], max(1, len(self._hist()) - 5)):
                t += f"\n• periode {k}: {h['winst']:+,.0f} USD, {sum(h['punten'])}/5 punten"
        return f"CLAUDE GOLD BOT · 🏢 {self.naam}\n\n🎯 DOEL\n" + t
