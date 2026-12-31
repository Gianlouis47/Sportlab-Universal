import pandas as pd,numpy as np
o=pd.read_pickle('/tmp/nfl/o.pkl'); o=o[(o.hs!=o.as_)&o.mk.notna()]; o['w']=(o.hs>o.as_).astype(int); rg=np.random.default_rng(7)
ll=lambda p,w:-np.log(np.where(w==1,p,1-p)); q=o[o.own.notna()]
def boot(d): d=np.asarray(d); z=rg.choice(d,(2000,len(d))).mean(1); return '%.4f [%.4f, %.4f] confianza %.1f%%'%(d.mean(),*np.percentile(z,[2.5,97.5]),100*(z>0).mean())
def line(n,q): print(n,len(q),' | '.join('%s %.4f / %.1f%%'%(k,ll(q[c],q.w).mean(),100*((q[c]>.5)==q.w).mean()) for k,c in(('nuestro','own'),('elo','pe'),('logistica','log'),('arboles','arb'),('ella 50/50','ella'),('casa','mk')) if q[c].notna().all()))
line('todos',o); line('con 5+ juegos',q)
for y in sorted(q.season.unique()): line(y,q[q.season==y])
print('ella vs nuestro',boot((ll(q.own,q.w)-ll(q.ella,q.w)))); print('casa vs ella',boot((ll(q.ella,q.w)-ll(q.mk,q.w))))
for k in(.1,.2,.3): print('casa+%d%% ella vs casa'%(100*k),boot((ll(o.mk,o.w)-ll((1-k)*o.mk+k*o.ella,o.w))), '| nuestro',boot((ll(q.mk,q.w)-ll((1-k)*q.mk+k*q.own,q.w))))
for t in(.05,.08,.12):
    x=o[(o.ella-o.mk).abs()>=t]; h=x.ella>x.mk; win=(h==(x.w==1)); pr=np.where(h,x.mk,1-x.mk); od=np.where(h,x.mlh,x.mla); pay=np.where(win,np.where(od>0,od/100,100/-od),-1); print('se aparta %d+'%(100*t),len(x),'gana %.1f casa decia %.1f ganancia %.1f%%'%(100*win.mean(),100*pr.mean(),100*pay.mean()))
x=q; print('margen error: nuestro %.2f ella %.2f casa %.2f'%tuple((x.hs-x.as_-x[c]).abs().mean() for c in('om','em','sp'))); print('total error: nuestro %.2f ella %.2f casa %.2f'%tuple((x.hs+x.as_-x[c]).abs().mean() for c in('ot','et','tl')))
z=pd.read_pickle('/tmp/nfl/o.pkl'); print(z[z.id.isin(['2026_15_SF_LAC','2026_16_HOU_PHI','2026_16_SF_KC'])][['id','hs','as_','ella','own','mk','em','et','sp','tl']].round(3).to_string())
for lo in(.5,.6,.7,.8):
    p=np.maximum(o.ella,1-o.ella); k=(o.ella>.5)==(o.w==1); s=(p>=lo)&(p<lo+.1); print('dice %.0f-%.0f'%(100*lo,100*lo+10),s.sum(),'%.1f ocurre %.1f'%(100*p[s].mean(),100*k[s].mean()))
