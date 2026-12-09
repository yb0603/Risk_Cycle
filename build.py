"""데이터 수집 → 점수 계산 → docs/data/*.json 생성.

    python build.py            # 실제 데이터 (ECOS_API_KEY 환경변수 필요, 없으면 한국 일부 생략)
    python build.py --demo     # 합성 데이터 (화면 확인용, 실제 값 아님)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from riskcycle import engine, timing
from riskcycle.registry import BLOCKS, GROUPS, REGISTRY
from riskcycle.markets import INDICES
from riskcycle.sources import FFILL as sources_ffill, ecos, fred, load, monthly, naver_daily, redact, yahoo_daily

ROOT = Path(__file__).parent
START = "1980-01-01"
LAGS: dict[str, list[str]] = {}   # 지표별로 적용한 발표 시차 (화면 설명용)


def collect():
    raw, failed, last = {}, [], {}
    for ind in REGISTRY:
        try:
            s = load(ind.fetch)
            raw[ind.key] = s
            last[ind.key] = f"{s.dropna().index[-1]:%Y-%m}"
            LAGS[ind.key] = s.attrs.get("lags", [])
        except Exception as e:  # 한 지표 실패로 전체를 멈추지 않는다
            failed.append(f"{ind.market} {ind.name}: {redact(str(e))}")
    # 미래 날짜(전망치 등)가 섞이지 않도록 이번 달까지만 사용
    end = pd.Timestamp.today().normalize() + pd.offsets.MonthEnd(0)
    df = pd.DataFrame(raw).sort_index().loc[START:end]
    df = df.reindex(pd.date_range(df.index[0], end, freq="ME"))
    # 지표마다 마지막 값을 쓸 수 있는 기간(stale)까지 채운다. 블록이 들쭉날쭉 빠지면 평균이 튀기 때문.
    keys = {i.key: i for i in REGISTRY}
    for c in df.columns:
        df[c] = df[c].ffill(limit=max(keys[c].stale - sources_ffill, 0))
    return df, failed, last


def demo():
    rng = np.random.default_rng(3)
    idx = pd.date_range("1985-01-31", "2026-11-30", freq="ME")
    cyc = np.sin(np.linspace(0, 9 * np.pi, len(idx)))
    df = pd.DataFrame({i.key: (cyc * -i.hot + np.cumsum(rng.normal(0, .05, len(idx))) + rng.normal(0, .25, len(idx)))
                       for i in REGISTRY}, index=idx)
    return df, [], {k: "2026-11" for k in df}


def r(s, nd=1):
    return [None if pd.isna(v) else round(float(v), nd) for v in s]


def last_val(s):
    s = s.dropna()
    return (None, None) if s.empty else (round(float(s.iloc[-1]), 1), f"{s.index[-1]:%Y-%m}")


# 산식 설명용 이름표 (코드 → 사람이 읽는 이름)
NAMES = {
    "DFII10": "10년 물가연동국채 금리", "DGS10": "10년 국채 금리", "DGS3MO": "3개월 국채 금리",
    "M2SL": "M2 통화량", "WALCL": "연준 총자산", "UNRATE": "실업률", "AAA10Y": "Aaa 회사채 금리 − 10년 국채 금리",
    "BAA": "Baa 회사채 금리", "AAA": "Aaa 회사채 금리", "CPF3M": "3개월 금융 CP 금리", "TB3MS": "3개월 T-bill 금리",
    "BAMLH0A0HYM2": "하이일드 OAS", "BAMLC0A0CM": "투자등급 OAS", "BAA10Y": "Baa 회사채 금리 − 10년 국채 금리",
    "CORBLACBS": "은행 기업대출 상각률(연율)", "BCNSDODNS": "비금융기업 부채 잔액", "GDP": "명목 GDP(연율)",
    "DRTSCILM": "대출기준을 강화한 은행 비율 − 완화한 은행 비율", "DEXKOUS": "원/달러 환율",
    "010220000": "국고채 10년 금리", "010200000": "국고채 3년 금리", "010300000": "회사채 AA- 3년 금리",
    "010320000": "회사채 BBB- 3년 금리", "010502000": "CD 91일 금리", "010503000": "CP 91일 금리",
    "FMB": "기대인플레이션율", "BBHS00": "M2 통화량", "I16E": "선행지수 순환변동치",
    "NFCI": "시카고 연은 금융여건지수(높을수록 긴축)", "AA01": "대출태도지수(대기업)", "BB01": "신용위험지수(대기업)",
}


def _nm(x):
    code = x[2] if isinstance(x, tuple) else x
    src = f"ECOS {x[0]}" if isinstance(x, tuple) else f"FRED {x}"
    return f"{NAMES.get(code, code)} ({src})"


def formula(fetch) -> str:
    f, *a = fetch
    if f in ("fred", "ecos"):
        return _nm(a[0])
    if f in ("fred_diff", "ecos_diff"):
        return f"{_nm(a[0])} − {_nm(a[1])}"
    if f == "fred_ratio":
        return f"{_nm(a[0])} ÷ {_nm(a[1])} × 100"
    if f in ("fred_pct", "ecos_pct"):
        return f"({_nm(a[0])} ÷ 1년 전 값 − 1) × 100"
    if f == "fred_chg":
        return f"{_nm(a[0])} − 12개월 전 값"
    if f == "kr_unemp_chg":
        return "실업률 = (1 − 취업자 ÷ 경제활동인구) × 100 (ECOS 901Y027), 그 값 − 12개월 전 값"
    custom = {
        "us_cape": "S&P 500 실질 주가 ÷ 지난 10년 평균 실질 이익 (Shiller 자료). 자료가 끝난 뒤는 CAPE × (실질 주가 ÷ 마지막 달 실질 주가)로 연장",
        "us_erp": "100 ÷ CAPE − 10년 물가연동국채 금리 (FRED DFII10)",
        "kospi_vol": "코스피 일별 로그수익률의 최근 63거래일 표준편차 × √252 × 100 (ECOS 802Y001)",
        "kr_buffett": "코스피 시가총액 ÷ (계절조정 명목 GDP 분기값 × 4) × 100 (ECOS 901Y014, 200Y107)",
        "kr_margin": "신용융자 잔고 ÷ (코스피 + 코스닥 시가총액) × 100 (ECOS 901Y056, 901Y014)",
        "kr_erp": "100 ÷ 코스피 PER − (국고 10년 금리 − 기대인플레이션율) (ECOS 901Y014, 817Y002, 511Y003)",
    }
    if f in custom:
        return custom[f]
    if f == "r_minus_g":
        return ("10년 국채 금리 − 명목 GDP 전년 대비 성장률 (FRED DGS10, GDP)" if a[0] == "US"
                else "국고 10년 금리 − 명목 GDP 전년 대비 성장률 (ECOS 817Y002, 200Y107)")
    if f == "m2_minus_gdp":
        return ("M2 전년 대비 증가율 − 명목 GDP 전년 대비 성장률 (FRED M2SL, GDP)" if a[0] == "US"
                else "M2 전년 대비 증가율 − 명목 GDP 전년 대비 성장률 (ECOS 161Y005, 200Y107)")
    if f == "bis_gap":
        return "민간 비금융부문 신용/GDP 비율 − 그 장기 추세(HP 필터) (BIS 신용갭 통계, 분기)"
    if f == "bis_credit":
        return "비금융기업 신용 잔액 ÷ GDP × 100 (BIS 총신용 통계, 분기)"
    return str(fetch)


def temp_calc(s: pd.Series, hot: int, min_n: int = engine.MIN_HISTORY):
    """최근 온도가 어떻게 나왔는지: 과거 몇 개월 중 몇 개월보다 높은가."""
    x = s.dropna()
    if len(x) <= min_n:
        return None
    past, cur = x.iloc[:-1], x.iloc[-1]
    below, equal = int((past < cur).sum()), int((past == cur).sum())
    pct = (below + 0.5 * equal) / len(past) * 100
    return {"n": len(past), "from": f"{past.index[0]:%Y-%m}", "to": f"{past.index[-1]:%Y-%m}",
            "below": below, "equal": equal, "pct": round(pct, 1), "temp": round(pct if hot > 0 else 100 - pct, 1)}


def indicator_rows(raw, temps, market, group, last):
    rows = []
    for i in REGISTRY:
        if i.market != market or i.group != group or i.key not in raw or raw[i.key].dropna().empty:
            continue
        s = raw[i.key].dropna()
        t = temps[i.key].dropna() if i.key in temps else pd.Series(dtype=float)
        rows.append({"key": i.key, "name": i.name, "block": BLOCKS[group][i.block], "unit": i.unit,
                     "value": round(float(s.iloc[-1]), 2), "date": last.get(i.key, f"{s.index[-1]:%Y-%m}"),
                     "temp": None if t.empty else round(float(t.iloc[-1])), "score": i.score,
                     "why": i.why, "source": i.source, "status": i.status, "hot": i.hot,
                     # 상세 보기 그래프용: series.dates 와 같은 길이
                     "formula": formula(i.fetch), "lags": LAGS.get(i.key, []), "calc": temp_calc(raw[i.key], i.hot) if i.score else None,
                     "hist": {"value": r(raw[i.key], 3), "temp": r(temps[i.key], 0) if i.key in temps else []}})
    return rows



def index_rows(index: pd.DatetimeIndex, is_demo: bool):
    """시장 지수 참고표: 최근값, 1개월·1년·연초 대비, 고점 대비 하락률 + 월별 그래프용 값."""
    out, failed, series = {"US": [], "KR": []}, [], {}
    rng = np.random.default_rng(7)
    for x in INDICES:
        try:
            if is_demo:
                d = pd.bdate_range("2000-01-03", "2026-11-30")
                s = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, len(d)))), index=d)
            else:
                s = yahoo_daily(x.symbol, x.adj) if x.source == "yahoo" else naver_daily(x.symbol)
            s = s.dropna()
            s = s[s.index <= pd.Timestamp.today()]
            last, t = float(s.iloc[-1]), s.index[-1]
            def back(off):
                p = s[s.index <= t - off]
                return None if p.empty else round((last / float(p.iloc[-1]) - 1) * 100, 1)
            ytd = s[s.index < pd.Timestamp(t.year, 1, 1)]
            peak_t = s.idxmax()
            m = monthly(s).reindex(index)
            series[x.key] = monthly(s)
            out[x.market].append({
                "key": x.key, "name": x.name, "kind": x.kind, "note": x.note,
                "source": f"{'Yahoo Finance' if x.source == 'yahoo' else '네이버 금융'} {x.symbol}",
                "value": round(last, 2), "date": f"{t:%Y-%m-%d}", "start": f"{s.index[0]:%Y-%m}",
                "chg1m": back(pd.DateOffset(months=1)), "chg1y": back(pd.DateOffset(years=1)),
                "ytd": None if ytd.empty else round((last / float(ytd.iloc[-1]) - 1) * 100, 1),
                "dd": round((last / float(s.max()) - 1) * 100, 1), "peak": f"{peak_t:%Y-%m-%d}",
                "hist": r(m, 2),
            })
        except Exception as e:  # 지수 하나가 실패해도 나머지는 계속
            failed.append(f"{x.market} {x.name}: {redact(str(e))}")
    return out, failed, series



def timing_targets(m: str, raw: pd.DataFrame, idx_series: dict, rep, is_demo: bool, failed: list) -> dict:
    """진입 타이밍 분석 대상: 주가지수(수익률), 10년 국채 금리(변화), 대표 스프레드(변화)."""
    t = {}
    def add(key, name, kind, unit, fn):
        try:
            s = fn()
            if s is not None and s.dropna().size > 60:
                s.index = s.index.normalize()
                t[key] = {"key": key, "name": name, "kind": kind, "unit": unit, "series": s.dropna()}
        except Exception as e:
            failed.append(f"{m} 타이밍 {name}: {redact(str(e))}")
    rng = np.random.default_rng(11 if m == "US" else 12)
    fake = lambda mu, sd: pd.Series(np.cumsum(rng.normal(mu, sd, len(raw.index))), index=raw.index)
    if m == "US":
        add("eq", "S&P 500", "ret", "%", lambda: np.exp(fake(.006, .045)) * 100 if is_demo else idx_series.get("idx_spx"))
        add("rate", "미국 10년 국채 금리", "chg", "%p", lambda: fake(0, .2) + 4 if is_demo else fred("DGS10"))
        add("spread", "Baa − 10년 국채 스프레드", "chg", "%p", lambda: rep)
    else:
        add("eq", "코스피", "ret", "%", lambda: np.exp(fake(.005, .06)) * 100 if is_demo else ecos(("802Y001", "D", "0001000")))
        add("rate", "국고채 10년 금리", "chg", "%p", lambda: fake(0, .2) + 3 if is_demo else ecos(("817Y002", "D", "010220000")))
        add("spread", "회사채 AA- 3년 − 국고 3년", "chg", "%p", lambda: rep)
    return t


def periods(flag: pd.Series) -> list[dict]:
    """True 가 이어진 기간을 [시작, 끝] 목록으로."""
    out, start, prev = [], None, None
    for t, v in flag.items():
        if v and start is None:
            start = t
        if not v and start is not None:
            out.append({"from": f"{start:%Y-%m}", "to": f"{prev:%Y-%m}"}); start = None
        prev = t
    if start is not None:
        out.append({"from": f"{start:%Y-%m}", "to": "진행 중"})
    # 2개월 이하로 끊긴 기간은 하나로 잇는다 (읽기 쉽게)
    merged = []
    for q in out:
        if merged and merged[-1]["to"] != "진행 중" and \
                (pd.Period(q["from"], "M") - pd.Period(merged[-1]["to"], "M")).n <= 3:
            merged[-1]["to"] = q["to"]
        else:
            merged.append(dict(q))
    return merged


def overheat_js(m: str, aux: dict) -> dict:
    """과열 경고 v2: 연료(과거 24개월 최고) × 열기(현재) 점수와 검증표."""
    sc = aux["score"]
    v, d = last_val(sc)
    lv = lambda k: last_val(aux[k])[0] if aux.get(k) is not None else None
    levels = {}
    for cut, name in engine.OVERHEAT["levels"]:
        levels[name] = periods(sc >= cut)
    return {"score": v, "date": d, "level": engine.overheat_level(np.nan if v is None else v),
            "fuel": lv("fuel"), "fuel_mem": lv("fuel_mem"), "heat": lv("heat"),
            "spread": lv("spread"), "valuation": lv("valuation"), "economy": lv("economy"),
            "rates": lv("rates"), "liquidity": lv("liquidity"),
            "rule": engine.OVERHEAT, "periods": levels, "check": engine.overheat_check(m, sc),
            "series": {"score": r(sc), "fuel": r(aux["fuel"]), "fuel_mem": r(aux["fuel_mem"]), "heat": r(aux["heat"]),
                       "economy": r(aux["economy"])}}


def pend_calc(res: dict, pend: dict) -> dict:
    raw_s = pend["raw"].dropna()
    if raw_s.empty:
        return {}
    t = raw_s.index[-1]
    parts = {g: (None if pd.isna(res[g]["own"].get(t, np.nan)) else round(float(res[g]["own"][t]), 1)) for g in pend["parts"]}
    return {"date": f"{t:%Y-%m}", "parts": parts, "weights": engine.PENDULUM_W, "raw": round(float(raw_s.iloc[-1]), 1),
            "pct": temp_calc(raw_s, 1, min_n=36)}


def block_calc(g: dict, temps: pd.DataFrame, group: str) -> dict:
    """마지막 달의 블록 온도가 어떤 지표 온도의 평균인지, 고유 온도가 어떤 블록의 평균인지."""
    own = g["own"].dropna()
    if own.empty:
        return {}
    t = own.index[-1]
    blocks = []
    for b in g["blocks"].columns:
        v = g["blocks"][b].get(t)
        members = [{"name": i.name, "temp": None if pd.isna(temps[i.key].get(t, np.nan)) else round(float(temps[i.key][t]), 1)}
                   for i in REGISTRY if i.group == group and i.block == b and i.score and i.key in temps]
        blocks.append({"name": BLOCKS[group][b], "value": None if pd.isna(v) else round(float(v), 1), "members": members})
    return {"date": f"{t:%Y-%m}", "blocks": blocks, "own": round(float(own.iloc[-1]), 1),
            "pct": temp_calc(g["page"].loc[:t], 1, min_n=36)}


def main():
    is_demo = "--demo" in sys.argv
    out_dir = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else ROOT / "docs" / "data"
    raw, failed, last = demo() if is_demo else collect()
    dates = [f"{d:%Y-%m}" for d in raw.index]
    head = {"generated": f"{pd.Timestamp.today():%Y-%m-%d}", "demo": is_demo, "failed": failed}
    common_js, credit_js, equity_js = dict(head, markets={}), dict(head, markets={}), dict(head, markets={}, ready=False)

    idx_rows, idx_failed, idx_series = index_rows(raw.index, is_demo)
    common_js["failed"] = common_js["failed"] + idx_failed

    for m in ["US", "KR"]:
        if not any(i.market == m and i.key in raw for i in REGISTRY):
            continue
        res = engine.build_market(m, raw, REGISTRY)
        pend = res["pendulum"]
        # 2026-12-07: 진자는 원점수로 판단한다. 백분위(pct)는 참고로만 남긴다.
        p_last, p_date = last_val(pend["raw"])
        stage, posture = engine.stage_of(p_last if p_last is not None else np.nan)
        fam_last = {k: last_val(v)[0] for k, v in pend["families"].items()}
        pcheck = engine.posture_check(stage, fam_last)
        # 대표 스프레드 (백테스트 기준)
        rep = (raw["us_aaa"] + raw["us_baa_aaa"]) if m == "US" and "us_aaa" in raw and "us_baa_aaa" in raw \
            else raw.get("kr_aa")
        rep_name = "Baa − 10년 국채 (= 우량 + 등급 프리미엄)" if m == "US" else "회사채 AA- 3년 − 국고 3년"

        cm = res.get("common")
        cr = res.get("credit")
        aux = res["aux"]
        tt = timing_targets(m, raw, idx_series, rep, is_demo, common_js["failed"])
        common_js["markets"][m] = {
            "pendulum": {"date": p_date, "score": p_last, "pct": last_val(pend["pct"])[0], "stage": stage,
                         "posture": posture if pcheck["ok"] else "행동 보류 (지표 가족 의견이 갈림)",
                         "posture_rule": posture, "families": fam_last, "family_check": pcheck,
                         "stages": [[c, n] for c, n, _ in engine.STAGES],
                         "raw": p_last, "parts": pend["parts"],
                         "parts_latest": {g: last_val(res[g]["own"])[0] for g in pend["parts"]},
                         "calc": pend_calc(res, pend)},
            "series": {"dates": dates, "pendulum": r(pend["raw"]), "pendulum_pct": r(pend["pct"]), "pendulum_raw": r(pend["raw"]),
                       "families": {k: r(v) for k, v in pend["families"].items()},
                       "common": r(cm["own"]) if cm else [], "credit_own": r(cr["own"]) if cr else [],
                       "equity_own": r(res["equity"]["own"]) if "equity" in res else []},
            "common_blocks": {BLOCKS["common"][b]: last_val(cm["blocks"][b])[0] for b in cm["blocks"]} if cm else {},
            "indicators": indicator_rows(raw, res["temps"], m, "common", last),
            "marks": engine.marks_check(pend["raw"], {"credit": cr["own"] if cr else None, "fuel": aux["fuel"]}) if m == "US" else [],
            "aux": overheat_js(m, aux),
            "forward": engine.forward_by_stage(pend["raw"], rep) if rep is not None else [],
            "forward_name": rep_name,
            "indices": idx_rows.get(m, []),
            "timing": timing.analyze(pend["raw"], tt, sig_p=pend["pct"]),
        }
        if cr:
            page_pct = engine.expanding_pct(cr["page"], min_n=36)
            cyc = cr["cycle"].replace("", np.nan).dropna()
            credit_js["markets"][m] = {
                "page": {"latest": last_val(cr["page"])[0], "own": last_val(cr["own"])[0],
                         "fuel": last_val(aux["fuel"])[0], "overheat": last_val(aux["score"])[0],
                         "overheat_level": engine.overheat_level(np.nan if last_val(aux["score"])[0] is None else last_val(aux["score"])[0]),
                         "pct": last_val(page_pct)[0],
                         "stage": engine.stage_of(np.nan if last_val(cr["page"])[0] is None else last_val(cr["page"])[0])[0],
                         "cycle": cyc.iloc[-1] if len(cyc) else "", "date": last_val(cr["page"])[1]},
                "blocks": {BLOCKS["credit"][b]: last_val(cr["blocks"][b])[0] for b in cr["blocks"]},
                "series": {"dates": dates, "page": r(cr["page"]), "page_pct": r(page_pct), "own": r(cr["own"]),
                           "blocks": {BLOCKS["credit"][b]: r(cr["blocks"][b]) for b in cr["blocks"]},
                           "cycle": list(cr["cycle"]), "rep": r(rep, 2) if rep is not None else [], "rep_name": rep_name},
                "indicators": indicator_rows(raw, res["temps"], m, "credit", last),
                "calc": block_calc(cr, res["temps"], "credit"),
            }
        eqg = res.get("equity")
        if eqg:
            page_pct = engine.expanding_pct(eqg["page"], min_n=36)
            eqs = tt.get("eq", {}).get("series")
            eq_rep = eqs.reindex(raw.index) if eqs is not None else None
            equity_js["markets"][m] = {
                "page": {"latest": last_val(eqg["page"])[0], "own": last_val(eqg["own"])[0],
                         "fuel": last_val(aux["fuel"])[0], "pct": last_val(page_pct)[0],
                         "stage": engine.stage_of(np.nan if last_val(eqg["page"])[0] is None else last_val(eqg["page"])[0])[0],
                         "date": last_val(eqg["page"])[1], "overheat": common_js["markets"][m]["aux"]["score"],
                         "overheat_level": common_js["markets"][m]["aux"]["level"]},
                "blocks": {BLOCKS["equity"][b]: last_val(eqg["blocks"][b])[0] for b in eqg["blocks"]},
                "series": {"dates": dates, "page": r(eqg["page"]), "page_pct": r(page_pct), "own": r(eqg["own"]),
                           "blocks": {BLOCKS["equity"][b]: r(eqg["blocks"][b]) for b in eqg["blocks"]},
                           "rep": r(eq_rep, 2) if eq_rep is not None else [],
                           "rep_name": tt["eq"]["name"] if "eq" in tt else ""},
                "indicators": indicator_rows(raw, res["temps"], m, "equity", last),
                "calc": block_calc(eqg, res["temps"], "equity"),
            }
            equity_js["ready"] = True

    # 안전장치: 점수 지표가 시장별로 4분의 1(최소 3개) 넘게 빠지면 결과가 왜곡되므로 기존 공개 데이터를 덮어쓰지 않는다
    if not is_demo:
        for mk in ["US", "KR"]:
            want = [i.key for i in REGISTRY if i.market == mk and i.score]
            miss = [k for k in want if k not in raw or raw[k].dropna().empty]
            if len(miss) > max(3, len(want) // 4):
                print(f"ABORT: {mk} 점수 지표 {len(miss)}/{len(want)}개 수집 실패 → 기존 데이터 유지")
                for f in common_js["failed"]:
                    print("  -", f)
                sys.exit(1)

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, js in [("common", common_js), ("credit", credit_js), ("equity", equity_js)]:
        (out_dir / f"{name}.json").write_text(json.dumps(js, ensure_ascii=False, separators=(",", ":")))
    summary = {m: (v["pendulum"]["stage"], v["pendulum"]["score"], v["pendulum"]["posture"], v["pendulum"]["families"])
               for m, v in common_js["markets"].items()}
    print("pendulum:", summary)
    failed = common_js["failed"]
    print("failed:", len(failed))
    for f in failed:
        print("  -", f)


if __name__ == "__main__":
    main()
