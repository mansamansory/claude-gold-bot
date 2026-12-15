"""TACTIEKFABRIEK — de bot bedenkt zelf tactieken en backtest ze direct (verzoek eigenaar 15-12-2026 17:42).

Eerlijk ingericht, zodat de fabriek geen toevalswinnaars 'uitvindt':
 1. ZOEKEN alleen op de ontwikkelingsperiode 2003–2014 (willekeurige regels uit bouwstenen + evolutie: de beste regels
    worden gemuteerd en opnieuw getest). Een regel moet in BEIDE helften (2003–08 en 2009–14) winst maken.
 2. VASTLEGGEN: de top 10 (verschillend van elkaar) wordt naar research/fabriek/generatie_<id>.json geschreven en in git
    vastgelegd VÓÓRDAT er naar nieuwere data wordt gekeken.
 3. ÉÉN TOETS op ongeziene data: validatie 2015–19 en test 2020–24 (route B: t ≥ 1,65 in beide) én samen
    t ≥ de Bonferroni-drempel over ALLE ooit door de fabriek getoetste regels (research/fabriek/teller.json),
    plus zilver (zelfde regel) bruto > 0. Kluis 2025–26 alleen ter info bij een geslaagde regel.
 4. Geslaagd = KANDIDAAT: alleen observatie (schaduw, geen orders), voorleggen aan de eigenaar.
Kosten 0,32/3650 × prijs per trade; swap per nacht (long −0,766, short +0,251 per 3650 × prijs; woensdag 3×).

Gebruik: python -m research.fabriek.fabriek <goud_M1.csv> <zilver_M1.csv> [--regels 6000] [--seed N]
"""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import random
import subprocess
import sys
import time
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COST_F = 0.32 / 3650
SWL, SWS = -0.766 / 3650, 0.251 / 3650
TFS = {"M15": "15min", "H1": "1h", "H4": "4h", "D1": "1D"}
HOLDS = (1, 2, 4, 8, 16)
QS = (0.05, 0.1, 0.2, 0.3, 0.7, 0.8, 0.9, 0.95)
NUM_FEATURES = ("ret1", "ret4", "ret12", "ret48", "rpos12", "rpos48", "body", "upwick", "lowwick", "ema20d",
                "atrpct", "dhi", "dlo")
SEGS = {"o1": (2003, 2008), "o2": (2009, 2014), "val": (2015, 2019), "test": (2020, 2024), "kluis": (2025, 2026)}
TELLER = HERE / "teller.json"


# ------------------------------------------------------------------ kern (C, met Python-terugval)
def _load_kernel():
    so = Path("/tmp/fabriek_scan.so")
    if not so.exists():
        try:
            subprocess.run(["gcc", "-O3", "-shared", "-fPIC", "-o", str(so), str(HERE / "scan.c")], check=True,
                           capture_output=True)
        except Exception:
            return None
    lib = ctypes.CDLL(str(so))
    lib.scan.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                         ctypes.c_int, ctypes.c_void_p]
    return lib


KERNEL = _load_kernel()


def scan(sig: np.ndarray, fwd: np.ndarray, H: int, seg_end: np.ndarray) -> np.ndarray:
    nseg = len(seg_end)
    out = np.zeros(3 * nseg)
    if KERNEL is not None:
        s = np.ascontiguousarray(sig, dtype=np.uint8)
        f = np.ascontiguousarray(fwd, dtype=np.float64)
        e = np.ascontiguousarray(seg_end, dtype=np.int32)
        KERNEL.scan(s.ctypes.data, f.ctypes.data, len(s), H, 1, e.ctypes.data, nseg, out.ctypes.data)
        return out.reshape(nseg, 3)
    i, n, seg = 0, len(sig), 0
    while i < n - H - 1:
        if sig[i] and not math.isnan(fwd[i]):
            while seg < nseg - 1 and i >= seg_end[seg]:
                seg += 1
            if i < seg_end[-1]:
                out[3 * seg] += 1
                out[3 * seg + 1] += fwd[i]
                out[3 * seg + 2] += fwd[i] ** 2
            i += H + 1
        else:
            i += 1
    return out.reshape(nseg, 3)


def stat(row) -> dict:
    n, s, ss = row
    if n < 3:
        return {"n": int(n)}
    m = s / n
    var = max(ss / n - m * m, 1e-18) * n / (n - 1)
    return {"n": int(n), "gem_pct": round(m * 100, 4), "t": round(m / math.sqrt(var) * math.sqrt(n), 2)}


