"""Isolated historical research; not canonical Qlib, deployment, or trade execution."""
from pathlib import Path
import argparse, hashlib, json, os
import numpy as np
import pandas as pd

BASE = ("r1", "r5", "r20", "r60", "vol20", "range", "flow", "turn", "size", "excess20", "beta60")
CHAN = ("stroke_dir", "stroke_move", "stroke_age")
VARIANTS = ("base", "chan")
FOLDS = (2021, 2022, 2023, 2024, 2025, 2026)
COST = (.0013, .0023)  # commission/tax assumptions + 10bp each side for slippage
END = "2026-09-30"  # membership snapshot boundary
LABEL_GAP = 6

def valid(x):
    return np.isfinite(x) & (x > 0)

def field(root, symbol, name, n):
    out = np.full(n, np.nan)
    f = root / "features" / symbol / (name + ".day.bin")
    if not f.is_file():
        return out
    v = np.fromfile(f, dtype="<f4")
    if not len(v) or not np.isfinite(v[0]) or v[0] != int(v[0]) or not 0 <= v[0] < n:
        raise ValueError(f"Malformed field header: {symbol}/{name}")
    i = int(v[0])
    k = min(len(v)-1, n-i)
    out[i:i+k] = v[1:k+1]
    return out

def members(root, dates):
    result = {}
    for row in (root / "instruments" / "csi800.txt").read_text().splitlines():
        s, start, end = row.lower().split()
        i, j = dates.searchsorted(start), dates.searchsorted(end, side="right")
        if i < j:
            result.setdefault(s, np.zeros(len(dates), dtype=bool))[i:j] = True
    return result

def features(c, h, low, money, turn, cap, idx):
    s = pd.Series(np.where(valid(c), c, np.nan))
    r = s.pct_change(fill_method=None)
    m = pd.Series(idx).pct_change(fill_method=None)
    return pd.DataFrame(dict(r1=r, r5=s.pct_change(5, fill_method=None),
        r20=s.pct_change(20, fill_method=None), r60=s.pct_change(60, fill_method=None),
        vol20=r.rolling(20, min_periods=15).std(), range=(h-low)/s,
        flow=pd.Series(np.log(np.where(valid(money), money, np.nan))).diff(5),
        turn=np.log(np.where(valid(turn), turn, np.nan)), size=np.log(np.where(valid(cap), cap, np.nan)),
        excess20=s.pct_change(20, fill_method=None)-pd.Series(idx).pct_change(20, fill_method=None),
        beta60=r.rolling(60, min_periods=45).cov(m)/m.rolling(60, min_periods=45).var()))

def stroke(dates, o, h, low, c, Engine, Bar):
    out = np.full((len(dates), 3), np.nan)
    engine, state = None, None
    for i, d in enumerate(dates):
        v = (o[i], h[i], low[i], c[i])
        if not all(valid(x) for x in v) or not low[i] <= min(o[i], c[i]) <= max(o[i], c[i]) <= h[i]:
            engine, state = None, None
            continue
        if engine is None:
            engine = Engine()
        for e in engine.append(Bar(str(d), *map(float, v))):
            if e.kind == "stroke" and e.state == "confirmed":
                a = dict(e.details)
                move = a["end_price"]/a["start_price"] - 1
                state = np.sign(move), move, i
        if state is not None:
            # Decision at close T, execution no earlier than open T+1.
            out[i] = state[0], state[1], i-state[2]
    return out

def open_returns(opens):
    x = pd.Series(opens)
    a, b = x.shift(-1), x.shift(-LABEL_GAP)
    return (b/a-1).where(valid(a)&valid(b)).to_numpy()

