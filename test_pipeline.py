import unittest
import numpy as np
import pandas as pd
from agent import SAMPLE, example_events
from feeds import FIELDS,normalize
from model import features,evaluate,sentiment

class PipelineTests(unittest.TestCase):
    def setUp(self):
        bars = pd.read_csv(SAMPLE,parse_dates=["time"])
        self.bars = bars[bars.ticker=="0700.HK"]
        self.events = pd.DataFrame(example_events("0700.HK",self.bars),columns=FIELDS)
        self.events["score"] = self.events.text.map(sentiment)

    def test_walk_forward_times(self):
        frame,cols=features(self.bars,self.events,"LIHKG")
        _,p=evaluate(frame,cols)
        self.assertTrue((p.train_end<p.index).all())
        self.assertTrue((p.target_time>p.index).all())
        self.assertFalse(p.index.has_duplicates)

    def test_future_text_cannot_change_previous_features(self):
        cutoff=self.bars.time.iloc[50]
        before,cols=features(self.bars,self.events,"LIHKG")
        altered=self.events.copy()
        altered.loc[altered.published>cutoff,"score"]=10000
        after,_=features(self.bars,altered,"LIHKG")
        pd.testing.assert_frame_equal(before.loc[:cutoff,cols],after.loc[:cutoff,cols])

    def test_social_schema_and_time_filter(self):
        start,end=pd.Timestamp("2026-12-01T00:00Z"),pd.Timestamp("2026-12-03T00:00Z")
        raw=[dict(type="channel",username="stocks",subscribers=150),
             dict(channel="stocks",text="Tencent bullish",date="2026-12-01T10:00:00+08:00",url="test",views=9),
             dict(text="Tencent sell",date="2026-12-04T00:00Z",url="future")]
        rows=normalize(raw,"Telegram","0700.HK",start,end)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["published"],pd.Timestamp("2026-12-01T02:00Z"))
        self.assertEqual(rows[0]["followers"],150)
        self.assertIsNone(rows[0]["reposts"])

    def test_forum_and_news_adapters(self):
        start,end=pd.Timestamp("2026-12-01T00:00Z"),pd.Timestamp("2026-12-03T00:00Z")
        for source,ticker,raw in [
            ("LIHKG","0700.HK",dict(title="騰訊 上升",thread_url="x",created_at=start.isoformat())),
            ("Naver","005930.KS",dict(stockCode="005930",type="post",text="매수",url="x",writtenAt=start.isoformat())),
            ("Exa","0700.HK",dict(title="Tencent earnings",url="x",publishedDate="2026-12-01"))]:
            row,=normalize([raw],source,ticker,start,end)
            self.assertEqual(row["published"],start+pd.Timedelta(days=int(source=="Exa")))

    def test_lexicon(self):
        self.assertEqual([sentiment(t) for t in ["bullish 利好","급락 하락","announcement"]],[1,-1,0])

if __name__=="__main__": unittest.main()
