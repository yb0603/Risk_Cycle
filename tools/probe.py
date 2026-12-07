"""데이터 출처 코드 확인용 (수동 실행). 키는 출력하지 않는다."""
import os, sys, requests

KEY = os.environ.get("ECOS_API_KEY", "")
WORDS = ["주가지수", "채권지수", "주식시장"]
UA = {"User-Agent": "Mozilla/5.0"}

def ecos(path):
    r = requests.get(f"https://ecos.bok.or.kr/api/{path.replace('{KEY}', KEY)}", timeout=60)
    return r.json()

js = ecos("StatisticTableList/{KEY}/json/kr/1/10000")
rows = js.get("StatisticTableList", {}).get("row", [])
print("tables:", len(rows))
for r in [r for r in rows if any(w in r["STAT_NAME"] for w in WORDS) and r.get("SRCH_YN") == "Y"]:
    print("TABLE", r["STAT_CODE"], r["CYCLE"], r["STAT_NAME"])
for code in sys.argv[1:]:
    js = ecos(f"StatisticItemList/{{KEY}}/json/kr/1/300/{code}")
    for r in js.get("StatisticItemList", {}).get("row", [])[:80]:
        print("ITEM", code, r["CYCLE"], r["ITEM_CODE"], r["ITEM_NAME"], r.get("START_TIME"), r.get("END_TIME"))


import datetime as dt
UA = {"User-Agent": "Mozilla/5.0"}
f = lambda t: dt.datetime.utcfromtimestamp(t).strftime("%Y-%m")
for q in ["^KS200?period1=0&period2=9999999999&interval=1mo", "^KS200?period1=0&period2=9999999999&interval=1d",
          "^KS200?range=30y&interval=1mo", "AGG?range=max&interval=1mo"]:
    try:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{q}", headers=UA, timeout=60)
        res = r.json()["chart"]["result"][0]; ts = res.get("timestamp") or []
        adj = res["indicators"].get("adjclose")
        print("YAHOO", q, len(ts), f(ts[0]) if ts else "-", f(ts[-1]) if ts else "-", "adj" if adj else "noadj")
    except Exception as e:
        print("YAHOO", q, "ERR", str(e)[:120])
for sym in ["KPI200", "KQ150", "KOSDAQ150", "KOSPI", "KOSDAQ"]:
    url = f"https://fchart.stock.naver.com/sise.nhn?symbol={sym}&timeframe=month&count=600&requestType=0"
    try:
        r = requests.get(url, headers=UA, timeout=60)
        items = [l for l in r.text.splitlines() if "<item" in l]
        print("NAVER", sym, r.status_code, len(items), items[:1], items[-1:])
    except Exception as e:
        print("NAVER", sym, "ERR", e)
