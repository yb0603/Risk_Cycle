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

from riskcycle import engine
from riskcycle.registry import BLOCKS, GROUPS, REGISTRY
from riskcycle.sources import load, redact

ROOT = Path(__file__).parent
START = "1980-01-01"


def collect():
    raw, failed, last = {}, [], {}
    for ind in REGISTRY:
        try:
            s = load(ind.fetch)
            raw[ind.key] = s
            last[ind.key] = f"{s.dropna().index[-1]:%Y-%m}"
        except Exception as e:  # 한 지표 실패로 전체를 멈추지 않는다
            failed.append(f"{ind.market} {ind.name}: {redact(str(e))}")
    # 미래 날짜(전망치 등)가 섞이지 않도록 이번 달까지만 사용
    df = pd.DataFrame(raw).sort_index().loc[START:pd.Timestamp.today() + pd.offsets.MonthEnd(0)]
    return df.ffill(limit=6), failed, last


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
                     "hist": {"value": r(raw[i.key], 3), "temp": r(temps[i.key], 0) if i.key in temps else []}})
    return rows


def main():
    is_demo = "--demo" in sys.argv
    out_dir = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else ROOT / "docs" / "data"
    raw, failed, last = demo() if is_demo else collect()
    dates = [f"{d:%Y-%m}" for d in raw.index]
    head = {"generated": f"{pd.Timestamp.today():%Y-%m-%d}", "demo": is_demo, "failed": failed}
    common_js, credit_js, equity_js = dict(head, markets={}), dict(head, markets={}), dict(head, markets={}, ready=False)

    for m in ["US", "KR"]:
        if not any(i.market == m and i.key in raw for i in REGISTRY):
            continue
        res = engine.build_market(m, raw, REGISTRY)
        pend = res["pendulum"]
        p_last, p_date = last_val(pend["pct"])
        stage, posture = engine.stage_of(p_last if p_last is not None else np.nan)
        # 대표 스프레드 (백테스트 기준)
        rep = (raw["us_aaa"] + raw["us_baa_aaa"]) if m == "US" and "us_aaa" in raw and "us_baa_aaa" in raw \
            else raw.get("kr_aa")
        rep_name = "Baa − 10년 국채 (= 우량 + 등급 프리미엄)" if m == "US" else "회사채 AA- 3년 − 국고 3년"

        cm = res.get("common")
        cr = res.get("credit")
        common_js["markets"][m] = {
            "pendulum": {"date": p_date, "pct": p_last, "stage": stage, "posture": posture,
                         "raw": last_val(pend["raw"])[0], "parts": pend["parts"],
                         "parts_latest": {g: last_val(res[g]["own"])[0] for g in pend["parts"]}},
            "series": {"dates": dates, "pendulum": r(pend["pct"]), "pendulum_raw": r(pend["raw"]),
                       "common": r(cm["own"]) if cm else [], "credit_own": r(cr["own"]) if cr else [],
                       "equity_own": r(res["equity"]["own"]) if "equity" in res else []},
            "common_blocks": {BLOCKS["common"][b]: last_val(cm["blocks"][b])[0] for b in cm["blocks"]} if cm else {},
            "indicators": indicator_rows(raw, res["temps"], m, "common", last),
            "marks": engine.marks_check(pend["pct"], {g: res[g]["own"] for g in pend["parts"]}) if m == "US" else [],
            "forward": engine.forward_by_stage(pend["pct"], rep) if rep is not None else [],
            "forward_name": rep_name,
        }
        if cr:
            page_pct = engine.expanding_pct(cr["page"], min_n=36)
            cyc = cr["cycle"].replace("", np.nan).dropna()
            credit_js["markets"][m] = {
                "page": {"latest": last_val(cr["page"])[0], "own": last_val(cr["own"])[0],
                         "common": last_val(cm["own"])[0] if cm else None,
                         "pct": last_val(page_pct)[0],
                         "stage": engine.stage_of(np.nan if last_val(page_pct)[0] is None else last_val(page_pct)[0])[0],
                         "cycle": cyc.iloc[-1] if len(cyc) else "", "date": last_val(cr["page"])[1]},
                "blocks": {BLOCKS["credit"][b]: last_val(cr["blocks"][b])[0] for b in cr["blocks"]},
                "series": {"dates": dates, "page": r(cr["page"]), "page_pct": r(page_pct), "own": r(cr["own"]),
                           "blocks": {BLOCKS["credit"][b]: r(cr["blocks"][b]) for b in cr["blocks"]},
                           "cycle": list(cr["cycle"]), "rep": r(rep, 2) if rep is not None else [], "rep_name": rep_name},
                "indicators": indicator_rows(raw, res["temps"], m, "credit", last),
            }

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, js in [("common", common_js), ("credit", credit_js), ("equity", equity_js)]:
        (out_dir / f"{name}.json").write_text(json.dumps(js, ensure_ascii=False, separators=(",", ":")))
    summary = {m: (v["pendulum"]["stage"], v["pendulum"]["pct"]) for m, v in common_js["markets"].items()}
    print("pendulum:", summary)
    print("failed:", len(failed))
    for f in failed:
        print("  -", f)


if __name__ == "__main__":
    main()
