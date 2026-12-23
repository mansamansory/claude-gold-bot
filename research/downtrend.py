"""Beschrijvend vervolg op ronde 40: WEEKTREND_V1 (ongewijzigd) in dalende markten. Geen nieuwe regels, telt niet als hypothese.
Daling = zigzag op dagslot: top -> bodem van minstens 15%, pas gedraaid na +15% (dus achteraf bepaald)."""
import json,numpy as np,pandas as pd,ronde40_weektrend as r
b=r.load('/home/claude/d/au/XAUUSD.txt'); x=r.prep(b); K=pd.read_pickle('trades.pkl')
d=b.c.resample('1D').last().dropna()
def legs(d,p):
    out=[];up=True;ext=d.iloc[0];et=d.index[0];top=None
    for t,v in d.items():
        if up:
            if v>ext: ext,et=v,t
            elif v<=ext*(1-p): top=(et,ext);up=False;ext,et=v,t
        else:
            if v<ext: ext,et=v,t
            elif v>=ext*(1+p): out.append((top[0],et,top[1],ext));up=True;ext,et=v,t
    if not up: out.append((top[0],et,top[1],ext))
    return out
F=legs(d,.15); __name__=='__main__' and print([(a.date(),z.date(),round(p),round(q),round((q/p-1)*100)) for a,z,p,q in F])
inn=lambda t:any(a<t<=z for a,z,_,_ in F)
def main():
    def s(T):
        if len(T)<5:return dict(n=len(T),R=round(sum(t[2] for t in T),1))
        v=np.array([t[2] for t in T]);w=pd.Series(v).groupby([t[4] for t in T]).sum()
        return dict(n=len(v),win=round(100*(v>0).mean()),gem=round(float(v.mean()),3),pf=r.pf(v),R=round(float(v.sum()),1),t=round(float(w.mean()/w.std()*len(w)**.5),2),zswap=r.pf(np.array([t[3] for t in T])))
    out={}
    for n,T in K.items():
        A=[t for t in T if inn(t[0])];B=[t for t in T if not inn(t[0])]
        out[n]={'in_daling':s(A),'buiten_daling':s(B),'per_daling':{str(a.date()):s([t for t in T if a<t[0]<=z]) for a,z,_,_ in F}}
        print(n,'IN',s(A),'BUITEN',s(B)); print('    ',{k:(v['n'],v.get('pf'),v['R']) for k,v in out[n]['per_daling'].items()})
    f=x['h4'][2];f=f[(x['dow'][f]<4)&np.isfinite(x['atr'][f])&(f>1500)&(f<x['n']-600)]
    hr=b.index.hour.to_numpy()
    f=f[hr[f]==8]
    for lab,m in {'model ziet NEER':x['trend'][f]==-1,'model ziet OP':x['trend'][f]==1,'geen trend':x['trend'][f]==0}.items():
        print(lab,m.sum(),{(k,mo):s([t for t in(r.trade(x,i,k,mo) for i in f[m]) if t]) for k in(1,-1) for mo in(0,1)})
    ds=pd.Series(x['trend'],index=b.index).resample('1D').last().dropna()
    q=pd.Series([inn(t) for t in ds.index],index=ds.index)
    print('trendsignaal in daling: NEER',round((ds[q]==-1).mean()*100),'OP',round((ds[q]==1).mean()*100),'| NEER-dagen die in echte daling vielen',round(q[ds==-1].mean()*100))
    for a,z,_,_ in F:
        y=ds[a:]; k=y[y==-1].index[0]; print('top',a.date(),'eerste NEER',k.date(),'koers al',round((d.asof(k)/d[a]-1)*100,1),'% ; hele daling',round((d[z]/d[a]-1)*100))
    print('open trades/last',d.index[-1],d.iloc[-1]);json.dump(out,open('downtrend_uitslag.json','w'),indent=1,default=str)
if __name__=='__main__': main()
