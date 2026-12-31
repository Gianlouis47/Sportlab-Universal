import pandas as pd,numpy as np
from collections import defaultdict
d=pd.concat([pd.read_csv(f'/tmp/nfl/player{y}.csv',low_memory=False) for y in range(2019,2027)])
def test(op,yd,pos,mn,PR):
    H=defaultdict(list); out=[]
    for r in d[d.position.isin(pos)].sort_values(['season','week'])[['player_id','season','week',op,yd]].itertuples(index=False):
        h=H[r[0]]; o,y=r[3] if r[3]==r[3] else 0,r[4] if r[4]==r[4] else 0
        if len(h)>=6 and r[1]>=2021:
            w=np.array([.86**k for k in range(len(h))][::-1]); O,Yd=np.array([x[0] for x in h]),np.array([x[1] for x in h]); eo=(w*O).sum()/w.sum()
            if eo>=mn:
                s=np.array([.97**k for k in range(len(h))][::-1]); rate=((s*Yd).sum()+PR*40)/((s*O).sum()+40)
                out.append((y,Yd[-5:].mean(),(w*Yd).sum()/w.sum(),eo*rate,o,O[-5:].mean(),eo))
        h.append((o,y)); del h[:-34]
    o=np.array(out); e=lambda i:abs(o[:,0]-o[:,i]).mean(); rg=np.random.default_rng(7); z=abs(o[:,0]-o[:,2])-abs(o[:,0]-o[:,3])
    c=lambda a,b:np.corrcoef(o[:,a],o[:,b])[0,1]
    print(op,len(o),'error en yardas: ultimos 5 %.2f | promedio pesado %.2f | oportunidad x rendimiento %.2f'%(e(1),e(2),e(3)),'confianza %.1f'%(100*(rg.choice(z,(1000,len(z))).mean(1)>0).mean()),'| que tan repetible: oportunidad %.2f yardas %.2f'%(c(4,6),c(0,2)))
test('targets','receiving_yards',['WR','TE'],4,7.8); test('carries','rushing_yards',['RB'],8,4.3)
