"""Laadt het centrale configuratiebestand en de lokale geheimen.

* config/settings.json  — alle instellingen (gaat WEL in Git, bevat geen geheimen)
* config/secrets.env    — tokens/wachtwoorden (staat in .gitignore, gaat NOOIT in Git)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VALID_MODES = ("READ_ONLY", "SIGNAL_ONLY", "AUTO_DEMO")
BLOCKED_MODES = ("AUTO_LIVE",)


def load_secrets(path: Path) -> dict:
    secrets: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            secrets[k.strip()] = v.strip().strip('"').strip("'")
    # Omgevingsvariabelen gaan voor (handig op een VPS)
    for k in ("MT5_LOGIN", "MT5_PASSWORD", "MT5_SERVER", "MT5_PATH",
              "TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_USER_ID", "ANTHROPIC_API_KEY"):
        if os.environ.get(k):
            secrets[k] = os.environ[k]
    return secrets


def load_config(settings_path: Path | None = None, secrets_path: Path | None = None) -> dict:
    settings_path = settings_path or ROOT / "config" / "settings.json"
    secrets_path = secrets_path or ROOT / "config" / "secrets.env"
    cfg = json.loads(settings_path.read_text(encoding="utf-8"))
    cfg["secrets"] = load_secrets(secrets_path)
    validate(cfg)
    return cfg


def validate(cfg: dict) -> None:
    mode = cfg["mode"]
    if mode in BLOCKED_MODES:
        raise SystemExit("AUTO_LIVE is technisch geblokkeerd in versie 1.0.")
    if mode not in VALID_MODES:
        raise SystemExit(f"Onbekende modus {mode!r}. Kies uit {VALID_MODES}.")
    r = cfg["risk"]
    # Harde plafonds: configuratie kan deze niet overschrijden. Verhoogd met expliciet akkoord eigenaar
    # 14-12-2026 08:36-08:41 (alleen demo): 2% per trade, max 3 posities, lot 0,01-0,12, dag 6%, drawdown 15%.
    if r["risk_per_trade_pct"] > 2.0:
        raise SystemExit("risk_per_trade_pct > 2% is niet toegestaan (plafond eigenaar 14-12-2026).")
    ai = cfg.get("ai_trader", {}) or {}
    if not 1 <= int(ai.get("max_posities", 1)) <= 10:
        raise SystemExit("ai_trader.max_posities moet 1 t/m 10 zijn (plafond eigenaar 15-12-2026 15:58).")
    if float(ai.get("risico_per_positie_pct", 0.6)) > 2.0:
        raise SystemExit("ai_trader.risico_per_positie_pct mag niet boven 2 (plafond eigenaar).")
    if not 0 <= float(ai.get("marge_reserve_pct", 20)) <= 90:
        raise SystemExit("ai_trader.marge_reserve_pct moet 0 t/m 90 zijn.")
    if float(ai.get("max_risico_totaal_pct", 2.0)) > 6.0:
        raise SystemExit("ai_trader.max_risico_totaal_pct mag niet boven 6 (plafond eigenaar 15-12-2026).")
    if ai.get("min_stop") not in (None, "klein", "middel", "groot"):
        raise SystemExit("ai_trader.min_stop moet klein, middel of groot zijn.")
    if not 0 <= int(ai.get("afkoelen_minuten", 0) or 0) <= 1440:
        raise SystemExit("ai_trader.afkoelen_minuten moet 0 t/m 1440 zijn.")
    rg = ai.get("regels") or {}
    if rg.get("aan", True) is not False:
        if not 0.5 <= float(rg.get("min_score", 0.65)) <= 1 or not 0 <= float(rg.get("min_verschil", 0.2)) <= 1:
            raise SystemExit("ai_trader.regels: min_score 0,5-1 en min_verschil 0-1.")
        if not 1 <= int(ai.get("max_samen_per_richting", 3)) <= 3:
            raise SystemExit("ai_trader.max_samen_per_richting: 1-3 (veiligheid eigenaar 24-12; hoger alleen met akkoord).")
        if not 1 <= int(rg.get("max_per_richting", 3)) <= 10 or int(rg.get("min_kansen", 1)) < 0:
            raise SystemExit("ai_trader.regels: max_per_richting 1-10, min_kansen >= 0.")
        if str(rg.get("historisch_filter", "informatief")) not in ("F1", "F2", "informatief", "uit"):
            raise SystemExit("ai_trader.regels.historisch_filter: F1, F2, informatief of uit.")
        if not 0 < float(rg.get("max_spread_usd", 0.5)) <= 2 or not 0 < float(rg.get("dagstop_r", 3)) <= 10:
            raise SystemExit("ai_trader.regels: max_spread_usd 0-2 en dagstop_r 0-10.")
    if not 0 <= int(ai.get("rem_richting_stops", 3) or 0) <= 10:
        raise SystemExit("ai_trader.rem_richting_stops moet 0 t/m 10 zijn.")
    if not 0 <= float(ai.get("rem_richting_uren", 4) or 0) <= 48:
        raise SystemExit("ai_trader.rem_richting_uren moet 0 t/m 48 zijn.")
    if (cfg.get("sluit_winst_na_stop") or {}).get("richting", "alle") not in ("alle", "zelfde"):
        raise SystemExit("sluit_winst_na_stop.richting moet alle of zelfde zijn.")
    validate_daghandel(cfg.get("daghandel"))
    validate_ai_daghandel(cfg.get("ai_daghandel"))
    if not 1 <= r["max_open_positions"] <= 3:
        raise SystemExit("max_open_positions moet 1 t/m 3 zijn (plafond eigenaar 14-12-2026).")
    if r.get("max_volume_lots", 0.12) > 0.12 or r.get("min_volume_lots", 0.01) < 0.01:
        raise SystemExit("Lotgrootte buiten 0,01-0,12 (plafond eigenaar 14-12-2026).")
    if r["max_daily_loss_pct"] > 6 or r["max_total_drawdown_pct"] > 15:
        raise SystemExit("Dag- of drawdownlimiet boven het plafond (6% / 15%).")


DAG_VARIANTEN = ("open", "londen", "newyork", "londen_azie", "newyork_nacht")


def validate_daghandel(d: dict | None) -> None:
    """Poot DAG (eigenaar 16-12-2026): plafonds zijn de keuzes van de eigenaar (€25 per dag, blokkade bij −€50)."""
    if not d:
        return
    if d.get("instap", "newyork") not in DAG_VARIANTEN:
        raise SystemExit(f"daghandel.instap moet een van {DAG_VARIANTEN} zijn.")
    if not 0.01 <= float(d.get("volume_lot", 0.01)) <= 0.10:
        raise SystemExit("daghandel.volume_lot moet 0,01 t/m 0,10 zijn.")
    if not 0 < float(d.get("max_dagverlies_eur", 25)) <= 25:
        raise SystemExit("daghandel.max_dagverlies_eur moet > 0 en ≤ 25 zijn (plafond eigenaar 16-12-2026).")
    if not 0 < float(d.get("blokkade_eur", 50)) <= 50:
        raise SystemExit("daghandel.blokkade_eur moet > 0 en ≤ 50 zijn (plafond eigenaar 16-12-2026).")
    if not 0 < float(d.get("meeloop_vanaf_eur", 25)) <= 1000:
        raise SystemExit("daghandel.meeloop_vanaf_eur moet > 0 zijn.")
    if not 0.5 <= float(d.get("eurusd_fallback", 1.05)) <= 2.0:
        raise SystemExit("daghandel.eurusd_fallback moet 0,5 t/m 2,0 zijn.")


def validate_ai_daghandel(d: dict | None) -> None:
    """Poot AIDAG (eigen AI-daghandelpositie, eigenaar 16-12-2026 16:22): zelfde plafonds als DAG; instap uiterlijk
    12:00 NY (later mag niet: de positie moet tijd hebben tot 16:50 NY)."""
    if not d:
        return
    if not isinstance(d.get("enabled", False), bool):
        raise SystemExit("ai_daghandel.enabled moet true of false zijn.")
    t = str(d.get("laatste_instap_ny", "12:00"))
    try:
        h, m = (int(x) for x in t.split(":"))
    except ValueError:
        raise SystemExit("ai_daghandel.laatste_instap_ny moet 'UU:MM' zijn (NY-tijd).")
    if not (0 <= h <= 12 and 0 <= m < 60) or h * 60 + m > 12 * 60:
        raise SystemExit("ai_daghandel.laatste_instap_ny moet tussen 00:00 en 12:00 NY liggen.")
    if not 0.01 <= float(d.get("volume_lot", 0.01)) <= 0.10:
        raise SystemExit("ai_daghandel.volume_lot moet 0,01 t/m 0,10 zijn.")
    if not 0 < float(d.get("max_dagverlies_eur", 25)) <= 25:
        raise SystemExit("ai_daghandel.max_dagverlies_eur moet > 0 en ≤ 25 zijn (plafond eigenaar 16-12-2026).")
    if not 0 < float(d.get("blokkade_eur", 50)) <= 50:
        raise SystemExit("ai_daghandel.blokkade_eur moet > 0 en ≤ 50 zijn (plafond eigenaar 16-12-2026).")
    if not 0 < float(d.get("meeloop_vanaf_eur", 25)) <= 1000:
        raise SystemExit("ai_daghandel.meeloop_vanaf_eur moet > 0 zijn.")
    if not 0.5 <= float(d.get("eurusd_fallback", 1.05)) <= 2.0:
        raise SystemExit("ai_daghandel.eurusd_fallback moet 0,5 t/m 2,0 zijn.")
