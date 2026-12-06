"""데이터 출처 코드 확인용 (수동 실행). 키는 출력하지 않는다."""
import os, sys, requests

KEY = os.environ.get("ECOS_API_KEY", "")
WORDS = ["소비자물가", "M2", "실업률", "대출행태", "경기종합", "회사채", "기대인플레", "신용융자", "부도"]

def ecos(path):
    r = requests.get(f"https://ecos.bok.or.kr/api/{path.replace('{KEY}', KEY)}", timeout=60)
    return r.json()

js = ecos("StatisticTableList/{KEY}/json/kr/1/10000")
rows = js.get("StatisticTableList", {}).get("row", [])
print("tables:", len(rows))
hits = [r for r in rows if any(w in r["STAT_NAME"] for w in WORDS) and r.get("SRCH_YN") == "Y"]
for r in hits:
    print("TABLE", r["STAT_CODE"], r["CYCLE"], r["STAT_NAME"])
for code in sys.argv[1:]:
    js = ecos(f"StatisticItemList/{{KEY}}/json/kr/1/300/{code}")
    for r in js.get("StatisticItemList", {}).get("row", [])[:120]:
        print("ITEM", code, r["CYCLE"], r["ITEM_CODE"], r["ITEM_NAME"], r.get("START_TIME"), r.get("END_TIME"))

for url in ["https://stats.bis.org/api/v2/data/dataflow/BIS/WS_TC/2.0/Q.KR.N.A.M.770.A?format=csv",
            "https://fred.stlouisfed.org/graph/fredgraph.csv?id=QKRNFNA066NBIS",
            "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPF3M",
            "https://fred.stlouisfed.org/graph/fredgraph.csv?id=AAA10Y"]:
    try:
        r = requests.get(url, timeout=60)
        print("URL", url, r.status_code, r.text[:160].replace("\n", " | "), "...", r.text[-80:].replace("\n", " | "))
    except Exception as e:
        print("URL", url, "ERR", e)
