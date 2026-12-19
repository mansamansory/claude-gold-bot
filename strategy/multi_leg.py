"""G1W3_PLUS_R_V1 — meerdere poten tegelijk (eigenaar 14-12-2026: max 3 posities).

Poten: G1 (weekend long), W3 (maandag short), R (trendomslag), AI, DAG (daghandel, eigenaar 16-12-2026; alleen als
daghandel.enabled) en AIDAG (eigen AI-daghandelpositie, eigenaar 16-12-2026 16:22; alleen als ai_daghandel.enabled en
de AI bestaat) — DAG/AIDAG gekoppeld door de engine. Eén positie per poot (AI: eigen plafond); G1 en W3 overlappen nooit.
Elke poot beslist alleen over zijn eigen positie (herkend aan het ordercommentaar CGB-<poot>-…).
"""
from __future__ import annotations

from core.models import CLOSE, HOLD, Signal
from strategy.regime_r import RegimeR
from strategy.weekend_g1_w3 import WeekendG1W3Strategy


class MultiLegStrategy:
    name = "G1W3_PLUS_R_V1"
    legs = ("G1", "W3", "R", "AI", "AIB", "DAG", "AIDAG", "TL")

    def __init__(self, cfg: dict):
        self.g1w3 = WeekendG1W3Strategy(cfg)
        self.r = RegimeR(cfg)
        # eigenaar 16-12-2026 (backtestrapport: R verliest consequent, PF 0,75): R opent geen nieuwe demo-posities meer;
        # een open R-positie wordt nog wel netjes beheerd en gesloten. R blijft op papier oefenen in de oefenarena.
        self.r_enabled = bool(cfg.get("r_enabled", True))
        # eigenaar 17-12-2026: een regel handelt pas bij PF ≥ 1,30 t/m 2020 én daarna; G1/W3 (brokerdata 0,79–1,14)
        # alleen meten (oefenarena); open posities worden wel gewoon beheerd/gesloten
        self.g1w3_enabled = bool(cfg.get("g1w3_enabled", True))
        self.ai = None                 # AITrader, gekoppeld door de engine (heeft db/telegram/sleutel nodig)
        self.ai_b = None               # variant B (poot AIB), eigenaar 17-12-2026
        self.dag = None                # DagLeg (daghandel), gekoppeld door de engine (heeft db/telegram nodig)
        self.aidag = None              # AIDagLeg (eigen AI-daghandelpositie), gekoppeld door de engine
        self.tl = None                 # TrendlijnLeg (poot TL, eigenaar 19-12-2026: aparte tactiek), gekoppeld door de engine
        self.d1 = None                 # afgeronde D1-candles, door de engine gezet vóór evaluate_all (alleen DAG)
        self._brake = lambda leg: False

    @property
    def brake(self):
        return self._brake

    @brake.setter
    def brake(self, fn):
        self._brake = fn
        self.g1w3.brake = fn
        self.r.brake = fn

    def evaluate_all(self, m1, m5, m15, h1, legs: dict) -> list[Signal]:
        out = []
        gleg = next((k for k in ("G1", "W3") if k in legs), None)
        gpos = legs.get(gleg) if gleg else None
        s = self.g1w3.evaluate(m1, m5, m15, gpos.side if gpos else None)
        if s.action == CLOSE:
            s.meta["leg"] = gleg
        elif not self.g1w3_enabled and s.action != HOLD:
            s = Signal(HOLD, "G1/W3 alleen meten: PF onder 1,30 (besluit eigenaar 17-12-2026)", s.candle_utc,
                       meta={"leg": s.meta.get("leg")})
        out.append(s)
        rpos = legs.get("R")
        if self.r_enabled or rpos is not None:
            rs = self.r.evaluate(m1, h1, rpos)
            if not self.r_enabled and rs.action not in (CLOSE, HOLD):
                rs = Signal(HOLD, "R staat uit (besluit eigenaar 16-12-2026)", rs.candle_utc, meta={"leg": "R"})
            out.append(rs)
        else:
            # fout gevonden 18-12-2026: met R uit werd het H1-regime niet meer bijgewerkt → uurlabel stond sinds 16-12
            # vast op BEARISH (dashboard, Telegram, AI-leerlus). Alleen de stand bijwerken; R opent niets.
            self.r.update(h1)
        if self.ai is not None:
            ai_open = getattr(self, "ai_open", None)
            out.append(self.ai.evaluate(m1, ai_open if ai_open is not None else legs.get("AI")))
        if self.ai_b is not None:
            b_open = getattr(self, "ai_b_open", None)
            out.append(self.ai_b.evaluate(m1, b_open if b_open is not None else legs.get("AIB")))
        if self.dag is not None:
            out.append(self.dag.evaluate(m1, h1, self.d1, legs.get("DAG")))
        if self.aidag is not None:     # na de AI: haalt de daghandelkeuze van het AI-besluit van deze minuut op
            out.append(self.aidag.evaluate(m1, legs.get("AIDAG")))
        if self.tl is not None:
            out.append(self.tl.evaluate(m1, h1, legs.get("TL")))
        return out

    def release(self, sig) -> None:
        leg = sig.meta.get("leg")
        if leg in ("AI", "AIB"):       # AI: geen herkansing; volgend uur een nieuwe beslissing
            ai = getattr(self, "ai_b" if leg == "AIB" else "ai", None)
            if ai is not None:
                ai.mark_blocked()      # telt dan niet mee voor de AI-daglimiet (gezien 14-12: 2 blokkades = 'limiet')
            return
        if leg == "TL":
            if self.tl is not None:
                self.tl.release(sig)
            return
        if leg in ("DAG", "AIDAG"):
            obj = self.dag if leg == "DAG" else self.aidag
            if obj is not None:
                obj.release(sig)
            return
        (self.r if leg == "R" else self.g1w3).release(sig)

    def evaluate(self, m1, m5, m15, position_side=None) -> Signal:   # compatibiliteit (backtest/tests)
        return self.g1w3.evaluate(m1, m5, m15, position_side)
