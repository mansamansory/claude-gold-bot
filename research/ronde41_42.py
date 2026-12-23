import ctypes,json,itertools,numpy as np,pandas as pd,ronde40_weektrend as r
from downtrend import F,inn
from statistics import NormalDist
L2=ctypes.CDLL('./k2.so');Dp=lambda a:a.ctypes.data_as(ctypes.POINTER(ctypes.c_double));Ip=lambda a:a.ctypes.data_as(ctypes.POINTER(ctypes.c_int))
G=r.load('/home/claude/d/au/XAUUSD.txt');S=r.load('/home/claude/d/ag/XAGUSD.txt');req=NormalDist().inv_cdf(1-.025/485)
P={'ontw':('2003','2015'),'val':('2015','2020'),'test':('2020','2024-12'),'kluis':('2024-12','2027'),'tm2020':('2003','2021'),'v2021':('2021','2027'),'alles':('2003','2027')}
pf=r.pf
class B:
  def __init__(s,b,tf='4h',path='h1',shift=0):
    k=(b.index-pd.Timedelta(hours=shift)).floor({'4h':'4h','1h':'1h','1D':'1D'}[tf]); g=b.groupby(k).agg(r.AG); s.g=g
    s.p=g if path=='tf' else b; f=np.arange(len(g)) if path=='tf' else np.unique(k,return_inverse=True)[1]
    s.tf=f.astype(np.int32); s.first=np.searchsorted(s.tf,np.arange(len(g)))
    s.o,s.h,s.l=[np.ascontiguousarray(s.p[q].to_numpy(float)) for q in 'ohl']; s.c=np.ascontiguousarray(g.c.to_numpy(float)); s.go=g.o.to_numpy(float)
    pc=np.r_[s.c[0],s.c[:-1]];H,L_=g.h.to_numpy(float),g.l.to_numpy(float); tr=np.maximum(H-L_,np.maximum(abs(H-pc),abs(L_-pc)))
    s.a20=pd.Series(tr).rolling(20).mean().to_numpy();s.a14=pd.Series(tr).rolling(14).mean().to_numpy()
    s.lo=np.ascontiguousarray(pd.Series(L_).rolling(30).min().to_numpy());s.hi=np.ascontiguousarray(pd.Series(H).rolling(30).max().to_numpy())
    s.t=s.p.index; s.day=s.t.normalize()
def one(x,i,d,j,slm,tpm,mb,gap,cost,swap):
    a=x.a14[j]; e=x.o[i]; px=ctypes.c_double()
    k=L2.k2(len(x.o),Dp(x.o),Dp(x.h),Dp(x.l),Ip(x.tf),Dp(x.c),Dp(x.lo if d>0 else x.hi),int(i),d,ctypes.c_double(e-d*slm*a),ctypes.c_double(e+d*tpm*a),mb,gap,ctypes.byref(px))
    if k<0:return None
    da,dz=x.day[i],x.day[k]; nn=(dz-da).days; wd=da.dayofweek
    if swap==39: N=nn+2*sum((wd+q)%7==2 for q in range(nn))
    else: N=sum((wd+q)%7<5 for q in range(nn))+2*sum((wd+q)%7==2 for q in range(nn))
    ret=d*(px.value/e-1)-cost*r.COST+(r.SW[d]*N if swap else 0)
    return (x.t[i],k,ret*e/(slm*a),ret*100,da-pd.Timedelta(days=wd),x.t[k],i)
def go(x,d=1,body=1.75,slm=2.3,tpm=1.6,mb=12,gap=1,cost=1,swap=1,filt=None,late=0,cand=None):
    if cand is None: cand=np.nonzero(d*(x.c-x.go)>body*x.a20)[0]
    T=[];free=-1;ld=None
    for j in cand:
        if j<31 or j+1+late>=len(x.first): continue
        i=x.first[j+1+late]
        if i<=free or x.day[i]==ld or not np.isfinite(x.a14[j]) or (filt is not None and not filt(x.t[i])): continue
        t=one(x,i,d,j,slm,tpm,mb,gap,cost,swap)
        if t is None: continue
        T.append(t);ld=x.day[i];free=x.first[x.tf[t[1]]] if False else t[1]
    return T
def st(T):
    if len(T)<8:return dict(n=len(T),R=round(sum(t[2] for t in T),1))
    p=np.array([t[3] for t in T]);R=np.array([t[2] for t in T])
    return dict(n=len(T),win=round(100*(p>0).mean()),pf=pf(p),pfR=pf(R),gemR=round(float(R.mean()),3),R=round(float(R.sum()),1),t=round(float(p.mean()/p.std()*len(p)**.5),2))
per=lambda T,k:[t for t in T if pd.Timestamp(P[k][0])<=t[0]<pd.Timestamp(P[k][1])]
def full(T): return {k:st(per(T,k)) for k in P}
def show(n,T,ag=None):
    q=full(T); print('\n#',n);print('  ',{k:(v['n'],v.get('win'),v.get('pf'),v.get('t'),v['R']) for k,v in q.items()}, 'zilver',ag and st(ag));return q
