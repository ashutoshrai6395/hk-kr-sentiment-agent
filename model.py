"""Each model uses one ticker. Label timestamps govern every training split."""
import re
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

POS = "bullish rebound rally rallies growth outperform upgrade profit surge beat buy 強勢 反彈 看好 利好 增長 上升 上漲 買入 상승 호재 매수 반등 성장 흑자".split()
NEG = "bearish decline selloff underperform downgrade loss slump miss sell weak 弱勢 下跌 看淡 利淡 虧損 下滑 賣出 하락 악재 매도 급락 적자 손실".split()
def pattern(words):
    return re.compile("|".join(r"\b"+w+r"\b" if w.isascii() else w for w in words), re.I)
POS_RE, NEG_RE = pattern(POS),pattern(NEG)


def sentiment(text):
    pos, neg = len(POS_RE.findall(text)),len(NEG_RE.findall(text))
    return (pos-neg)/(pos+neg) if pos+neg else 0.0


def features(bars, events, local_source):
    frame = bars.sort_values("time").set_index("time").copy()
    frame["momentum"] = frame.close.pct_change(fill_method=None)
    frame["volatility"] = frame.momentum.rolling(8).std()
    frame["range"] = (frame.high-frame.low)/frame.close
    frame["support"] = frame.low.rolling(20).min()
    frame["resistance"] = frame.high.rolling(20).max()
    cols = ["momentum","volatility","range"]
    for label,src in [("forum",local_source),("telegram","Telegram"),("news","Exa")]:
        selected = events.loc[events.source.isin(["Naver","LIHKG"]) if label=="forum" else events.source.eq(src)].copy()
        selected["bin"] = frame.index.searchsorted(pd.DatetimeIndex(selected.published),side="left") if len(selected) else []
        grouped = selected.groupby("bin").score.agg(["sum","count"]).reindex(range(len(frame))).fillna(0)
        rolling = grouped.rolling(8,min_periods=1).sum()
        frame[label+"_count"] = np.log1p(rolling["count"].to_numpy())
        frame[label+"_tone"] = (rolling["sum"]/rolling["count"].clip(lower=1)).to_numpy()
        cols += [label+"_count",label+"_tone"]
    frame["next_close"] = frame.close.shift(-1)
    frame["target_time"] = frame.index.to_series().shift(-1)
    frame["target"] = frame.next_close/frame.close-1
    return frame.dropna(subset=cols+["support"]),cols


def estimate(train, test, cols):
    fitted = make_pipeline(StandardScaler(),Ridge(alpha=20))
    fitted.fit(train[cols],train.target)
    return test.close.to_numpy()*(1+fitted.predict(test[cols]))


def evaluate(frame, cols):
    dates = frame.index.normalize()
    checks = []
    for day in dates.unique().sort_values()[3:]:
        test = frame.loc[(dates==day)&frame.target.notna()]
        if test.empty:
            continue
        train = frame.loc[frame.target_time.lt(test.index.min())]
        if len(train)<30:
            continue
        checks.append(test[["close","next_close","target_time"]].assign(
            forecast=estimate(train,test,cols),price_only=estimate(train,test,cols[:3]),
            train_end=train.target_time.max(),train_n=len(train)))
    if not checks:
        raise ValueError("Insufficient sessions for chronological validation")
    latest = frame.tail(1)
    final = frame.loc[frame.target_time.le(latest.index[0])]
    return float(estimate(final,latest,cols)[0]),pd.concat(checks)
