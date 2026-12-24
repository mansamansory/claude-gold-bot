"""Ronde 40 WEEKTREND_V1 (prereg: prereg_ronde40_weektrend.md)."""
import ctypes, json, os, sys
import numpy as np, pandas as pd
from statistics import NormalDist
L=ctypes.CDLL(os.path.join(os.path.dirname(os.path.abspath(__file__)),'sim.so'))
D=ctypes.POINTER(ctypes.c_double)
def load(p):
    q=p+'.h1.pkl'
    if os.path.exists(q): return pd.read_pickle(q)
    d=pd.read_csv(p,skiprows=1,header=None,usecols=[1,2,3,4,5,6],names=['T','d','t','o','h','l','c','v'],dtype={'d':'int64','t':'int64'})
    u=pd.to_datetime(d.d*1000000+d.t,format='%Y%m%d%H%M%S',utc=True)
    d.index=pd.DatetimeIndex(u).tz_convert('America/New_York').tz_localize(None)+pd.Timedelta(hours=7)
    if 'XAG' in p:
        m=d.c.rolling(61,center=True,min_periods=1).median(); d=d[(d[['o','h','l','c']].div(m,axis=0)-1).abs().max(axis=1)<.2]
    b=d.sort_index(kind='stable').resample('1h').agg({'o':'first','h':'max','l':'min','c':'last'}).dropna()
    b=b[b.index.dayofweek<5]; b.to_pickle(q); return b
AG={'o':'first','h':'max','l':'min','c':'last'}
def prep(b):
    x={}
    d1=b.resample('1D').agg(AG).dropna(); pc=d1.c.shift()
    atr=pd.concat([d1.h-d1.l,(d1.h-pc).abs(),(d1.l-pc).abs()],axis=1).max(axis=1).rolling(14).mean()
    e20,e50=d1.c.ewm(span=20,adjust=False).mean(),d1.c.ewm(span=50,adjust=False).mean()
    wk=b.resample('W-SUN',label='left',closed='right').agg(AG)  # placeholder, vervangen
    monday=b.index.normalize()-pd.to_timedelta(b.index.dayofweek,unit='D')
    w1=b.groupby(monday).agg(AG); we=w1.c.ewm(span=20,adjust=False).mean()
    wt=np.sign(w1.c-we).shift(1); ph,pl=w1.h.shift(1),w1.l.shift(1)      # alleen vorige, afgesloten week
    day=b.index.normalize()
    ed=np.sign(e20-e50).shift(1); cd=np.sign(d1.c-e50).shift(1); at=atr.shift(1); ed.iloc[:60]=np.nan   # alleen gisteren
    g=lambda s,k:s.reindex(k).to_numpy()
    x['ema']=np.nan_to_num(g(ed,day)).astype(np.int8)
    t=g(ed,day); x['trend']=np.where((t==g(cd,day))&(t==g(wt,monday)),t,0); x['atr']=g(at,day)
    x['ph'],x['pl']=g(ph,monday),g(pl,monday)
    x['dayi']=np.unique(day,return_inverse=True)[1].astype(np.int32)
    k4=b.index.floor('4h'); x['h4e']=np.r_[k4[1:]!=k4[:-1],True].astype(np.int8)
    h4=b.groupby(k4).agg(AG); em=h4.c.ewm(span=20,adjust=False).mean()
    first=np.searchsorted(b.index.values,h4.index.values); x['h4']=(h4,em.to_numpy(),first)
    x['week']=monday; x['o'],x['h'],x['l'],x['c']=[np.ascontiguousarray(b[k].to_numpy(float)) for k in 'ohlc']
    x['idx']=b.index; x['dow']=b.index.dayofweek.to_numpy(); x['n']=len(b); return x
COST=.32/3650; SW={1:-.766/3650,-1:.251/3650}
def trade(x,i,s,mode):
    R=x['atr'][i]; px=ctypes.c_double()
    P=lambda a,t:a.ctypes.data_as(ctypes.POINTER(t))
    k=L.sim(x['n'],P(x['o'],ctypes.c_double),P(x['h'],ctypes.c_double),P(x['l'],ctypes.c_double),P(x['c'],ctypes.c_double),
      P(x['dayi'],ctypes.c_int),P(x['ema'],ctypes.c_byte),P(x['h4e'],ctypes.c_byte),int(i),s,ctypes.c_double(R),mode,ctypes.byref(px))
    if k<0: return None
    e=x['o'][i]; a,z=x['idx'][i].normalize(),x['idx'][k].normalize(); nn=(z-a).days
    wd=a.dayofweek; w=sum((wd+q)%7==2 for q in range(nn)); we=sum((wd+q)%7>4 for q in range(nn))
    nights=nn-we+2*w                                   # 5 nachten per week, woensdag 3x = 7
    bruto=s*(px.value-e)/R; kost=COST*e/R; swap=SW[s]*e*nights/R
    return (x['idx'][i],k,bruto-kost+swap,bruto-kost,x['week'][i],R/e,(z-a).days)
