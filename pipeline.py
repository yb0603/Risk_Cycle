"""리스크 프리미엄 왜곡 & 사이클 위치 파이프라인.

수집(FRED·ECOS) → 월말 정렬 → 확장창 z-점수 → 지수 3개 → 신호·사이클 국면 → 대시보드 데이터

  RPI (Risk Premium Index)  : 프리미엄 지표 z 평균. + 두꺼움(공포), − 얇음(안일)
  FRI (Fundamental Risk Idx): 펀더멘털 지표 z 평균. + 실제 위험 증가
  왜곡 Gap = RPI − FRI       : ≤ −1 과열 신호, ≥ +1 진입 신호
  사이클 국면                : RPI 수준(x) × RPI 6개월 변화(y) 4분면

실행:
    pip install -r requirements.txt
    export ECOS_API_KEY=...     # 없으면 한국 지표 중 ECOS 항목은 건너뜀
    python pipeline.py          # docs/data.json, output/report.md 생성
    python pipeline.py --demo   # 합성 데이터로 대시보드 확인(네트워크 불필요)

설계 메모:
- 룩어헤드 방지: 각 시점의 z-점수는 그 시점까지의 이력(확장창, 최소 60개월)만으로 계산.
- 혼합 주기는 월말로 맞추고, 분기 지표는 발표 지연을 감안해 최대 6개월 앞값을 쓴다.
- 지수는 지표 단순평균. 같은 정보를 담은 지표(예: NFCI 전체 = 스프레드 포함)는 이중계산을 피하려 제외했다.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from indicators import ALL, ENTRY, OVERHEAT, Indicator

ROOT = Path(__file__).parent
CACHE = ROOT / "data"
OUT = ROOT / "output"
DOCS = ROOT / "docs"
START = "1986-01-01"
MIN_HISTORY = 60
Z_CLIP = 3.0
MOMENTUM = 6  # 사이클 국면용 RPI 변화 기간(개월)
LAST_OBS: dict[str, str] = {}  # 앞값 채우기 전 실제 마지막 관측월

FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
ECOS_URL = ("https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/100000/"
            "{table}/{freq}/{start}/{end}/{item}")


# ------------------------------------------------------------------ 수집
def fetch_fred(sid: str) -> pd.Series:
    path = CACHE / f"fred_{sid}.csv"
    if not path.exists():
        r = requests.get(FRED_URL.format(sid=sid), timeout=60)
        r.raise_for_status()
        path.write_text(r.text)
    df = pd.read_csv(path, na_values=".")
    return pd.Series(df.iloc[:, 1].astype(float).values, index=pd.to_datetime(df.iloc[:, 0])).dropna()


def fetch_ecos(table: str, freq: str, item: str) -> pd.Series:
    path = CACHE / f"ecos_{table}_{freq}_{item}.csv"
    if not path.exists():
        key = os.environ.get("ECOS_API_KEY")
        if not key:
            raise RuntimeError("ECOS_API_KEY 없음")
        fmt = {"D": "%Y%m%d", "M": "%Y%m"}[freq]
        url = ECOS_URL.format(key=key, table=table, freq=freq, item=item,
                              start=pd.Timestamp("1995-01-01").strftime(fmt),
                              end=pd.Timestamp.today().strftime(fmt))
        js = requests.get(url, timeout=60).json()
        if "StatisticSearch" not in js:
            raise RuntimeError(f"ECOS 오류: {js.get('RESULT', js)}")
        rows = js["StatisticSearch"]["row"]
        pd.DataFrame({"date": [r["TIME"] for r in rows],
                      "value": [r["DATA_VALUE"] for r in rows]}).to_csv(path, index=False)
    df = pd.read_csv(path, dtype={"date": str})
    idx = pd.to_datetime(df["date"], format="%Y%m%d" if freq == "D" else "%Y%m")
    return pd.Series(pd.to_numeric(df["value"], errors="coerce").values, index=idx).dropna()


def to_monthly(s: pd.Series) -> pd.Series:
    return s.resample("ME").last().ffill(limit=6)


def load(ind: Indicator) -> pd.Series:
    """code 문법: A-B (차), A/B (비율), 끝에 :chgN (N관측 차분) 또는 :pctN (N관측 변화율 %)."""
    code, transform = (ind.code.split(":") + [None])[:2]
    if ind.source == "ecos":
        table, freq, items = code.split("/")
        names, op = items.split("-"), ("-" if "-" in items else None)
        parts = [fetch_ecos(table, freq, n) for n in names]
    else:
        op = "-" if "-" in code else "/" if "/" in code else None
        parts = [fetch_fred(p) for p in re.split(r"[-/]", code)]

    if op:
        a, b = (to_monthly(p) for p in parts) if not transform else parts
        a, b = a.align(b, join="inner")
        s = a - b if op == "-" else a / b
    else:
        s = parts[0]
    if transform:
        n = int(re.findall(r"\d+", transform)[0])
        s = s.diff(n) if transform.startswith("chg") else s.pct_change(n) * 100
    return to_monthly(s.dropna())


# ------------------------------------------------------------------ 계산
def expanding_z(s: pd.Series) -> pd.Series:
    x = s.dropna()
    mu, sd = x.expanding(MIN_HISTORY).mean(), x.expanding(MIN_HISTORY).std()
    return ((x - mu) / sd).clip(-Z_CLIP, Z_CLIP).reindex(s.index)


def expanding_pct(s: pd.Series) -> pd.Series:
    x = s.dropna()
    return x.expanding(MIN_HISTORY).apply(lambda v: (v[:-1] < v[-1]).mean() * 100, raw=True).reindex(s.index)


def phase(rpi: float, d: float) -> str:
    if pd.isna(rpi) or pd.isna(d):
        return ""
    if rpi < 0:
        return "확장·과열" if d <= 0 else "하강 초입"
    return "위기·침체" if d > 0 else "회복"


def signal(gap: float) -> str:
    if pd.isna(gap):
        return ""
    return "과열" if gap <= OVERHEAT else ("진입" if gap >= ENTRY else "중립")


def build_market(m: str, raw: pd.DataFrame, meta: pd.DataFrame) -> dict:
    cols = [k for k in meta.index if meta.at[k, "market"] == m]
    z = raw[cols].apply(expanding_z).mul(meta.loc[cols, "sign"], axis=1)
    pct = raw[cols].apply(expanding_pct)
    prem = [k for k in cols if meta.at[k, "role"] == "premium"]
    fund = [k for k in cols if meta.at[k, "role"] == "fundamental"]

    rpi = z[prem].mean(axis=1).where(z[prem].notna().sum(axis=1) >= min(2, len(prem)))
    fri = z[fund].mean(axis=1).where(z[fund].notna().sum(axis=1) >= 1) if fund else pd.Series(np.nan, z.index)
    gap = rpi - fri.fillna(0)            # 펀더멘털 지표가 없으면 '중립(0)'으로 간주
    d_rpi = rpi - rpi.shift(MOMENTUM)
    df = pd.DataFrame({"rpi": rpi, "fri": fri, "gap": gap, "d_rpi": d_rpi}).dropna(subset=["rpi"])
    df["phase"] = [phase(a, b) for a, b in zip(df["rpi"], df["d_rpi"])]
    df["signal"] = df["gap"].map(signal)

    head = prem[0]  # 대표 스프레드 (US: HY OAS, KR: AA-)
    bt = backtest(df, raw[head])

    last = df.iloc[-1]
    inds = []
    for k in cols:
        s = raw[k].dropna()
        if s.empty:
            continue
        p_, z_ = pct[k].dropna(), z[k].dropna()
        inds.append({
            "name": meta.at[k, "name"], "role": meta.at[k, "role"], "unit": meta.at[k, "unit"],
            "note": meta.at[k, "note"], "date": LAST_OBS.get(k, f"{s.index[-1]:%Y-%m}"), "value": round(float(s.iloc[-1]) * meta.at[k, "scale"], 3),
            "pct": None if p_.empty else round(float(p_.iloc[-1])),
            "z": None if z_.empty else round(float(z_.iloc[-1]), 2),
        })
    r = lambda s: [None if pd.isna(v) else round(float(v), 3) for v in s]
    return {
        "latest": {"date": f"{df.index[-1]:%Y-%m}", "rpi": r([last.rpi])[0], "fri": r([last.fri])[0],
                   "gap": r([last.gap])[0], "d_rpi": r([last.d_rpi])[0],
                   "phase": last.phase, "signal": last.signal},
        "series": {"dates": [f"{d:%Y-%m}" for d in df.index], "rpi": r(df.rpi), "fri": r(df.fri),
                   "gap": r(df.gap), "d_rpi": r(df.d_rpi), "signal": list(df.signal),
                   "headline_name": meta.at[head, "name"],
                   "headline": r(raw[head].reindex(df.index))},
        "indicators": inds,
        "backtest": bt,
        "has_fundamentals": bool(fund and df["fri"].notna().any()),
    }


def backtest(df: pd.DataFrame, spread: pd.Series, h: int = 12) -> list[dict]:
    """신호별 향후 12개월 대표 스프레드 변화. 과열 뒤엔 확대(+), 진입 뒤엔 축소(−)가 나와야 한다."""
    fwd = (spread.shift(-h) - spread).reindex(df.index)
    t = pd.DataFrame({"signal": df["signal"], "fwd": fwd}).dropna()
    out = []
    for sig in ["과열", "중립", "진입"]:
        x = t.loc[t.signal == sig, "fwd"]
        if len(x):
            out.append({"signal": sig, "months": int(len(x)), "mean": round(float(x.mean()), 2),
                        "hit": round(float(((x > 0) if sig == "과열" else (x < 0)).mean() * 100))})
    return out


# ------------------------------------------------------------------ 실행
def redact(msg: str) -> str:
    """오류 메시지에 섞일 수 있는 API 키를 지운다. 결과는 공개 페이지(docs/data.json)에 실리기 때문."""
    key = os.environ.get("ECOS_API_KEY")
    msg = msg.replace(key, "***") if key else msg
    return re.sub(r"(StatisticSearch/)[^/]+", r"\1***", msg)[:200]


def collect() -> tuple[pd.DataFrame, list[str]]:
    CACHE.mkdir(exist_ok=True)
    raw, failed = {}, []
    for ind in ALL:
        try:
            raw[ind.key] = load(ind)
            LAST_OBS[ind.key] = f"{raw[ind.key].dropna().index[-1]:%Y-%m}"
        except Exception as e:  # 한 지표 실패로 전체를 멈추지 않는다
            failed.append(f"{ind.name}: {redact(str(e))}")
    return pd.DataFrame(raw).loc[START:].ffill(limit=6), failed


def demo_data() -> pd.DataFrame:
    """네트워크 없이 대시보드를 확인하기 위한 합성 데이터(실제 값 아님)."""
    rng = np.random.default_rng(7)
    idx = pd.date_range("1996-01-31", "2026-11-30", freq="ME")
    n = len(idx)
    cyc = np.sin(np.linspace(0, 7 * np.pi, n))
    out = {}
    for ind in ALL:
        base = cyc * (1 if ind.role == "premium" else -0.6) + np.cumsum(rng.normal(0, .08, n))
        out[ind.key] = base * ind.sign + rng.normal(0, .3, n)
    return pd.DataFrame(out, index=idx)


def main():
    demo = "--demo" in sys.argv
    raw, failed = (demo_data(), []) if demo else collect()
    meta = pd.DataFrame([vars(i) for i in ALL]).set_index("key").loc[raw.columns]
    # 프리미엄 지표가 하나도 없는 시장은 신호를 낼 수 없으므로 건너뛴다
    markets = {}
    for m in ["US", "KR"]:
        prem = [k for k in meta.index if meta.at[k, "market"] == m and meta.at[k, "role"] == "premium"]
        if prem and raw[prem].notna().any().any():
            markets[m] = build_market(m, raw, meta)
        else:
            failed.append(f"{m}: 프리미엄 지표가 없어 신호 계산 생략")
    if not markets:
        sys.exit("수집된 지표가 없습니다: " + " / ".join(failed))

    DOCS.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    payload = {"generated": f"{pd.Timestamp.today():%Y-%m-%d}", "demo": demo,
               "thresholds": {"overheat": OVERHEAT, "entry": ENTRY}, "failed": failed, "markets": markets}
    (DOCS / "data.json").write_text(json.dumps(payload, ensure_ascii=False))
    raw.to_csv(OUT / "raw_monthly.csv")
    write_report(payload)
    print((OUT / "report.md").read_text())


def write_report(p: dict):
    L = [f"# 리스크 프리미엄 왜곡 리포트 ({p['generated']}{', 합성 데이터' if p['demo'] else ''})", ""]
    for m, d in p["markets"].items():
        a = d["latest"]
        L += [f"## {m} ({a['date']}): 신호 **{a['signal']}**, 사이클 **{a['phase']}**", "",
              f"- 프리미엄 지수 RPI {a['rpi']:+.2f}, 펀더멘털 지수 FRI "
              f"{'-' if a['fri'] is None else f'{a['fri']:+.2f}'}, 왜곡 {a['gap']:+.2f}", "",
              "| 지표 | 구분 | 최근 | 백분위 | z |", "| --- | --- | --- | --- | --- |"]
        L += [f"| {i['name']} | {i['role']} | {i['value']} {i['unit']} | "
              f"{'-' if i['pct'] is None else str(i['pct']) + '%'} | {'-' if i['z'] is None else i['z']} |"
              for i in d["indicators"]]
        if d["backtest"]:
            L += ["", f"백테스트: 신호별 향후 12개월 {d['series']['headline_name']} 변화", "",
                  "| 신호 | 개월 | 평균 변화 | 적중률 |", "| --- | --- | --- | --- |"]
            L += [f"| {b['signal']} | {b['months']} | {b['mean']:+.2f} | {b['hit']}% |" for b in d["backtest"]]
        L.append("")
    if p["failed"]:
        L += ["## 수집 실패", ""] + [f"- {f}" for f in p["failed"]]
    (OUT / "report.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