def pooled(rows) -> dict:
    return stat(np.sum(np.array(rows), axis=0))


# ------------------------------------------------------------------ data en bouwstenen
def load(path: str, end: str = "2026-11-01") -> pd.DataFrame:
    d = pd.read_csv(path, usecols=["open_utc", "open", "high", "low", "close"], parse_dates=["open_utc"])
    d = d.drop_duplicates("open_utc", keep="last").sort_values("open_utc")
    d = d[d.open_utc < pd.Timestamp(end, tz="UTC")]
    srv = d.open_utc.dt.tz_convert("America/New_York").dt.tz_localize(None) + pd.Timedelta(hours=7)
    return d.set_index(srv)[["open", "high", "low", "close"]]


def clean_silver(m):
    med = m.close.rolling(1440, min_periods=60, center=True).median()
    bad = ((m[["open", "high", "low", "close"]].div(med, axis=0) - 1).abs() > 0.2).any(axis=1)
    return m[~bad]


def nights(t0: pd.DatetimeIndex, t1: pd.DatetimeIndex) -> np.ndarray:
    d0 = t0.normalize().to_numpy().astype("datetime64[D]")
    d1 = t1.normalize().to_numpy().astype("datetime64[D]")
    one = np.timedelta64(1, "D")
    return (np.busday_count(d0 + one, d1 + one, weekmask="1111100")
            + 2 * np.busday_count(d0 + one, d1 + one, weekmask="0001000"))


class Frame:
    """Eén tijdframe: candles, bouwstenen en vooruitberekende rendementen per vasthoudtijd."""

    def __init__(self, m: pd.DataFrame, rule: str, costs: bool = True):
        b = m.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
        b = b[b.index.weekday < 5]
        self.idx = b.index
        O, H, L, C = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
        pc = np.r_[np.nan, C[:-1]]
        tr = np.maximum(H - L, np.maximum(np.abs(H - pc), np.abs(L - pc)))
        atr = pd.Series(tr).rolling(14).mean().to_numpy()
        lr = np.log(pd.Series(C)).diff()
        sd = lr.rolling(500, min_periods=100).std().to_numpy()
        f = {}
        for k in (1, 4, 12, 48):
            f[f"ret{k}"] = (np.log(pd.Series(C)).diff(k).to_numpy()) / (sd * math.sqrt(k))
        for n in (12, 48):
            hi = pd.Series(H).rolling(n).max().to_numpy()
            lo = pd.Series(L).rolling(n).min().to_numpy()
            f[f"rpos{n}"] = (C - lo) / np.where(hi > lo, hi - lo, np.nan)
        f["body"] = (C - O) / atr
        f["upwick"] = (H - np.maximum(O, C)) / atr
        f["lowwick"] = (np.minimum(O, C) - L) / atr
        ema = lambda x, s: pd.Series(x).ewm(span=s, adjust=False).mean().to_numpy()  # noqa: E731
        f["ema20d"] = (C - ema(C, 20)) / atr
        f["trend"] = np.sign(ema(C, 50) - ema(C, 200))
        f["atrpct"] = atr / pd.Series(atr).rolling(500, min_periods=100).median().to_numpy()
        day = pd.Series(self.idx.normalize())
        dh = pd.Series(H).groupby(day.values).transform("max")
        dl = pd.Series(L).groupby(day.values).transform("min")
        pdh = pd.Series(dh.values, index=self.idx).groupby(self.idx.normalize()).first().shift(1)
        pdl = pd.Series(dl.values, index=self.idx).groupby(self.idx.normalize()).first().shift(1)
        f["dhi"] = (C - pdh.reindex(self.idx.normalize()).to_numpy()) / atr
        f["dlo"] = (C - pdl.reindex(self.idx.normalize()).to_numpy()) / atr
        ny = (self.idx - pd.Timedelta(hours=7))
        f["uur"] = ny.hour.to_numpy()
        f["dag"] = self.idx.weekday.to_numpy()
        self.f = {k: np.asarray(v, dtype=np.float64) for k, v in f.items()}
        self.fwd = {}
        n = len(C)
        # dagpauze goud (NY 17:00-18:00) + kwartier ervoor/erna: in oudere data staan daar heropeningskoersen die niet
        # te handelen zijn (artefact, zie catalogus 12B H3; fabriek-generatie 1 vond vooral 'NY-uur 17-18')
        nym = ny.hour.to_numpy() * 60 + ny.minute.to_numpy()
        in_pause = (nym >= 16 * 60 + 45) & (nym < 18 * 60 + 15)
        if rule == "1D":
            in_pause[:] = False
        for h in HOLDS:
            e = np.r_[O[1:], np.nan]
            x = np.r_[O[1 + h:], np.full(1 + h, np.nan)]
            r = x / e - 1
            bad = np.r_[in_pause[1:], True] | np.r_[in_pause[1 + h:], np.ones(1 + h, dtype=bool)]
            r = np.where(bad, np.nan, r)               # geen instap of uitstap in de pauze
            if costs:
                t0 = self.idx[np.minimum(np.arange(n) + 1, n - 1)]
                t1 = self.idx[np.minimum(np.arange(n) + 1 + h, n - 1)]
                nt = nights(t0, t1)
                self.fwd[(h, 1)] = r - COST_F + nt * SWL
                self.fwd[(h, -1)] = -r - COST_F + nt * SWS
            else:
                self.fwd[(h, 1)], self.fwd[(h, -1)] = r, -r
        yrs = self.idx.year.to_numpy()
        self.seg_end = np.array([np.searchsorted(yrs, SEGS[s][1] + 1) for s in ("o1", "o2", "val", "test", "kluis")],
                                dtype=np.int32)
        dev = slice(0, self.seg_end[1])
        self.q = {k: np.nanquantile(self.f[k][dev], QS) for k in NUM_FEATURES}

    def mask(self, conds) -> np.ndarray:
        m = np.ones(len(self.idx), dtype=bool)
        for c in conds:
            v = self.f[c["f"]]
            if c["f"] == "uur":
                m &= ((v - c["a"]) % 24) < c["w"]
            elif c["f"] == "dag":
                m &= v == c["a"]
            elif c["f"] == "trend":
                m &= v == c["a"]
            else:
                with np.errstate(invalid="ignore"):
                    m &= (v > c["x"]) if c["op"] == ">" else (v < c["x"])
        return m


