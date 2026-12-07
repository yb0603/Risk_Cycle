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


UA = {"User-Agent": "Mozilla/5.0"}
for sym in ["KPI200", "KQ150", "KOSDAQ150", "KRX150"]:
    url = f"https://api.finance.naver.com/siseJson.naver?symbol={sym}&requestType=1&startTime=19900101&endTime=20261231&timeframe=month"
    try:
        r = requests.get(url, headers=UA, timeout=60)
        lines = [l for l in r.text.splitlines() if l.strip().startswith("[\"")]
        print("NAVERJ", sym, r.status_code, len(lines), lines[:1], lines[-1:])
    except Exception as e:
        print("NAVERJ", sym, "ERR", e)
for sym in ["KQ150", "KOSDAQ150"]:
    for url in [f"https://m.stock.naver.com/api/index/{sym}/basic", f"https://polling.finance.naver.com/api/realtime/domestic/index/{sym}"]:
        try:
            r = requests.get(url, headers=UA, timeout=60); print("NAVERM", url, r.status_code, r.text[:150])
        except Exception as e:
            print("NAVERM", url, "ERR", e)
