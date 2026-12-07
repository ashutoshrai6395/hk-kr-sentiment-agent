"""Run a live collection, an offline integration demo, or a market-price control."""
import argparse
import json
import os
from urllib.error import URLError
from pathlib import Path
import numpy as np
import pandas as pd
from feeds import ACTORS, ASSETS, FIELDS, gather, prices
from model import evaluate, features, sentiment
from report import write_report

SNAPSHOT_END = pd.Timestamp("2026-12-07T09:02:00Z")
SAMPLE = Path(__file__).parent / "sample" / "market_bars.csv"


def example_events(ticker, bars):
    rng = np.random.default_rng(int(ticker.split(".")[0])+73)
    sources = ["LIHKG" if ticker.endswith(".HK") else "Naver","Telegram","Exa"]
    terms = ["bullish rebound","bearish decline","next results scheduled","growth","loss"]
    rows = []
    for time in bars.time:
        for src in sources:
            if rng.random()<0.22:
                rows.append(dict(ticker=ticker,source=src,published=time-pd.Timedelta(minutes=3),
                                 text=f"Illustrative text: {ASSETS[ticker][0]} {rng.choice(terms)}",
                                 url=f"fixture:{ticker}/{src}/{time.value}"))
    return rows


def summarize(ticker, bars, events):
    forum = "LIHKG" if ticker.endswith(".HK") else "Naver"
    f, cols = features(bars,events,forum)
    forecast, predictions = evaluate(f,cols)
    latest = f.iloc[-1]
    captured = events.loc[events.published.le(latest.name)]
    social = captured.loc[captured.source.ne("Exa")]
    tone = float(social.score.mean()) if len(social) else 0.0
    change = 100*(forecast/latest.close-1)
    direction = "Up" if change>0.1 else "Down" if change< -0.1 else "Flat"
    signal = "Long" if direction=="Up" and tone>0 else "Short" if direction=="Down" and tone<0 else "None"
    realized = predictions.next_close
    row = dict(ticker=ticker,name=ASSETS[ticker][0],asof=latest.name.isoformat(),
               close=latest.close,forecast=forecast,return_pct=change,direction=direction,
               position=signal,mentions=len(social),tone=tone,forum=int(captured.source.isin(["Naver","LIHKG"]).sum()),
               telegram=int((captured.source=="Telegram").sum()),news=int((captured.source=="Exa").sum()),
               support=latest.support,resistance=latest.resistance,checks=len(predictions),
               folds=predictions.index.normalize().nunique(),mae=(predictions.forecast-realized).abs().mean(),
               price_mae=(predictions.price_only-realized).abs().mean(),
               baseline_mae=(predictions.close-realized).abs().mean(),
               hit_rate=(np.sign(predictions.forecast-predictions.close)==np.sign(realized-predictions.close)).mean())
    return row,predictions.assign(ticker=ticker)


def run(mode, out, end):
    if out.exists() and any(out.iterdir()):
        raise SystemExit("Choose a new or empty output directory to keep prior results.")
    live = mode=="live"
    if live and not all(os.getenv(k) for k in ["APIFY_TOKEN","EXA_API_KEY"]):
        raise SystemExit("Live mode needs APIFY_TOKEN and EXA_API_KEY in the environment.")
    start = end-pd.Timedelta(days=10)
    cache = Path(".cache")/end.strftime("%Y%m%dT%H%M%SZ")
    if live:
        cache.mkdir(parents=True,exist_ok=True)
    else:
        sample = pd.read_csv(SAMPLE,parse_dates=["time"])
    summary,checks,all_events,all_bars = [],[],[],[]
    provider_errors = []
    for ticker in ASSETS:
        bars = prices(ticker,start,end) if live else sample.loc[sample.ticker.eq(ticker)].copy()
        forum = "LIHKG" if ticker.endswith(".HK") else "Naver"
        rows = []
        if live:
            for source in [forum,"Telegram","Exa"]:
                try:
                    rows.extend(gather(source,ticker,start,end,cache))
                except (URLError,RuntimeError,TimeoutError,ConnectionError) as exc:
                    provider_errors.append({"ticker":ticker,"source":source,"error":type(exc).__name__})
                    print(f"{ticker} {source} unavailable ({type(exc).__name__}). Continuing other feeds.")
        elif mode=="demo":
            rows = example_events(ticker,bars)
        events = pd.DataFrame(rows,columns=FIELDS).drop_duplicates(["ticker","source","url"])
        events["published"] = pd.to_datetime(events.published,utc=True)
        events["score"] = events.text.map(sentiment).astype(float)
        row,p = summarize(ticker,bars,events)
        summary.append(row)
        checks.append(p)
        all_events.append(events)
        all_bars.append(bars)
    label = {"demo":"DEMO · GENERATED SENTIMENT", "control":"PRICE-ONLY CONTROL · SOCIAL AND NEWS FEEDS DISABLED",
             "live":"LIVE COLLECTION · HISTORICAL REPLAY"}[mode]
    out.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(summary).to_csv(out/"tickers.csv",index=False)
    pd.concat(checks).to_csv(out/"walk_forward.csv",index_label="origin")
    pd.concat(all_events).to_csv(out/"events.csv",index=False)
    pd.concat(all_bars).to_csv(out/"bars.csv",index=False)
    missing = [f"{r['ticker']} {s}" for r in summary for s in ("forum","telegram","news") if r[s]==0]
    (out/"manifest.json").write_text(json.dumps(dict(mode=mode,start=start.isoformat(),end=end.isoformat(),
           actors=ACTORS,provider_errors=provider_errors,missing_coverage=missing,source="Yahoo Finance chart, 15m"),indent=2))
    write_report(out,summary,label,start,end)
    print(f"{out}/report.html | {len(summary)} tickers | {sum(len(p) for p in checks)} held-out predictions")
    if live and missing:
        raise SystemExit("Partial coverage. Review manifest.json before submission: "+", ".join(missing))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["live","demo","control"])
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--as-of",help="Timezone-aware live cutoff. Repeat the same cutoff to reuse cached social/news responses.")
    args=parser.parse_args()
    end=pd.Timestamp.now(tz="UTC").floor("min") if args.mode=="live" else SNAPSHOT_END
    if args.as_of:
        if args.mode!="live": parser.error("--as-of applies to live only")
        end=pd.Timestamp(args.as_of)
        if end.tzinfo is None or end>pd.Timestamp.now(tz="UTC"): parser.error("Use a past UTC or offset timestamp")
        end=end.tz_convert("UTC")
    run(args.mode,args.out,end)