# ------------------------------------------------------------------ regels maken en muteren
def random_cond(rnd: random.Random, fr: Frame) -> dict:
    kind = rnd.random()
    if kind < 0.15:
        return {"f": "uur", "a": rnd.randrange(24), "w": rnd.choice((1, 2, 3, 4, 6))}
    if kind < 0.22:
        return {"f": "dag", "a": rnd.randrange(5)}
    if kind < 0.32:
        return {"f": "trend", "a": rnd.choice((-1, 1))}
    k = rnd.choice(NUM_FEATURES)
    qi = rnd.randrange(len(QS))
    return {"f": k, "qi": qi, "x": float(fr.q[k][qi]), "op": ">" if QS[qi] >= 0.5 else "<"}


def random_rule(rnd, frames) -> dict:
    tf = rnd.choice(list(frames))
    fr = frames[tf]
    return {"tf": tf, "side": rnd.choice((1, -1)), "hold": rnd.choice(HOLDS),
            "conds": [random_cond(rnd, fr) for _ in range(rnd.choice((1, 2, 2, 3)))]}


def mutate(rnd, rule, frames) -> dict:
    r = json.loads(json.dumps(rule))
    fr = frames[r["tf"]]
    op = rnd.random()
    if op < 0.25:
        r["hold"] = rnd.choice(HOLDS)
    elif op < 0.5 and r["conds"]:
        c = rnd.choice(r["conds"])
        if "qi" in c:
            c["qi"] = max(0, min(len(QS) - 1, c["qi"] + rnd.choice((-1, 1))))
            c["x"] = float(fr.q[c["f"]][c["qi"]])
            c["op"] = ">" if QS[c["qi"]] >= 0.5 else "<"
        elif c["f"] == "uur":
            c["a"] = (c["a"] + rnd.choice((-1, 1))) % 24
        else:
            r["conds"][r["conds"].index(c)] = random_cond(rnd, fr)
    elif op < 0.75 and len(r["conds"]) < 3:
        r["conds"].append(random_cond(rnd, fr))
    elif len(r["conds"]) > 1:
        r["conds"].pop(rnd.randrange(len(r["conds"])))
    else:
        r["conds"] = [random_cond(rnd, fr)]
    return r


