# Hong Kong and Korea sentiment agent

Forecast the next observed 15-minute closing price for five HKEX shares and five KRX shares. Each ticker has a separate model, a local discussion source, Telegram coverage and an Exa news query. The HTML report ranks tickers within each exchange and links each forecast to a timestamp, currency and validation record.

## Review the results

Open `outputs/verified/report.html` for the live-data report. It uses 1,415 market bars, 212 distinct public social posts and 154 distinct Exa news URLs in the ten-calendar-day window ending 7 December 2026 at 09:02 UTC. A post about several stocks contributes once to each matched ticker. The sample preserves event timestamps, source URLs, extracted scores and available engagement. Social posts and articles remain available from their publishers.

All ten stocks have at least one usable social source and news. The Hong Kong sources are LIHKG and public Telegram. The Korean sources are Naver Finance and public Telegram. Coverage varies by stock. The table uses only events published by each forecast's market-bar cutoff. Several Naver posts arrived after the last price bar and were excluded from that forecast. The coverage CSV counts the full collection window. The report makes no claim that a missing source had zero public discussion.

Across 700 held-out forecasts the model with sentiment had lower mean absolute price error than the price-only ridge on four of ten stocks and beat an unchanged-price forecast on two. This sample provides limited evidence for incremental forecast value. The final ten predictions remain unscored until a later bar is observed.

To reproduce the reported results without credentials, install the dependencies and run `python replay_snapshot.py --out runs/replay`. This uses archived provider records and repeats feature construction, training, scoring and reporting. The live command collects a new window, so its results will change. `outputs/control/report.html` contains the market-only comparison and `outputs/demo/report.html` uses generated sentiment to exercise the workflow.

## Run with Python 3.11 or 3.12

From the repository root, create a virtual environment and install the pinned numerical libraries.

```sh
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell uses .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest -v
python agent.py demo --out runs/demo
python agent.py control --out runs/control
```

For a live run, set APIFY_TOKEN and EXA_API_KEY in the launching process or repository runner's secret settings. The program reads those environment variables directly. Actor usage and search calls consume provider credit. Use a dedicated funded free-tier allowance for the review. The project uses Exa for news. Tavily is not a dependency.

```sh
python agent.py live --out runs/live
# After the next observed market bar
python check_forecasts.py runs/live --out runs/scored_latest.csv
```

The default end time is the start of the current UTC minute. The optional live argument `--as-of YYYY-MM-DDTHH:MM:00Z` fixes the cutoff. After a provider failure, retry with the same cutoff to reuse completed social and news responses in .cache. Each output directory must be new or empty. Intraday price history is limited by the provider. A nonzero exit with a completed report indicates missing ticker/source coverage. Inspect the manifest before using the report. A provider error before modeling stops the run and preserves earlier cached responses.

## Sources and collection

| Market | Stocks | Forum | Second social source |
|---|---|---|---|
| Hong Kong | Tencent 0700, Alibaba 9988, HSBC 0005, Xiaomi 1810, BYD 1211 | LIHKG public thread titles | Public Telegram channel posts |
| South Korea | Samsung Electronics 005930, SK hynix 000660, Hyundai Motor 005380, NAVER 035420, Kia 000270 | Naver Finance ticker-board posts | Public Telegram channel posts |

| Source | Actor ID or endpoint | Request scope per ticker |
|---|---|---|
| LIHKG | [claude_code_reviewer/lihkg-scraper-en](https://apify.com/claude_code_reviewer/lihkg-scraper-en) | Keyword search. Up to 20 threads per query, newest created first |
| Naver Finance | [hgservices/naver-stock-discussion-scraper](https://apify.com/hgservices/naver-stock-discussion-scraper) | Up to 100 newest posts on the asset's board |
| Telegram | [first-penguin/telegram-scraper](https://apify.com/first-penguin/telegram-scraper) | Up to 100 results per asset, five public channels per keyword |
| Exa | [Search API](https://exa.ai/docs/reference/search) | Up to 20 relevant news headlines with publication dates |
| Yahoo Finance | chart API, query1 and query2 hosts | Unadjusted price bars, 15-minute interval, regular session request |

Social search uses tickers, numeric cashtags and English/local asset names. Naver uses the stock-specific board directly. Off-board posts and news must contain an asset alias. Missing engagement fields remain null. A Telegram channel subscriber count represents the publisher's audience. Mutable engagement totals are retained for inspection and excluded from historical prediction. Source caps limit total coverage. Results can contain edited posts, ambiguous names and archive survivorship effects.

## Forecast and validation design

The prediction origin is the end of an observed bar. Bar-open timestamps are advanced by 15 minutes. Short intervals, auction prints and vendor gaps can affect these labels. The target is the next available bar's close, including across a lunch break or overnight. All sources use UTC. A timestamp exactly at a cutoff enters that bar. Later events enter the next available bar. Date-only or midnight-stamped news is deferred until the following UTC day.

Each social source and Exa contribute an eight-bar rolling mention count and mean tone. The fixed English, Chinese and Korean finance lexicon scores positive and negative terms. A zero score can mean neutral, mixed or unrecognized language. Sarcasm, negation and stock slang can be misclassified. Price features include last return, eight-bar volatility and relative high-low range. Each ticker's standardized ridge model estimates next-bar percentage return. A second ridge model uses price features alone. Support and resistance use the last 20 bars.

Validation holds out entire sessions in chronological order after at least three warm-up sessions and 30 training observations. Each session gets a fresh fit. All training label timestamps precede its first forecast origin. Test outcomes never enter feature scaling or model fitting for that fold. Fixed model settings avoid searching the short holdout for favorable parameters. The report shows MAE in local currency and exact return-sign accuracy including unchanged outcomes. Cross-currency raw errors should be read per ticker. All three predictors use identical target rows. Historical replay assumes contemporaneous availability of text at publication time. It cannot recover actual scrape latency or previous versions of edited text.

The rule for a hypothetical long requires a forecast above +0.10% and positive social tone. A short requires a forecast below −0.10% and negative tone. All other combinations yield no position. Tone on the ranking table covers captured social posts from the full window through the ticker's latest bar. Model features use the shorter trailing window.

## Outputs

- `report.html` contains rankings, source counts, forecast prices, positions, technical levels and benchmark comparisons.
- `walk_forward.csv` records each forecast origin, last training label time, training sample count, target timestamp, predicted price and observed price.
- `tickers.csv` records the ten latest forecasts and their metrics.
- `bars.csv`, `events.csv` and `manifest.json` preserve the inputs, run mode and coverage. Live events and raw cache entries belong in local run directories.
- `check_forecasts.py` checks the issued live predictions against the first subsequent available bar, recording an explicit waiting status while that bar is unavailable.

## Live collection details

The archived run used public Telegram channel timelines and channel-restricted keyword searches to supplement keyword discovery. Channels included StockIntelligence, stock_messenger and moneythemestock. Ticker matching excludes URLs embedded in post text. The collection used several requests per market and deduplicated results by ticker, source and URL. The free-tier caps and provider timeouts limited recovery on some feeds. The saved snapshot supports exact replay despite those changes in provider availability.

Run `python live_review.py` in an interactive terminal to supply the provider keys through hidden prompts. Supply reviewer credentials privately.