def main():
    res={'vereiste_t':round(req,2)}
    # ---- ronde 41
    au,ag=r.prep(G),r.prep(S)
    def state(b,x,kind):
        d=b.groupby(b.index.normalize()).agg(r.AG);c=d.c;e=lambda n:c.ewm(span=n,adjust=False).mean();pc=c.shift()
        at=pd.concat([d.h-d.l,(d.h-pc).abs(),(d.l-pc).abs()],axis=1).max(axis=1).rolling(14).mean()
        if kind=='SNEL': s=((c<e(20))&(e(10)<e(20))).to_numpy()
        else:
            on=(c<d.l.rolling(20).min().shift()) if kind=='STRUCTUUR' else (c<c.rolling(60).max()-3*at)
            of=(c>d.h.rolling(10).max().shift()) if kind=='STRUCTUUR' else (c>e(20))
            s=[];q=False
            for a,z in zip(on,of): q=(q or a) and not z; s.append(q)
            s=np.array(s)
        return pd.Series(np.where(s,-1,1),index=d.index).shift(1).fillna(1)
    for kind in ('BASIS_R40','SNEL','STRUCTUUR','VANAF_TOP'):
        TT=[]
        for b,x0 in((G,au),(S,ag)):
            x=dict(x0)
            if kind!='BASIS_R40':
                s=state(b,x,kind);v=s.reindex(b.index.normalize()).to_numpy().astype(np.int8);x['trend']=np.where(v<0,-1,0);x['ema']=np.ascontiguousarray(v)
            TT.append(r.run(x,'UITBRAAK',-1,1)); 
            if b is G: X=x
        T,Z=TT; q={k:r.st(T,*v) for k,v in P.items()}; ds=pd.Series(X['trend'],index=G.index).groupby(G.index.normalize()).last();dc=G.groupby(G.index.normalize()).c.last()
        I=pd.Series([inn(t) for t in ds.index],index=ds.index); lag=[]
        for a,z,_,_ in F:
            y=ds[(ds.index>a)&(ds.index<=z)];y=y[y==-1]
            lag.append(round((dc.asof(y.index[0])/dc[a]-1)*100,1) if len(y) else None)
        q.update(zilver=r.st(Z,'2003','2027'),in_daling=round(sum(t[2] for t in T if inn(t[0])),1),buiten=round(sum(t[2] for t in T if not inn(t[0])),1),juist=round(100*I[ds==-1].mean()),dekking=round(100*(ds[I]==-1).mean()),al_gedaald=lag,mediaan=float(np.median([v for v in lag if v is not None])))
        res['r41_'+kind]=q;print('\n#41',kind,{k:(q[k]['n'],q[k].get('pf'),q[k].get('t')) for k in P},'zilver',q['zilver'].get('pf'),'\n  ',{k:q[k] for k in('in_daling','buiten','juist','dekking','mediaan','al_gedaald')})
    # ---- ronde 42
    h4=B(G);h4t=B(G,path='tf');ag4=B(S)
    old=go(h4t,gap=0,swap=39);res['controle_r39']=show('controle ronde 39 (moet n 398, PF 1,51 zijn)',old)
    base=go(h4);res['basis']=show('BASIS draaiende EA',base,go(ag4));res['basis_zilver']=st(go(ag4))
    tr=pd.Series(au['trend'],index=G.index);trz=pd.Series(ag['trend'],index=S.index)
    f=lambda s,fn:(lambda t:fn(s.get(t,0)))
    hy={'VERKOOP':(h4,ag4,dict(d=-1)),'VERKOOP_NEER':(h4,ag4,dict(d=-1,fn=lambda v:v==-1)),'KOOP_OP':(h4,ag4,dict(fn=lambda v:v==1)),'KOOP_NIET_NEER':(h4,ag4,dict(fn=lambda v:v!=-1)),'KOOP_H1':(B(G,'1h'),B(S,'1h'),{}),'KOOP_D1':(B(G,'1D'),B(S,'1D'),{})}
    rng=np.random.default_rng(42)
    def bench(x,T,d,n=300):
        yr=np.array([t.year for t in x.t[x.first]]);js=np.arange(40,len(x.first)-30);py={y:js[yr[js+1]==y] for y in set(t[0].year for t in T)};cnt=pd.Series([t[0].year for t in T]).value_counts();C={};o=[]
        for _ in range(n):
            v=[]
            for y,k in cnt.items():
                for j in rng.choice(py[y],k):
                    if j not in C: t=one(x,x.first[j+1],d,j,2.3,1.6,12,1,1,1);C[j]=t[3] if t else 0.
                    v.append(C[j])
            o.append(np.mean(v))
        return round(float(np.mean(o)),3),round(100*float(np.mean(np.array(o)<np.mean([t[3] for t in T]))),1)
    print('willekeurig basis',bench(h4,base,1));res['basis_willekeurig']=bench(h4,base,1)
    for n,(x,z,kw) in hy.items():
        kw=dict(kw);fn=kw.pop('fn',None);T=go(x,filt=fn and f(tr,fn),**kw);Z=go(z,filt=fn and f(trz,fn),**kw);res[n]=show(n,T,Z);res[n]['zilver']=st(Z);bb=bench(x,T,kw.get('d',1));res[n]['willekeurig']=bb;print('   willekeurig',bb)
    print('\n== fases basis'); 
    fa={'in grote daling':[t for t in base if inn(t[0])],'daarbuiten':[t for t in base if not inn(t[0])],'weektrend OP':[t for t in base if tr[t[0]]==1],'weektrend NEER':[t for t in base if tr[t[0]]==-1],'geen trend':[t for t in base if tr[t[0]]==0]}
    res['fases']={k:st(v) for k,v in fa.items()};[print(k,v) for k,v in res['fases'].items()]
    V=go(h4,d=-1);print('verkoop in daling',st([t for t in V if inn(t[0])]),'buiten',st([t for t in V if not inn(t[0])]));res['verkoop_in']=st([t for t in V if inn(t[0])]);res['verkoop_buiten']=st([t for t in V if not inn(t[0])])
    print('per daling',{str(a.date()):st([t for t in base if a<t[0]<=z]) for a,z,_,_ in F})
    print('\n== stress');sx={}
    for n,(x,kw) in {'kosten x2':(h4,dict(cost=2)),'kosten x3':(h4,dict(cost=3)),'kosten x5':(h4,dict(cost=5)),'zonder swap':(h4,dict(swap=0)),'1 candle later':(h4,dict(late=1)),'schuif 1u':(B(G,shift=1),{}),'schuif 2u':(B(G,shift=2),{}),'schuif 3u':(B(G,shift=3),{}),'doel 1x (alleen tijd/stop/low)':(h4,dict(tpm=99.))}.items():
        q=full(go(x,**kw));sx[n]={k:q[k] for k in('tm2020','v2021','test','alles')};print(n,{k:(v['n'],v['pf'],v['t']) for k,v in sx[n].items()})
    res['stress']=sx
    g=[]
    for bo,sl,tp,mb in itertools.product((1.25,1.5,1.75,2,2.25),(1.5,2,2.3,3),(1.2,1.6,2.4,3.2,5),(6,12,24,0)):
        T=go(h4,body=bo,slm=sl,tpm=tp,mb=mb);q=[st(per(T,k)) for k in('tm2020','v2021','alles','test')];g.append((bo,sl,tp,mb,len(T),q[0]['pf'],q[1]['pf'],q[2]['pf'],q[2]['t'],q[3]['pf']))
    g=pd.DataFrame(g,columns='body stop doel max n pf20 pf21 pf t pftest'.split());g.to_csv('k2_raster.csv',index=False)
    ok=(g.pf20>=1.3)&(g.pf21>=1.3);print('\n== raster',len(g),'winstgevend',(g.pf>1).mean(),'beide>=1.3',ok.mean(),'mediaan',g[['pf20','pf21','pf','pftest']].median().to_dict());print(g[['pf20','pf21','pf','pftest']].describe().loc[['min','max']])
    for k in('body','stop','doel','max'): print(g.assign(ok=ok).groupby(k)[['n','pf20','pf21','pf','pftest','ok']].mean().round(2))
    res['raster']=dict(winst=float((g.pf>1).mean()),beide=float(ok.mean()))
    R=np.array([t[2] for t in base]);e=np.cumsum(R);dd=(np.maximum.accumulate(np.r_[0,e])[1:]-e);k=dd.argmax();top=e[:k+1].argmax()
    print('\n== DD',dd.max(),base[top][5],base[k][5],'per jaar R',R.sum()/23.5,'n/jr',len(R)/23.5,'win',R[R>0].mean(),'verl',R[R<0].mean(),'dagen',np.mean([(t[5]-t[0]).total_seconds()/86400 for t in base]))
    y=pd.Series(R,index=[t[5].year for t in base]).groupby(level=0).sum();print(y.round(1).to_dict(),(y>0).sum())
    run=0;mx=0
    for v in R: run=run+1 if v<0 else 0;mx=max(mx,run)
    a=h4.a14[-2];print('verliesreeks',mx,'ATR14 H4',a,'1R $ bij 0,01',2.3*a,'body-eis nu',1.75*h4.a20[-2],'koers',h4.c[-1]);res['oneR']=2.3*a
    mc=rng.choice(R,(20000,17));c=np.cumsum(mc,1);res['mc']={}
    for risk in(.25,.5,1,2,3):
        eq=c*risk;res['mc'][risk]=dict(kans_min8=round(100*float((eq.min(1)<=-8).mean()),1),kans_plus10=round(100*float((eq.max(1)>=10).mean()),1),mediaan=round(float(np.median(eq[:,-1])),1),kans_verliesjaar=round(100*float((eq[:,-1]<0).mean())),dd_hist=round(float(dd.max()*risk),1))
        print('risico %',risk,res['mc'][risk])
    print('laatste trades',[(str(t[0]),str(t[5]),round(t[2],2)) for t in base[-6:]])
    json.dump(res,open('ronde41_42_uitslag.json','w'),indent=1,default=str)
if __name__=='__main__': main()
