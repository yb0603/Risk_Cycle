"""시장 지수 참고표. 온도·진자 점수에는 넣지 않는다(가격은 밸류에이션 지표와 겹치므로).

채권은 지수 자체를 무료로 받을 곳이 없어 해당 지수를 따르는 ETF의 분배금 재투자 가격(총수익)을 쓴다.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MarketIndex:
    key: str
    market: str      # "US" | "KR"
    kind: str        # "주식" | "채권"
    name: str
    source: str      # "yahoo" | "naver"
    symbol: str
    adj: bool = False
    note: str = ""


INDICES = [
    MarketIndex("idx_spx", "US", "주식", "S&P 500", "yahoo", "^GSPC", note="가격지수"),
    MarketIndex("idx_ndx", "US", "주식", "나스닥 100", "yahoo", "^NDX", note="가격지수"),
    MarketIndex("idx_agg", "US", "채권", "미국 종합채권 (AGG)", "yahoo", "AGG", True,
                "Bloomberg US Aggregate 추종 ETF, 총수익"),
    MarketIndex("idx_ief", "US", "채권", "미국 국채 7–10년 (IEF)", "yahoo", "IEF", True, "ICE 국채 7–10년 추종 ETF, 총수익"),
    MarketIndex("idx_lqd", "US", "채권", "미국 투자등급 회사채 (LQD)", "yahoo", "LQD", True, "iBoxx IG 추종 ETF, 총수익"),
    MarketIndex("idx_hyg", "US", "채권", "미국 하이일드 (HYG)", "yahoo", "HYG", True, "iBoxx HY 추종 ETF, 총수익"),
    MarketIndex("idx_k200", "KR", "주식", "코스피 200", "naver", "KPI200", note="가격지수, 2006년부터"),
    MarketIndex("idx_kq150", "KR", "주식", "코스닥 150 (KODEX ETF)", "yahoo", "229200.KS",
                note="지수 원자료를 무료로 받을 곳이 없어 추종 ETF 가격으로 대신함, 2015년부터"),
    MarketIndex("idx_ktb3", "KR", "채권", "한국 국고채 3년 (KODEX ETF)", "yahoo", "114260.KS", True, "추종 ETF, 총수익"),
    MarketIndex("idx_ktb10", "KR", "채권", "한국 국고채 10년 (KOSEF ETF)", "yahoo", "148070.KS", True, "추종 ETF, 총수익"),
    MarketIndex("idx_kbond", "KR", "채권", "한국 종합채권 AA- 이상 (KODEX ETF)", "yahoo", "273130.KS", True,
                "추종 ETF, 총수익, 2017년부터"),
]
