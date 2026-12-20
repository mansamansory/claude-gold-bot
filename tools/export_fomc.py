"""Eenmalig (bestand data/EXPORT_COBALT met inhoud 'fomc'): FOMC-vergaderpagina's van federalreserve.gov ophalen voor
de pre-FOMC-drift-ronde. Alleen lezen. Uitvoer: data/fomc/*.htm + status.json → COBALT_KLAAR (watchdog-melding)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.export_cobalt import http  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "fomc"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    res = {}
    urls = {f"fomc_{y}": f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm" for y in range(2002, 2021)}
    urls["fomc_kalender"] = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
    for k, u in urls.items():
        try:
            d = http(u)
            (OUT / f"{k}.htm").write_bytes(d)
            res[k] = f"OK {len(d)}"
        except Exception as e:
            res[k] = f"mislukt: {str(e)[:120]}"
    (OUT / "status.json").write_text(json.dumps(res), encoding="utf-8")
    ok = sum(v.startswith("OK") for v in res.values())
    (ROOT / "data" / "COBALT_KLAAR").write_text(json.dumps({"ok": ok > 15, "broker_cobalt": f"fomc {ok}/{len(res)}"}),
                                                 encoding="utf-8")


if __name__ == "__main__":
    main()
