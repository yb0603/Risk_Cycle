"""데이터 수집. 각 함수는 월말 기준 pd.Series 를 돌려준다.

API 키는 환경변수(ECOS_API_KEY)로만 받는다. 오류 메시지에서 키를 지운 뒤 밖으로 낸다.
원자료는 data/cache/ 에 저장하며 이 폴더는 저장소에 올리지 않는다.
"""
from __future__ import annotations

import io
import json
import os
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
ECOS = "https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/100000/{table}/{freq}/{start}/{end}/{item}"
BIS = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_TC/2.0/Q.{cty}.N.A.M.770.A?format=csv"
FFILL = 3  # 서로 다른 주기의 시계열을 맞출 때만 쓰는 짧은 채움. 발표 지연 반영은 build.collect 에서 지표별 stale 로


def redact(msg: str) -> str:
    key = os.environ.get("ECOS_API_KEY")
    if key:
        msg = msg.replace(key, "***")
    return re.sub(r"(StatisticSearch/)[^/]+", r"\1***", msg)[:200]


def monthly(s: pd.Series) -> pd.Series:
    return s.dropna().resample("ME").last().ffill(limit=FFILL)


UA = {"User-Agent": "Mozilla/5.0 (risk-cycle personal dashboard)"}


_HOST_FAIL: dict[str, int] = {}


def _get(url: str, name: str, headers: dict | None = None) -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / name
    if not path.exists():
        host = url.split("/")[2]
        # 일시적인 지연에 대비해 두 번 더 시도. 같은 곳에서 실패가 쌓이면 한 번만 시도해 전체가 늘어지지 않게 한다.
        waits = (0,) if _HOST_FAIL.get(host, 0) >= 2 else (0, 5, 20)
        last = None
        for wait in waits:
            time.sleep(wait)
            try:
                r = requests.get(url, timeout=(10, 60), headers=headers)
                r.raise_for_status()
                path.write_text(r.text)
                break
            except requests.RequestException as e:
                last = e
        else:
            _HOST_FAIL[host] = _HOST_FAIL.get(host, 0) + 1
            raise last
    return path.read_text()


# ---------------------------------------------------------------- FRED
def _fred_raw(sid: str) -> pd.Series:
    df = pd.read_csv(io.StringIO(_get(FRED.format(sid=sid), f"fred_{sid}.csv")), na_values=".")
    return pd.Series(df.iloc[:, 1].astype(float).values, index=pd.to_datetime(df.iloc[:, 0])).dropna()


def fred(sid):
    return monthly(_fred_raw(sid))


def fred_diff(a, b):
    x, y = monthly(_fred_raw(a)).align(monthly(_fred_raw(b)), join="inner")
    return (x - y).dropna()


def fred_ratio(a, b, scale=1.0):
    x, y = monthly(_fred_raw(a)).align(monthly(_fred_raw(b)), join="inner")
    return (x / y / 1000 * scale).dropna()  # 백만달러 ÷ 십억달러 보정


def fred_pct(sid, n):
    s = _fred_raw(sid)
    return monthly(s.pct_change(n, fill_method=None) * 100)


def fred_chg(sid, n):
    return monthly(_fred_raw(sid).diff(n))


# ---------------------------------------------------------------- ECOS
def _ecos_raw(table: str, freq: str, item: str) -> pd.Series:
    key = os.environ.get("ECOS_API_KEY")
    if not key and not (CACHE / f"ecos_{table}_{freq}_{item}.json").exists():
        raise RuntimeError("ECOS_API_KEY 없음")
    fmt = {"D": "%Y%m%d", "M": "%Y%m", "Q": None}[freq]
    today = pd.Timestamp.today()
    start, end = ("19900101", today.strftime("%Y%m%d")) if freq == "D" else \
                 ("199001", today.strftime("%Y%m")) if freq == "M" else ("1990Q1", f"{today.year}Q4")
    url = ECOS.format(key=key or "", table=table, freq=freq, start=start, end=end, item=item)
    try:
        txt = _get(url, f"ecos_{table}_{freq}_{item}.json")
    except Exception as e:
        raise RuntimeError(redact(str(e))) from None
    js = json.loads(txt)
    if "StatisticSearch" not in js:
        (CACHE / f"ecos_{table}_{freq}_{item}.json").unlink(missing_ok=True)
        raise RuntimeError(f"ECOS 응답 오류 {table}/{item}: {redact(str(js.get('RESULT', ''))[:120])}")
    rows = js["StatisticSearch"]["row"]
    t = [r["TIME"] for r in rows]
    if freq == "Q":
        idx = pd.PeriodIndex([x.replace("Q", "-Q") for x in t], freq="Q").to_timestamp(how="end").normalize()
    else:
        idx = pd.to_datetime(t, format=fmt)
    v = pd.to_numeric(pd.Series([r["DATA_VALUE"] for r in rows]), errors="coerce").values
    out = pd.Series(v, index=idx).dropna().sort_index()
    out.attrs["unit"] = (rows[0].get("UNIT_NAME") or "").strip() if rows else ""
    return out


