"""Synthetic tests for timing, fills and research accounting."""
import tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
from research_runner import field, features, members, open_returns, rank_rows, replay, stroke, train_mask

class Tests(unittest.TestCase):
    def test_label_and_embargo(self):
        x=np.arange(1.,11.)
        y=open_returns(x)
        self.assertAlmostEqual(y[0],7/2-1)
        self.assertTrue(np.isnan(y[-6:]).all())
        ds=pd.Index(pd.date_range("2020-12-20",periods=34).strftime("%Y-%m-%d"))
        p=pd.DataFrame({"t":np.arange(34),"y":0.})
        m=train_mask(p,"2021-01-01",ds)
        self.assertEqual(p.t[m].max(),5)
    def test_feature_prefix(self):
        x=np.arange(1.,101.)
        a=features(x,x+1,x-1,x,x,x,x)
        y=x.copy(); y[78:]*=10
        b=features(y,y+1,y-1,y,y,y,y)
        pd.testing.assert_frame_equal(a.iloc[:78],b.iloc[:78])
    def test_market_membership_and_field_alignment(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"features"/"a").mkdir(parents=True)
            (p/"instruments").mkdir()
            (p/"instruments"/"csi800.txt").write_text("A 2021-01-02 2021-01-03\n")
            np.array([1,20,30],dtype="<f4").tofile(p/"features"/"a"/"open.day.bin")
            ds=pd.Index([f"2021-01-0{i}" for i in range(1,5)])
            np.testing.assert_array_equal(members(p,ds)["a"],[False,True,True,False])
            np.testing.assert_array_equal(field(p,"a","open",4),[np.nan,20,30,np.nan])
    def test_stroke_not_backdated_and_gap_resets(self):
        class Engine:
            def __init__(self): self.seen=0
            def append(self,bar):
                self.seen+=1
                if self.seen==2:
                    return [SimpleNamespace(kind="stroke",state="confirmed",details=(("start_price",1),("end_price",2)))]
                return []
        x=np.array([1.,1.,1.,np.nan,1.,1.])
        a=stroke([f"2021-01-0{i}" for i in range(1,7)],x,x,x,x,Engine,lambda *x: x)
        self.assertTrue(np.isnan(a[0]).all())
        np.testing.assert_array_equal(a[1],[1,1,0])
        self.assertTrue(np.isnan(a[3:5]).all())
    def test_replay_keeps_top_rank_and_blocks_missing_sales(self):
        o=np.full((7,1),10.)
        o[3,0]=np.nan
        c=np.full((7,1),10.)
        a=replay({0:["a"],1:["a"],2:[]},o,c,np.full(7,100.),(.01,.02),0,{"a":0},0,6)
        self.assertEqual(a["quote_trades"],2)
        self.assertEqual(a["blocked_missing_open"],1)
        self.assertAlmostEqual(a["net_quote_return"], .8+.2/1.01*.98-1)
    def test_replay_uses_next_open_not_signal_day(self):
        o=np.array([[5.],[10.],[20.]])
        c=np.array([[5.],[10.],[20.]])
        a=replay({0:["a"],1:["a"]},o,c,np.full(3,100.),(0,0),0,{"a":0},0,2)
        self.assertAlmostEqual(a["net_quote_return"],.2)
        self.assertEqual(a["ending_holdings"],1)
    def test_deterministic_tie_and_close_gate(self):
        g=pd.DataFrame({"s":["b","a","c"],"pred":[2.,2.,3.]})
        x=np.array([[1.,1.,np.nan]])
        self.assertEqual(rank_rows(g,{"a":0,"b":1,"c":2},"pred",x,0),["a","b"])
if __name__=="__main__":
    unittest.main()
