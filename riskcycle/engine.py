"""점수 계산.

지표 온도 → 블록 온도 → 묶음(공통·주식 전용·크레딧 전용) 온도 → 페이지 점수 → 진자.
각 지표는 한 번만 계산되고, 공통 묶음은 주식·크레딧 페이지 점수에 각각 25%로 들어가며,
진자에는 한 번만(25%) 들어간다.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .registry import BLOCKS, Indicator

MIN_HISTORY = 60          # 백분위를 내기 위한 최소 이력(개월)
# 2026-12-07 변경(YB 승인): 금리·유동성·경기(공통 블록)는 점수에서 빼고 보조지표로만 본다.
# 금리 하락·유동성 확대는 탐욕 그 자체가 아니라 '연료'이고, 위험자산 가격이 실제로 뜨거울 때만 과열 경고에 쓴다.
PENDULUM_W = {"equity": 0.5, "credit": 0.5}
# 과열 경고 v2 (2026-12-07, 결과를 보기 전에 정한 규칙)
#   연료 = '경제 대비 유동성' 블록 온도(금리−성장률, M2−GDP 증가율, 금융여건, 신용/GDP 갭)의 3개월 평균
#   연료 기억 = 지난 24개월 동안의 연료 최고값 (돈이 먼저 풀리고 1~2년 뒤 자산이 과열되는 시차)
#   열기 = 스프레드 블록과 주식 밸류에이션 블록의 평균
#   과열 점수 = √(연료 기억 × 열기)  → 둘 중 하나만 높으면 점수가 크게 오르지 않는다
#   단계: 80 이상 경고 / 70~80 주의 / 60~70 관찰 / 60 미만 없음
OVERHEAT = {"fuel_window": 24, "fuel_smooth": 3, "levels": [(80, "경고"), (70, "주의"), (60, "관찰")]}
OVERHEAT_CHECK = [  # 검증 시점: 결과를 보기 전에 정함
    ("US", "1999-06", "2000-03", "on", "닷컴 버블"), ("US", "2006-06", "2007-06", "on", "신용 버블"),
    ("US", "2021-03", "2021-12", "on", "코로나 유동성 랠리"), ("US", "2009-01", "2009-06", "off", "금융위기 바닥"),
    ("US", "2020-03", "2020-05", "off", "코로나 폭락"),
    ("KR", "2007-06", "2007-10", "on", "2007 코스피 과열"), ("KR", "2021-03", "2021-08", "on", "코로나 유동성 랠리"),
    ("KR", "2008-10", "2009-03", "off", "금융위기 바닥"), ("KR", "2020-03", "2020-05", "off", "코로나 폭락"),
]


def overheat_level(v: float) -> str:
    if pd.isna(v):
        return ""
    for cut, name in OVERHEAT["levels"]:
        if v >= cut:
            return name
    return "없음"


def overheat_check(m: str, score: pd.Series) -> list[dict]:
    out = []
    for mk, a, b, want, label in OVERHEAT_CHECK:
        if mk != m:
            continue
        x = score.loc[pd.Timestamp(a) + pd.offsets.MonthEnd(0): pd.Timestamp(b) + pd.offsets.MonthEnd(0)].dropna()
        if x.empty:
            out.append({"from": a, "to": b, "label": label, "want": want, "max": None, "level": "", "ok": None})
            continue
        lvl = overheat_level(x.max())
        ok = lvl in ("경고", "주의") if want == "on" else lvl in ("없음", "관찰")
        out.append({"from": a, "to": b, "label": label, "want": want, "max": round(float(x.max()), 1),
                    "level": lvl, "ok": bool(ok)})
    return out
# 2026-12-07 변경(YB 승인, 심층 검증 P0): 진자는 백분위가 아니라 원점수(블록 온도 평균)로 본다.
# 원점수는 온도들의 평균이라 0~100 전체를 쓰지 않으므로, 단계 경계는 미국·한국 원점수 전체 이력(2026-12 기준)의
# 5·20·80·95% 분위수(40.3·50.2·69.1·78.5)를 반올림해 한 번 정하고 고정한다. 결과를 보고 고치지 않는다.
STAGES = [(40, "극단적 공포", "공격 최대 (분할 매수)"), (50, "공포", "공격 쪽으로"),
          (70, "중간", "아무것도 하지 않음"), (80, "탐욕", "수비 쪽으로"),
          (101, "극단적 탐욕", "수비 최대")]
RAW_MID = 60   # 원점수 이력의 중앙값(59.9)
# 행동 문구는 지표 가족 중 둘 이상이 같은 쪽일 때만 보여 준다 (2026-12-07 YB 승인).
#   가족: 밸류에이션(주식 밸류에이션·위험 프리미엄 블록 평균), 크레딧(크레딧 고유), 심리(주식 심리·수급 블록)
#   같은 쪽: 탐욕 쪽이면 가족 온도 ≥ 70, 공포 쪽이면 < 50 (단계 경계와 같은 숫자)
FAMILY_HOT, FAMILY_COLD, FAMILY_MIN = 70, 50, 2
MARKS_CALLS = [  # 하워드 막스 메모 "Taking the Temperature"(2023) 등에서 밝힌 판단
    ("2000-01", "닷컴 버블 경고 (bubble.com)", "hot"),
    ("2005-05", "방어 전환 (There They Go Again)", "hot"),
    ("2007-07", "방어 유지 (It's All Good)", "hot"),
    ("2008-10", "공격적 매수 (The Limits to Negativism)", "cold"),
    ("2012-03", "비관 과잉, 긍정적 (Déjà Vu All Over Again)", "cold"),
    ("2020-03", "매수 (Nobody Knows II)", "cold"),
]


# ---------------------------------------------------------------- 기본 연산
def expanding_pct(s: pd.Series, min_n: int = MIN_HISTORY) -> pd.Series:
    """그 시점까지의 이력 안에서 현재 값의 백분위(0~100). 미래 데이터를 쓰지 않는다."""
    x = s.dropna()
    def f(v):
        past, cur = v[:-1], v[-1]
        return ((past < cur).mean() + 0.5 * (past == cur).mean()) * 100
    return x.expanding(min_n).apply(f, raw=True).reindex(s.index)


def temperature(s: pd.Series, hot: int) -> pd.Series:
    p = expanding_pct(s)
    return p if hot > 0 else 100 - p


def stage_of(p: float) -> tuple[str, str]:
    if pd.isna(p):
        return "", ""
    for cut, name, posture in STAGES:
        if p < cut:
            return name, posture
    return STAGES[-1][1], STAGES[-1][2]


def mean_available(df: pd.DataFrame, min_n: int = 1) -> pd.Series:
    return df.mean(axis=1).where(df.notna().sum(axis=1) >= min_n)


def weighted_available(parts: dict[str, pd.Series], w: dict[str, float]) -> pd.Series:
    df = pd.DataFrame(parts)
    weights = df.notna().mul(pd.Series(w)[df.columns], axis=1)
    out = (df.fillna(0) * weights).sum(axis=1) / weights.sum(axis=1)
    return out.where(weights.sum(axis=1) > 0)


# ---------------------------------------------------------------- 묶음
def group_temps(raw: pd.DataFrame, inds: list[Indicator], group: str):
    """그룹의 지표 온도, 블록 온도, 그룹 온도."""
    members = [i for i in inds if i.group == group and i.key in raw]
    temps = pd.DataFrame({i.key: temperature(raw[i.key], i.hot) for i in members}, index=raw.index)
    blocks = {}
    for b in BLOCKS[group]:
        keys = [i.key for i in members if i.block == b and i.score]
        if keys:
            blocks[b] = mean_available(temps[keys])
    blocks = pd.DataFrame(blocks, index=raw.index)
    gtemp = mean_available(blocks, min_n=min(2, max(1, blocks.shape[1])))
    return temps, blocks, gtemp


def credit_cycle(blocks: pd.DataFrame) -> pd.Series:
    """크레딧 사이클 6단계 (막스의 크레딧 사이클). 규칙 기반 v1, 검토 대상."""
    S = blocks.get("spread")
    L = blocks.get("lending")
    V = blocks.get("leverage")
    if S is None:
        return pd.Series("", index=blocks.index)
    dS = S - S.shift(6)
    out = []
    for t in blocks.index:
        s, d = S.get(t), dS.get(t)
        l = L.get(t) if L is not None else np.nan
        v = V.get(t) if V is not None else np.nan
        if pd.isna(s):
            out.append("")
        elif s <= 20 and (pd.isna(l) or l <= 30):
            out.append("5. 신용 경색")
        elif s < 50 and not pd.isna(d) and d < -10:
            out.append("4. 손실")
        elif s <= 40 and not pd.isna(d) and d > 0:
            out.append("6. 회복")
        elif s >= 80 and ((not pd.isna(l) and l >= 60) or (not pd.isna(v) and v >= 80)):
            out.append("3. 무분별한 대출")
        elif s >= 50 and (pd.isna(l) or l >= 50) and (pd.isna(d) or d >= 0):
            out.append("2. 대출 확대")
        else:
            out.append("1. 번영")
    return pd.Series(out, index=blocks.index)


# ---------------------------------------------------------------- 시장 단위
def build_market(m: str, raw: pd.DataFrame, inds: list[Indicator]) -> dict:
    inds = [i for i in inds if i.market == m]
    res = {}
    temps_all = {}
    for g in ["common", "credit", "equity"]:
        if any(i.group == g and i.key in raw for i in inds):
            temps, blocks, gtemp = group_temps(raw, inds, g)
            res[g] = {"temps": temps, "blocks": blocks, "own": gtemp}
            temps_all.update(temps.to_dict("series"))
    for g in ["credit", "equity"]:
        if g in res:
            res[g]["page"] = res[g]["own"]   # 페이지 점수 = 그 시장 고유 지표만

    # 보조지표: 유동성 환경(연료) = 금리·유동성 블록 평균, 경기 = 경기 블록
    cb = res.get("common", {}).get("blocks", pd.DataFrame(index=raw.index))
    nan = pd.Series(np.nan, index=raw.index)
    fuel = cb["excess"] if "excess" in cb else nan
    fuel_s = fuel.rolling(OVERHEAT["fuel_smooth"], min_periods=1).mean()
    fuel_mem = fuel_s.rolling(OVERHEAT["fuel_window"], min_periods=1).max()
    spread = res.get("credit", {}).get("blocks", pd.DataFrame(index=raw.index)).get("spread", nan)
    val = res.get("equity", {}).get("blocks", pd.DataFrame(index=raw.index)).get("valuation", nan)
    heat = mean_available(pd.DataFrame({"spread": spread, "valuation": val}))
    score = np.sqrt(fuel_mem * heat)
    res["aux"] = {"fuel": fuel, "fuel_mem": fuel_mem, "heat": heat, "score": score,
                  "economy": cb.get("economy", nan), "rates": cb.get("rates", nan), "liquidity": cb.get("liquidity", nan),
                  "spread": spread, "valuation": val}

    parts = {g: res[g]["own"] for g in ["equity", "credit"] if g in res}
    pend_raw = weighted_available(parts, PENDULUM_W)
    if not any(g in res for g in ["equity", "credit"]):
        pend_raw = pend_raw * np.nan
    pend = expanding_pct(pend_raw, min_n=36)
    res["pendulum"] = {"raw": pend_raw, "pct": pend, "parts": list(parts), "families": families(res)}
    if "credit" in res:
        res["credit"]["cycle"] = credit_cycle(res["credit"]["blocks"])
    res["temps"] = pd.DataFrame(temps_all, index=raw.index)
    return res


def families(res: dict) -> dict[str, pd.Series]:
    """지표 가족별 온도 시계열."""
    out = {}
    eq = res.get("equity", {}).get("blocks")
    if eq is not None:
        v = [eq[b] for b in ("valuation", "erp") if b in eq]
        if v:
            out["밸류에이션"] = mean_available(pd.concat(v, axis=1))
        if "sentiment" in eq:
            out["심리"] = eq["sentiment"]
    if "credit" in res:
        out["크레딧"] = res["credit"]["own"]
    return out


def posture_check(stage: str, fam_last: dict[str, float]) -> dict:
    """단계가 공포·탐욕일 때, 가족 중 몇 개가 같은 쪽인지. 둘 이상이면 행동 문구를 보여 준다."""
    vals = {k: v for k, v in fam_last.items() if v is not None and not pd.isna(v)}
    side = "hot" if "탐욕" in stage else "cold" if "공포" in stage else ""
    if not side:
        return {"side": "", "agree": [], "ok": True}
    agree = [k for k, v in vals.items() if (v >= FAMILY_HOT if side == "hot" else v < FAMILY_COLD)]
    return {"side": side, "agree": agree, "ok": len(agree) >= FAMILY_MIN}


def marks_check(pct: pd.Series, parts: dict | None = None) -> list[dict]:
    """pct 자리에 진자 원점수를 넣는다. 일치 = 탐욕(70+)·공포(50 미만) 단계, 방향 일치 = 중앙값(60)의 맞는 쪽."""
    out = []
    for d, label, side in MARKS_CALLS:
        t = pd.Timestamp(d) + pd.offsets.MonthEnd(0)
        v = pct.get(t, np.nan)
        if pd.isna(v):
            verdict = "데이터 없음"
        elif (side == "hot" and v >= STAGES[2][0]) or (side == "cold" and v < STAGES[1][0]):
            verdict = "일치"
        elif (side == "hot" and v >= RAW_MID) or (side == "cold" and v < RAW_MID):
            verdict = "방향 일치"
        else:
            verdict = "불일치"
        out.append({"date": d, "call": label, "expected": "탐욕(수비)" if side == "hot" else "공포(공격)",
                    "pct": None if pd.isna(v) else round(float(v)), "stage": stage_of(v)[0], "verdict": verdict,
                    "parts": {k: (None if x is None or pd.isna(x.get(t, np.nan)) else round(float(x.get(t))))
                              for k, x in (parts or {}).items()}})
    return out


def forward_by_stage(pct: pd.Series, spread: pd.Series, h: int = 12) -> list[dict]:
    fwd = (spread.shift(-h) - spread).reindex(pct.index)
    df = pd.DataFrame({"stage": pct.map(lambda v: stage_of(v)[0]), "fwd": fwd}).dropna()
    df = df[df.stage != ""]
    out = []
    for _, name, _ in STAGES:
        x = df.loc[df.stage == name, "fwd"]
        if len(x):
            out.append({"stage": name, "months": int(len(x)), "mean": round(float(x.mean()), 2),
                        "widen_share": round(float((x > 0).mean() * 100))})
    return out
