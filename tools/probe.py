"""데이터 출처 확인용 (수동 실행). 키는 출력하지 않는다.
2026-12-09: 가치 축 설계용 출처 확인 (연준 EBP, Shiller 장기 자료, FINRA 마진, KRX 접근성)."""
import io, os, re, sys
import subprocess
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "openpyxl"])
import numpy as np, pandas as pd, requests

UA = {"User-Agent": "Mozilla/5.0 (risk-cycle personal dashboard)"}

def get(url, **kw):
    return requests.get(url, headers=UA, timeout=60, **kw)

# 1) 연준 EBP
try:
    r = get("https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv")
    e = pd.read_csv(io.StringIO(r.text))
    print("EBP cols", list(e.columns), "rows", len(e))
    print(e.head(2).to_string()); print(e.tail(3).to_string())
    for c in e.columns[1:]:
        x = pd.to_numeric(e[c], errors="coerce")
        print("EBP stat", c, "mean", round(x.mean(), 2), "sd", round(x.std(), 2), "p5", round(x.quantile(.05), 2), "p95", round(x.quantile(.95), 2))
except Exception as ex:
    print("EBP FAIL", ex)

# 2) Shiller 최신 파일
try:
    html = get("https://www.shillerdata.com/").text
    print("SHILLER html len", len(html), "ie_data count", html.count("ie_data"))
    for mm in re.finditer(r"ie_data", html):
        print("SHILLER ctx", repr(html[max(0, mm.start() - 160): mm.end() + 80]))
        break
    html = html.replace("\\/", "/").replace("\\u002F", "/")
    urls = [("https:" + u if u.startswith("//") else u) for u in re.findall(r'(?:https?:)?//[^"\'\s<>]+ie_data\.xls[^"\'\s<>]*', html)]
    print("SHILLER urls", urls[:2])
    urls = [u.replace("&amp;", "&") for u in urls]
    raw = pd.read_excel(io.BytesIO(get(urls[0]).content), sheet_name="Data", header=None)
    for k in range(4, 8):
        print("HROW", k, [str(v)[:12] for v in raw.iloc[k].tolist()[:16]])
    d = raw.iloc[8:]
    dt = pd.to_numeric(d[0], errors="coerce"); ok = dt.notna()
    df = pd.DataFrame({"date": dt[ok], "P": pd.to_numeric(d.loc[ok, 1], errors="coerce"),
                       "CPI": pd.to_numeric(d.loc[ok, 4], errors="coerce"), "GS10": pd.to_numeric(d.loc[ok, 6], errors="coerce"),
                       "CAPE": pd.to_numeric(d.loc[ok, 12], errors="coerce")})
    c = df.dropna(subset=["CAPE"])
    print("CAPE last", c.tail(3).to_string())
    ey = 100 / c["CAPE"]
    print("1/CAPE all: mean", round(ey.mean(), 2), "sd", round(ey.std(), 2), "median", round(ey.median(), 2), "p5", round(ey.quantile(.05), 2), "p95", round(ey.quantile(.95), 2), "now", round(ey.iloc[-1], 2))
    post = ey[c["date"] >= 1950]
    print("1/CAPE 1950+: mean", round(post.mean(), 2), "sd", round(post.std(), 2))
    infl = (df["CPI"] / df["CPI"].shift(120)) ** (1 / 10) * 100 - 100
    real = df["GS10"] - infl
    erp = (100 / df["CAPE"]) - real
    m = erp.dropna()
    print("ERP(1/CAPE − (GS10 − 10y 물가)) mean", round(m.mean(), 2), "sd", round(m.std(), 2), "now", round(m.iloc[-1], 2), "n", len(m))
    # 장기 수익률 상관 (실질 가격 기준)
    rp = df["P"] / df["CPI"]
    for h in (60, 120):
        f = (rp.shift(-h) / rp) ** (12 / h) * 100 - 100
        z = pd.concat([ey.reindex(df.index), f], axis=1).dropna()
        print("corr 1/CAPE vs real price ret", h, round(z.corr().iloc[0, 1], 2), "n", len(z))
except Exception as ex:
    print("SHILLER FAIL", ex)

# 3) FINRA 마진 통계
try:
    html = get("https://www.finra.org/rules-guidance/key-topics/margin-accounts/margin-statistics").text
    links = sorted(set(re.findall(r'href="([^"]+\.xlsx?)"', html)))
    print("FINRA links", links[:5])
    if links:
        u = links[0] if links[0].startswith("http") else "https://www.finra.org" + links[0]
        x = pd.read_excel(io.BytesIO(get(u).content), header=None)
        print("FINRA head", x.head(4).to_string()); print("FINRA tail", x.tail(3).to_string())
except Exception as ex:
    print("FINRA FAIL", ex)

# 4) KRX 정보데이터시스템 접근성 (키 없는 화면 자료)
for u in ["https://data.krx.co.kr/contents/MDC/MAIN/main.jspx", "https://openapi.krx.co.kr/contents/OPP/MAIN/main.jsp"]:
    try:
        print("KRX", u, get(u).status_code)
    except Exception as ex:
        print("KRX FAIL", u, ex)
