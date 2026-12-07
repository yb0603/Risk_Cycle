"""지표 목록. 모든 지표는 여기에서 한 번만 정의한다.

group  : "common"(공통 블록) | "equity"(주식 전용) | "credit"(크레딧 전용)
block  : 그룹 안의 블록
hot    : 값이 클수록 '뜨거운'(탐욕·안일·완화) 방향이면 +1, 작을수록 뜨거우면 -1
score  : False 이면 화면에만 표시하고 점수에는 쓰지 않는다
fetch  : sources.py 의 함수 이름과 인자. 지표마다 계산식이 달라 함수로 둔다.

온도 0 = 극단적 공포(쌈), 100 = 극단적 탐욕(비쌈).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Indicator:
    key: str
    market: str           # "US" | "KR"
    group: str            # "common" | "equity" | "credit"
    block: str
    name: str
    hot: int
    fetch: tuple          # (함수 이름, 인자...)
    unit: str = ""
    why: str = ""
    source: str = ""
    score: bool = True
    status: str = ""      # 유지 / 이동 / 신규 / 통합 / 표시만
    stale: int = 6        # 새 값이 없을 때 마지막 값을 최대 몇 개월 쓰는가 (분기·발표 지연이 긴 지표는 12)


GROUPS = {"common": "공통", "equity": "주식", "credit": "크레딧"}

BLOCKS = {
    "common": {"rates": "금리", "liquidity": "유동성", "economy": "경기", "excess": "경제 대비 유동성(연료)"},
    "credit": {"spread": "스프레드", "excess": "내재 vs 실제 손실",
               "leverage": "레버리지·인수금융", "lending": "대출기준·발행"},
    "equity": {"valuation": "밸류에이션", "erp": "주식 위험 프리미엄", "sentiment": "심리·수급"},
}

# 817Y002 = 시장금리(일별). 항목: 010200000 국고3Y, 010220000 국고10Y, 010300000 회사채AA-3Y,
# 010320000 회사채BBB-3Y, 010502000 CD91일, 010503000 CP91일 (2026-12-06 실데이터로 확인)
I = Indicator
REGISTRY: list[Indicator] = [
    # ================================================================ 공통 · 미국
    I("us_real10", "US", "common", "rates", "10년 실질금리", -1, ("fred", "DFII10"), "%",
      "모든 자산 가격의 할인율. 낮을수록 위험자산에 우호적", "FRED DFII10", status="신규"),
    I("us_curve", "US", "common", "rates", "10년 − 3개월 금리차", -1, ("fred_diff", "DGS10", "DGS3MO"), "%p",
      "좁아지거나 역전(음수)될수록 사이클 후반의 신호", "FRED DGS10, DGS3MO", status="이동"),
    I("us_m2", "US", "common", "liquidity", "M2 증가율(전년비)", 1, ("fred_pct", "M2SL", 12), "%",
      "시장에 풀린 돈의 방향", "FRED M2SL", status="신규"),
    I("us_fedbs", "US", "common", "liquidity", "연준 자산 증가율(전년비)", 1, ("fred_pct", "WALCL", 52), "%",
      "양적완화(+)·긴축(−)", "FRED WALCL", status="신규"),
    I("us_unemp", "US", "common", "economy", "실업률 12개월 변화", -1, ("fred_chg", "UNRATE", 12), "%p",
      "실업률이 오르기 시작하면 경기 둔화", "FRED UNRATE", status="이동"),
    I("us_r_g", "US", "common", "excess", "10년 금리 − 명목 성장률 (r − g)", -1, ("r_minus_g", "US"), "%p",
      "금리가 경제 성장률보다 낮을수록 돈 빌리기 쉬운 환경", "FRED DGS10, GDP", status="신규", stale=12),
    I("us_m2_gdp", "US", "common", "excess", "M2 증가율 − 명목 GDP 증가율", 1, ("m2_minus_gdp", "US"), "%p",
      "경제가 필요로 하는 것보다 더 풀린 돈", "FRED M2SL, GDP", status="신규", stale=12),
    I("us_nfci", "US", "common", "excess", "시카고 연은 금융여건지수 (NFCI)", -1, ("fred", "NFCI"), "",
      "0보다 낮으면 평균보다 느슨한 금융여건", "FRED NFCI", status="신규"),
    I("us_gap", "US", "common", "excess", "민간신용/GDP 갭 (BIS)", 1, ("bis_gap", "US"), "%p",
      "장기 추세보다 신용이 얼마나 빨리 늘었나", "BIS 신용갭 통계", status="신규", stale=12),
    # ================================================================ 공통 · 한국
    I("kr_real10", "KR", "common", "rates", "국고 10년 − 기대인플레이션", -1,
      ("ecos_diff", ("817Y002", "D", "010220000"), ("511Y003", "M", "FMB")), "%p",
      "한국의 실질금리 근사치", "ECOS 817Y002, 511Y003", status="신규"),
    I("kr_curve", "KR", "common", "rates", "국고 10년 − 3년 금리차", -1,
      ("ecos_diff", ("817Y002", "D", "010220000"), ("817Y002", "D", "010200000")), "%p",
      "장단기 금리차", "ECOS 817Y002", status="이동"),
    I("kr_m2", "KR", "common", "liquidity", "M2 증가율(전년비)", 1, ("ecos_pct", ("161Y005", "M", "BBHS00"), 12), "%",
      "시장에 풀린 돈의 방향", "ECOS 161Y005", status="신규"),
    I("kr_fx", "KR", "common", "liquidity", "원/달러 1년 변화율", -1, ("fred_pct", "DEXKOUS", 252), "%",
      "원화 약세(+)는 외국인 자금 이탈·달러 부채 부담", "FRED DEXKOUS", status="이동"),
    I("kr_unemp", "KR", "common", "economy", "실업률 12개월 변화", -1, ("kr_unemp_chg",), "%p",
      "실업률이 오르기 시작하면 경기 둔화 (실업자 ÷ 경제활동인구)", "ECOS 901Y027", status="이동"),
    I("kr_cli", "KR", "common", "economy", "선행지수 순환변동치", 1, ("ecos", ("901Y067", "M", "I16E")), "",
      "100보다 높으면 경기 확장 국면", "ECOS 901Y067", status="신규"),

    # ================================================================ 주식 · 미국
    I("us_cape", "US", "equity", "valuation", "경기조정 PER (Shiller CAPE)", 1, ("us_cape",), "배",
      "10년 평균 실질이익 대비 주가. Shiller 자료가 끝난 뒤는 가격·물가 변화로 연장 추정", "Shiller ie_data, Yahoo ^GSPC, FRED CPIAUCSL", status="신규"),
    I("us_buffett", "US", "equity", "valuation", "시가총액 / GDP (버핏 지표)", 1,
      ("fred_ratio", "NCBEILQ027S", "GDP", 100), "%", "경제 규모 대비 주식시장 크기", "FRED NCBEILQ027S, GDP", status="신규", stale=12),
    I("us_erp", "US", "equity", "erp", "주식 위험 프리미엄 (CAPE 이익수익률 − 실질금리)", -1, ("us_erp",), "%p",
      "주식이 채권보다 더 주는 기대 보상. 낮을수록 주식이 비쌈", "Shiller CAPE, FRED DFII10", status="신규"),
    I("us_vix", "US", "equity", "sentiment", "VIX (변동성 지수)", -1, ("fred", "VIXCLS"), "",
      "옵션시장이 보는 공포. 낮을수록 안일", "FRED VIXCLS", status="신규"),
    I("us_margin", "US", "equity", "sentiment", "신용(마진) 대출 / 시가총액", 1,
      ("fred_ratio", "BOGZ1FL663067003Q", "NCBEILQ027S", 100000), "%", "빚내서 주식을 사는 정도", "FRED Z.1 BOGZ1FL663067003Q", status="신규", stale=12),
    # ================================================================ 주식 · 한국
    I("kr_per", "KR", "equity", "valuation", "코스피 PER", 1, ("ecos", ("901Y014", "M", "1110000")), "배",
      "이익 대비 주가", "ECOS 901Y014", status="신규"),
    I("kr_buffett", "KR", "equity", "valuation", "코스피 시가총액 / GDP", 1, ("kr_buffett",), "%",
      "경제 규모 대비 주식시장 크기", "ECOS 901Y014, 200Y107", status="신규", stale=12),
    I("kr_erp", "KR", "equity", "erp", "주식 위험 프리미엄 (코스피 이익수익률 − 실질금리)", -1, ("kr_erp",), "%p",
      "주식이 채권보다 더 주는 기대 보상. 낮을수록 주식이 비쌈", "ECOS 901Y014, 817Y002, 511Y003", status="신규"),
    I("kr_vol", "KR", "equity", "sentiment", "코스피 3개월 변동성", -1, ("kospi_vol",), "%",
      "실제 주가 흔들림(연율). 낮을수록 안일", "ECOS 802Y001", status="신규"),
    I("kr_margin", "KR", "equity", "sentiment", "신용융자 잔고 / 시가총액", 1, ("kr_margin",), "%",
      "빚내서 주식을 사는 정도", "ECOS 901Y056, 901Y014", status="신규"),

    # ================================================================ 공통 · 한국 · 경제 대비 유동성
    I("kr_r_g", "KR", "common", "excess", "국고 10년 − 명목 성장률 (r − g)", -1, ("r_minus_g", "KR"), "%p",
      "금리가 경제 성장률보다 낮을수록 돈 빌리기 쉬운 환경", "ECOS 817Y002, 200Y107", status="신규", stale=12),
    I("kr_m2_gdp", "KR", "common", "excess", "M2 증가율 − 명목 GDP 증가율", 1, ("m2_minus_gdp", "KR"), "%p",
      "경제가 필요로 하는 것보다 더 풀린 돈", "ECOS 161Y005, 200Y107", status="신규", stale=12),
    I("kr_gap", "KR", "common", "excess", "민간신용/GDP 갭 (BIS)", 1, ("bis_gap", "KR"), "%p",
      "장기 추세보다 신용이 얼마나 빨리 늘었나", "BIS 신용갭 통계", status="신규", stale=12),

    # ================================================================ 크레딧 · 미국
    I("us_aaa", "US", "credit", "spread", "우량 프리미엄 (Aaa − 10년 국채)", -1, ("fred", "AAA10Y"), "%p",
      "최우량 회사채의 위험 보상", "FRED AAA10Y", status="통합"),
    I("us_baa_aaa", "US", "credit", "spread", "등급 프리미엄 (Baa − Aaa)", -1, ("fred_diff", "BAA", "AAA"), "%p",
      "등급 간 차별화. 좁을수록 하위등급에 관대", "FRED BAA, AAA", status="유지"),
    I("us_cp", "US", "credit", "spread", "단기자금 스프레드 (CP 3개월 − T-bill)", -1, ("fred_diff", "CPF3M", "TB3MS"), "%p",
      "단기자금시장 경색", "FRED CPF3M, TB3MS", status="유지"),
    I("us_hy", "US", "credit", "spread", "HY OAS", -1, ("fred", "BAMLH0A0HYM2"), "%p",
      "대표 지표지만 FRED 제공 이력이 약 3년이라 표시만", "FRED (ICE BofA)", score=False, status="표시만"),
    I("us_ig", "US", "credit", "spread", "IG OAS", -1, ("fred", "BAMLC0A0CM"), "%p",
      "FRED 제공 이력이 약 3년이라 표시만", "FRED (ICE BofA)", score=False, status="표시만"),
    I("us_excess", "US", "credit", "excess", "초과 프리미엄 (Baa 스프레드 − 기업대출 상각률)", -1,
      ("fred_diff", "BAA10Y", "CORBLACBS"), "%p",
      "스프레드가 실제 손실을 얼마나 넘어서 보상하는가", "FRED BAA10Y, CORBLACBS", status="신규", stale=12),
    I("us_corp_debt", "US", "credit", "leverage", "비금융기업 부채 / GDP", 1, ("fred_ratio", "BCNSDODNS", "GDP", 100), "%",
      "기업 부문의 구조적 레버리지", "FRED BCNSDODNS, GDP", status="유지", stale=12),
    I("us_sloos", "US", "credit", "lending", "은행 대출기준 순강화 비율 (SLOOS)", -1, ("fred", "DRTSCILM"), "%",
      "대출 기준을 조인 은행 비율 − 푼 은행 비율. 조이는 쪽(+)일수록 차가움", "FRED DRTSCILM", status="유지", stale=12),
    # ================================================================ 크레딧 · 한국
    I("kr_aa", "KR", "credit", "spread", "우량 프리미엄 (회사채 AA- 3년 − 국고 3년)", -1,
      ("ecos_diff", ("817Y002", "D", "010300000"), ("817Y002", "D", "010200000")), "%p",
      "우량 회사채의 위험 보상", "ECOS 817Y002", status="통합"),
    I("kr_bbb_aa", "KR", "credit", "spread", "등급 프리미엄 (BBB- − AA-)", -1,
      ("ecos_diff", ("817Y002", "D", "010320000"), ("817Y002", "D", "010300000")), "%p",
      "등급 간 차별화", "ECOS 817Y002", status="유지"),
    I("kr_cp", "KR", "credit", "spread", "단기자금 스프레드 (CP 91일 − CD 91일)", -1,
      ("ecos_diff", ("817Y002", "D", "010503000"), ("817Y002", "D", "010502000")), "%p",
      "단기자금시장 경색 (2022년 레고랜드 사태 때 급등)", "ECOS 817Y002", status="유지"),
    I("kr_corp_debt", "KR", "credit", "leverage", "비금융기업 신용 / GDP", 1, ("bis_credit", "KR"), "%",
      "기업 부문의 구조적 레버리지", "BIS 총신용 통계", status="신규", stale=12),
    I("kr_lend_attitude", "KR", "credit", "lending", "은행 대기업 대출태도지수", 1,
      ("ecos", ("514Y001", "Q", "AA01")), "",
      "은행의 대출 태도. +는 완화, −는 강화 (다음 분기 전망)", "ECOS 514Y001 대출행태서베이", status="신규", stale=12),
    I("kr_credit_risk", "KR", "credit", "lending", "은행 대기업 신용위험지수", -1,
      ("ecos", ("514Y002", "Q", "BB01")), "",
      "은행이 보는 차주 신용위험. 낮게 볼수록 안일", "ECOS 514Y002 대출행태서베이", status="신규", stale=12),
]


def by_key() -> dict[str, Indicator]:
    return {i.key: i for i in REGISTRY}
