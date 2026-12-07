"""Public market bars and time-stamped social/news adapters."""
import hashlib
import json
import os
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd

ASSETS = {
    "0700.HK": ("Tencent", "騰訊"), "9988.HK": ("Alibaba", "阿里巴巴"),
    "0005.HK": ("HSBC", "滙豐"), "1810.HK": ("Xiaomi", "小米"),
    "1211.HK": ("BYD", "比亞迪"), "005930.KS": ("Samsung Electronics", "삼성전자"),
    "000660.KS": ("SK hynix", "SK하이닉스"), "005380.KS": ("Hyundai Motor", "현대자동차"),
    "035420.KS": ("NAVER", "네이버"), "000270.KS": ("Kia", "기아"),
}
ACTORS = {"Telegram": "first-penguin/telegram-scraper",
          "LIHKG": "claude_code_reviewer/lihkg-scraper-en",
          "Naver": "hgservices/naver-stock-discussion-scraper"}
FIELDS = ["ticker","source","published","text","url","likes","reposts","views","followers"]


def request(url, payload=None, headers=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(url, data, {"User-Agent":"Mozilla/5.0", "Content-Type":"application/json",
                              **(headers or {})})
    with urlopen(req, timeout=330) as response:
        return json.load(response)


def prices(symbol, start, end):
    query = urlencode(dict(period1=int(start.timestamp())-86400, period2=int(end.timestamp()),
                           interval="15m", includePrePost="false"))
    for host in ["query1","query2"]:
        try:
            raw = request(f"https://{host}.finance.yahoo.com/v8/finance/chart/{symbol}?{query}")
            chart = raw["chart"]["result"][0]
            break
        except Exception:
            if host == "query2":
                raise
    bars = pd.DataFrame(chart["indicators"]["quote"][0])
    bars["time"] = pd.to_datetime(chart["timestamp"], unit="s", utc=True) + pd.Timedelta("15min")
    bars["ticker"] = symbol
    bars = bars.loc[bars.time.between(start,end)].dropna(subset=["close","high","low"])
    return bars[bars.close.gt(0)].sort_values("time").drop_duplicates("time")


def gather(source, ticker, start, end, cache):
    name, local = ASSETS[ticker]
    code = ticker.split(".")[0]
    keywords = [ticker, "$"+code, local, name]
    if source == "Telegram":
        payload = dict(keywords=keywords, sinceDate=str(start.date()), maxItems=100,
                       maxChannelsPerKeyword=5, includeChannelInfo=True)
    elif source == "LIHKG":
        payload = dict(mode="search",keywords=keywords,dateFrom=start.strftime("%m/%d/%y"),
                       order="desc_create_time",maxItems=20)
    elif source == "Naver":
        payload = dict(stocks=[code],dateFrom=str(start.date()),maxResults=100)
    else:
        payload = dict(query=f"{name} {local} {ticker} stock earnings or company news",
                       category="news",type="auto",numResults=20,
                       startPublishedDate=start.isoformat(),endPublishedDate=end.isoformat())
    digest = hashlib.sha256(json.dumps([source,ticker,payload],sort_keys=True).encode()).hexdigest()[:20]
    file = cache / (digest+".json")
    if file.exists():
        raw = json.loads(file.read_text())
    else:
        if source == "Exa":
            raw = request("https://api.exa.ai/search",payload,{"x-api-key":os.environ["EXA_API_KEY"]})["results"]
        else:
            actor = ACTORS[source].replace("/","~")
            try:
                raw = request(f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items?timeout=300",
                              payload,{"Authorization":"Bearer "+os.environ["APIFY_TOKEN"]})
            except HTTPError as exc:
                body = exc.read().decode("utf-8",errors="replace")
                if source != "Telegram" or exc.code != 400 or "run-failed" not in body:
                    raise RuntimeError(f"{source} actor returned HTTP {exc.code}: {body[:400]}") from exc
                raw = [{"type":"failed","status":"failed","reason":"keyword actor run failed"}]
        if not isinstance(raw,list):
            raise ValueError(f"{source} returned an unexpected response")
        temp = file.with_suffix(".tmp")
        temp.write_text(json.dumps(raw,ensure_ascii=False))
        temp.replace(file)
    found = normalize(raw,source,ticker,start,end)
    if source == "LIHKG" and not found:
        extra = cache / f"lihkg-variants-{ticker}.json"
        if extra.exists():
            more = json.loads(extra.read_text())
        else:
            variants = {"0700.HK":["700","騰訊控股","騰訊"],
                        "9988.HK":["9988","阿里"],"1810.HK":["1810","小米集團"],
                        "1211.HK":["1211","比亞迪股份"],"0005.HK":["匯控","滙控","匯豐"]}[ticker]
            options = dict(payload,keywords=variants,maxItems=12)
            more = request("https://api.apify.com/v2/acts/claude_code_reviewer~lihkg-scraper-en/run-sync-get-dataset-items?timeout=300",
                           options,{"Authorization":"Bearer "+os.environ["APIFY_TOKEN"]})
            extra.write_text(json.dumps(more,ensure_ascii=False))
        found = normalize(more,source,ticker,start,end)
    if source == "Telegram" and not found:
        market = ticker.split(".")[-1]
        channel_file = cache / f"telegram-market-{market}.json"
        if channel_file.exists():
            channel_rows = json.loads(channel_file.read_text())
        else:
            channels = ["StockIntelligence"] if market == "HK" else ["stock_messenger","moneythemestock"]
            options = dict(channels=channels,sinceDate=str(start.date()),maxItems=100,
                           maxMessagesPerChannel=100,includeChannelInfo=True)
            try:
                channel_rows = request("https://api.apify.com/v2/acts/first-penguin~telegram-scraper/run-sync-get-dataset-items?timeout=300",
                                       options,{"Authorization":"Bearer "+os.environ["APIFY_TOKEN"]})
            except HTTPError as exc:
                if exc.code != 400 or "run-failed" not in exc.read().decode(errors="replace"):
                    raise
                channel_rows = [{"type":"failed","status":"failed","reason":"channel actor run failed"}]
            tmp = channel_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(channel_rows,ensure_ascii=False))
            tmp.replace(channel_file)
        found = normalize(channel_rows,source,ticker,start,end)
        if not found:
            groups = ([("StockIntelligence",[local,code.zfill(5)+".HK",name])]
                      if market == "HK" else
                      [("stock_messenger",["삼성전자","SK하이닉스","현대차","기아","네이버"]),
                       ("moneythemestock",["하이닉스","현대차","기아","삼성전자","네이버"])])
            for channel, terms in groups:
                subset_file = cache / (f"telegram-search-{channel}-{ticker}.json" if market=="HK" else f"telegram-search-{channel}.json")
                if subset_file.exists():
                    subset = json.loads(subset_file.read_text())
                else:
                    options = dict(channels=[channel], keywords=terms, searchOnlyInChannels=True,
                                   sinceDate=str(start.date()), maxItems=80, includeChannelInfo=True)
                    subset = request("https://api.apify.com/v2/acts/first-penguin~telegram-scraper/run-sync-get-dataset-items?timeout=180&maxTotalChargeUsd=0.25",
                                     options,{"Authorization":"Bearer "+os.environ["APIFY_TOKEN"]})
                    subset_file.write_text(json.dumps(subset,ensure_ascii=False))
                found.extend(normalize(subset,source,ticker,start,end))
                if found:
                    break
    return found


