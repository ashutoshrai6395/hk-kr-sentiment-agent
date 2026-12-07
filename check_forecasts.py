"""Score a saved live forecast once the next bar is available."""
import argparse
import json
from pathlib import Path
import pandas as pd
from feeds import prices

def check(run, output):
    if json.loads((run/"manifest.json").read_text())["mode"]!="live":
        raise SystemExit("Select a live run to check its issued forecasts.")
    end = pd.Timestamp.now(tz="UTC")
    rows = []
    for row in pd.read_csv(run/"tickers.csv").itertuples():
        origin = pd.Timestamp(row.asof)
        bars = prices(row.ticker,origin,end)
        following = bars.loc[bars.time.gt(origin)]
        record = dict(ticker=row.ticker,origin=origin,predicted=row.forecast,status="waiting")
        if len(following):
            actual = following.iloc[0]
            record.update(status="scored",target_time=actual.time,actual=actual.close,
                          absolute_error=abs(row.forecast-actual.close),
                          unchanged_absolute_error=abs(row.close-actual.close))
        rows.append(record)
    pd.DataFrame(rows).to_csv(output,index=False)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    check(args.run,args.out)