def describe(rule) -> str:
    names = {"ret1": "rendement 1 candle", "ret4": "rendement 4 candles", "ret12": "rendement 12 candles",
             "ret48": "rendement 48 candles", "rpos12": "positie in 12-candle-range", "rpos48": "positie in 48-range",
             "body": "body/ATR", "upwick": "bovenlont/ATR", "lowwick": "onderlont/ATR", "ema20d": "afstand EMA20/ATR",
             "atrpct": "beweeglijkheid t.o.v. normaal", "dhi": "afstand tot gisteren-hoog/ATR",
             "dlo": "afstand tot gisteren-laag/ATR"}
    parts = []
    for c in rule["conds"]:
        if c["f"] == "uur":
            parts.append(f"NY-uur {c['a']:02d}–{(c['a'] + c['w']) % 24:02d}")
        elif c["f"] == "dag":
            parts.append(["ma", "di", "wo", "do", "vr"][c["a"]])
        elif c["f"] == "trend":
            parts.append("EMA50 > EMA200" if c["a"] > 0 else "EMA50 < EMA200")
        else:
            parts.append(f"{names[c['f']]} {c['op']} {c['x']:.2f} (q{int(QS[c['qi']] * 100)})")
    return (f"{rule['tf']}: {'LONG' if rule['side'] > 0 else 'SHORT'} als " + " én ".join(parts)
            + f"; {rule['hold']} candles vasthouden")


# ------------------------------------------------------------------ beoordelen
def evaluate_dev(rule, frames):
    fr = frames[rule["tf"]]
    sig = fr.mask(rule["conds"])
    res = scan(sig, fr.fwd[(rule["hold"], rule["side"])], rule["hold"], fr.seg_end)
    o1, o2 = stat(res[0]), stat(res[1])
    dev = pooled(res[:2])
    ok = (dev.get("n", 0) >= 60 and o1.get("n", 0) >= 25 and o2.get("n", 0) >= 25
          and o1.get("gem_pct", -1) > 0 and o2.get("gem_pct", -1) > 0)
    return (dev.get("t", -99) if ok else -99), res, sig


def fabriek_teller() -> dict:
    return json.loads(TELLER.read_text()) if TELLER.exists() else {"getoetst_op_ongeziene_data": 0, "generaties": []}


def required_t(total: int) -> float:
    return max(3.0, NormalDist().inv_cdf(1 - 0.05 / (2 * max(total, 1))))


