import html
import json

STYLE = """
*{box-sizing:border-box}body{background:#f6f6ef;color:#182d34;font:15px system-ui,sans-serif;margin:0}
main{max-width:1450px;margin:auto;padding:36px 4vw}h1{font:clamp(34px,5vw,65px) Georgia,serif;letter-spacing:-.04em;margin:10px 0}
h2{font:32px Georgia,serif;margin-bottom:5px}p{line-height:1.55;max-width:95ch}
header{border-bottom:3px solid #21565a}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;background:white}
th,td{padding:10px 8px;border-bottom:1px solid #d8e1dd;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left}th{background:#e3ece7;font-size:12px}small{color:#48636b}
meter{width:52px}select{padding:5px;margin-bottom:8px}td b{display:block}
"""
def write_report(out, rows, mode, start, end):
    content = [f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>Market sentiment monitor</title><style>{STYLE}</style><main><header><p>MARKET RESEARCH &nbsp; / &nbsp; {html.escape(mode)}</p><h1>Market sentiment monitor</h1><p>{start:%d %b %Y %H:%M} – {end:%d %b %Y %H:%M} UTC · Next observed 15-minute bar close</p></header>"]
    if mode.startswith("DEMO"):
        content.append("<p><strong>Synthetic demonstration.</strong> Price bars come from the archived Yahoo Finance snapshot. Social posts and news are generated examples. These scores test the pipeline only.</p>")
    if mode.startswith("PRICE-ONLY"):
        content.append("<p><strong>Price-only benchmark.</strong> This run uses archived market bars. Zero source counts indicate disabled feeds. Sentiment is unavailable.</p>")
    content.append("<p>Mentions count unique social posts. Tone ranges from −1 to +1 and averages the captured social posts through the displayed bar close. News enters the model separately. Flat denotes a forecast within ±0.10%. Positions are hypothetical signals.</p>")
    for exchange,unit in [("HK","HKD"),("KS","KRW")]:
        title = "Hong Kong" if exchange=="HK" else "South Korea"
        content.append(f"<section><h2>{title}</h2><p>{unit} per share · Sort by <select aria-label='Sort {title}' onchange='reorder(this)'><option value='0'>Social mentions</option><option value='1'>Social sentiment</option><option value='2'>Forecast return</option></select></p><div class=scroll><table><thead><tr>")
        fields = ["Asset","Bar close UTC","Mentions","Forum / TG / news","Tone","Close","Forecast","Direction","Position","Support","Resistance"]
        content.append("".join(f"<th>{f}</th>" for f in fields)+"</tr></thead><tbody>")
        subset = sorted((r for r in rows if r["ticker"].endswith(exchange)),key=lambda r:(r["mentions"],r["tone"]),reverse=True)
        for r in subset:
            tone = r['tone']
            tone_cell = (f"<meter min='-1' max='1' value='{tone}'></meter> {tone:+.2f}"
                         if r['mentions'] else "No observations")
            content.append(f"<tr data-sort='{json.dumps([r['mentions'],tone,r['return_pct']])}'><td><b>{r['name']}</b><small>{r['ticker']}</small></td><td>{r['asof'][5:16]}</td><td>{r['mentions']}</td><td>{r['forum']} / {r['telegram']} / {r['news']}</td><td>{tone_cell}</td><td>{r['close']:,.2f}</td><td>{r['forecast']:,.2f}</td><td>{r['direction']} {r['return_pct']:+.2f}%</td><td>{r['position']}</td><td>{r['support']:,.2f}</td><td>{r['resistance']:,.2f}</td></tr>")
        content.append("</tbody></table></div><p><b>Walk-forward checks</b> · Mean absolute error per share. Smaller values indicate closer forecasts.</p><div class=scroll><table><thead><tr>"+"".join(f"<th>{x}</th>" for x in ["Ticker","Predictions","Sessions tested","Model MAE","Price-only MAE","Unchanged MAE","Direction accuracy"])+"</tr></thead><tbody>")
        for r in subset:
            content.append(f"<tr><td>{r['ticker']}</td><td>{r['checks']}</td><td>{r['folds']}</td><td>{r['mae']:.3f}</td><td>{r['price_mae']:.3f}</td><td>{r['baseline_mae']:.3f}</td><td>{r['hit_rate']:.1%}</td></tr>")
        content.append("</tbody></table></div><h3>Forecast error against the unchanged-price benchmark</h3><p>Each bar shows model MAE divided by unchanged-price MAE. Values below 1.00 beat the benchmark.</p>")
        ratios = [(r['name'], r['mae']/r['baseline_mae']) for r in subset if r['baseline_mae']>0]
        scale = max([1.15]+[v for _,v in ratios])*1.05
        for name,ratio in ratios:
            color = "#33746b" if ratio<1 else "#ad633d"
            content.append(f"<div style='display:grid;grid-template-columns:minmax(100px,155px) minmax(100px,520px) 55px;gap:8px;margin:6px 0;align-items:center'><span>{name}</span><div style='background:#e4e8df;position:relative;height:12px'><div style='height:12px;width:{100*ratio/scale:.2f}%;background:{color}'></div><i style='position:absolute;top:-2px;height:16px;border-left:2px solid #162d35;left:{100/scale:.2f}%'></i></div><b>{ratio:.2f}</b></div>")
        content.append("</section>")
    content.append("""<p>Support and resistance are trailing 20-bar lows and highs. Each validation session uses only outcomes known before its first forecast. Source caps, edits, missing posts and retrieval delays limit retrospective inference. Ten calendar days cannot establish durable performance.</p></main><script>function reorder(s){const b=s.closest('section').querySelector('tbody');[...b.rows].sort((a,c)=>JSON.parse(c.dataset.sort)[+s.value]-JSON.parse(a.dataset.sort)[+s.value]).forEach(r=>b.appendChild(r))}</script>""")
    (out/"report.html").write_text("".join(content),encoding="utf-8")