def normalize(rows, source, ticker, start, end):
    result = []
    channels = {(r.get("username") or r.get("channel") or "").lower().lstrip("@"):r.get("subscribers",r.get("channelSubscribers")) for r in rows
                if r.get("type")=="channel"}
    name, local = ASSETS[ticker]
    code = ticker.split(".")[0]
    aliases = [name,local,ticker,"$"+code]
    if ticker.endswith(".HK"):
        aliases += ["$"+str(int(code)),str(int(code))+".HK",code.zfill(5)+".HK"]
    aliases += {"000660.KS":["하이닉스","SK 하이닉스"], "005380.KS":["현대차"], "0005.HK":["匯豐","滙控","匯控"], "0700.HK":["騰訊控股"],
                "035420.KS":["NAVER"], "9988.HK":["阿里巴巴－Ｗ"]}.get(ticker,[])
    if source=="LIHKG":
        # Require a cashtag, stock label or company name for bare numeric searches.
        aliases += ["股"+str(int(code)), str(int(code))+"股", "$"+str(int(code))]
    for r in rows:
        if r.get("type") in ("channel","notice","failed") or r.get("status")=="failed":
            continue
        title = " ".join(filter(None,[r.get("title"),r.get("text"),r.get("content")])).strip()
        if not title:
            continue
        match_text = re.sub(r"https?://[^\s]+", " ", title)
        if source == "Naver":
            returned = str(r.get("stockCode","")).upper()
            expected = ticker if ticker.endswith(".HK") else code
            if returned.lstrip("0") != expected.lstrip("0"):
                continue
        elif not any(re.search((r"(?<![a-z0-9])"+re.escape(a)+r"(?![a-z0-9])")
                               if a.isascii() else re.escape(a),match_text,re.I) for a in aliases):
            continue
        stamp = r.get("created_at") or r.get("writtenAt") or r.get("publishedDate") or r.get("date")
        if not stamp:
            continue
        t = pd.Timestamp(stamp)
        if source == "Exa" and (len(str(stamp))==10 or t.time().isoformat()=="00:00:00"):
            # With uncertain precision, expose this headline only after the entire UTC day.
            t = pd.Timestamp(str(stamp)[:10],tz="UTC")+pd.Timedelta(days=1)
        if t.tzinfo is None or not start <= t <= end:
            continue
        url = r.get("url") or r.get("thread_url")
        if not url:
            continue
        likes = r.get("likes",r.get("like_count"))
        if source=="Telegram" and isinstance(r.get("reactions"),list):
            likes = sum(v.get("count",0) for v in r["reactions"] if v.get("emoji")=="👍")
        result.append(dict(zip(FIELDS,[ticker,source,t.tz_convert("UTC"),title,url,likes,
                           r.get("forwards",r.get("reposts")),r.get("views"),
                           channels.get((r.get("channel") or "").lower().lstrip("@"),r.get("authorFollowers"))])))
    return result