def ecos(spec):
    return monthly(_ecos_raw(*spec))


def ecos_diff(a, b):
    x, y = monthly(_ecos_raw(*a)).align(monthly(_ecos_raw(*b)), join="inner")
    return (x - y).dropna()


def ecos_pct(spec, n):
    return monthly(_ecos_raw(*spec).pct_change(n, fill_method=None) * 100)


def kr_unemp_chg():
    labor = monthly(_ecos_raw("901Y027", "M", "I61B"))
    emp = monthly(_ecos_raw("901Y027", "M", "I61BA"))
    rate = (1 - emp / labor) * 100
    return rate.diff(12).dropna()  # 원계열이라 12개월 차분으로 계절성 제거


# ---------------------------------------------------------------- BIS
def bis_credit(cty):
    df = pd.read_csv(io.StringIO(_get(BIS.format(cty=cty), f"bis_tc_{cty}.csv")))
    idx = pd.PeriodIndex(df["TIME_PERIOD"], freq="Q").to_timestamp(how="end").normalize()
    return monthly(pd.Series(df["OBS_VALUE"].astype(float).values, index=idx).sort_index())


# ---------------------------------------------------------------- 시장 지수 (참고용, 점수 미반영)
def yahoo_daily(sym: str, adj: bool = False) -> pd.Series:
    """Yahoo Finance 일별 종가. adj=True 면 분배금 재투자 반영 가격(총수익)."""
    # range=max 로 요청하면 일별 대신 월·분기 간격으로 내려오므로 기간을 직접 준다
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
           f"?period1=0&period2={int(time.time())}&interval=1d&events=div%2Csplit")
    res = json.loads(_get(url, f"yahoo_{sym}.json", UA))["chart"]["result"][0]
    ind = res["indicators"]
    v = ind["adjclose"][0]["adjclose"] if adj and ind.get("adjclose") else ind["quote"][0]["close"]
    idx = pd.to_datetime(res["timestamp"], unit="s") + pd.Timedelta(hours=9 if sym.endswith(".KS") else 0)
    return pd.Series(v, index=idx.normalize(), dtype=float).dropna().groupby(level=0).last()


def naver_daily(sym: str) -> pd.Series:
    """네이버 금융 지수 일별 종가 (KOSPI200 등)."""
    url = (f"https://api.finance.naver.com/siseJson.naver?symbol={sym}&requestType=1"
           f"&startTime=19900101&endTime={pd.Timestamp.today():%Y%m%d}&timeframe=day")
    rows = [l.strip().rstrip(",") for l in _get(url, f"naver_{sym}.txt", UA).splitlines() if l.strip().startswith('["')]
    data = [json.loads(l.replace("'", '"')) for l in rows]
    return pd.Series([d[4] for d in data], index=pd.to_datetime([d[0] for d in data]), dtype=float)


# ---------------------------------------------------------------- 주식 지표
UNIT_WON = {"원": 1, "천원": 1e3, "백만원": 1e6, "십억원": 1e9, "억원": 1e8, "조원": 1e12}


def _won(s: pd.Series) -> pd.Series:
    """ECOS 금액 시계열을 원 단위로. 단위를 모르면 오류로 알린다(잘못된 비율을 내지 않도록)."""
    u = s.attrs.get("unit", "")
    if u not in UNIT_WON:
        raise RuntimeError(f"ECOS 단위 미확인: {u!r}")
    return s * UNIT_WON[u]


def _get_bytes(url: str, name: str) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / name
    if not path.exists():
        r = requests.get(url, timeout=(10, 90), headers=UA)
        r.raise_for_status()
        path.write_bytes(r.content)
    return path.read_bytes()


SHILLER = ["https://img1.wsimg.com/blobby/go/e5e77e0b-59d1-44d9-ab25-4763ac982e53/downloads/ie_data.xls",
           "http://www.econ.yale.edu/~shiller/data/ie_data.xls"]


def _shiller() -> pd.DataFrame:
    """Shiller ie_data.xls 의 월별 S&P 가격·CPI·CAPE. 두 사본 중 최신 날짜까지 있는 쪽을 쓴다."""
    best = None
    for k, url in enumerate(SHILLER):
        try:
            raw = pd.read_excel(io.BytesIO(_get_bytes(url, f"shiller_{k}.xls")), sheet_name="Data", header=None, skiprows=8)
        except Exception:
            continue
        d = pd.to_numeric(raw[0], errors="coerce")
        ok = d.notna()
        y = d[ok].astype(int)
        mth = ((d[ok] - y) * 100).round().astype(int)
        df = pd.DataFrame({"P": pd.to_numeric(raw.loc[ok, 1], errors="coerce").values,
                           "CPI": pd.to_numeric(raw.loc[ok, 4], errors="coerce").values,
                           "CAPE": pd.to_numeric(raw.loc[ok, 12], errors="coerce").values},
                          index=pd.to_datetime(dict(year=y.values, month=mth.values, day=1)) + pd.offsets.MonthEnd(0))
        if best is None or df["CAPE"].last_valid_index() > best["CAPE"].last_valid_index():
            best = df
    if best is None:
        raise RuntimeError("Shiller 자료를 받지 못함")
    return best


