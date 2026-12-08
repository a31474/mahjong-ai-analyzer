import json
import urllib.request

import pytest

from salasa import fetch_record
from tests.record_fixtures import load_flat, wrap_v2, platform_data


def _mock_response(payload: dict):
    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(payload).encode('utf-8')

    return FakeResp()


def test_fetch_record_keeps_score_rank(monkeypatch):
    """fetch_record 返回的 players 必须保留平台最终 score/rank（前端反推起始分依赖）。"""
    platform_payload = {
        'success': True,
        'data': {
            'game_id': 'abc123',
            'rule': 'guobiao',
            'players': [
                {'user_id': 1, 'username': '甲', 'score': 71, 'rank': 1, 'original_player_index': 0},
                {'user_id': 2, 'username': '乙', 'score': 55, 'rank': 2, 'original_player_index': 1},
                {'user_id': 3, 'username': '丙', 'score': -12, 'rank': 3, 'original_player_index': 2},
                {'user_id': 4, 'username': '丁', 'score': -114, 'rank': 4, 'original_player_index': 3},
            ],
            'record': {'game_title': {}, 'game_round': {}},
        },
    }
    monkeypatch.setattr(
        urllib.request, 'urlopen',
        lambda url, timeout: _mock_response(platform_payload),
    )
    out = fetch_record('abc123', 'https://salasasa.cn')
    scores = {p['original']: p['score'] for p in out['players']}
    ranks = {p['original']: p['rank'] for p in out['players']}
    assert scores == {0: 71, 1: 55, 2: -12, 3: -114}
    assert ranks == {0: 1, 1: 2, 2: 3, 3: 4}


def _fetch_with(monkeypatch, data):
    monkeypatch.setattr(
        urllib.request, 'urlopen',
        lambda url, timeout: _mock_response({'success': True, 'data': data}),
    )
    return fetch_record('v2game01', 'https://salasasa.cn')


def test_fetch_record_v2_container(monkeypatch):
    """0.5.x 平台返回 match record v2 容器：选中 main 桌、players 取该桌快照。"""
    flat = load_flat()
    out = _fetch_with(monkeypatch, platform_data(wrap_v2(flat)))
    assert out['selected_table_id'] == 'main'
    assert set(out['record']['tables']) == {'main'}       # 原样保留正文供缓存
    assert out['sub_rule'] == 'guobiao/standard'
    assert out['room_type'] == 'match'
    assert out['match_type'] == '4/4_rank'
    assert [p['original'] for p in out['players']] == [0, 1, 2, 3]
    assert {p['original']: p['username'] for p in out['players']} == {
        0: '玩家A', 1: '玩家B', 2: '玩家C', 3: '玩家D'}


def test_fetch_record_empty_body_raises(monkeypatch):
    """正文缺失（锁定/隐藏/接口变化）时报错，而不是静默空牌谱。"""
    with pytest.raises(RuntimeError, match='为空'):
        _fetch_with(monkeypatch, {'game_id': 'x', 'record': None})
