"""설계 원칙 점검: 지표는 한 번만, 정해진 그룹·블록에만 속한다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from riskcycle.registry import BLOCKS, GROUPS, REGISTRY  # noqa: E402
from riskcycle.sources import FUNCS  # noqa: E402


def test_keys_unique():
    keys = [i.key for i in REGISTRY]
    assert len(keys) == len(set(keys)), "같은 지표 키가 두 번 정의됨"


def test_same_source_not_scored_twice():
    seen = {}
    for i in REGISTRY:
        if not i.score:
            continue
        sig = (i.market, i.fetch)
        assert sig not in seen, f"{i.key} 와 {seen.get(sig)} 가 같은 데이터를 중복 점수화"
        seen[sig] = i.key


def test_group_and_block_valid():
    for i in REGISTRY:
        assert i.group in GROUPS, i.key
        assert i.block in BLOCKS[i.group], i.key
        assert i.hot in (1, -1), i.key
        assert i.market in ("US", "KR"), i.key
        assert i.fetch[0] in FUNCS, i.key


def test_no_secrets_in_registry():
    text = (Path(__file__).resolve().parent.parent / "riskcycle" / "registry.py").read_text()
    assert "api_key=" not in text.lower()


def test_common_not_in_scores():
    """금리·유동성·경기(공통)는 진자 가중치에 들어가지 않는다 (2026-12-07 결정)."""
    from riskcycle.engine import PENDULUM_W
    assert "common" not in PENDULUM_W
    assert abs(sum(PENDULUM_W.values()) - 1) < 1e-9


def test_release_lag_shift():
    """분기 FRED 자료는 발표 시차만큼 뒤로 밀린다 (룩어헤드 방지)."""
    import pandas as pd
    from riskcycle import sources
    s = pd.Series([1.0, 2.0], index=pd.to_datetime(["2024-01-01", "2024-04-01"]))
    out = sources._shift(s, sources.FRED_QLAG["NCBEILQ027S"], "x")
    assert out.index[0] == pd.Timestamp("2024-06-01")
    assert sources.monthly(out).index[0] == pd.Timestamp("2024-06-30")


def test_posture_needs_two_families():
    from riskcycle.engine import posture_check, stage_of
    assert stage_of(72)[0] == "탐욕" and stage_of(45)[0] == "공포" and stage_of(60)[0] == "중간"
    assert posture_check("탐욕", {"밸류에이션": 90, "크레딧": 75, "심리": 20})["ok"]
    assert not posture_check("공포", {"밸류에이션": 30, "크레딧": 60, "심리": 55})["ok"]
    assert posture_check("중간", {"밸류에이션": 30})["ok"]
