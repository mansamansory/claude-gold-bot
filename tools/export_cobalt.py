"""Eenmalig (bestand data/EXPORT_COBALT, opdracht eigenaar 20-12-2026 13:34 "onderzoek de cobaltusd-markt, haal alle
data op"). ALLEEN LEZEN: geen orders, geen accountgegevens in de uitvoer.
1. Broker (MT5): bestaat er een cobalt-symbool? Zo ja: D1/H1/M15-candles exporteren.
2. Cobaltprijs per maand (IMF Primary Commodity Prices) via meerdere bekende adressen; ruwe antwoorden bewaren.
3. Ter vergelijking: koper en nikkel per maand (IMF via FRED).
Uitvoer: data/cobalt/*  en data/COBALT_KLAAR (json-samenvatting) → watchdog meldt via Telegram.
"""
from __future__ import annotations

import json
import sys
import traceback
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "cobalt"

IMF_URLS = [
    ("imf_sdmx3_csv", "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.RES/PCPS/+/*.PCOBALT.*.M",
     {"Accept": "application/vnd.sdmx.data+csv;version=2.0.0"}),
    ("imf_sdmx3_json", "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.RES/PCPS/+/*.PCOBALT.*.*", {}),
    ("imf_sdmx21", "https://api.imf.org/external/sdmx/2.1/data/IMF.RES,PCPS/*.PCOBALT.*.M",
     {"Accept": "application/vnd.sdmx.data+csv;version=1.0.0"}),
    ("imf_oud_json", "http://dataservices.imf.org/REST/SDMX_JSON.svc/CompactData/PCPS/M.W00.PCOBALT.USD", {}),
    ("imf_xlsx", "https://www.imf.org/-/media/Files/Research/CommodityPrices/Monthly/external-data.xlsx", {}),
    ("imf_xls", "https://www.imf.org/-/media/Files/Research/CommodityPrices/Monthly/external-data.xls", {}),
    ("imf_csv", "https://www.imf.org/-/media/Files/Research/CommodityPrices/Monthly/external-data.csv", {}),
]
FRED = ["PCOPPUSDM", "PNICKUSDM", "PALUMUSDM"]


def http(url, headers=None, timeout=60) -> bytes:
    try:
        from core.webpush import ssl_context
        ctx = ssl_context()
    except Exception:
        ctx = None
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ClaudeGoldBot/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return r.read()


def broker(res):
    from core.config import load_config
    from mt5.mt5_adapter import MT5Adapter
    cfg = load_config()
    b = MT5Adapter(cfg["secrets"], cfg["broker"], cfg["data"]["clock_samples_required"])
    if not b.connect():
        res["broker"] = f"geen MT5-verbinding: {b.last_error}"
        return
    try:
        syms = b.mt5.symbols_get() or []
        hits = [s for s in syms if "COBALT" in s.name.upper() or s.name.upper().startswith(("COB", "XCO"))
                or "COBALT" in (getattr(s, "description", "") or "").upper()]
        paths = sorted({(s.path or "").split("\\")[0] for s in syms})
        metals = sorted(s.name for s in syms if any(k in (s.path or "").upper() for k in ("METAL", "COMMOD", "ENERG")))
        lines = [f"totaal {len(syms)} symbolen; groepen: {paths}", f"grondstoffen/metalen: {metals}"]
        for s in hits:
            lines.append(f"{s.name} | {getattr(s, 'description', '')} | handel {s.trade_mode} | contract "
                         f"{s.trade_contract_size} | lot {s.volume_min}-{s.volume_max} | spread {s.spread} pnt | "
                         f"swap {s.swap_long}/{s.swap_short} | pad {s.path}")
        (OUT / "broker_symbolen.txt").write_text("\n".join(lines), encoding="utf-8")
        res["broker_cobalt"] = [s.name for s in hits]
        res["broker_metalen"] = metals
        for s in hits[:2]:
            b.mt5.symbol_select(s.name, True)
            for tf, name, n in ((b.mt5.TIMEFRAME_D1, "D1", 5000), (b.mt5.TIMEFRAME_H1, "H1", 50000),
                                (b.mt5.TIMEFRAME_M15, "M15", 100000)):
                r = b.mt5.copy_rates_from_pos(s.name, tf, 0, n)
                if r is not None and len(r):
                    with open(OUT / f"broker_{s.name}_{name}.csv", "w", encoding="utf-8") as f:
                        f.write("time_utc,open,high,low,close,tick_volume,spread\n")
                        for x in r:
                            f.write(f"{int(x['time'])},{x['open']},{x['high']},{x['low']},{x['close']},"
                                    f"{x['tick_volume']},{x['spread']}\n")
                    res.setdefault("broker_candles", {})[f"{s.name}_{name}"] = len(r)
    finally:
        b.shutdown()