def atomic(out, text):
    tmp = out.with_suffix(out.suffix+".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, out)

def train_mask(frame, start, dates):
    cut = dates.searchsorted(start)
    lo = dates.searchsorted(str(int(start[:4])-5)+"-01-01")
    return (frame.t >= lo) & (frame.t + LABEL_GAP < cut) & np.isfinite(frame.y)

def rank_rows(g, cols, score, close, q):
    # Day-T close/score only; deterministic tie-breaking.
    order = g.loc[np.isfinite(g[score])].sort_values([score,"s"], ascending=[False,True])
    return [s for s in order.s if valid(close[q, cols[s]])]

def replay(scores, opens, closes, idx, cost, rule, cols, start, end):
    cash, holdings, marks = 1., {}, {}
    nav, prev_rank, trade_count, blocked, exposure, no_mark_days = [], [], 0, 0, [], 0
    for i in range(start,end+1):
        # If a quote is absent, carry last observed mark; never liquidate at a made-up price.
        for s in holdings:
            q = opens[i,cols[s]]
            if valid(q): marks[s] = q
        if any(not valid(opens[i,cols[s]]) for s in holdings):
            no_mark_days += 1
        if i > start:
            allowed = set(prev_rank[:12])
            for s,(units,entry) in list(holdings.items()):
                sell = s not in allowed if rule == 0 else i-entry >= rule
                if sell and i > entry:
                    q = opens[i,cols[s]]
                    if valid(q):
                        cash += units*q*(1-cost[1])
                        del holdings[s], marks[s]
                        trade_count += 1
                    else:
                        blocked += 1
            old_nav = cash + sum(u*marks[s] for s,(u,_) in holdings.items())
            slots = 5-len(holdings)
            for s in prev_rank[:5]:
                if not slots: break
                if s in holdings: continue
                q = opens[i,cols[s]]
                if not valid(q):
                    blocked += 1
                    continue
                budget = min(cash, old_nav/5)
                if budget <= 1e-12: break
                holdings[s] = (budget / (q*(1+cost[0])), i)
                marks[s] = q
                cash -= budget
                slots -= 1
                trade_count += 1
        # Close NAV: include the final session, never assume we can sell residual positions.
        for s in holdings:
            q = closes[i,cols[s]]
            if valid(q): marks[s] = q
        val = cash + sum(u*marks[s] for s,(u,_) in holdings.items())
        nav.append(val)
        exposure.append((val-cash)/val)
        prev_rank = scores.get(i, ())
    n=np.array(nav)
    benchmark=idx[end]/idx[start]-1 if valid(idx[start]) and valid(idx[end]) else None
    return dict(net_quote_return=float(n[-1]-1), drawdown=float(np.min(n/np.maximum.accumulate(n)-1)),
        csi300tr=float(benchmark) if benchmark is not None else None,
        excess=float(n[-1]-1-benchmark) if benchmark is not None else None,
        quote_trades=trade_count, blocked_missing_open=blocked, stale_open_days=no_mark_days,
        mean_exposure=float(np.mean(exposure)), ending_holdings=len(holdings))

def build(root, core, out):
    import importlib.util, sys
    spec=importlib.util.spec_from_file_location("research_chan_core", core)
    mod=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=mod
    spec.loader.exec_module(mod)
    dates=pd.Index((root/"calendars"/"day.txt").read_text().splitlines())
    if not dates.is_unique or not dates.is_monotonic_increasing:
        raise ValueError("calendar not unique and increasing")
    n=len(dates)
    m=members(root,dates)
    codes=sorted(m)
    idx=field(root,"sh000300tr","close",n)
    if valid(idx).sum() < .95*n: raise ValueError("total-return index coverage")
    mo=np.full((n,len(codes)), np.nan)
    mc=mo.copy()
    rows=[]
    for j,s in enumerate(codes):
        o,h,l,c,mny,t,cap=[field(root,s,f,n) for f in ("open","high","low","close","money","turnover_rate","circ_mv")]
        mo[:,j], mc[:,j]=o,c
        keep=m[s]&valid(c)&(dates<=END)
        if not keep.any(): continue
        f=features(c,h,l,mny,t,cap,idx)
        f[list(CHAN)]=stroke(dates,o,h,l,c,mod.Engine,mod.Bar)
        f["y"]=open_returns(o)
        f["t"]=np.arange(n)
        f["s"]=s
        rows.append(f.loc[keep])
        if j%150==0: print("panel",j,len(codes),flush=True)
    p=pd.concat(rows, ignore_index=True)
    p.loc[:,list(BASE+CHAN)]=p[list(BASE+CHAN)].replace([np.inf,-np.inf],np.nan)
    # Train on daily relative return; unavailable T+6 outcomes never enter training.
    p["y"] -= p.groupby("t").y.transform("median")
    p.to_parquet(out/"panel.tmp.parquet",index=False)
    np.savez(out/"quotes.tmp.npz",open=mo,close=mc,index=idx,codes=codes,dates=dates.to_numpy(dtype="U10"))
    os.replace(out/"panel.tmp.parquet",out/"panel.parquet")
    os.replace(out/"quotes.tmp.npz",out/"quotes.npz")
    atomic(out/"panel_receipt.json",json.dumps(dict(rows=len(p), symbols=len(codes),
        first=str(dates[p.t.min()]),last=str(dates[p.t.max()]), core=hashlib.sha256(core.read_bytes()).hexdigest())))

def main():
    import lightgbm as lgb
    a=argparse.ArgumentParser()
    for k in ("provider","chan-core","out"): a.add_argument("--"+k,type=Path,required=True)
    args=a.parse_args()
    out=args.out
    out.mkdir(parents=True,exist_ok=True)
    if not (out/"panel_receipt.json").exists(): build(args.provider,args.chan_core,out)
    p=pd.read_parquet(out/"panel.parquet").sort_values(["t","s"],ignore_index=True)
    q=np.load(out/"quotes.npz",allow_pickle=False)
    mo,mc,idx=q["open"],q["close"],q["index"]
    dates=pd.Index(q["dates"]); cols={s:i for i,s in enumerate(q["codes"])}
    for year in FOLDS:
        artifact=out/f"fold_{year}.json"
        if artifact.exists(): continue
        start=f"{year}-01-01"
        lo=dates.searchsorted(start); hi=dates.searchsorted(min(f"{year}-12-31",END),side="right")-1
        if hi<=lo: continue
        train=p.loc[train_mask(p,start,dates)]
        val=p.loc[p.t.between(lo,hi)].copy()
        assert train.t.max()+LABEL_GAP<lo and val.t.min()>=lo
        report={"year":year,"train_rows":len(train),"last_train":str(dates[train.t.max()]),
            "first":str(dates[lo]),"last":str(dates[hi]),"selection":{},"replay":{}}
        for mode in VARIANTS:
            columns=list(BASE+(CHAN if mode=="chan" else ()))
            model=lgb.LGBMRegressor(n_estimators=140,learning_rate=.05,num_leaves=23,max_depth=5,
                min_child_samples=800,colsample_bytree=1,random_state=20261127,deterministic=True,
                force_col_wise=True,n_jobs=6,verbosity=-1)
            model.fit(train[columns],train.y.clip(-.20,.20))
            model.booster_.save_model(str(out/f"{year}_{mode}.txt"))
            val["pred"]=model.predict(val[columns])
            days={t:rank_rows(g,cols,"pred",mc,t) for t,g in val.groupby("t",sort=True)}
            # Selection summary never backfills using future quote validity.
            marks=[]
            for t, names in days.items():
                if t+LABEL_GAP>hi or len(names)<5: continue
                j=[cols[s] for s in names[:5]]
                a,b=mo[t+1,j],mo[t+LABEL_GAP,j]
                if np.all(valid(a)&valid(b)):
                    marks.append(float(np.mean(b/a-1)))
            report["selection"][mode]=dict(complete_top5_days=len(marks),
                 decision_days=len(days),mean_5d_gross=float(np.mean(marks)) if marks else None)
            for rule in (0,3,5):
                label="dynamic" if rule==0 else f"fixed{rule}"
                report["replay"][f"{mode}_{label}"]=replay(days,mo,mc,idx,COST,rule,cols,lo,hi)
        atomic(artifact,json.dumps(report,indent=2,allow_nan=False))
        print(json.dumps(report,allow_nan=False),flush=True)

if __name__=="__main__":
    main()
