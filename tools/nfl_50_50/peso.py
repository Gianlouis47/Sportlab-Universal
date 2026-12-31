import pandas as pd,numpy as np
from scipy.stats import norm
o=pd.read_pickle('/tmp/nfl/o.pkl'); q=o[o.own.notna()&o.sp.notna()&o.tl.notna()&(o.hs!=o.as_)]; w=(q.hs>q.as_).values; rg=np.random.default_rng(7); M=(q.hs-q.as_).values; T=(q.hs+q.as_).values
def L(k,own='om',ot='ot',y=slice(None)):
    m=k*q.sp.values+(1-k)*q[own].values; t=k*q.tl.values+(1-k)*q[ot].values; p=norm.cdf(m/12.6); return -np.log(np.where(w,p,1-p)),abs(M-m),abs(T-t)
b=L(0)
for k in(0,.5,.7,.8,.9,1):
    a=L(k); per=[a[0][(q.season==y).values].mean()<b[0][(q.season==y).values].mean() for y in q.season.unique()]
    c=[100*(rg.choice(b[i]-a[i],(2000,len(M))).mean(1)>0).mean() for i in range(3)]
    print('casa %d%%'%(100*k),len(M),'sorpresa %.4f margen %.3f total %.3f'%tuple(x.mean() for x in a),'temporadas mejores %d/%d'%(sum(per),len(per)),'confianza %.1f %.1f %.1f'%tuple(c),'2026: %.4f'%a[0][(q.season==2026).values].mean())
print('--- modelo de ella en la mezcla')
for k in(.7,.8,.9): a=L(k,'em','et'); print('casa %d%%'%(100*k),'%.4f %.3f %.3f'%tuple(x.mean() for x in a))