def run(gold, silver, n_rules=6000, seed=None, commit=True, out_dir=HERE):
    seed = seed if seed is not None else int(time.time()) % 100000
    rnd = random.Random(seed)
    t0 = time.time()
    g = load(gold)
    frames = {tf: Frame(g, rule) for tf, rule in TFS.items()}
    print(f"bouwstenen klaar ({time.time() - t0:.0f}s)", flush=True)

    # 1. zoeken (alleen 2003-2014): willekeurig + evolutie
    pop = []
    seen = set()

    def add(rule):
        key = json.dumps(rule, sort_keys=True)
        if key in seen:
            return
        seen.add(key)
        fit, _, _ = evaluate_dev(rule, frames)          # signalen niet bewaren (geheugen)
        pop.append((fit, rule))
    for _ in range(int(n_rules * 0.5)):
        add(random_rule(rnd, frames))
    for gen in range(5):
        pop.sort(key=lambda x: -x[0])
        parents = [r for f, r in pop[:60] if f > -99]
        if not parents:
            break
        for _ in range(int(n_rules * 0.1)):
            add(mutate(rnd, rnd.choice(parents), frames))
        print(f"generatie {gen + 1}: {len(pop)} regels, beste ontw-t {pop[0][0]:.2f}", flush=True)
    pop.sort(key=lambda x: -x[0])

    # 2. top 10, onderling verschillend (signalen overlappen < 50%)
    short = []
    for fit, rule in pop:
        if fit < 2.58 or len(short) >= 10:
            break
        sig = frames[rule["tf"]].mask(rule["conds"])
        if any(rule["tf"] == s["regel"]["tf"] and
               (sig & s["_sig"]).sum() > 0.5 * min(sig.sum(), s["_sig"].sum()) for s in short):
            continue
        short.append({"regel": rule, "beschrijving": describe(rule), "ontwikkeling_t": fit, "_sig": sig})
    gid = time.strftime("%Y%m%d_%H%M%S") + f"_s{seed}"
    pre = {"generatie": gid, "seed": seed, "regels_getest_op_ontwikkeling": len(pop),
           "door_ontwikkeling": sum(1 for f, _ in pop if f >= 2.58),
           "shortlist": [{k: v for k, v in s.items() if k != "_sig"} for s in short]}
    gf = out_dir / f"generatie_{gid}.json"
    gf.write_text(json.dumps(pre, indent=1, ensure_ascii=False))
    if commit and short:
        subprocess.run(["git", "add", str(gf)], cwd=ROOT, capture_output=True)
        subprocess.run(["git", "commit", "-qm", f"Tactiekfabriek {gid}: shortlist vastgelegd vóór toets op ongeziene data"],
                       cwd=ROOT, capture_output=True)
    print(f"shortlist {len(short)} vastgelegd: {gf.name}", flush=True)

    # 3. één toets op ongeziene data (2015-2024) + zilver
    tel = fabriek_teller()
    tel["getoetst_op_ongeziene_data"] += len(short)
    if short and commit:
        sys.path.insert(0, str(ROOT))
        from research import teller as hoofdteller   # elke regel die ongeziene data ziet telt ook in de hoofdteller
        hoofdteller.register(f"fabriek_{gid}", len(short), time.strftime("%Y-%m-%d"))
    req = required_t(tel["getoetst_op_ongeziene_data"])
    sv = clean_silver(load(silver, end="2024-12-01")) if short else None
    sframes = {}
    results = []
    for s in short:
        rule = s["regel"]
        fr = frames[rule["tf"]]
        res = scan(s["_sig"], fr.fwd[(rule["hold"], rule["side"])], rule["hold"], fr.seg_end)
        val, test, kluis = stat(res[2]), stat(res[3]), stat(res[4])
        samen = pooled(res[2:4])
        if rule["tf"] not in sframes:
            sframes[rule["tf"]] = Frame(sv, TFS[rule["tf"]], costs=False)
        sf = sframes[rule["tf"]]
        conds = [dict(c) for c in rule["conds"]]   # zelfde drempels (in ATR/sd-eenheden, overdraagbaar)
        sres = scan(sf.mask(conds), sf.fwd[(rule["hold"], rule["side"])], rule["hold"], sf.seg_end)
        zil = pooled(sres[:4])
        ok = bool(val.get("t", 0) >= 1.65 and test.get("t", 0) >= 1.65 and samen.get("t", 0) >= req
                  and zil.get("gem_pct", -1) > 0)
        results.append({**{k: v for k, v in s.items() if k != "_sig"}, "validatie": val, "test": test,
                        "val_test_samen": samen, "zilver_bruto": zil,
                        "kluis_2025_26_info": kluis if ok else "pas zichtbaar bij slagen", "geslaagd": ok})
    tel["generaties"].append({"generatie": gid, "getoetst": len(short), "vereiste_t_samen": round(req, 2),
                              "kandidaten": sum(r["geslaagd"] for r in results)})
    TELLER.write_text(json.dumps(tel, indent=1))
    out = {**pre, "vereiste_t_val_test_samen": round(req, 2), "resultaten": results,
           "kandidaten": [r for r in results if r["geslaagd"]], "duur_s": round(time.time() - t0)}
    out.pop("shortlist", None)
    (out_dir / f"generatie_{gid}_uitslag.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    (ROOT / "research" / "data" / "fabriek_laatste.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("goud")
    ap.add_argument("zilver")
    ap.add_argument("--regels", type=int, default=6000)
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args(argv)
    out = run(a.goud, a.zilver, a.regels, a.seed)
    print(f"\nGetest: {out['regels_getest_op_ontwikkeling']} regels; door ontwikkeling (t ≥ 2,58, beide helften +): "
          f"{out['door_ontwikkeling']}; op ongeziene data getoetst: {len(out['resultaten'])}; "
          f"drempel samen t ≥ {out['vereiste_t_val_test_samen']}")
    for r in out["resultaten"]:
        print(f"{'KANDIDAAT ' if r['geslaagd'] else ''}{r['beschrijving']}\n   ontw t {r['ontwikkeling_t']:.2f} | "
              f"val {r['validatie'].get('gem_pct')}% t {r['validatie'].get('t')} | test {r['test'].get('gem_pct')}% "
              f"t {r['test'].get('t')} | samen t {r['val_test_samen'].get('t')} | zilver {r['zilver_bruto'].get('gem_pct')}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
