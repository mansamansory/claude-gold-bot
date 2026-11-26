"""Prestatiemetingen — gedeeld door live/demo-rapportage en backtests."""
from __future__ import annotations


def summarize(net_results: list[float], start_equity: float | None = None) -> dict:
    n = len(net_results)
    wins = [x for x in net_results if x > 0]
    losses = [x for x in net_results if x <= 0]
    gross_win, gross_loss = sum(wins), -sum(losses)
    eq, peak, max_dd = (start_equity or 0.0), (start_equity or 0.0), 0.0
    for x in net_results:
        eq += x
        peak = max(peak, eq)
        max_dd = max(max_dd, peak - eq)
    return {
        "trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "winrate_pct": round(100 * len(wins) / n, 1) if n else 0.0,
        "net": round(sum(net_results), 2),
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else None,
        "avg_win": round(gross_win / len(wins), 2) if wins else 0.0,
        "avg_loss": round(-gross_loss / len(losses), 2) if losses else 0.0,
        "expectancy": round(sum(net_results) / n, 2) if n else 0.0,
        "max_drawdown": round(max_dd, 2),
        "max_drawdown_pct": round(100 * max_dd / start_equity, 2) if start_equity else None,
    }


def format_summary(s: dict, title: str) -> str:
    pf = s["profit_factor"] if s["profit_factor"] is not None else "n.v.t."
    return (f"{title}\nTrades: {s['trades']} (W {s['wins']} / V {s['losses']})\n"
            f"Winrate: {s['winrate_pct']}%\nNetto: {s['net']:+.2f}\nProfit factor: {pf}\n"
            f"Gem. winst/verlies: {s['avg_win']:+.2f} / {s['avg_loss']:+.2f}\n"
            f"Expectancy per trade: {s['expectancy']:+.2f}\nMax drawdown: {s['max_drawdown']:.2f}")
