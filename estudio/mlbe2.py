import pickle,math,numpy as np,pandas as pd
from sklearn.linear_model import Ridge,LogisticRegression,PoissonRegressor
from sklearn.ensemble import HistGradientBoostingRegressor,HistGradientBoostingClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
X=pickle.load(open('/tmp/probe/mlbX2.pkl','rb')); X['m']=X.hr-X.ar; X['t']=X.hr+X.ar; X['w']=(X.m>0)*1
n=lambda o:float(str(o).replace('+','')) if o not in(None,'') and str(o).replace('+','').replace('-','').replace('.','').isdigit() else None
imp=lambda o:-o/(100-o) if o<0 else 100/(100+o)
def fair(a,b):
    a,b=n(a),n(b); return imp(a)/(imp(a)+imp(b)) if a and b and abs(a)>=100 and abs(b)>=100 and 1.01<imp(a)+imp(b)<1.12 else np.nan
X['hc']=[fair(q[8],q[9]) if q else np.nan for q in X.q]; X['ho']=[fair(q[14],q[15]) if q and q[14] else np.nan for q in X.q]
X['tl']=[q[10] if q else np.nan for q in X.q]; X['po']=[fair(q[11],q[12]) if q else np.nan for q in X.q]
D=pd.DataFrame({'dbatR':X.x_hbatR-X.x_abatR,'dbat':X.x_hbat-X.x_abat,'dsp':X.x_asp-X.x_hsp,'dspr':X.x_aspr-X.x_hspr,'dspk':X.x_hspk-X.x_aspk,'dout':X.x_hout-X.x_aout,'dpen':X.x_apen-X.x_hpen,'dpenr':X.x_apenr-X.x_hpenr,'dtir':X.x_atir-X.x_htir,'drd':(X.x_hrf-X.x_hra)-(X.x_arf-X.x_ara),'elo':X.x_elo,'dk':X.x_abk-X.x_hbk})
Ts=pd.DataFrame({'bat':X.x_hbat+X.x_abat,'sp':X.x_asp+X.x_hsp,'spr':X.x_aspr+X.x_hspr,'spk':X.x_hspk+X.x_aspk,'out':X.x_hout+X.x_aout,'pen':X.x_apen+X.x_hpen,'penr':X.x_apenr+X.x_hpenr,'tir':X.x_atir+X.x_htir,'rf':X.x_hrf+X.x_arf,'ra':X.x_hra+X.x_ara,'park':X.x_park,'ump':X.x_ump,'temp':X.x_temp,'noche':X.x_noche*1.,'lg':X.x_lg,'bk':X.x_hbk+X.x_abk})
Y=X.y.values; ys=(2023,2024,2025,2026); rng=np.random.default_rng(5)
lin=lambda C:make_pipeline(SimpleImputer(),StandardScaler(),LogisticRegression(C=C)); rid=lambda a:make_pipeline(SimpleImputer(),StandardScaler(),Ridge(alpha=a))
gbc=lambda:HistGradientBoostingClassifier(max_iter=120,max_leaf_nodes=7,min_samples_leaf=100,learning_rate=.03,l2_regularization=15,early_stopping=False,random_state=1); gbr=lambda:HistGradientBoostingRegressor(max_iter=120,max_leaf_nodes=7,min_samples_leaf=100,learning_rate=.03,l2_regularization=15,early_stopping=False,random_state=1)
def wf(mk,F,t,proba):
    q=np.full(len(X),np.nan)
    for y in ys:
        a,b=Y<y,Y==y; k=mk().fit(F[a],t[a]); q[b]=k.predict_proba(F[b])[:,1] if proba else k.predict(F[b])
    return q
w=X.w.values; ok=Y>=2023; ll=lambda p:np.where(w==1,-np.log(p),-np.log(1-p))

hc=X.hc.values;ho=X.ho.values
real=[c for c in D if c not in('dbat',)]; prev=[c for c in D if c!='dbatR']; sinal=[c for c in D if c not in('dbat','dbatR','dk')]
P={'alineacion real':wf(lambda:lin(.01),D[real],w,1),'alineacion previa':wf(lambda:lin(.01),D[prev],w,1),'sin alineacion':wf(lambda:lin(.01),D[sinal],w,1)}
zo=ok&~np.isnan(ho)&~np.isnan(hc)
fam=((X.x_hdsc<=7)&(X.x_hdsc>=4)&(X.x_adsc<=7)&(X.x_adsc>=4)&(X.x_hout>=14)&(X.x_aout>=14)).values
mov=np.abs(np.nan_to_num(hc)-np.nan_to_num(ho))
print('apertura',ll(ho)[zo].mean().round(4),'cierre',ll(hc)[zo].mean().round(4),'movimiento medio',mov[zo].mean().round(4),np.quantile(mov[zo],[.5,.9,.99]).round(3),'normales',(zo&fam).sum())
def roi(p,oi,mask,th):
    u=[];cl=[]
    for i in np.where(mask)[0]:
        q=X.q[i]; oh,oa=n(q[oi]),n(q[oi+1]); ch,ca=n(q[8]),n(q[9])
        if not oh or not oa: continue
        for pr,o,wn,cf in((p[i],oh,w[i]==1,hc[i]),(1-p[i],oa,w[i]==0,1-hc[i])):
            dd=1+(100/-o if o<0 else o/100)
            if pr*dd-1>th: u.append(dd*wn-1); cl.append(cf*dd-1)
    return 'n %d roi %+.1f +-%.1f valor contra cierre %+.1f%%'%(len(u),100*np.mean(u),196*np.std(u)/len(u)**.5,100*np.mean(cl))
for k,p in P.items():
    d=(ll(ho)-ll(.5*p+.5*ho))[zo]; print(k,ll(p)[zo].mean().round(4),'mitad con apertura',ll(.5*p+.5*ho)[zo].mean().round(4),'conf %.1f%%'%(100*np.mean([rng.choice(d,len(d)).sum()>0 for _ in range(2000)])))
    for nm,mk in(('todos',zo),('abridor normal',zo&fam),('mov<5 pts',zo&fam&(mov<.05)),('2024',zo&fam&(Y==2024)),('2025',zo&fam&(Y==2025)),('2026',zo&fam&(Y==2026))): print('   ',nm,'th3',roi(p,14,mk,.03),'| th6',roi(p,14,mk,.06))
    print('    al cierre normal th3',roi(p,8,zo&fam,.03))
# control: el lado contrario y al azar
print('favorito siempre apertura',roi(np.where(ho>.5,.99,.01),14,zo&fam,0)); print('no favorito',roi(np.where(ho>.5,.01,.99),14,zo&fam,0))
pickle.dump(P,open('/tmp/probe/mlbP2.pkl','wb'))
