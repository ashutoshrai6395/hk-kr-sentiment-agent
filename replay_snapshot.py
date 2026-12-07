"""Recreate the live assessment from archived per-event scores and price bars."""
import argparse
from pathlib import Path
import pandas as pd
from agent import ASSETS, SNAPSHOT_END, SAMPLE, summarize
from report import write_report

def replay(out):
    if out.exists() and any(out.iterdir()):
        raise SystemExit("Select an empty directory.")
    data = Path(__file__).parent / "sample" / "live_events.csv"
    events = pd.read_csv(data, parse_dates=["published"])
    bars = pd.read_csv(SAMPLE, parse_dates=["time"])
    rows, tests = [], []
    for ticker in ASSETS:
        summary, predicted = summarize(ticker, bars[bars.ticker == ticker],
                                       events[events.ticker == ticker])
        rows.append(summary)
        tests.append(predicted)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out/"tickers.csv",index=False)
    pd.concat(tests).to_csv(out/"walk_forward.csv",index_label="origin")
    write_report(out, rows, "LIVE PROVIDER SNAPSHOT · SEE SOURCE COUNTS",
                 SNAPSHOT_END-pd.Timedelta(days=10), SNAPSHOT_END)
    coverage = pd.read_csv(data.with_name("live_coverage.csv"))
    missing = coverage[coverage.collected.eq(0)]
    counts = events.groupby("source").size()
    details = ", ".join(f"{src}: {val}" for src,val in counts.items())
    coverage_note = f"<p><b>Observed source coverage.</b> {details}. Counts are deduplicated per ticker. "
    if len(missing):
        coverage_note += "Source gaps: " + ", ".join(missing.ticker+" / "+missing.source) + ". "
    coverage_note += "A missing feed leaves its sentiment unobserved. It does not establish neutral sentiment.</p>"
    report = out/"report.html"
    report.write_text(report.read_text().replace("</header>", "</header>"+coverage_note))
    return rows

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    replay(p.parse_args().out)
