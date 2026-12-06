"""지표 정의.

두 종류로 나눈다.

role = "premium"     : 투자자가 위험에 요구하는 가격(리스크 프리미엄). 스프레드, 변동성 등.
                       z > 0 = 프리미엄이 두껍다(공포), z < 0 = 얇다(안일함).
role = "fundamental" : 실제 위험의 크기. 대출기준, 레버리지, 부실률, 경기.
                       z > 0 = 실제 위험이 커지는 중.

sign 은 원자료를 위 방향으로 맞추는 부호다.
(예: 10Y−3M 금리차는 작을수록(역전) 위험이 크므로 sign = −1)

리스크 프리미엄 왜곡 = 프리미엄 지수(RPI) − 펀더멘털 지수(FRI)
  크게 음수 → 위험은 쌓이는데 보상은 얇다 → 과열 신호
  크게 양수 → 실제 위험보다 공포가 과하다 → 진입 신호
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Indicator:
    key: str
    name: str
    source: str       # "fred" 또는 "ecos"
    code: str         # FRED id, 또는 ECOS "통계표/주기/항목". A-B 차, A/B 비율, :chgN, :pctN 변환
    market: str       # "US" 또는 "KR"
    role: str         # "premium" 또는 "fundamental"
    sign: int = 1
    unit: str = ""
    note: str = ""
    scale: float = 1.0  # 표시 단위 환산 (z-점수에는 영향 없음)


US = [
    # ---- 리스크 프리미엄 (가격)
    # 첫 프리미엄 지표가 대표 스프레드(차트·백테스트 기준)다. 장기 이력이 있는 Baa를 쓴다.
    Indicator("us_baa", "Baa − 10Y 국채", "fred", "BAA10Y", "US", "premium", 1, "%p",
              "1986년부터 일간. 장기 백테스트의 기준"),
    Indicator("us_baa_aaa", "Baa − Aaa 신용등급 스프레드", "fred", "BAA-AAA", "US", "premium", 1, "%p",
              "금리 수준과 무관한 순수 신용위험 보상. 1919년부터 월간"),
    Indicator("us_vix", "VIX", "fred", "VIXCLS", "US", "premium", 1, ""),
    # ICE BofA 지수는 FRED에서 최근 약 3년만 제공(라이선스). 60개월 이력이 쌓이기 전에는 지수에서 빠지고 값만 표시된다.
    Indicator("us_hy_oas", "HY OAS", "fred", "BAMLH0A0HYM2", "US", "premium", 1, "%p",
              "FRED 제공 이력이 약 3년이라 아직 지수 계산에서 제외"),
    Indicator("us_ig_oas", "IG OAS", "fred", "BAMLC0A0CM", "US", "premium", 1, "%p",
              "FRED 제공 이력이 약 3년이라 아직 지수 계산에서 제외"),
    Indicator("us_ccc_bb", "CCC − BB OAS 격차", "fred", "BAMLH0A3HYC-BAMLH0A1HYBB", "US", "premium", 1, "%p",
              "하위등급 위험 보상. FRED 이력이 짧아 아직 지수 계산에서 제외"),
    # ---- 펀더멘털 (실제 위험)
    Indicator("us_sloos", "SLOOS 대·중견기업 대출기준 순강화", "fred", "DRTSCILM", "US", "fundamental", 1, "%",
              "부도율을 12~18개월 선행"),
    Indicator("us_nfci_lev", "NFCI 레버리지 하위지수", "fred", "NFCILEVERAGE", "US", "fundamental", 1, ""),
    Indicator("us_corp_debt_gdp", "비금융기업 부채 / GDP", "fred", "BCNSDODNS/GDP", "US", "fundamental", 1, "%",
              "바이아웃·크레딧의 구조적 레버리지 (분기)", 0.1),
    Indicator("us_ci_delinq", "C&I 대출 연체율", "fred", "DRBLACBS", "US", "fundamental", 1, "%"),
    Indicator("us_t10y3m", "10Y − 3M 금리차", "fred", "T10Y3M", "US", "fundamental", -1, "%p",
              "역전(음수)일수록 경기 위험"),
    Indicator("us_unrate_chg", "실업률 12개월 변화", "fred", "UNRATE:chg12", "US", "fundamental", 1, "%p"),
]

# ECOS: 인증키를 환경변수 ECOS_API_KEY 로. 817Y002 = 시장금리(일별). 항목코드는 첫 실행 전 ECOS에서 대조.
KR = [
    Indicator("kr_aa", "회사채 AA- 3Y − 국고 3Y", "ecos", "817Y002/D/010300000-010200000", "KR", "premium", 1, "%p"),
    Indicator("kr_bbb", "회사채 BBB- 3Y − 국고 3Y", "ecos", "817Y002/D/010320000-010200000", "KR", "premium", 1, "%p"),
    Indicator("kr_bbb_aa", "BBB- − AA- 격차", "ecos", "817Y002/D/010320000-010300000", "KR", "premium", 1, "%p"),
    Indicator("kr_cp_cd", "CP 91일 − CD 91일", "ecos", "817Y002/D/010503000-010502000", "KR", "premium", 1, "%p",
              "단기자금시장 경색(2022년 레고랜드 사태 때 급등)"),
    Indicator("kr_fx", "원/달러 1년 변화율", "fred", "DEXKOUS:pct252", "KR", "fundamental", 1, "%",
              "원화 약세 = 외화 유출·달러 부채 부담"),
    Indicator("kr_t10y3y", "국고 10Y − 3Y 금리차", "ecos", "817Y002/D/010220000-010200000", "KR", "fundamental", -1, "%p"),
]

ALL = US + KR

# 신호 기준 (z 단위)
OVERHEAT = -1.0   # 왜곡(RPI − FRI)이 이보다 작으면 과열
ENTRY = 1.0       # 이보다 크면 진입
