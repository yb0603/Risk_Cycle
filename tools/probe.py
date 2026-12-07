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

import io
import pandas as pd
r = requests.get("http://www.econ.yale.edu/~shiller/data/ie_data.xls", headers=UA, timeout=60)
x = pd.ExcelFile(io.BytesIO(r.content))
print("SHEETS", x.sheet_names)
df = x.parse("Data", header=None)
for k in range(0, 9):
    print("HROW", k, [str(v)[:14] for v in df.iloc[k].tolist()[:24]])
for k in range(len(df) - 4, len(df)):
    print("TAIL", k, [str(v)[:10] for v in df.iloc[k].tolist()[:24]])
