"""Analyze completed research folds; no refit, no return-dependent ranking."""
import argparse, json
from pathlib import Path
import lightgbm as lgb
import numpy as np
import pandas as pd
from research_runner import BASE, CHAN, COST, LABEL_GAP, atomic, field, rank_rows, replay, valid

def main(run, provider):
    p=pd.read_parquet(run/"panel.parquet")
    with np.load(run/"quotes.npz",allow_pickle=False) as z:
        o,c,idx,dates,codes=(z[k] for k in ("open","close","index","dates","codes"))
    market_open=field(provider,'sh000300tr','open',len(dates))
    cols={s:i for i,s in enumerate(codes)}
    out={}
    for f in sorted(run.glob("fold_*.json")):
        prior=json.loads(f.read_text())
        year=prior["year"]
        lo,hi=np.searchsorted(dates,[prior["first"],prior["last"]])
        v=p.loc[p.t.between(lo,hi)].copy()
        for model, features in (("base",BASE),("chan",BASE+CHAN)):
            v[model]=lgb.Booster(model_file=str(run/f"{year}_{model}.txt")).predict(v[list(features)],num_threads=6)
        d1,d2=[{t:rank_rows(g,cols,name,c,t) for t,g in v.groupby("t",sort=True)} for name in ("base","chan")]
        matched=[]
        for t in d1:
            if t+LABEL_GAP>hi or min(len(d1[t]),len(d2[t]))<5: continue
            jj=[[cols[s] for s in d[t][:5]] for d in (d1,d2)]
            aa,bb=o[t+1,jj],o[t+LABEL_GAP,jj]
            ba,be=market_open[t+1],market_open[t+LABEL_GAP]
            if np.all(valid(aa)&valid(bb)) and valid(ba) and valid(be):
                matched.append([*np.mean(bb/aa-1,axis=1),be/ba-1])
        assert matched
        ar=np.asarray(matched)
        record=dict(shared_top5_days=len(matched),base_gross_excess=float(np.mean(ar[:,0]-ar[:,2])),
            chan_gross_excess=float(np.mean(ar[:,1]-ar[:,2])),
            chan_minus_base=float(np.mean(ar[:,1]-ar[:,0])),replay={})
        for name,ranks in (("base",d1),("chan",d2)):
            for rule,policy in ((0,"dynamic"),(3,"fixed3"),(5,"fixed5")):
                tag=f"{name}_{policy}"
                net=replay(ranks,o,c,idx,COST,rule,cols,lo,hi)
                if abs(net["net_quote_return"]-prior["replay"][tag]["net_quote_return"])>1e-10:
                    raise ValueError(f"Reproduction mismatch for {year} {tag}")
                zero=replay(ranks,o,c,idx,(0.,0.),rule,cols,lo,hi)
                record["replay"][tag]=dict(zero_cost_excess=zero["excess"], costed_excess=net["excess"],
                    fee_drag=zero["net_quote_return"]-net["net_quote_return"],
                    same_trade_count=zero["quote_trades"]==net["quote_trades"])
        out[str(year)]=record
    if len(out)!=6: raise ValueError("Expected all 6 fold receipts")
    atomic(run/"attribution_aligned.json",json.dumps(out,indent=2,allow_nan=False))
    print("Reproduced all 36 costed replay cells.")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("run",type=Path)
    p.add_argument("--provider",type=Path,required=True)
    args=p.parse_args()
    main(args.run,args.provider)
