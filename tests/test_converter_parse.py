import json
from converter import parse_record, RoundRecord, GameRecord
from tests.record_fixtures import load_flat, wrap_v2, platform_data

def _load():
    with open('tests/fixtures/guobiao_example.json') as f:
        data = json.load(f)
    return data

def test_parse_rounds():
    data = _load()
    g = parse_record(data, 'demo1', [], 'guobiao')
    assert isinstance(g, GameRecord)
    assert len(g.rounds) == 2
    r1 = g.rounds[0]
    assert r1.current_round == 1
    assert r1.seats == [0, 1, 2, 3]
    assert len(r1.hands[0]) == 13

def test_hands_contain_flower():
    data = _load()
    g = parse_record(data, 'demo1', [], 'guobiao')
    assert 53 in g.rounds[0].hands[0]      # p0 起手含花 53

def test_bh_variants():
    data = _load()
    g = parse_record(data, 'demo1', [], 'guobiao')
    bh3 = [t for t in g.rounds[0].action_ticks if t[0] == 'bh']
    assert bh3 and bh3[0][0] == 'bh'       # 3 元素 bh 可解析

def _signature(g):
    """回合 / 手牌 / tick 的可比较快照（用于确认不同外形解析结果一致）。"""
    return [((r.round_index, r.current_round), r.seats, r.dealer_index,
             r.start_player_index, r.hands, r.action_ticks) for r in g.rounds]

def test_parse_v2_container_matches_flat():
    """0.5.x 的 tables[table].payload 容器与旧平铺正文解析结果一致。"""
    flat = load_flat()
    old = parse_record(flat, 'demo1', [], 'guobiao')
    new = parse_record(wrap_v2(flat), 'demo1', [], 'guobiao')
    assert _signature(new) == _signature(old)
    assert len(new.rounds) == 2

def test_parse_platform_wrapper():
    """平台 /api/platform/record/<id> 的 data 外壳（record 字段里是 v2 容器）。"""
    flat = load_flat()
    g = parse_record(platform_data(wrap_v2(flat)), 'demo1', [], None)
    assert len(g.rounds) == 2
    assert g.rule == 'guobiao'            # rule 缺省时从 game_title 取