def signals(x,kind,s):
    h4,em,first=x['h4']; o,h,l,c=(h4[k].to_numpy() for k in 'ohlc'); out=[]
    hr=h4.index.hour.to_numpy()
    for j in range(300,len(c)-1):
        i=first[j+1]
        if x['trend'][i]!=s or x['dow'][i]==4 or not np.isfinite(x['atr'][i]): continue
        if kind=='TERUGVAL': ok=(s>0 and l[j]<=em[j]<c[j] and c[j]>o[j]) or (s<0 and h[j]>=em[j]>c[j] and c[j]<o[j])
        elif kind=='VERDEELD': ok=h4.index[j+1].hour==8
        else: ok=c[j]>x['ph'][first[j]] if s>0 else c[j]<x['pl'][first[j]]
        if ok: out.append(i)
    return out
def run(x,kind,s,mode):
    T=[];open_=[];ld=-1;wk=None;nw=0
    for i in signals(x,kind,s):
        if x['week'][i]!=wk: wk,nw=x['week'][i],0
        open_=[k for k in open_ if k>=i]
        if x['dayi'][i]==ld or nw>=4 or len(open_)>=4: continue
        t=trade(x,i,s,mode)
        if t is None: continue
        T.append(t);open_.append(t[1]);ld=x['dayi'][i];nw+=1
    return T
pf=lambda r:round(float(r[r>0].sum()/-r[r<0].sum()),2) if (r<0).any() else None
def st(T,a,z,col=2):
    U=[t for t in T if pd.Timestamp(a)<=t[0]<pd.Timestamp(z)]
    if len(U)<5: return {'n':len(U)}
    r=np.array([t[col] for t in U]); w=pd.Series(r).groupby([t[4] for t in U]).sum()
    return {'n':len(r),'gemR':round(r.mean(),3),'pf':pf(r),'t':round(float(w.mean()/w.std()*len(w)**.5),2),'win%':round(100*(r>0).mean()),'dagen':round(np.mean([t[6] for t in U]),1)}
P={'ontw':('2003','2015'),'val':('2015','2020'),'test':('2020','2024-12'),'kluis':('2024-12','2027'),'tm2020':('2003','2021'),'v2021':('2021','2027'),'alles':('2003','2027')}
def main():
    au,ag=prep(load('/home/claude/d/au/XAUUSD.txt')),prep(load('/home/claude/d/ag/XAGUSD.txt'))
    N=464+12; req=max(2.58,NormalDist().inv_cdf(1-.025/N)); res={'vereiste_t':round(req,2)}; keep={}
    rng=np.random.default_rng(40); yr=au['idx'].year.to_numpy()
    f4=au['h4'][2]; f4=f4[(au['dow'][f4]<4)&np.isfinite(au['atr'][f4])&(f4>1500)&(f4<au['n']-600)]
    for s in (1,-1):
      for kind in ('TERUGVAL','VERDEELD','UITBRAAK'):
        for mode in (0,1):
            nm=f"{'KOOP' if s>0 else 'VERKOOP'}_{kind}_{'TREND' if mode else 'WEEK'}"
            T=run(au,kind,s,mode); keep[nm]=T; q={k:st(T,*v) for k,v in P.items()}
            q['zonder_swap']=st(T,'2003','2027',3); q['zilver']=st(run(ag,kind,s,mode),'2003','2027')
            cnt=pd.Series([t[0].year for t in T]).value_counts(); m=np.mean([t[2] for t in T]); S=[]
            pool={y:f4[yr[f4]==y] for y in cnt.index}
            cache={}
            for _ in range(200):
                v=[]
                for y,k in cnt.items():
                    for i in rng.choice(pool[y],size=min(k,len(pool[y])),replace=False):
                        if i not in cache: 
                            tt=trade(au,i,s,mode); cache[i]=tt[2] if tt else 0.
                        v.append(cache[i])
                S.append(np.mean(v))
            q['willekeurig']=round(float(np.mean(S)),3); q['beter_dan_willek%']=round(100*float(np.mean(np.array(S)<m)),1)
            q['PF_regel']=(q['tm2020'].get('pf') or 0)>=1.3 and (q['v2021'].get('pf') or 0)>=1.3
            t3=[q[k].get('t',0) for k in('ontw','val','test')]
            q['routeA']=t3[0]>=req; q['routeB']=t3[0]>=2.58 and t3[1]>=1.65 and t3[2]>=1.65
            r=pd.Series([t[2] for t in T],index=[au['idx'][t[1]] for t in T]).sort_index(); eq=r.cumsum()
            q['maxDD_R']=round(float((eq.cummax()-eq).max()),1); q['totR']=round(float(r.sum()),1)
            q['per_jaar']={str(y):round(float(v),1) for y,v in r.groupby(r.index.year).sum().items()}
            res[nm]=q
            print(nm,{k:q[k] for k in P},'\n   ',{k:q[k] for k in('zonder_swap','zilver','willekeurig','beter_dan_willek%','PF_regel','routeA','routeB','maxDD_R','totR')},flush=True)
    i=au['n']-1; print('laatste',au['idx'][i],'ATR',au['atr'][i],'koers',au['c'][i],'trend',au['trend'][i],'req',res['vereiste_t'])
    json.dump(res,open('ronde40_uitslag.json','w'),indent=1,default=str); pd.to_pickle(keep,'trades.pkl')
if __name__=='__main__': main()
