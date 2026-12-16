import sys, numpy as np, pandas as pd, json
COST_F = 0.32/3650
def load(path):
    d = pd.read_csv(path, usecols=[0,1,2,3,4])
    d.columns = ["t","o","h","l","c"]
    d["t"] = pd.to_datetime(d["t"], utc=True)
    return d.sort_values("t").drop_duplicates("t").reset_index(drop=True)
def prep(d):
    t = d["t"].values.astype("datetime64[m]").astype(np.int64)  # minutes
    o,h,l,c = (d[k].values for k in "ohlc")
    b = t//5
    g = pd.DataFrame({"b":b,"h":h,"l":l,"c":c}).groupby("b").agg(h=("h","max"),l=("l","min"),c=("c","last"))
    pc = g["c"].shift(1)
    tr = np.maximum(g["h"]-g["l"], np.maximum((g["h"]-pc).abs(), (g["l"]-pc).abs()))
    atr = tr.rolling(14).mean().shift(1)          # alleen afgeronde M5-candles vóór de huidige
    atr_b = pd.Series(atr.values, index=g.index).reindex(b).values
    dc = np.r_[np.nan, np.diff(c)]
    ok = np.r_[False, np.diff(t)==1]
    k1 = np.where(ok, dc/(atr_b*np.sqrt(0.2)), np.nan)
    return t,o,h,l,c,k1
def run(t,o,h,l,c,sig,side,stop=0.003,dx=1.0,maxm=30):
    idx = np.flatnonzero(sig[:-1])+1      # instap op open van volgende candle
    n=len(t); res=[]; times=[]; i_ok=0
    j=0
    while True:
        k = np.searchsorted(idx, i_ok)
        if k>=len(idx): break
        e = idx[k]
        if t[e]-t[e-1]!=1: i_ok=e+1; continue
        px=o[e]; sd=px*stop; sl=px+sd if side<0 else px-sd; tp=px-sd*dx if side<0 else px+sd*dx
        end=np.searchsorted(t, t[e]+maxm, "left")-1
        end=max(end,e)
        hh=h[e:end+1]; ll=l[e:end+1]
        if side<0:
            hs=np.flatnonzero(hh>=sl); ht=np.flatnonzero(ll<=tp)
        else:
            hs=np.flatnonzero(ll<=sl); ht=np.flatnonzero(hh>=tp)
        fs=hs[0] if len(hs) else 10**9; ft=ht[0] if len(ht) else 10**9
        if fs<=ft and fs<10**9: ex=sl; xi=e+fs
        elif ft<10**9: ex=tp; xi=e+ft
        else: ex=c[end]; xi=end
        pnl=(ex-px)*side - COST_F*px
        res.append(pnl/sd); times.append(t[e]); i_ok=xi+1
    return np.array(res), np.array(times)
def summ(r):
    if len(r)<2: return {"n":len(r)}
    m=r.mean(); s=r.std(ddof=1); return {"n":int(len(r)),"gem":round(float(m),4),"t":round(float(m/s*np.sqrt(len(r))),2),"win":round(float((r>0).mean()),3)}
def split(r,tm):
    yr = (tm.astype("datetime64[m]").astype("datetime64[Y]").astype(int)+1970)
    out={}
    for nm,(a,b) in {"dev":(2003,2014),"val":(2015,2019),"test":(2020,2024)}.items():
        out[nm]=summ(r[(yr>=a)&(yr<=b)])
    return out
if __name__=="__main__":
    res={}
    for asset,path in (("XAU","/home/claude/data_in/ft_XAUUSD_M1.csv"),("XAG","/home/claude/data_in/ft_XAGUSD_M1.csv")):
        t,o,h,l,c,k1=prep(load(path)); print(asset,len(t),flush=True)
        valid=~np.isnan(k1)
        for nm,sig,side in (("speler51",valid&(k1<-0.1),-1),("altijd_sell",valid,-1),("spiegel_buy",valid&(k1>0.1),1)):
            if asset=="XAG" and nm!="speler51": continue
            r,tm=run(t,o,h,l,c,sig,side); res[f"{asset}_{nm}"]=split(r,tm); print(asset,nm,res[f"{asset}_{nm}"],flush=True)
    json.dump(res,open("/home/claude/r26/uitslag.json","w"),indent=1)
