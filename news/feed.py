"""Live nieuwsfeed voor goud en de Amerikaanse dollar.

Twee bronnen, elk met een eigen, bewust begrensde rol:

1. ECONOMISCHE KALENDER (ForexFactory-feed van Fair Economy, gratis JSON)
   → ACTIEF in de bot als RISICOFILTER: rond high-impact USD-gebeurtenissen (CPI, NFP, FOMC, …)
     worden GEEN nieuwe signalen/trades gegeven. Spreads en slippage zijn dan extreem; dit is
     een gangbare, verdedigbare risicoregel en verhoogt nooit het risico.

2. NIEUWSKOPPEN (RSS: Google News-zoekopdrachten en vakbronnen)
   → Sentimentscore per kop (regels/trefwoorden, transparant). In OBSERVATIEMODUS: wordt gelogd,
     getoond in Telegram en aan elk signaal gekoppeld, maar stuurt GEEN orders totdat bewezen is
     (masterprompt §10) dat het buiten de trainingsdata waarde toevoegt.

Alles draait in een achtergrondthread; de hoofdlus leest alleen een momentopname (geen netwerk-
wachttijd in de handelslus, MT5 blijft exclusief in de hoofdlus). Netwerkfouten breken nooit iets.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime

from core.timeutil import ensure_utc, utc_now

log = logging.getLogger("cgb.news")
UA = {"User-Agent": "Mozilla/5.0 (ClaudeGoldBot/1.0; +research)"}

# Trefwoorden en hun verwachte invloed op GOUD (+ = goudpositief). Transparant en aanpasbaar.
US_CTX = r"\bfed\b|\bfomc\b|\bpowell\b|\bfederal reserve\b|\bu\.?s\.?\b|\bunited states\b|\bwall street\b|\btreasur"
# Rentewoorden tellen ALLEEN in Amerikaanse context (een renteverhoging in Zuid-Afrika zegt niets over goud/USD).
US_ONLY = [
    (r"\brate cuts?\b|\bcuts? rates?\b|\bdovish\b|\beasing\b", +1.0),
    (r"\brate hikes?\b|\bhikes? rates?\b|\bhawkish\b|\btightening\b", -1.0),
]
LEXICON = [
    (r"\bweak(er)? (us )?dollar\b|\bdollar (falls|slips|drops|weakens|declines)\b", +1.0),
    (r"\bstrong(er)? (us )?dollar\b|\bdollar (rises|gains|jumps|strengthens|climbs)\b", -1.0),
    (r"\byields? (fall|drop|slide|decline|ease)\b", +0.7),
    (r"\byields? (rise|jump|climb|surge)\b", -0.7),
    (r"\bsafe[- ]haven\b|\bgeopolitic\w*\b|\bwar\b|\bconflict\b|\bescalat\w*\b|\bsanction\w*\b", +0.6),
    (r"\bcentral banks? (buy|buying|purchases?)\b|\bgold reserves?\b", +0.6),
    (r"\bgold (rises|gains|jumps|climbs|rallies|surges|hits record|record high)\b", +0.8),
    (r"\bgold (falls|drops|slips|slides|declines|tumbles|plunges)\b", -0.8),
    (r"\brisk[- ]on\b|\bstocks rally\b", -0.3),
    (r"\brecession\b|\bslowdown\b|\bjob losses\b|\bweak jobs\b", +0.5),
    (r"\bhot inflation\b|\binflation (rises|accelerates|jumps)\b", -0.3),
]


def score_headline(title: str) -> float:
    t = title.lower()
    s = sum(w for pat, w in LEXICON if re.search(pat, t))
    if re.search(US_CTX, t):
        s += sum(w for pat, w in US_ONLY if re.search(pat, t))
    return max(-1.0, min(1.0, s))


@dataclass
class Event:
    time_utc: datetime
    title: str
    country: str
    impact: str
    forecast: str = ""
    previous: str = ""


@dataclass
class Headline:
    time_utc: datetime
    source: str
    title: str
    link: str
    score: float


@dataclass
class NewsSnapshot:
    events: list[Event] = field(default_factory=list)
    headlines: list[Headline] = field(default_factory=list)
    updated_utc: datetime | None = None
    errors: list[str] = field(default_factory=list)


def parse_calendar(raw: str) -> list[Event]:
    out = []
    for e in json.loads(raw):
        try:
            t = ensure_utc(datetime.fromisoformat(e["date"].replace("Z", "+00:00")))
        except (KeyError, ValueError):
            continue
        out.append(Event(t, e.get("title", ""), e.get("country", ""), e.get("impact", ""),
                         e.get("forecast", "") or "", e.get("previous", "") or ""))
    return sorted(out, key=lambda x: x.time_utc)


def parse_rss(raw: bytes, source: str) -> list[Headline]:
    out = []
    root = ET.fromstring(raw)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate")
        try:
            t = ensure_utc(parsedate_to_datetime(pub)) if pub else utc_now()
        except (TypeError, ValueError):
            t = utc_now()
        if title:
            out.append(Headline(t, source, title, link, score_headline(title)))
    return out


class NewsService:
    def __init__(self, cfg: dict, fetch=None):
        self.cfg = cfg
        self._fetch = fetch or self._http
        self._lock = threading.Lock()
        self._snap = NewsSnapshot()
        self._stop = threading.Event()
        self._skip_until: dict[str, float] = {}   # bron → tijdstip (time.time) tot wanneer overslaan
        self._refused: dict[str, int] = {}        # bron → aantal opeenvolgende 401/403-weigeringen
        self._fetched_at: dict[str, float] = {}   # bron → laatste geslaagde ophaling (voor min_minutes per bron)
        self._host_last: dict[str, float] = {}    # host → laatste verzoek (spreiding per host)
        self._host_gap = float(self.cfg.get("seconden_tussen_zelfde_host", 4))
        self._cache: dict[str, list] = {}         # bron → koppen van de laatste ophaling

    BACKOFF_S = 3600   # na 'te veel aanvragen' (HTTP 429) of serverfout een bron 60 min overslaan
    BLOCKED_S = 6 * 3600   # na 3× achter elkaar 'geweigerd' (HTTP 401/403) een bron 6 uur overslaan

    def _get(self, key: str, url: str) -> bytes:
        if time.time() < self._skip_until.get(key, 0):
            raise RuntimeError("tijdelijk overgeslagen na eerdere weigering (backoff)")
        try:
            data = self._fetch(url)
            self._refused.pop(key, None)
            return data
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                self._skip_until[key] = time.time() + self.BACKOFF_S
            elif e.code in (401, 403):
                self._refused[key] = self._refused.get(key, 0) + 1
                if self._refused[key] >= 3:
                    self._skip_until[key] = time.time() + self.BLOCKED_S
                    self._refused[key] = 0
            raise

    @staticmethod
    def _http(url: str) -> bytes:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read()

    def refresh(self) -> NewsSnapshot:
        snap, errs = NewsSnapshot(), []
        try:
            snap.events = parse_calendar(self._get("kalender", self.cfg["calendar_url"]).decode("utf-8"))
        except Exception as e:
            errs.append(f"kalender: {e}")
        seen = set()
        for src in self.cfg["rss_feeds"]:
            try:
                fresh = time.time() - self._fetched_at.get(src["name"], 0) < src.get("min_minutes", 0) * 60
                if fresh:                         # bron wil niet vaker dan min_minutes bevraagd worden (Google: 429)
                    items = self._cache.get(src["name"], [])
                else:
                    host = src["url"].split("/")[2] if "://" in src["url"] else ""
                    wait = self._host_gap - (time.time() - self._host_last.get(host, 0))
                    if wait > 0:                  # niet alle Google-zoekvragen tegelijk (gaf HTTP 429 op 15-12)
                        time.sleep(wait)
                    self._host_last[host] = time.time()
                    items = parse_rss(self._get(src["name"], src["url"]), src["name"])
                    self._fetched_at[src["name"]], self._cache[src["name"]] = time.time(), items
                for h in items:
                    key = h.title.lower()[:80]
                    if key not in seen:
                        seen.add(key)
                        snap.headlines.append(h)
            except Exception as e:
                errs.append(f"{src['name']}: {e}")
        cutoff = utc_now() - timedelta(hours=self.cfg.get("headline_max_age_hours", 24))
        snap.headlines = sorted([h for h in snap.headlines if h.time_utc >= cutoff],
                                key=lambda h: h.time_utc, reverse=True)
        snap.updated_utc, snap.errors = utc_now(), errs
        with self._lock:
            # bij een volledige mislukking de vorige gegevens behouden
            if not snap.events and self._snap.events:
                snap.events = self._snap.events
            if not snap.headlines and self._snap.headlines:
                snap.headlines = self._snap.headlines
            self._snap = snap
        real = [e for e in errs if "tijdelijk overgeslagen" not in e]   # bewuste pauze na 429/403 = geen nieuwe fout
        if real:
            log.warning("Nieuwsfeed deels mislukt: %s", "; ".join(real))
        elif errs:
            log.debug("Nieuwsfeed: bronnen in pauze: %s", "; ".join(errs))
        return snap

    def snapshot(self) -> NewsSnapshot:
        with self._lock:
            return self._snap

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.refresh()
            except Exception as e:
                log.warning("Nieuwsfeed fout: %s", e)
            self._stop.wait(self.cfg.get("refresh_minutes", 10) * 60)

    def start(self) -> None:
        threading.Thread(target=self._loop, name="news", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    # ------------------------------------------------------------------ gebruik in de bot
    def relevant_events(self, snap: NewsSnapshot | None = None) -> list[Event]:
        snap = snap or self.snapshot()
        cur = set(self.cfg.get("currencies", ["USD"]))
        imp = set(self.cfg.get("blackout_impacts", ["High"]))
        return [e for e in snap.events if e.country in cur and e.impact in imp]

    def blackout(self, now: datetime) -> Event | None:
        """High-impact USD-event binnen [−voor, +na] minuten → dat event (geen nieuwe trades)."""
        before = timedelta(minutes=self.cfg.get("blackout_before_min", 30))
        after = timedelta(minutes=self.cfg.get("blackout_after_min", 30))
        for e in self.relevant_events():
            if e.time_utc - before <= now <= e.time_utc + after:
                return e
        return None

    def next_event(self, now: datetime) -> Event | None:
        nxt = [e for e in self.relevant_events() if e.time_utc > now]
        return nxt[0] if nxt else None

    def sentiment(self, now: datetime, hours: float = 6) -> tuple[float, int]:
        """Gemiddelde goud-sentiment van koppen met een score ≠ 0 in de laatste `hours` uur."""
        hs = [h for h in self.snapshot().headlines if h.score and h.time_utc >= now - timedelta(hours=hours)]
        if not hs:
            return 0.0, 0
        return round(sum(h.score for h in hs) / len(hs), 2), len(hs)
