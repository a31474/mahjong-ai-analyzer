"""牌谱正文版本兼容层：旧平铺 / 平台外壳 / match record v2 容器。"""
import pytest

from record_format import select_payload, table_players
from tests.record_fixtures import load_flat, wrap_v2, platform_data


def test_flat_payload_unchanged():
    flat = load_flat()
    payload, table_id = select_payload(flat)
    assert payload is flat and table_id is None


def test_platform_wrapper_unwrapped():
    flat = load_flat()
    data = platform_data(wrap_v2(flat))
    payload, table_id = select_payload(data)
    assert table_id == 'main'
    assert payload['game_round'] is data['record']['tables']['main']['payload']['game_round']


def test_v2_container_main():
    flat = load_flat()
    container = wrap_v2(flat)
    payload, table_id = select_payload(container)
    assert table_id == 'main'
    assert set(payload['game_round']) == {'round_index_1', 'round_index_2'}


def test_v2_selected_table_wins():
    """复式 open/closed 两桌：以平台给的 selected_table_id 为准。"""
    flat = load_flat()
    container = wrap_v2(flat)
    container['tables']['closed'] = {
        'table_id': 'closed', 'payload': {'game_title': {'rule': 'sichuan'},
                                          'game_round': {'round_index_1': {}}},
        'players': []}
    container['selected_table_id'] = 'closed'
    payload, table_id = select_payload(container)
    assert table_id == 'closed'
    assert payload['game_title']['rule'] == 'sichuan'


def test_v2_missing_main_falls_back_to_available_table():
    """main 桌缺失/隐藏（payload=null）时退到有正文的桌。"""
    flat = load_flat()
    container = wrap_v2(flat, table='open')
    container['tables']['main'] = {'table_id': 'main', 'payload': None,
                                   'record_state': 'missing'}
    payload, table_id = select_payload(container)
    assert table_id == 'open'
    assert payload['game_round']


def test_v2_without_usable_table_raises():
    with pytest.raises(ValueError, match='桌'):
        select_payload({'tables': {'main': {'payload': None}}})


def test_non_record_raises():
    with pytest.raises(ValueError):
        select_payload(None)
    with pytest.raises(ValueError, match='game_round'):
        select_payload({'game_title': {}})


def test_table_players():
    flat = load_flat()
    container = wrap_v2(flat)
    players = table_players(container)
    assert [p['original_player_index'] for p in players] == [0, 1, 2, 3]
    assert players[0]['username'] == flat['game_title']['p0_name']
    # 旧平铺没有每桌 players
    assert table_players(flat) == []
