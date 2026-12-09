"""진입 타이밍 분석: 진자(백분위)와 그 뒤 시장 움직임의 관계.

모든 계산은 월말 기준. 진자 값은 그 시점까지의 데이터만으로 계산된 것이라(look-ahead 없음),
'그때 이 숫자를 봤다면 이후 어땠나'를 그대로 확인할 수 있다.

target 종류
  ret : 주가지수. 이후 h개월 수익률(%) = (P[t+h] / P[t] − 1) × 100
  chg : 금리·스프레드. 이후 h개월 변화(%p) = X[t+h] − X[t]
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import STAGES, stage_of

HORIZONS = (3, 6, 12)
LAGS = range(1, 25)
TOP = {"from": 80, "drop": 20, "window": 3}      # 탐욕 꺾임: 최근 3개월 안에 80 이상이었다가 20포인트 이상 하락
BOTTOM = {"from": 20, "rise": 20, "window": 3}   # 공포 반등: 최근 3개월 안에 20 이하였다가 20포인트 이상 상승
COOLDOWN = 12                                     # 같은 종류 신호는 12개월 안에 다시 세지 않는다


def fwd(x: pd.Series, h: int, kind: str) -> pd.Series:
    return (x.shift(-h) / x - 1) * 100 if kind == "ret" else x.shift(-h) - x


def _episodes(mask: pd.Series) -> int:
    """연속된 달을 한 구간으로 셌을 때 구간 수 (겹치는 표본이 많다는 점을 보여 주기 위함)."""
    m = mask.fillna(False).astype(int)
    return int(((m.diff().fillna(m.iloc[0] if len(m) else 0)) == 1).sum())


def forward_table(p: pd.Series, x: pd.Series, kind: str) -> list[dict]:
    stage = p.map(lambda v: stage_of(v)[0])
    rows = []
    for _, name, _ in STAGES + [(None, "전체 평균", None)]:
        mask = (stage == name) if name != "전체 평균" else p.notna()
        row = {"stage": name, "episodes": _episodes(mask)}
        for h in HORIZONS:
            f = fwd(x, h, kind).reindex(p.index)[mask].dropna()
            row[f"h{h}"] = None if f.empty else {
                "mean": round(float(f.mean()), 2), "median": round(float(f.median()), 2),
                "up": round(float((f > 0).mean() * 100)), "n": int(len(f))}
        if row["h12"] or row["h3"]:
            rows.append(row)
    return rows


def lag_corr(p: pd.Series, x: pd.Series, kind: str) -> list:
    """진자 수준과 '이후 k개월 누적 변화'의 상관계수 (k = 1..24)."""
    out = []
    for k in LAGS:
        d = pd.concat([p, fwd(x, k, kind).reindex(p.index)], axis=1).dropna()
        out.append(None if len(d) < 36 else round(float(d.corr().iloc[0, 1]), 2))
    return out


def signals(p: pd.Series) -> dict[str, list[pd.Timestamp]]:
    p = p.dropna()
    hi = p.rolling(TOP["window"] + 1, min_periods=1).max()
    lo = p.rolling(BOTTOM["window"] + 1, min_periods=1).min()
    raw = {"top": p[(hi >= TOP["from"]) & (p <= hi - TOP["drop"])].index,
           "bottom": p[(lo <= BOTTOM["from"]) & (p >= lo + BOTTOM["rise"])].index}
    out = {}
    for k, idx in raw.items():
        kept, last = [], None
        for t in idx:
            if last is None or (t.to_period("M") - last.to_period("M")).n >= COOLDOWN:
                kept.append(t); last = t
        out[k] = kept
    return out


def event_rows(p: pd.Series, t_list, eq: pd.Series | None, others: dict[str, tuple[pd.Series, str]], kind: str):
    """신호가 난 달마다: 이후 12개월 수익률, 24개월 안의 최대 낙폭과 바닥까지 걸린 개월, 금리·스프레드 변화."""
    rows = []
    for t in t_list:
        win = p.loc[:t].iloc[-(TOP["window"] + 1):]
        r = {"date": f"{t:%Y-%m}", "p": round(float(p[t]), 1),
             "p_ref": round(float(win.max() if kind == "top" else win.min()), 1)}
        if eq is not None and t in eq.index and not pd.isna(eq[t]):
            path = eq.loc[t:].iloc[:25]
            r["ret12"] = round((float(path.iloc[12]) / float(eq[t]) - 1) * 100, 1) if len(path) > 12 else None
            rel = path / float(eq[t]) - 1
            r["mdd24"] = round(float(rel.min()) * 100, 1)
            r["trough_m"] = int(rel.values.argmin())
            r["complete"] = len(path) > 24
        for key, (x, k) in others.items():
            f = fwd(x, 12, k)
            r[key] = None if t not in f.index or pd.isna(f[t]) else round(float(f[t]), 2)
        rows.append(r)
    return rows


def analyze(p: pd.Series, targets: dict[str, dict], sig_p: pd.Series | None = None) -> dict:
    """targets: key -> {"name", "kind", "unit", "series"} (월말 시계열, p 와 같은 달력).
    p = 진자 원점수(단계별 표·시차 상관). sig_p = 꺾임·반등 신호에 쓸 시계열(규칙 재설계 전까지 예전 백분위)."""
    p = p.dropna()
    sp = p if sig_p is None else sig_p.dropna()
    out = {"targets": [{k: v[k] for k in ("key", "name", "kind", "unit")} for v in targets.values()],
           "horizons": list(HORIZONS), "lags": list(LAGS), "forward": {}, "lagcorr": {},
           "rules": {"top": TOP, "bottom": BOTTOM, "cooldown": COOLDOWN},
           "p_start": f"{p.index[0]:%Y-%m}" if len(p) else None}
    for key, t in targets.items():
        x = t["series"].reindex(p.index.union(t["series"].index)).sort_index()
        x = x.reindex(pd.date_range(min(x.index[0], p.index[0]), x.index[-1], freq="ME"))
        pp = p.reindex(x.index)
        out["forward"][key] = forward_table(pp, x, t["kind"])
        out["lagcorr"][key] = lag_corr(pp, x, t["kind"])
    eq = next((v for v in targets.values() if v["kind"] == "ret"), None)
    others = {k: (v["series"], v["kind"]) for k, v in targets.items() if v["kind"] == "chg"}
    sig = signals(sp)
    eqs = None
    if eq is not None:
        eqs = eq["series"].reindex(pd.date_range(sp.index[0], eq["series"].index[-1], freq="ME"))
    out["events"] = {k: event_rows(sp, v, eqs, others, k) for k, v in sig.items()}
    out["signal_basis"] = "pct" if sig_p is not None else "raw"
    return out
