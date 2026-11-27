"""Test de nieuwsfeed op deze pc: welke bronnen werken, en stuurt een briefing naar Telegram.
Plaatst GEEN orders. Start: NEWS_TEST.bat"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ROOT, load_config  # noqa: E402
from core.timeutil import utc_now  # noqa: E402
from news.feed import NewsService  # noqa: E402
from telegram import messages as M  # noqa: E402
from telegram.client import TelegramClient  # noqa: E402


def main() -> int:
    cfg = load_config()
    svc = NewsService(cfg["news"])
    snap = svc.refresh()
    lines = [f"Kalender: {len(snap.events)} events, waarvan {len(svc.relevant_events())} high-impact USD"]
    per = {}
    for h in snap.headlines:
        per[h.source] = per.get(h.source, 0) + 1
    for src in cfg["news"]["rss_feeds"]:
        lines.append(f"Bron {src['name']}: {per.get(src['name'], 0)} koppen")
    lines += [f"FOUT {e}" for e in snap.errors]
    txt = M.news_briefing(svc, utc_now(), None, "NIEUWSFEED TEST")
    print("\n".join(lines) + "\n\n" + txt)
    (ROOT / "reports" / f"news_test_{utc_now().strftime('%Y%m%dT%H%M%SZ')}.txt").write_text(
        "\n".join(lines) + "\n\n" + txt, encoding="utf-8")
    s = cfg["secrets"]
    ok = TelegramClient(s.get("TELEGRAM_TOKEN", ""), s.get("TELEGRAM_CHAT_ID", "")).send(txt)
    print("\nTelegram: " + ("verstuurd" if ok else "NIET verstuurd"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
