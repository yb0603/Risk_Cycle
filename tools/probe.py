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

for sym in ["^GSPC", "^NDX", "^KS200", "^KQ150", "229200.KS", "AGG", "LQD", "HYG", "IEF", "TLT",
            "114260.KS", "148070.KS", "273130.KS", "385560.KS", "^KS11", "^KQ11"]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=max&interval=1mo"
    try:
        r = requests.get(url, headers=UA, timeout=60)
        res = r.json()["chart"]["result"][0]
        ts = res.get("timestamp") or []
        import datetime as dt
        f = lambda t: dt.datetime.utcfromtimestamp(t).strftime("%Y-%m")
        print("YAHOO", sym, r.status_code, len(ts), f(ts[0]) if ts else "-", f(ts[-1]) if ts else "-",
              res["meta"].get("longName") or res["meta"].get("shortName"))
    except Exception as e:
        print("YAHOO", sym, "ERR", str(e)[:120])

for url in ["https://fred.stlouisfed.org/graph/fredgraph.csv?id=SP500",
            "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQ100",
            "https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAMLCC0A0CMTRIV",
            "https://stooq.com/q/d/l/?s=^spx&i=m", "https://stooq.com/q/d/l/?s=^ndx&i=m"]:
    try:
        r = requests.get(url, headers=UA, timeout=60)
        t = r.text.strip().splitlines()
        print("URL", url, r.status_code, len(t), t[:2], t[-1:])
    except Exception as e:
        print("URL", url, "ERR", e)