def us_cape() -> pd.Series:
    """Shiller CAPE. 자료가 끝난 뒤는 '10년 평균 실질이익이 그대로'라고 보고 실질 주가 변화로 연장 추정한다."""
    sh = _shiller()
    cape = sh["CAPE"].dropna()
    last = cape.index[-1]
    px = monthly(yahoo_daily("^GSPC"))
    cpi = monthly(_fred_raw("CPIAUCSL"))
    real = (px / cpi).dropna()
    if last in real.index:
        ext = cape.iloc[-1] * real.loc[last:] / real.loc[last]
        cape = pd.concat([cape, ext.iloc[1:]])
    cape.attrs["extended_from"] = f"{last:%Y-%m}"
    return cape


def us_erp() -> pd.Series:
    """주식 위험 프리미엄 = CAPE 이익수익률(100/CAPE) − 10년 실질금리."""
    x, y = (100 / us_cape()).align(fred("DFII10"), join="inner")
    return (x - y).dropna()


def kospi_vol() -> pd.Series:
    """코스피 3개월(63거래일) 실현 변동성, 연율 %."""
    px = _ecos_raw("802Y001", "D", "0001000")
    r = np.log(px).diff()
    return monthly(r.rolling(63).std() * np.sqrt(252) * 100)


def _kr_mcap() -> pd.Series:
    """코스피 + 코스닥 시가총액(원)."""
    a = _won(_ecos_raw("901Y014", "M", "1040000"))
    b = _won(_ecos_raw("901Y014", "M", "2040000"))
    return monthly(a).add(monthly(b), fill_value=0)


def kr_buffett() -> pd.Series:
    """코스피 시가총액 ÷ 명목 GDP(계절조정 분기 × 4) × 100."""
    cap = monthly(_won(_ecos_raw("901Y014", "M", "1040000")))
    gdp = monthly(_won(_ecos_raw("200Y107", "Q", "10601")) * 4)
    x, y = cap.align(gdp, join="inner")
    return (x / y * 100).dropna()


def kr_margin() -> pd.Series:
    """신용융자 잔고 ÷ (코스피+코스닥 시가총액) × 100."""
    x, y = monthly(_won(_ecos_raw("901Y056", "M", "S23E"))).align(_kr_mcap(), join="inner")
    return (x / y * 100).dropna()


def kr_erp() -> pd.Series:
    """코스피 이익수익률(100/PER) − (국고 10년 − 기대인플레이션)."""
    per = ecos(("901Y014", "M", "1110000"))
    real = ecos_diff(("817Y002", "D", "010220000"), ("511Y003", "M", "FMB"))
    x, y = (100 / per).align(real, join="inner")
    return (x - y).dropna()


# ---------------------------------------------------------------- 경제 대비 유동성
def _ngdp_growth(cty: str) -> pd.Series:
    """명목 GDP 전년 동기 대비 증가율(%), 분기 → 월."""
    if cty == "US":
        g = _fred_raw("GDP")
    else:
        g = _ecos_raw("200Y107", "Q", "10601")
    return monthly(g.pct_change(4, fill_method=None) * 100)


def r_minus_g(cty: str) -> pd.Series:
    r = fred("DGS10") if cty == "US" else ecos(("817Y002", "D", "010220000"))
    x, y = r.align(_ngdp_growth(cty).ffill(limit=FFILL), join="inner")
    return (x - y).dropna()


def m2_minus_gdp(cty: str) -> pd.Series:
    m2 = fred_pct("M2SL", 12) if cty == "US" else ecos_pct(("161Y005", "M", "BBHS00"), 12)
    x, y = m2.align(_ngdp_growth(cty).ffill(limit=FFILL), join="inner")
    return (x - y).dropna()


BIS_GAP = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CREDIT_GAP/1.0/Q.{cty}.P.A.C?format=csv"


def bis_gap(cty: str) -> pd.Series:
    """BIS 민간 비금융부문 신용/GDP 갭(%p, 실제 비율 − HP 추세)."""
    df = pd.read_csv(io.StringIO(_get(BIS_GAP.format(cty=cty), f"bis_gap_{cty}.csv")))
    idx = pd.PeriodIndex(df["TIME_PERIOD"], freq="Q").to_timestamp(how="end").normalize()
    return monthly(pd.Series(df["OBS_VALUE"].astype(float).values, index=idx).sort_index())


FUNCS = {f.__name__: f for f in [fred, fred_diff, fred_ratio, fred_pct, fred_chg,
                                  ecos, ecos_diff, ecos_pct, kr_unemp_chg, bis_credit,
                                  us_cape, us_erp, kospi_vol, kr_buffett, kr_margin, kr_erp,
                                  r_minus_g, m2_minus_gdp, bis_gap]}


def load(fetch: tuple) -> pd.Series:
    name, *args = fetch
    s = FUNCS[name](*args)
    s.index = s.index.normalize()
    return s
