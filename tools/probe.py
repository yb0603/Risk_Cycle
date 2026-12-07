"""데이터 출처 코드 확인용 (수동 실행). 키는 출력하지 않는다."""
import os, sys, re, requests

KEY = os.environ.get("ECOS_API_KEY", "")
UA = {"User-Agent": "Mozilla/5.0"}
WORDS = ["증시", "주식", "국내총생산", "투자자", "신용공여", "PER", "주가"]

def ecos(path):
    return requests.get(f"https://ecos.bok.or.kr/api/{path.replace('{KEY}', KEY)}", timeout=60).json()

rows = ecos("StatisticTableList/{KEY}/json/kr/1/10000").get("StatisticTableList", {}).get("row", [])
for r in [r for r in rows if any(w in r["STAT_NAME"] for w in WORDS) and r.get("SRCH_YN") == "Y"]:
    print("TABLE", r["STAT_CODE"], r["CYCLE"], r["STAT_NAME"])
for code in sys.argv[1:]:
    for r in ecos(f"StatisticItemList/{{KEY}}/json/kr/1/300/{code}").get("StatisticItemList", {}).get("row", [])[:60]:
        print("ITEM", code, r["CYCLE"], r["ITEM_CODE"], r["ITEM_NAME"], r.get("START_TIME"), r.get("END_TIME"))

for sid in ["NCBEILQ027S", "VIXCLS", "BOGZ1FL663067003Q", "BOGZ1FL663067005Q", "BOGZ1FL153067005Q", "BOGZ1LM893064105Q"]:
    try:
        t = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", timeout=(10, 60)).text.strip().splitlines()
        print("FRED", sid, len(t), t[1:2], t[-1:])
    except Exception as e:
        print("FRED", sid, "ERR", str(e)[:80])

for path in ["shiller-pe/table/by-month", "s-p-500-pe-ratio/table/by-month", "s-p-500-earnings-yield/table/by-month"]:
    try:
        r = requests.get(f"https://www.multpl.com/{path}", headers=UA, timeout=60)
        cells = re.findall(r"<td[^>]*>(.*?)</td>", r.text, re.S)
        print("MULTPL", path, r.status_code, len(cells), [re.sub("<[^>]+>|&#x2002;|\\s+", " ", c).strip() for c in cells[:4]], [re.sub("<[^>]+>|\\s+", " ", c).strip() for c in cells[-2:]])
    except Exception as e:
        print("MULTPL", path, "ERR", e)
for url in ["http://www.econ.yale.edu/~shiller/data/ie_data.xls", "https://img1.wsimg.com/blobby/go/e5e77e0b-59d1-44d9-ab25-4763ac982e53/downloads/ie_data.xls"]:
    try:
        r = requests.get(url, headers=UA, timeout=60); print("SHILLER", url, r.status_code, len(r.content), r.headers.get("content-type"))
    except Exception as e:
        print("SHILLER", url, "ERR", e)
