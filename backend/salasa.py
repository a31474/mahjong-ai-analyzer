import urllib.request, urllib.error, json
from urllib.parse import quote

from record_format import select_payload, table_players, normalize_players

def _players(data, record, table_id):
    """选中桌的玩家快照。

    0.5.x 的 API 把每桌 players 放在 `tables[id].players`（含 original_player_index）；
    旧 API（以及隐藏桌）只在顶层给一份，按 table_id 过滤后回退。
    """
    raw = table_players(record, table_id)
    if not raw:
        raw = [p for p in (data.get('players') or [])
               if isinstance(p, dict) and p.get('table_id') in (None, table_id)]
    return normalize_players(raw)

def fetch_record(game_id, platform='https://salasasa.cn'):
    url = '%s/api/platform/record/%s' % (platform.rstrip('/'), quote(game_id, safe=''))
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            data = json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raise RuntimeError('HTTP %d: %s' % (e.code, url)) from e
    if not data.get('success'):
        raise RuntimeError('平台返回失败: %r' % data)
    d = data['data']
    record = d.get('record')
    if not isinstance(record, dict):
        raise RuntimeError('平台返回的牌谱正文为空: %r' % (record,))
    # 解包 match record v2 容器，拿到要分析的那一桌（普通对局为 main）与元信息
    payload, table_id = select_payload(record, d.get('selected_table_id'))
    title = payload.get('game_title') or {}
    return {'game_id': d.get('game_id'), 'rule': d.get('rule') or title.get('rule'),
            'sub_rule': d.get('sub_rule') or title.get('sub_rule'),
            'room_type': d.get('room_type') or title.get('room_type'),
            'match_type': d.get('match_type'),
            'selected_table_id': table_id,
            'players': _players(d, record, table_id), 'record': record}
