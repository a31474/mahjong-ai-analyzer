"""牌谱测试数据：旧平铺正文与 open_mahjong 0.5.x 的 match record v2 容器。

v2 容器把每桌牌谱包在 ``tables[table_id].payload`` 里（见
``open_mahjong_server/server/gamestate/public/game_record_format.md``）。测试里
用同一份旧平铺数据现场包一层，既覆盖新格式，又不用再存一份大 fixture。
"""
import copy
import json
import os

FIXTURE = os.path.join(os.path.dirname(__file__), 'fixtures', 'guobiao_example.json')


def load_flat():
    """旧平铺正文：{"game_title": ..., "game_round": ...}。"""
    with open(FIXTURE, encoding='utf-8') as f:
        return json.load(f)


def players_from_title(title, scores=(71, 55, -12, -114)):
    return [{'user_id': title.get('p%d_uid' % i), 'username': title.get('p%d_name' % i),
             'score': scores[i], 'rank': i + 1, 'original_player_index': i}
            for i in range(4)]


def wrap_v2(flat, table='main', players=None, selected_table_id=None):
    """把旧平铺正文包成 v2 容器；players 为空时按 game_title 的 pN_uid/pN_name 生成。"""
    payload = copy.deepcopy(flat)
    title = payload.get('game_title') or {}
    container = {
        'format': 'open_mahjong.match_record',
        'schema_version': 2,
        'match_id': 'test-match',
        'match_format': 'single_table',
        'rule': title.get('rule', 'guobiao'),
        'sub_rule': title.get('sub_rule'),
        'completeness': 'complete',
        'tables': {
            table: {
                'table_id': table,
                'table_record_id': 'TABLEREC01',
                'record_state': 'complete',
                'payload_codec': 'om.action_ticks.v1',
                'payload': payload,
                'players': players if players is not None else players_from_title(title),
                'round_meta': {},
                'source_sha256': '0' * 64,
            },
        },
    }
    if selected_table_id:
        container['selected_table_id'] = selected_table_id
    return container


def platform_data(container, game_id='v2game01', **extra):
    """平台 /api/platform/record/<id> 的 data 外壳。"""
    data = {
        'game_id': game_id,
        'rule': 'guobiao',
        'sub_rule': 'guobiao/standard',
        'room_type': 'match',
        'match_type': '4/4_rank',
        'selected_table_id': next(iter(container['tables'])),
        'players': [dict(p, table_id=next(iter(container['tables'])))
                    for p in next(iter(container['tables'].values()))['players']],
        'record': container,
    }
    data.update(extra)
    return data