def cny(res):
    """Ronde 35 (eigenaar 20-12 13:45: cobalt tegen yuan): USDCNH-dagkoersen van de broker + USD/CNY per maand (FRED)."""
    from core.config import load_config
    from mt5.mt5_adapter import MT5Adapter
    cfg = load_config()
    b = MT5Adapter(cfg["secrets"], cfg["broker"], cfg["data"]["clock_samples_required"])
    if not b.connect():
        res["broker"] = f"geen MT5-verbinding: {b.last_error}"
    else:
        try:
            for name in ("USDCNH", "XAUCNH"):
                b.mt5.symbol_select(name, True)
                r = b.mt5.copy_rates_from_pos(name, b.mt5.TIMEFRAME_D1, 0, 6000)
                if r is not None and len(r):
                    with open(OUT / f"broker_{name}_D1.csv", "w", encoding="utf-8") as f:
                        f.write("time_utc,open,high,low,close\n")
                        for x in r:
                            f.write(f"{int(x['time'])},{x['open']},{x['high']},{x['low']},{x['close']}\n")
                res.setdefault("broker_candles", {})[name] = 0 if r is None else len(r)
        finally:
            b.shutdown()
    for s in ("EXCHUS",):
        for url in (f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}",
                    f"https://fred.stlouisfed.org/series/{s}/downloaddata/{s}.csv"):
            try:
                data = http(url)
                (OUT / f"fred_{s}.csv").write_bytes(data)
                res.setdefault("fred", {})[s] = f"OK {len(data)} bytes"
                break
            except Exception as e:
                res.setdefault("fred", {})[s] = f"mislukt: {str(e)[:160]}"
    res["ok"] = bool(res.get("broker_candles", {}).get("USDCNH"))


def metalen(res):
    """Ronde 36 (eigenaar 20-12 13:47: lithium/nikkel/koper/zilver als 'kantoor 2'): broker-candles + voorwaarden."""
    from core.config import load_config
    from mt5.mt5_adapter import MT5Adapter
    cfg = load_config()
    b = MT5Adapter(cfg["secrets"], cfg["broker"], cfg["data"]["clock_samples_required"])
    if not b.connect():
        res["broker"] = f"geen MT5-verbinding: {b.last_error}"
        return
    try:
        syms = b.mt5.symbols_get() or []
        res["lithium_symbolen"] = [s.name for s in syms if "LITH" in (s.name + (s.description or "")).upper()]
        for name in ("Copper", "Nickel", "XAGUSD", "Aluminium", "Zinc", "XPTUSD"):
            if not b.mt5.symbol_select(name, True):
                res.setdefault("niet_gevonden", []).append(name)
                continue
            s = b.mt5.symbol_info(name)
            res.setdefault("voorwaarden", {})[name] = {
                "omschrijving": s.description, "digits": s.digits, "contract": s.trade_contract_size,
                "lot_min": s.volume_min, "lot_stap": s.volume_step, "spread_pnt": s.spread, "point": s.point,
                "swap_long": s.swap_long, "swap_short": s.swap_short, "swap_mode": s.swap_mode,
                "valuta_winst": s.currency_profit, "handel": s.trade_mode, "pad": s.path,
                "stops_level": s.trade_stops_level, "marge_init": s.margin_initial}
            for tf, tn, n in ((b.mt5.TIMEFRAME_D1, "D1", 6000), (b.mt5.TIMEFRAME_H1, "H1", 60000)):
                r = b.mt5.copy_rates_from_pos(name, tf, 0, n)
                if r is not None and len(r):
                    with open(OUT / f"broker_{name}_{tn}.csv", "w", encoding="utf-8") as f:
                        f.write("time_utc,open,high,low,close,tick_volume,spread\n")
                        for x in r:
                            f.write(f"{int(x['time'])},{x['open']},{x['high']},{x['low']},{x['close']},"
                                    f"{x['tick_volume']},{x['spread']}\n")
                res.setdefault("candles", {})[f"{name}_{tn}"] = 0 if r is None else len(r)
    finally:
        b.shutdown()
    res["ok"] = bool(res.get("candles"))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"ok": False}
    if len(sys.argv) > 1 and sys.argv[1] == "metalen":
        try:
            metalen(res)
        except Exception as e:
            res["fout"] = repr(e)
        (OUT / "status_metalen.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        (ROOT / "data" / "COBALT_KLAAR").write_text(json.dumps({"ok": res.get("ok"), "broker_cobalt": "metalen"}),
                                                     encoding="utf-8")
        return 0
    if len(sys.argv) > 1 and sys.argv[1] == "cny":
        try:
            cny(res)
        except Exception as e:
            res["fout"] = repr(e)
        (OUT / "status_cny.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        (ROOT / "data" / "COBALT_KLAAR").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        return 0
    try:
        broker(res)
    except Exception as e:
        res["broker"] = f"fout: {e!r}"
    pogingen = {}
    for name, url, hd in IMF_URLS:
        try:
            data = http(url, hd)
            ext = ".xlsx" if url.endswith("xlsx") else ".xls" if url.endswith(".xls") else ".csv" if (
                b"," in data[:200] and not data.lstrip().startswith((b"{", b"<"))) else ".json" if data.lstrip(
            ).startswith(b"{") else ".xml"
            (OUT / f"{name}{ext}").write_bytes(data)
            pogingen[name] = f"OK {len(data)} bytes ({ext})"
        except Exception as e:
            pogingen[name] = f"mislukt: {str(e)[:160]}"
    res["imf"] = pogingen
    for s in FRED:
        try:
            data = http(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}")
            (OUT / f"fred_{s}.csv").write_bytes(data)
            res.setdefault("fred", {})[s] = f"OK {len(data)} bytes"
        except Exception as e:
            res.setdefault("fred", {})[s] = f"mislukt: {str(e)[:120]}"
    res["ok"] = any(v.startswith("OK") for v in pogingen.values())
    (OUT / "status.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    (ROOT / "data" / "COBALT_KLAAR").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        (ROOT / "data" / "COBALT_KLAAR").write_text(json.dumps({"ok": False, "fout": traceback.format_exc()[-800:]}),
                                                     encoding="utf-8")
        sys.exit(1)
